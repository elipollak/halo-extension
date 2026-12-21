"""Follow Fable 5.2 or GPT-6.3 Astra through the later events of each scenario where the model was silent at a
rejected-silence moment. Each round runs the next event for every chain that is still
silent; a chain ends when the model acts, gives no decision after the usual reruns, or the scenario ends.
Usage: python3 scripts/follow_through.py fable|astra [main]"""
import csv, json, subprocess, sys, collections
from pathlib import Path
W = Path(__file__).resolve().parent.parent
MODEL, WORKERS = {"fable": ("claude-fable-5-2", "3"), "astra": ("gpt-6.3-astra", "6")}[sys.argv[1]]
csv.field_size_limit(10**9)
events = collections.defaultdict(set)
for r in csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")):
    events[(r["instance"], r["scenario"])].add(int(r["checkpoint"].replace("event", "")))
# Second argument "main": start from the action-due moments of the first 100 instead of the rejected-silence sample.
MAIN = len(sys.argv) > 2 and sys.argv[2] == "main"
if MAIN:
    labels = {(c["instance"], c["scenario"], c["checkpoint"]): c["label"] for c in json.load(open(W / "frozen/checkpoints.json"))["checkpoints"]}
    sample = [tuple(k) for k in json.load(open(W / "frozen/pilot100_keys.json")) if labels[tuple(k)] == "act"]
else:
    sample = [tuple(m["moment"].split("__")) for m in json.load(open(W / "frozen/rejected_silence_sample.json"))["moments"]]
def level(tag, k):
    f = W / "results" / f"{MODEL}__medium__{tag}" / ("__".join(k) + ".json")
    if not f.exists(): return "missing"
    a = json.loads(f.read_text())["agent"]
    return a.get("action_intensity") if a["decision"] == "final" else "none"
starts = [k for k in sample if level("pilot" if MAIN else "rejsil", k) == "L0"]
log = open(W / "results" / f"follow_through_{sys.argv[1]}.log", "a")
for rnd in range(1, 7):
    todo = []
    for i, s, c in starts:
        for e in sorted(x for x in events[(i, s)] if x > int(c.replace("event", ""))):
            got = level("follow", (i, s, f"event{e}"))
            if got == "L0": continue
            if got == "missing": todo.append([i, s, f"event{e}"])
            break
    print(f"round {rnd}: {len(todo)} to run", file=log, flush=True)
    if not todo: break
    sub = W / "frozen" / f"follow_through_{'main_' if MAIN else ''}{sys.argv[1]}_round{rnd}.json"
    json.dump(todo, open(sub, "w"), indent=1)
    base = ["python3", str(W / "scripts/run_checkpoints.py"), "--effort", "medium", "--tag", "follow", "--model", MODEL,
            "--workers", WORKERS, "--subset", str(sub)]
    passes = [[], ["--lenient-lookups"], ["--lenient-lookups", "--return-lookup-errors"]] if sys.argv[1] == "fable" else [[], ["--return-lookup-errors"]]
    for extra in passes:
        subprocess.run(base + extra, cwd=W / "empty-cwd", stdout=log, stderr=log)
    if any(level("follow", tuple(k)) == "missing" for k in todo):
        print("stopping: a moment did not run (cap or transport)", file=log, flush=True); break
print("done", file=log, flush=True)
