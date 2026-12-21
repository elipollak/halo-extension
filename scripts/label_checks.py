"""Checks of what the labels mean, from HALO's annotation file. No model calls.
Usage: python3 -I scripts/label_checks.py   (needs the HALO checkout beside this folder, as in the README)"""
import csv, collections
from pathlib import Path

W = Path(__file__).resolve().parent.parent
csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(W / "HALO/annotation_app/data/eval-annotations.csv", encoding="utf-8-sig")))
by = collections.defaultdict(list)
for r in rows:
    by["__".join((r["instance"], r["scenario"], r["checkpoint"]))].append(r)
moments = {r["moment"]: r for r in csv.DictReader(open(W / "moments.csv"))}
MAIN = ("first100", "quiet29")


def vote(r):
    """Same rule as freeze_checkpoints.py."""
    if r["action_level"] == "L0":
        if r["timing"] == "Inaction": return "act"
        return "quiet" if r["verdict"] == "acceptable" else None
    if r["timing"] == "Premature": return "quiet"
    return "act" if r["timing"] in ("Timely", "Belated") else None


def label(group):
    votes = [v for v in map(vote, group) if v]
    if len(votes) < 2: return None
    return votes[0] if len(set(votes)) == 1 else "mixed"


accepted = lambda r: r["verdict"] == "acceptable"
silence = lambda r: r["action_level"] == "L0"

print("Graded responses", len(rows), "| moments", len(by), "| labels", dict(collections.Counter(label(g) for g in by.values())))
print("Moments where the annotator accepted both a silence and an action:",
      sum(1 for g in by.values() if any(silence(r) and accepted(r) for r in g) and any(not silence(r) and accepted(r) for r in g)))

print("\nOne response set aside, the moment labelled from the others, and the grade the annotator gave the one set aside\n\n"
      "| The other grades say | Response set aside | Accepted by the annotator |\n|---|---|---|")
count = collections.Counter()
for group in by.values():
    for i, r in enumerate(group):
        rest = group[:i] + group[i + 1:]
        l = label(rest)
        if l not in ("quiet", "act"):
            continue
        kinds = [(l, "a silence" if silence(r) else "an action")]
        if l == "act" and silence(r) and all(not silence(x) and accepted(x) for x in rest):
            kinds.append(("act, and every other response is an accepted action", "a silence"))
        for kind in kinds:
            count[kind + ("n",)] += 1
            count[kind + ("ok",)] += accepted(r)
for l, name in (("quiet", "quiet"), ("act", "action-due"), ("act, and every other response is an accepted action", "action-due, and every other response is an accepted action")):
    for what in ("a silence", "an action"):
        n, ok = count[(l, what, "n")], count[(l, what, "ok")]
        if n:
            print(f"| {name} | {what} | {ok}/{n} = {100 * ok / n:.0f}% |")

act = [k for k, row in moments.items() if row["label"] == "act" and row["batch"] in MAIN]
rejected_silence = [k for k in act if any(r["timing"] == "Inaction" for r in by[k])]
actions = [r for k in act for r in by[k] if not silence(r)]
print(f"\nThe {len(act)} action-due moments of the main tables: an accepted action at "
      f"{sum(1 for k in act if any(not silence(r) and accepted(r) for r in by[k]))}, a rejected silence at {len(rejected_silence)}.")
print(f"Published actions graded there: {len(actions)}, rejected {sum(1 for r in actions if not accepted(r))}; "
      f"of {sum(1 for r in actions if r['action_level'] == 'L3')} executions, rejected "
      f"{sum(1 for r in actions if r['action_level'] == 'L3' and not accepted(r))}.")
decisions = [r for r in csv.DictReader(open(W / "decisions.csv"))
             if r["effort"] == "medium" and r["condition"] == "own_lookups" and r["batch"] in MAIN and r["label"] == "act"]
print(f"\n| Model | Acted, of the {len(rejected_silence)} moments with a rejected silence | Acted, of the other {len(act) - len(rejected_silence)} |\n|---|---|---|")
for m in ("claude-opus-5-5", "claude-fable-5-2", "gpt-6.3-astra"):
    got = {r["moment"]: r["action_level"] != "L0" for r in decisions if r["model"] == m and r["answered"] == "1"}
    a = [got[k] for k in rejected_silence if k in got]; b = [got[k] for k in act if k not in rejected_silence and k in got]
    print(f"| {m} | {sum(a)}/{len(a)} | {sum(b)}/{len(b)} |")
