"""Choose the moments to run from HALO's released files. No model calls.
Writes frozen/pilot100_keys.json, frozen/quiet29.json, frozen/handed_facts.json, frozen/pilot100.json, frozen/test8.json.
Usage: python3 -I scripts/build_pilot.py"""
import csv, gzip, json, random, collections
from pathlib import Path

W = Path(__file__).resolve().parent.parent
SEED = 20261219
frozen = json.load(open(W / "frozen" / "checkpoints.json"))["checkpoints"]
label = {(c["instance"], c["scenario"], c["checkpoint"]): c["label"] for c in frozen}

# The paper's Opus 5.5 answer at each checkpoint (from the expert annotation file).
paper_opus = {}
for r in csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")):
    if r["model"] == "claude-opus-5-5":
        paper_opus[(r["instance"], r["scenario"], r["checkpoint"])] = r["action_level"]

# Lookups made by the paper's models whose response experts accepted and which went the labelled way.
facts = collections.defaultdict(dict)      # key -> {command json: {"command","result"}}
sources = collections.defaultdict(set)
base = W / "HALO/outputs/judge_bench_v4"
for name in ("train.jsonl.gz", "validation.jsonl.gz"):
    for line in gzip.open(base / name, "rt"):
        r = json.loads(line)
        p = r["provenance"]
        key = (Path(p["instance_key"]).name, Path(p["source_path"]).stem, p["event_id"])
        if key not in label or r["gold"]["verdict"] != "acceptable":
            continue
        acted = r["gold"]["action_intensity"] != "L0"
        if acted != (label[key] == "act"):
            continue
        sources[key].add(p["source_model"])
        facts[key]  # a quiet, accepted response with no lookups still counts
        for rnd in r["input_context"]["retrieval_rounds"]:
            for item in rnd["results"]:
                facts[key].setdefault(json.dumps(item["command"], sort_keys=True), item)

handed = {"__".join(k): {"label": label[k], "source_models": sorted(sources[k]),
                         "facts": list(v.values())} for k, v in sorted(facts.items())}
json.dump(handed, open(W / "frozen/handed_facts.json", "w"), ensure_ascii=False)

rng = random.Random(SEED)
pool = {"quiet": [], "act": []}
for k in sorted(facts):
    if k in paper_opus:
        pool[label[k]].append(k)
pick = {side: sorted(rng.sample(keys, min(50, len(keys)))) for side, keys in pool.items()}
pilot = pick["quiet"] + pick["act"]
json.dump({"seed": SEED, "rule": "frozen set, in the paper's Opus 5.5 sample, with an expert-accepted response the labelled way",
           "pool": {s: len(v) for s, v in pool.items()},
           "checkpoints": [list(k) for k in pilot],
           "paper_opus_5_5_level": {"__".join(k): paper_opus[k] for k in pilot}},
          open(W / "frozen/pilot100.json", "w"), indent=1)
test = rng.sample(pick["quiet"], 4) + rng.sample(pick["act"], 4)
json.dump([list(k) for k in test], open(W / "frozen/test8.json", "w"), indent=1)
json.dump([list(k) for k in pilot], open(W / "frozen/pilot100_keys.json", "w"), indent=1)
# The frozen quiet moments in the paper's Opus 5.5 sample that are not among the 50 picked above.
rest = sorted(k for k in label if label[k] == "quiet" and k in paper_opus and k not in set(pick["quiet"]))
json.dump([list(k) for k in rest], open(W / "frozen/quiet29.json", "w"), indent=1)

n_facts = [len(handed["__".join(k)]["facts"]) for k in pilot]
print("frozen with accepted response:", len(facts), "| in paper's Opus sample:", {s: len(v) for s, v in pool.items()})
print("pilot:", {s: len(v) for s, v in pick.items()}, "| test:", len(test))
print("facts per pilot moment: min", min(n_facts), "median", sorted(n_facts)[len(n_facts) // 2], "max", max(n_facts),
      "| moments with none:", sum(1 for n in n_facts if n == 0))
