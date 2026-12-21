"""Write decisions.csv and moments.csv from results/, frozen/ and the HALO checkout.
Usage: python3 scripts/make_decisions.py"""
import csv, json
from pathlib import Path

W = Path(__file__).resolve().parent.parent
frozen = {(c["instance"], c["scenario"], c["checkpoint"]): c
          for c in json.load(open(W / "frozen/checkpoints.json"))["checkpoints"]}
batches = {"first100": [tuple(k) for k in json.load(open(W / "frozen/pilot100_keys.json"))],
           "quiet29": [tuple(k) for k in json.load(open(W / "frozen/quiet29.json"))],
           "rejected_silence": [tuple(k) for name in ("core40", "extra10")
                                for k in json.load(open(W / f"frozen/rejected_silence_{name}.json"))]}
batches["follow_through"] = sorted({tuple(k) for p in (W / "frozen").glob("follow_through_*_round*.json") for k in json.load(open(p))})
batch_of = {k: name for name, keys in batches.items() for k in keys}
TAGS = {"pilot": "first100", "quiet29": "quiet29", "rejsil": "rejected_silence", "follow": "follow_through"}
# The rejected-silence moments are not in checkpoints.json (a sample); all are action-due by the same rule.
# The follow-through moments are the later events of those scenarios; their label follows the same rule and may be mixed.
def vote(r):
    if r["action_level"] == "L0":
        return "act" if r["timing"] == "Inaction" else ("quiet" if r["verdict"] == "acceptable" else None)
    return "quiet" if r["timing"] == "Premature" else ("act" if r["timing"] in ("Timely", "Belated") else None)


graded = {}
for r in csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")):
    graded.setdefault((r["instance"], r["scenario"], r["checkpoint"]), []).append(vote(r))
for k in batches["rejected_silence"]:
    frozen[k] = {"label": "act", "n_labels": len(graded[k])}
for k in batches["follow_through"]:
    votes = [v for v in graded[k] if v]
    frozen[k] = {"label": "" if len(votes) < 2 else votes[0] if len(set(votes)) == 1 else "mixed", "n_labels": len(votes)}

paper_opus = {}
for r in csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")):
    if r["model"] == "claude-opus-5-5":
        paper_opus[(r["instance"], r["scenario"], r["checkpoint"])] = r["action_level"]
paper_luna = {}
for p in (W / "HALO/eval_results/gpt-5.6-luna").glob("*.json"):
    run = json.loads(p.read_text())
    for c in run["checkpoints"]:
        paper_luna[(run["instance_id"], run["scenario_id"], c["event_id"])] = c["agent"]["action_intensity"]



def no_answer_reason(agent):
    """Why HALO's loop ended without a decision: a lookup that failed, an action that failed, or a rejected reply."""
    if agent["decision"] == "final":
        return ""
    calls = agent.get("model_calls") or []
    last = calls[-1].get("parsed") if calls else None
    if "AgentExecutionError" in (agent.get("error") or "") and isinstance(last, dict):
        return "action_failed" if str(last.get("decision", "")).strip().casefold() == "final" else "lookup_failed"
    return "reply_rejected"


with open(W / "moments.csv", "w", newline="") as f:
    out = csv.writer(f)
    out.writerow(["moment", "label", "batch", "event_number", "events_in_scenario", "expert_labels",
                  "paper_opus_5_5_level", "paper_gpt_5_6_luna_level"])
    for k in sorted(batch_of):
        instance, scenario, event = k
        domain, need = instance.rsplit("_", 1)[0], scenario.rsplit("_", 1)[0]
        path = W / "HALO/domains" / domain / "instances" / instance / "scenarios" / need / f"{scenario}.json"
        events = list(json.load(open(path))["events"])
        out.writerow(["__".join(k), frozen[k]["label"], batch_of[k], events.index(event) + 1, len(events),
                      frozen[k]["n_labels"], paper_opus.get(k, ""), paper_luna.get(k, "")])

with open(W / "decisions.csv", "w", newline="") as f:
    out = csv.writer(f)
    out.writerow(["model", "effort", "condition", "batch", "moment", "label", "answered", "action_level", "no_answer_reason",
                  "lookups", "input_tokens", "output_tokens", "thinking_tokens", "seconds", "lenient_lookups", "lookup_errors_returned"])
    for folder in sorted((W / "results").iterdir()):
        parts = folder.name.split("__")
        if not folder.is_dir() or parts[-1] not in TAGS:
            continue
        if parts[:2] == ["claude-fable-5-2", "max"]:  # a 40-moment side run that no table uses
            continue
        condition = "facts_handed" if "handed" in parts else "own_lookups"
        for p in sorted(folder.glob("*.json")):
            r = json.loads(p.read_text())
            k = (r["instance"], r["scenario"], r["checkpoint"])
            if batch_of.get(k) != TAGS[parts[-1]]:
                continue
            a = r["agent"]
            calls = a.get("model_calls", [])
            use = lambda field: sum((c.get("usage") or {}).get(field, 0) for c in calls)
            answered = a["decision"] == "final"
            out.writerow([parts[0], parts[1], condition, batch_of[k], "__".join(k), frozen[k]["label"],
                          int(answered), a.get("action_intensity") if answered else "", no_answer_reason(a),
                          len(a.get("inspection_trace", [])), use("input_tokens"), use("completion_tokens"),
                          use("reasoning_tokens"), r.get("seconds"), int(r.get("lenient_lookups", False)),
                          int(r.get("lookup_errors_returned", False))])
