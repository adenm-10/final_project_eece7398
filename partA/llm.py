"""LLM access for the experiments: one ask() for every model.

    from partA.llm import ask
    r = ask("sonnet", system, user, schema, run=1, log={"experiment": "x3", "arm": "c2", "paper": pid})
    r["reply"]        # the parsed JSON object (None if the model never gave valid JSON)

The experiments don't know which route answered. Every route gets the same prompt: our system prompt, then the
reply format (a JSON Schema) written out in plain text. The reply is parsed and checked against the schema here,
and retried once with the error if it doesn't fit.

Routes
  claude_code  Claude Code headless (claude -p) on a Claude subscription: no API key. Tools off, our own system
               prompt, user and project settings ignored, run from one fixed empty folder, no background model calls.
               Claude Code still adds ~600 tokens we didn't write (a "Claude agent" line, folder, OS, model name,
               date, account details, a note on untrusted files); docs/LLM_BLOCKS.md states this. That text changes with
               the Claude Code version, so every call logs the version ("harness"). Costs are list-price estimates.
  ollama       a local model through Ollama (http://localhost:11434), context capped at QWEN_CONTEXT tokens.
               Ollama also forces the reply into the schema. Run n uses seed n.

Every answer is cached in cache/llm/<rung>/<key>.json (key = hash of route, model, prompts, schema, effort, run,
and tools if any), so a rerun sends nothing. Every ask() writes one row to cache/llm/calls.csv, cached or not.
With LLM_CACHE_ONLY=1 in the environment, a reply that is not in the cache raises an error instead of being sent:
use it to replay the published cache (README) without any LLM access or cost.
ask() may be called from several threads at once (the experiments send a few papers in parallel).

Files (X4 L4, the PDF): attach(path) copies the file into the work folder under a name made from its content and
returns that name; put it in the prompt and pass tools="Read". Only the claude_code route can read files.

python -m partA.llm --probe haiku sonnet opus qwen      one tiny classification per rung, printed as a table
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request

import jsonschema

from partA.read import REPO

# rung -> (route, model id)
MODELS = {
    "qwen": ("ollama", "qwen3:4b"),
    "haiku": ("claude_code", "claude-haiku-5-5"),
    "sonnet": ("claude_code", "claude-sonnet-5-5"),
    "opus": ("claude_code", "claude-opus-5-5"),
}
CACHE_DIR = os.path.join(REPO, "cache", "llm")
CALL_LOG = os.path.join(CACHE_DIR, "calls.csv")
CACHE_ONLY = os.environ.get("LLM_CACHE_ONLY") == "1"     # replay only: never send a call
# claude -p runs here: an empty folder, the same for every call, outside the project so its path says nothing
WORK_DIR = os.path.join(os.path.expanduser("~"), ".cache", "llm_workdir")
LOG_COLUMNS = ["time", "experiment", "arm", "paper", "rung", "model", "run", "cached", "ok", "attempts",
               "input_tokens", "output_tokens", "cost_usd", "seconds", "harness", "error", "key"]

EFFORT = None              # Claude effort level (None = the model's default); part of the cache key
CLAUDE_TIMEOUT = 900       # seconds for one claude -p call (a whole paper on Opus can be slow)
# no background Haiku call on every request; no self-update in the middle of a run
CLAUDE_ENV = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}
LIMIT_TEXT = re.compile(r"rate.?limit|usage limit|limit reached|overloaded|too many requests|\b(429|529)\b", re.I)
LIMIT_WAIT = 300           # seconds to wait when a usage or rate limit is hit
LIMIT_TRIES = 24           # ... and how often (24 x 5 min = 2 h) before giving up
TOOL_TURNS = 8             # with tools (L4 reads the PDF): at most this many turns
LOG_LOCK = threading.Lock()   # one writer at a time for the call log

OLLAMA_URL = "http://localhost:11434/api/chat"
QWEN_CONTEXT = 8192        # tokens: what fits next to a 4B model in the laptop's 4 GB GPU
QWEN_REPLY_ROOM = 1024     # tokens kept free for the reply
QWEN_THINK = False         # Qwen3's thinking mode off: answers come straight away
CHARS_PER_TOKEN = 3.0      # rough, on the safe side: a prompt longer than this estimate is refused, not cut
OLLAMA_TIMEOUT = 600


FORMAT_TEXT = ("Reply with only one JSON object that matches this JSON Schema. No other text, no code fences.\n"
               "JSON Schema:\n{schema}")
RETRY_TEXT = ("Your previous reply could not be used: {error}\n"
              "Reply again with only one JSON object that matches the JSON Schema.")
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


# ---------------------------------------------------------------- routes: (model, system, user, schema, run) -> dict

VERSION = {}               # claude --version, read once per process


def claude_version():
    if "claude" not in VERSION:
        done = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60)
        VERSION["claude"] = "claude-code " + (done.stdout.split() or ["unknown"])[0]
    return VERSION["claude"]


# Each returns {"text": the model's reply, "harness", "input_tokens", "output_tokens", "cost_usd"}, or
# {"limit": message} when a usage or rate limit was hit (the caller waits and tries again).
# Other failures raise RuntimeError.

def claude_code(model, system, user, schema, run, tools=""):
    os.makedirs(WORK_DIR, exist_ok=True)
    cmd = ["claude", "-p", "--model", model, "--system-prompt", system, "--tools", tools, "--setting-sources", "",
           "--output-format", "json", "--no-session-persistence"]
    if tools:              # e.g. "Read": allowed without asking, and only a few turns
        cmd += ["--allowedTools", tools, "--max-turns", str(TOOL_TURNS)]
    if EFFORT:
        cmd += ["--effort", EFFORT]
    done = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=WORK_DIR, timeout=CLAUDE_TIMEOUT,
                          env={**os.environ, **CLAUDE_ENV})
    try:
        out = json.loads(done.stdout)
    except json.JSONDecodeError:
        message = (done.stderr or done.stdout or "no output").strip()[-500:]
        if LIMIT_TEXT.search(message):
            return {"limit": message}
        raise RuntimeError(f"claude -p failed (exit {done.returncode}): {message}")
    if out.get("is_error"):
        message = str(out.get("result") or out.get("api_error_status") or out.get("subtype"))
        if LIMIT_TEXT.search(message) or out.get("api_error_status") in (429, 529):
            return {"limit": message}
        raise RuntimeError(f"claude -p error: {message}")
    usage = out.get("usage") or {}
    return {"text": out.get("result") or "", "harness": claude_version(),
            "input_tokens": sum(usage.get(k) or 0 for k in
                                ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "output_tokens": usage.get("output_tokens") or 0,
            "cost_usd": out.get("total_cost_usd")}


def ollama(model, system, user, schema, run, tools=""):
    if tools:
        raise ValueError("the ollama route has no tools")
    estimate = (len(system) + len(user)) / CHARS_PER_TOKEN
    if estimate > QWEN_CONTEXT - QWEN_REPLY_ROOM:
        raise ValueError(f"prompt too long for {model}: about {estimate:.0f} tokens, limit "
                         f"{QWEN_CONTEXT - QWEN_REPLY_ROOM}")
    body = {"model": model, "stream": False, "format": schema, "think": QWEN_THINK,
            "options": {"num_ctx": QWEN_CONTEXT, "seed": run},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    request = urllib.request.Request(OLLAMA_URL, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=OLLAMA_TIMEOUT) as response:
            out = json.loads(response.read())
    except urllib.error.URLError as e:
        raise RuntimeError(f"Ollama not reachable at {OLLAMA_URL} (is it installed and running?): {e}")
    if out.get("prompt_eval_count", 0) >= QWEN_CONTEXT - QWEN_REPLY_ROOM:
        raise ValueError(f"prompt filled the {QWEN_CONTEXT}-token context of {model}: it may have been cut")
    return {"text": out["message"]["content"], "harness": "ollama", "input_tokens": out.get("prompt_eval_count", 0),
            "output_tokens": out.get("eval_count", 0), "cost_usd": 0.0}


ROUTES = {"claude_code": claude_code, "ollama": ollama}


# ---------------------------------------------------------------- reply, cache, log

def parse_reply(text, schema):
    """(the JSON object, None) or (None, why it can't be used)."""
    text = FENCE.sub("", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None, "no JSON object in the reply"
    try:
        reply = json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        return None, f"not valid JSON ({e})"
    try:
        jsonschema.validate(reply, schema)
    except jsonschema.ValidationError as e:
        where = "/".join(str(p) for p in e.absolute_path) or "top level"
        return None, f"does not match the schema at {where}: {e.message}"
    return reply, None


def cache_key(route, model, system, user, schema, run, tools=""):
    parts = [route, model, system, user, schema, EFFORT, run] + ([tools] if tools else [])   # old keys stay valid
    text = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def write_log(row):
    with LOG_LOCK:
        os.makedirs(os.path.dirname(CALL_LOG), exist_ok=True)
        new = not os.path.exists(CALL_LOG)
        with open(CALL_LOG, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_COLUMNS, extrasaction="ignore")
            if new:
                writer.writeheader()
            writer.writerow(row)


def attach(path):
    """Copy a file (the paper's PDF) into the work folder as files/<hash of its bytes><ext>; returns that
    relative name for the prompt. Same bytes, same name, so the prompt (and the cache key) follow the content."""
    with open(path, "rb") as f:
        name = os.path.join("files", hashlib.sha256(f.read()).hexdigest()[:16] + os.path.splitext(path)[1])
    target = os.path.join(WORK_DIR, name)
    if not os.path.exists(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(path, target)
    return name


def call_with_waits(route, model, system, user, schema, run, tools=""):
    """One route call, waiting out usage limits."""
    for attempt in range(LIMIT_TRIES + 1):
        out = ROUTES[route](model, system, user, schema, run, tools)
        if "limit" not in out:
            return out
        if attempt == LIMIT_TRIES:
            raise RuntimeError(f"still limited after {LIMIT_TRIES} waits: {out['limit']}")
        print(f"  limit hit ({out['limit'][:80]}); waiting {LIMIT_WAIT} s")
        time.sleep(LIMIT_WAIT)


def ask(rung, system, user, schema, run=1, log=None, tools=""):
    """Ask one model for one JSON reply. Returns {"reply", "ok", "error", "attempts", "input_tokens",
    "output_tokens", "cost_usd", "seconds", "cached", "rung", "model", "run", "key"}. Tokens, cost and seconds
    are summed over attempts. A reply that is still invalid after one retry gives reply None and ok False.
    tools: "" (none) or a Claude Code tool list such as "Read" (claude_code route only)."""
    route, model = MODELS[rung]
    full_system = system + "\n\n" + FORMAT_TEXT.format(schema=json.dumps(schema, ensure_ascii=False))
    key = cache_key(route, model, full_system, user, schema, run, tools)
    path = os.path.join(CACHE_DIR, rung, key + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            result = {**json.load(f)["result"], "cached": True}
    elif CACHE_ONLY:
        raise RuntimeError(f"{rung} reply {key} is not in cache/llm; unset LLM_CACHE_ONLY to send the call")
    else:
        result = {"reply": None, "ok": False, "error": None, "attempts": 0, "harness": None, "input_tokens": 0,
                  "output_tokens": 0, "cost_usd": 0.0, "seconds": 0.0, "cached": False,
                  "rung": rung, "model": model, "run": run, "key": key}
        prompt, texts = user, []
        for attempt in (1, 2):
            start = time.time()
            try:
                out = call_with_waits(route, model, full_system, prompt, schema, run, tools)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                result["error"] = str(e)[:500]
                result["seconds"] += time.time() - start
                break
            result["seconds"] += time.time() - start
            result["attempts"] = attempt
            result["harness"] = out.get("harness")
            result["input_tokens"] += out["input_tokens"]
            result["output_tokens"] += out["output_tokens"]
            result["cost_usd"] = None if out["cost_usd"] is None or result["cost_usd"] is None \
                else result["cost_usd"] + out["cost_usd"]
            texts.append(out["text"])
            result["reply"], result["error"] = parse_reply(out["text"], schema)
            if result["reply"] is not None:
                result["ok"] = True
                break
            prompt = user + "\n\n" + RETRY_TEXT.format(error=result["error"])
        result["seconds"] = round(result["seconds"], 2)
        if result["ok"] or result["attempts"] == 2:  # a final answer; a crash (timeout, no Ollama) isn't cached
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"request": {"route": route, "model": model, "run": run, "effort": EFFORT,
                                       "tools": tools, "system": full_system, "user": user, "schema": schema},
                           "texts": texts, "result": result}, f, ensure_ascii=False, indent=1)
    write_log({**(log or {}), **result, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
    return result


# ---------------------------------------------------------------- probe: is each rung reachable?

PROBE_SYSTEM = "You label one specification from an analog circuit paper."
PROBE_USER = 'Specification: "The amplifier operates from a 1.8 V supply." Is the 1.8 V an objective or a constraint?'
PROBE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["role"],
                "properties": {"role": {"type": "string", "enum": ["objective", "constraint"]}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--probe", nargs="+", choices=sorted(MODELS), required=True)
    parser.add_argument("--run", type=int, default=1, help="change to send fresh calls instead of cached ones")
    args = parser.parse_args()
    print("| rung | model | ok | reply | in tokens | out tokens | cost $ (list) | s | cached | error |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for rung in args.probe:
        r = ask(rung, PROBE_SYSTEM, PROBE_USER, PROBE_SCHEMA, run=args.run,
                log={"experiment": "probe", "arm": "probe"})
        print(f"| {rung} | {r['model']} | {r['ok']} | {json.dumps(r['reply'])} | {r['input_tokens']} | "
              f"{r['output_tokens']} | {r['cost_usd']} | {r['seconds']} | {r['cached']} | {r['error'] or ''} |")


if __name__ == "__main__":
    main()
