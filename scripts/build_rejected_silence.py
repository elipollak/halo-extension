"""Freeze the follow-up sample: action-due moments where HALO's annotator rejected a silence.
Usage: python3 -I scripts/build_rejected_silence.py
A moment qualifies if its label is action-due (same rule as freeze_checkpoints.py), a published silence was rejected there
(diagnosis Inaction), at least one published action was accepted, no response was graded Belated, and its scenario is not
among the 129 moments already run. One moment per scenario: the earliest. 66 qualify.
The sample is 50: every moment at event 1 or 2, every later one where the rejected silence was the published Opus 5.5's,
and a seeded random draw of the rest by whose silence was rejected. It is split into a core of 40 and a further 10."""
import csv, json, random, collections
from pathlib import Path

W = Path(__file__).resolve().parent.parent
csv.field_size_limit(10**9)
SEED = 20261221
rows = list(csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")))
by = collections.defaultdict(list)
for r in rows: by[(r["instance"], r["scenario"], r["checkpoint"])].append(r)
def vote(r):
    if r["action_level"] == "L0":
        return "act" if r["timing"] == "Inaction" else ("quiet" if r["verdict"] == "acceptable" else None)
    return "quiet" if r["timing"] == "Premature" else ("act" if r["timing"] in ("Timely", "Belated") else None)
def label(g):
    v = [x for x in map(vote, g) if x]
    return None if len(v) < 2 else (v[0] if len(set(v)) == 1 else "mixed")
ev = lambda k: int(k[2].replace("event", ""))
used = {tuple(k[:2]) for f in ("frozen/pilot100_keys.json", "frozen/quiet29.json") for k in json.load(open(W / f))}
cand = collections.defaultdict(list)
for k, g in by.items():
    if (label(g) == "act" and any(r["timing"] == "Inaction" for r in g)
            and any(r["action_level"] != "L0" and r["verdict"] == "acceptable" for r in g)
            and not any(r["timing"] == "Belated" for r in g) and k[:2] not in used):
        cand[k[:2]].append(k)
pick = sorted(min(v, key=ev) for v in cand.values())
who = lambda k: next(r["model"] for r in by[k] if r["timing"] == "Inaction")
group = lambda k: "early" if ev(k) <= 2 else who(k)
rng = random.Random(SEED)
groups = collections.defaultdict(list)
for k in pick: groups[group(k)].append(k)
for g in groups.values(): rng.shuffle(g)
#           group: (in the 50, in the core 40)
PLAN = {"early": (16, 16), "claude-opus-5-5": (3, 3), "gemini-3.8-flash": (6, 4), "qwen3.5-9b": (22, 15), "gpt-oss-20b": (3, 2)}
core, extra = [], []
for g, (n50, n40) in PLAN.items():
    assert len(groups[g]) >= n50, (g, len(groups[g]))
    core += groups[g][:n40]; extra += groups[g][n40:n50]
rng.shuffle(core); rng.shuffle(extra)
meta = [{"moment": "__".join(k), "event": ev(k), "rejected_silence_by": who(k), "part": part}
        for part, ks in (("core40", core), ("extra10", extra)) for k in ks]
json.dump([list(k) for k in core], open(W / "frozen/rejected_silence_core40.json", "w"), indent=1)
json.dump([list(k) for k in extra], open(W / "frozen/rejected_silence_extra10.json", "w"), indent=1)
json.dump({"seed": SEED, "qualifying": len(pick), "available_by_group": {g: len(v) for g, v in groups.items()},
           "plan": PLAN, "moments": meta}, open(W / "frozen/rejected_silence_sample.json", "w"), indent=1)
print("qualifying", len(pick), {g: len(v) for g, v in groups.items()}, "| core", len(core), "extra", len(extra))
