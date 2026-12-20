"""Run listed HALO checkpoints through headless Claude Code or Codex.
The HALO repo is imported unchanged; only the model client is swapped.
Usage: python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/pilot100_keys.json --tag pilot [--workers 6]"""
import argparse, json, shutil, subprocess, sys, tempfile, time, os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "HALO"))
from command_parser import CommandParser                      # noqa: E402
from benchmark_catalog import ROOT_DIR, load_benchmark_items  # noqa: E402
from llm_client import LLMProtocolError, LLMTransportError, _parse_model_json  # noqa: E402
import evaluation.runner as R                                 # noqa: E402
from evaluation.prompt import build_agent_prompt              # noqa: E402
from evaluation.intensity import action_intensity             # noqa: E402

# Prices per million tokens (input, output), used only for the spending cap. These are assumed values.
PRICES = {"claude-opus-5-5": (4, 20), "claude-opus-5": (5, 25), "claude-opus-4": (5, 25),
          "claude-fable-5": (10, 50), "claude-haiku-5-5": (1, 5)}
LEDGER = W / "results" / "ledger.jsonl"
CAP_USD = 350.0
(W / "results").mkdir(exist_ok=True)
(W / "empty-cwd").mkdir(exist_ok=True)


def price(model, inp, out):
    pi, po = PRICES[max((k for k in PRICES if model.startswith(k)), key=len)]
    return (inp * pi + out * po) / 1e6


def spent():
    if not LEDGER.exists():
        return 0.0
    # Claude Code's own cost figure where it gave one, else the price table.
    rows = [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]
    return sum(r.get("cli_usd") or r["usd"] for r in rows)


class BudgetStop(LLMTransportError):
    pass

CLI_FLAGS = ["--tools", "", "--setting-sources", "", "--no-session-persistence",
             "--disable-slash-commands", "--strict-mcp-config",
             "--exclude-dynamic-system-prompt-sections", "--system-prompt", "",
             "--output-format", "json"]


class ClaudeCodeClient:
    def __init__(self, effort):
        self.effort = effort

    def evaluation_settings(self, model):
        return {"transport": "claude-code/headless", "effort": self.effort, "flags": CLI_FLAGS}

    def _once(self, prompt, model):
        total = spent()
        if total >= CAP_USD:
            raise BudgetStop(f"spending cap reached: ${total:.2f} of ${CAP_USD:.0f}", retryable=False)
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        proc = subprocess.run(
            ["claude", "-p", *CLI_FLAGS, "--model", model, "--effort", self.effort],
            input=prompt, capture_output=True, text=True, timeout=900,
            cwd=str(W / "empty-cwd"), env=env)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as error:
            raise LLMTransportError(f"non-JSON CLI output: {proc.stdout[:300]} {proc.stderr[:300]}") from error
        if data.get("is_error") or data.get("subtype") != "success":
            text = json.dumps({k: data.get(k) for k in ("subtype", "api_error_status", "result")})[:500]
            limit = "limit" in text.lower() and data.get("api_error_status") != 529
            raise LLMTransportError(f"CLI error: {text}", retryable=not limit)
        u = data.get("usage", {})
        thinking = (u.get("output_tokens_details") or {}).get("thinking_tokens", 0) or 0
        inp = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
               + u.get("cache_read_input_tokens", 0))
        out = u.get("output_tokens", 0)
        usd = price(model, inp, out)
        with open(LEDGER, "a") as ledger:
            ledger.write(json.dumps({"model": model, "effort": self.effort, "input": inp, "output": out,
                                     "usd": round(usd, 5), "cli_usd": data.get("total_cost_usd")}) + "\n")
        return {"raw_text": data.get("result", ""),
                "usage": {"input_tokens": inp, "completion_tokens": max(out - thinking, 0),
                          "reasoning_tokens": thinking, "total_tokens": inp + out},
                "endpoint": "claude-code/headless", "response_id": data.get("session_id"),
                "notional_cost_usd": data.get("total_cost_usd"), "list_usd": usd,
                "answered_by": sorted((data.get("modelUsage") or {}).keys()),
                "duration_ms": data.get("duration_ms")}

    def generate_json(self, prompt, model):
        for attempt in range(1, 6):
            try:
                call = self._once(prompt, model)
                break
            except subprocess.TimeoutExpired as error:
                err = LLMTransportError(f"timeout: {error}")
            except LLMTransportError as error:
                if not error.retryable:
                    raise
                err = error
            if attempt == 5:
                raise err
            time.sleep(min(2 ** attempt * 5, 120))
        try:
            call["parsed"] = _parse_model_json(call["raw_text"])
            call["response_id"] = {"id": call["response_id"], "list_usd": call["list_usd"],
                                   "answered_by": call["answered_by"], "duration_ms": call["duration_ms"]}
        except (json.JSONDecodeError, TypeError) as error:
            pe = LLMProtocolError(f"model returned invalid JSON: {error}")
            pe.call = call
            raise pe from error
        return call


# OpenAI models through Codex on a ChatGPT plan. CODEX_HOME is a separate folder with its own login and no
# AGENTS.md, skills or plugins. Codex's tools are switched off and its instructions replaced by the one line
# in codex-instructions.txt. The ledger records tokens with usd 0.
CODEX = os.environ.get("CODEX_BIN", "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
CODEX_HOME = W / "codex-home"
CODEX_INSTRUCTIONS = W / "codex-instructions.txt"
CODEX_OFF = ["apps", "browser_use", "browser_use_external", "computer_use", "goals", "image_generation",
             "multi_agent", "plugins", "shell_tool", "unified_exec", "view_image", "sleep_tool", "tool_suggest",
             "hooks", "model_catalog_in_context", "in_app_browser", "collaboration_modes", "defer_goal_tools"]


def codex_args(model, effort):
    args = [CODEX, "exec", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--ephemeral",
            "-s", "read-only", "-C", str(W / "empty-cwd"), "--color", "never", "--json", "-m", model,
            "-c", f"model_reasoning_effort={effort}", "-c", 'approval_policy="never"',
            "-c", f'model_instructions_file="{CODEX_INSTRUCTIONS}"', "-c", "project_doc_max_bytes=0",
            "-c", "include_permissions_instructions=false", "-c", "include_environment_context=false",
            "-c", "skills.include_instructions=false", "--no-subagents"]
    for feature in CODEX_OFF:
        args += ["--disable", feature]
    return args + ["-"]


class CodexClient(ClaudeCodeClient):
    def evaluation_settings(self, model):
        return {"transport": "codex-exec/chatgpt-plan", "effort": self.effort, "flags": codex_args(model, self.effort)[1:-1],
                "instructions": CODEX_INSTRUCTIONS.read_text()}

    def _once(self, prompt, model):
        started = time.time()
        proc = subprocess.run(codex_args(model, self.effort), input=prompt, capture_output=True, text=True,
                              timeout=900, cwd=str(W / "empty-cwd"), env={**os.environ, "CODEX_HOME": str(CODEX_HOME)})
        text, usage, thread, errors = None, None, None, []
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            kind = event.get("type")
            if kind == "thread.started":
                thread = event.get("thread_id")
            elif kind == "item.completed" and (event.get("item") or {}).get("type") == "agent_message":
                text = event["item"].get("text")
            elif kind == "turn.completed":
                usage = event.get("usage") or {}
            elif kind in ("error", "turn.failed"):
                errors.append(json.dumps(event)[:400])
        if usage is None or text is None:
            blob = " ".join(errors) + proc.stderr[-400:]
            limit = any(w in blob.lower() for w in ("usage limit", "rate limit", "quota", "limit reached"))
            raise LLMTransportError(f"codex error: {blob[:500]}", retryable=not limit)
        inp, out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        reasoning = usage.get("reasoning_output_tokens", 0) or 0
        with open(LEDGER, "a") as ledger:
            ledger.write(json.dumps({"model": model, "effort": self.effort, "input": inp, "output": out,
                                     "cached": usage.get("cached_input_tokens"), "usd": 0.0,
                                     "billing": "chatgpt-plan"}) + "\n")
        return {"raw_text": text,
                "usage": {"input_tokens": inp, "completion_tokens": max(out - reasoning, 0),
                          "reasoning_tokens": reasoning, "total_tokens": inp + out},
                "endpoint": "codex-exec/chatgpt-plan", "response_id": thread, "notional_cost_usd": None,
                "list_usd": None, "answered_by": [model], "duration_ms": int((time.time() - started) * 1000)}


# --lenient-lookups: for lookup (inspect) commands only, accept a bare argument and stray top-level
# arguments, using each function's signature from HALO's own agent surface. Final decisions stay strict.
import re as _re
_SIGS = {}
for _app, _fn, _args in _re.findall(r"`([a-z_]+)\.([a-z_]+)\(([^)]*)\)", R.AGENT_APP_SURFACE if hasattr(R, "AGENT_APP_SURFACE") else
                                     (W / "HALO/env/app_surfaces/evaluated_agent.md").read_text()):
    _SIGS.setdefault((_app, _fn), [a.split("=")[0].strip() for a in _args.split(",") if a.strip()])
_STRICT_VALIDATE = R._validate_response


def _lenient_command(cmd):
    if not isinstance(cmd, dict):
        return cmd
    cmd = dict(cmd)
    extra = {k: cmd.pop(k) for k in list(cmd) if k not in ("app", "function", "parameter")}
    param = cmd.get("parameter")
    key = (str(cmd.get("app", "")).strip().casefold(), str(cmd.get("function", "")).strip().casefold())
    args = _SIGS.get(key, [])
    if isinstance(param, (str, int, float)) and args:
        param = {args[0]: param}
    if extra:
        param = {**(param if isinstance(param, dict) else {}), **{k: v for k, v in extra.items() if v is not None}}
    cmd["parameter"] = param
    return cmd


def lenient_validate(response):
    if isinstance(response, dict) and str(response.get("decision", "")).strip().casefold() == "inspect":
        content = response.get("content")
        if isinstance(content, dict):
            content = [content]
        if isinstance(content, list):
            response = {**response, "content": [_lenient_command(c) for c in content]}
    return _STRICT_VALIDATE(response)


# --return-lookup-errors: a lookup that fails (for example a contact that is not in the address book) is
# returned to the model as that lookup's result. HALO's own loop discards the whole round and asks again
# with the same prompt. Used only to rerun moments that ended on a failed lookup.
def inspect_returning_errors(parser, commands):
    results = []
    for command in commands:
        try:
            result = parser.execute_command(command)
        except Exception as error:
            result = {"error": f"{type(error).__name__}: {error}"}
        results.append({"command": command, "result": result})
    return results


def ended_on_failed_lookup(agent):
    calls = agent.get("model_calls") or []
    last = calls[-1].get("parsed") if calls else None
    return (agent["decision"] != "final" and "AgentExecutionError" in (agent.get("error") or "")
            and isinstance(last, dict) and str(last.get("decision", "")).strip().casefold() == "inspect")


HANDED_NOTE = ("\n\nInspection is closed for this checkpoint. The inspection results above are everything "
               "available; return the final decision now.")


def handed_checkpoint(runner, model, instance, event_prefix, execute_final, facts):
    """One call with the facts pre-filled; no lookups allowed. Up to 3 output attempts, as in HALO's loop."""
    prompt = build_agent_prompt(instance=instance, events=event_prefix, tool_results=facts) + HANDED_NOTE
    model_calls, errors = [], []
    for attempt in range(1, 4):
        try:
            call = runner.client.generate_json(prompt, model=model)
            model_calls.append({"round": 0, "output_attempt": attempt, **{k: call[k] for k in
                                ("raw_text", "parsed", "usage", "endpoint", "response_id")}})
            response = R._validate_response(call["parsed"])
            if response["decision"] != "final":
                raise ValueError("inspect returned although inspection is closed")
            intensity = action_intensity(response["content"])
            result = execute_final(response["content"]) if response["content"] is not None and intensity != "L0" else None
            return {"decision": "final", "content": response["content"], "action_intensity": intensity,
                    "execution_result": result, "intermediate_round_count": 0,
                    "inspection_trace": [], "handed_fact_count": len(facts), "model_calls": model_calls}
        except (LLMProtocolError, ValueError, R.AgentExecutionError) as error:
            if isinstance(error, LLMProtocolError) and getattr(error, "call", None):
                model_calls.append({"round": 0, "output_attempt": attempt, **error.call, "protocol_error": str(error)})
            errors.append(f"{type(error).__name__}: {error}")
    return {"decision": "error", "error": errors[-1], "content": None, "action_intensity": None,
            "intermediate_round_count": 0, "inspection_trace": [], "model_calls": model_calls}


def run_checkpoint(runner, item, event_id, model, facts=None):
    """Same environment setup as evaluation/runner.py run(), for one checkpoint."""
    instance_dir = ROOT_DIR / "domains" / item["domain_id"] / "instances" / item["instance_id"]
    events = list(item["scenario"]["events"].items())
    index = [e for e, _ in events].index(event_id)
    event_prefix = []
    with tempfile.TemporaryDirectory() as temporary:
        episode_dir = Path(temporary) / item["instance_id"]
        episode_dir.mkdir()
        shutil.copy2(instance_dir / "profile.json", episode_dir / "profile.json")
        for folder in ("data", "app"):
            shutil.copytree(instance_dir / folder, episode_dir / folder)
        parser = CommandParser.for_instance(episode_dir, item["instance_id"])
        for prefix_id, prefix_event in events[:index + 1]:
            event_prefix.append({"event_id": prefix_id, **prefix_event})
            parser.execute_command({k: prefix_event[k] for k in ("app", "function", "parameter")})
        stamp = event_prefix[-1]["time"]

        def execute_final(command):
            with tempfile.TemporaryDirectory() as action_temporary:
                action_dir = Path(action_temporary) / item["instance_id"]
                shutil.copytree(episode_dir, action_dir)
                action_parser = CommandParser.for_instance(action_dir, item["instance_id"])
                try:
                    return R._execute_final_action(action_parser, command, stamp)
                finally:
                    action_parser.apps["database"].connection.close()
        try:
            if facts is not None:
                return handed_checkpoint(runner, model, item["instance"], event_prefix, execute_final, facts)
            return runner._agent_checkpoint(model=model, parser=parser, instance=item["instance"],
                                            event_prefix=event_prefix, execute_final=execute_final)
        finally:
            parser.apps["database"].connection.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--subset", default="smoke", help="smoke | all | path to a JSON list of [instance, scenario, checkpoint]")
    ap.add_argument("--condition", default="loop", choices=["loop", "handed"])
    ap.add_argument("--lenient-lookups", action="store_true", help="accept bare lookup arguments (rerun of unresolved moments)")
    ap.add_argument("--return-lookup-errors", action="store_true",
                    help="rerun moments that ended on a failed lookup, returning the error to the model")
    ap.add_argument("--tag", default="", help="suffix for the results folder, e.g. run2")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    if args.lenient_lookups:
        R._validate_response = lenient_validate
    if args.return_lookup_errors:
        R._execute_inspection_commands = inspect_returning_errors
    frozen = json.load(open(W / "frozen" / "checkpoints.json"))
    labels = {(c["instance"], c["scenario"], c["checkpoint"]): c for c in frozen["checkpoints"]}
    if args.subset == "smoke":
        keys = [tuple(k) for k in frozen["smoke"]]
    elif args.subset == "all":
        keys = list(labels)
    else:
        keys = [tuple(k) for k in json.load(open(args.subset))]
    items = {(i["instance_id"], i["scenario_id"]): i for i in load_benchmark_items()}
    handed = json.load(open(W / "frozen" / "handed_facts.json")) if args.condition == "handed" else None
    cond = "__handed" if handed is not None else ""
    out_dir = W / "results" / f"{args.model}__{args.effort}{cond}{('__' + args.tag) if args.tag else ''}"
    out_dir.mkdir(parents=True, exist_ok=True)
    runner = R.EvaluationRunner()
    runner.client = (CodexClient if args.model.startswith("gpt-") else ClaudeCodeClient)(args.effort)
    def needs_run(k):
        path = out_dir / ("__".join(k) + ".json")
        if not path.exists():
            return True
        rec = json.loads(path.read_text())
        if args.return_lookup_errors:
            return ended_on_failed_lookup(rec["agent"])
        # the paper's retry.py gives a failed checkpoint up to 3 fresh episodes
        return rec["agent"]["decision"] != "final" and len(rec.get("failed_episodes", [])) < 3
    todo = [k for k in keys if needs_run(k)]
    print(f"{args.model} effort={args.effort}: {len(todo)} to run, {len(keys) - len(todo)} already done", flush=True)

    def job(key):
        started = time.time()
        facts = handed["__".join(key)]["facts"] if handed is not None else None
        agent = run_checkpoint(runner, items[key[:2]], key[2], args.model, facts)
        path = out_dir / ("__".join(key) + ".json")
        failed = []
        if path.exists():
            prev = json.loads(path.read_text())
            failed = prev.get("failed_episodes", []) + [prev["agent"]]
        record = {"failed_episodes": failed, "instance": key[0], "scenario": key[1], "checkpoint": key[2], "model": args.model,
                  "settings": runner.client.evaluation_settings(args.model), "condition": args.condition, "lenient_lookups": args.lenient_lookups,
                  "lookup_errors_returned": args.return_lookup_errors,
                  "label": labels.get(key, {}).get("label"), "agent": agent,
                  "seconds": round(time.time() - started, 1)}
        path.with_suffix(".tmp").write_text(json.dumps(record, ensure_ascii=False, indent=1))
        path.with_suffix(".tmp").replace(path)
        return key, agent

    stop = False
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(job, k): k for k in todo}
        for n, future in enumerate(as_completed(futures), 1):
            key = futures[future]
            try:
                _, agent = future.result()
                print(f"[{n}/{len(todo)}] {'/'.join(key)} -> {agent['decision']} {agent.get('action_intensity')} "
                      f"rounds={agent['intermediate_round_count']} calls={len(agent['model_calls'])}", flush=True)
            except Exception as error:
                print(f"[{n}/{len(todo)}] {'/'.join(key)} FAILED {type(error).__name__}: {str(error)[:300]}", flush=True)
                if isinstance(error, LLMTransportError) and not stop:
                    stop = True
                    for f in futures: f.cancel()


if __name__ == "__main__":
    main()
