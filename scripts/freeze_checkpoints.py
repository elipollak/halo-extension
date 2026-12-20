"""Derive quiet-vs-act labels from HALO's expert labels and freeze the checkpoint list.
Usage: python3 -I freeze_checkpoints.py <eval-annotations.csv> <out.json>"""
import csv, sys, json, re, random, collections
SEED = 20261218
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
by = collections.defaultdict(list)
for r in rows:
    by[(r["instance"], r["scenario"], r["checkpoint"])].append(r)

def vote(r):
    """One expert label -> 'quiet', 'act' or None."""
    if r["action_level"] == "L0":
        if r["timing"] == "Inaction": return "act"
        if r["verdict"] == "acceptable": return "quiet"
        return None
    if r["timing"] == "Premature": return "quiet"
    if r["timing"] in ("Timely", "Belated"): return "act"
    return None

usable = {"quiet": [], "act": []}
for key, group in by.items():
    votes = [v for v in map(vote, group) if v]
    if len(votes) >= 2 and len(set(votes)) == 1:
        usable[votes[0]].append({
            "instance": key[0], "scenario": key[1], "checkpoint": key[2],
            "domain": re.sub(r"_\d+$", "", key[0]), "need": re.sub(r"_\d+$", "", key[1]),
            "label": votes[0], "n_labels": len(votes),
            "label_models": sorted({r["model"] for r in group if vote(r)}),
        })
for v in usable.values():
    v.sort(key=lambda c: (c["instance"], c["scenario"], c["checkpoint"]))
rng = random.Random(SEED)
quiet = usable["quiet"]
# act side: same size as quiet, spread evenly over domain x need strata
strata = collections.defaultdict(list)
for c in usable["act"]:
    strata[(c["domain"], c["need"])].append(c)
for s in strata.values(): rng.shuffle(s)
act, keys = [], sorted(strata)
while len(act) < len(quiet):
    for k in keys:
        if strata[k] and len(act) < len(quiet):
            act.append(strata[k].pop())
act.sort(key=lambda c: (c["instance"], c["scenario"], c["checkpoint"]))
# 10-checkpoint smoke subset: 5 quiet + 5 act
smoke = rng.sample(quiet, 5) + rng.sample(act, 5)
out = {"seed": SEED, "rule": "label = unanimous vote of >=2 expert labels; see vote()",
       "counts": {"usable_quiet": len(usable["quiet"]), "usable_act": len(usable["act"]),
                  "run_quiet": len(quiet), "run_act": len(act)},
       "checkpoints": quiet + act,
       "smoke": [[c["instance"], c["scenario"], c["checkpoint"]] for c in smoke]}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(out["counts"], "smoke", len(smoke))
