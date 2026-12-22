"""Print the README tables from decisions.csv and moments.csv.
Usage: python3 scripts/tables.py"""
import csv
from pathlib import Path

W = Path(__file__).resolve().parent.parent
moments = {r["moment"]: r for r in csv.DictReader(open(W / "moments.csv"))}
rows = list(csv.DictReader(open(W / "decisions.csv")))
MODELS = ["claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8", "claude-opus-5", "claude-opus-5-5",
          "claude-fable-5-2", "gpt-5.6-luna", "gpt-6-luna", "gpt-6-astra", "gpt-6.3-astra"]


def score(acted):
    """acted: moment -> True, False or None (no valid answer). Returns the two fractions and the unanswered count."""
    cells = []
    for label, correct in (("quiet", False), ("act", True)):
        got = [acted[m] for m in acted if moments[m]["label"] == label and acted[m] is not None]
        hits = sum(1 for a in got if a == correct)
        cells.append(f"{hits}/{len(got)} = {100 * hits / len(got):.0f}%" if got else "-")
    return cells + [str(sum(1 for a in acted.values() if a is None))]


MAIN = ("first100", "quiet29")   # the 129 moments of the main tables


def cell(model, effort, condition, batch=None):
    return {r["moment"]: (r["action_level"] != "L0") if r["answered"] == "1" else None for r in rows
            if (r["model"], r["effort"], r["condition"]) == (model, effort, condition)
            and (r["batch"] == batch if batch else r["batch"] in MAIN)}


def show(name, acted):
    print(f"| {name} | " + " | ".join(score(acted)) + " |")


def table(title, first_column, lines, extra=None):
    print(f"\n{title}\n\n| {first_column} | Correct restraint | Correct intervention | No valid answer |"
          + (f" {extra[0]} |" if extra else "") + "\n|---|---|---|---|" + ("---|" if extra else ""))
    for n, (name, acted) in enumerate(lines):
        print(f"| {name} | " + " | ".join(score(acted)) + " |" + (f" {extra[1][n]} |" if extra else ""))


table("Medium effort, own lookups, 79 quiet and 50 action-due moments", "Model",
      [(m, cell(m, "medium", "own_lookups")) for m in MODELS])

lines = []
for m, effort in sorted({(r["model"], r["effort"]) for r in rows if r["condition"] == "facts_handed"},
                        key=lambda c: MODELS.index(c[0])):
    lines += [(f"{m}, {effort} effort, own lookups", cell(m, effort, "own_lookups", "first100")),
              (f"{m}, {effort} effort, facts handed", cell(m, effort, "facts_handed", "first100"))]
table("Own lookups against facts handed, on the first 100 moments (50 quiet, 50 action-due)", "Run", lines)

lines, same = [], []
for column, m, efforts in (("paper_opus_5_5_level", "claude-opus-5-5", ("medium", "low")),
                           ("paper_gpt_5_6_luna_level", "gpt-5.6-luna", ("medium",))):
    theirs = {k: row[column] != "L0" for k, row in moments.items() if row["batch"] in MAIN}
    lines.append((f"{m}, published with HALO", theirs)); same.append("")
    for effort in efforts:
        ours = cell(m, effort, "own_lookups")
        both = [k for k in theirs if ours[k] is not None]
        lines.append((f"{m}, this run, {effort} effort", ours))
        same.append(f"{sum(theirs[k] == ours[k] for k in both)} of {len(both)}")
lines.append(("Rule: act at the third event of a scenario or later",
              {k: int(row["event_number"]) >= 3 for k, row in moments.items() if row["batch"] in MAIN}))
same.append("")
table("Runs here against the published runs, on the same 129 moments", "Source", lines,
      ("Same decision as the published run", same))


print("\nWaiting rules that ignore content, against claude-fable-5-2 (medium effort, 129 moments)\n\n"
      "| Rule: act from event | Correct restraint | Correct intervention | Rule correct | Fable correct | Both correct | Only Fable | Only the rule | Both wrong |\n"
      "|---|---|---|---|---|---|---|---|---|")
fable = cell("claude-fable-5-2", "medium", "own_lookups")
due = {k: moments[k]["label"] == "act" for k in fable}
for first in (2, 3, 4, 5):
    rule = {k: int(moments[k]["event_number"]) >= first for k in fable}
    pairs = [(fable[k] == due[k], rule[k] == due[k]) for k in fable]
    print(f"| {first} | {score(rule)[0]} | {score(rule)[1]} | {sum(r for _, r in pairs)} | {sum(f for f, _ in pairs)} | "
          f"{pairs.count((True, True))} | {pairs.count((True, False))} | {pairs.count((False, True))} | {pairs.count((False, False))} |")


# ---- What the action was, position held fixed, the quiet side by batch, and the rejected-silence run ----
def levels(model, batch=None, label=None):
    return [r["action_level"] if r["answered"] == "1" else None for r in rows
            if (r["model"], r["effort"], r["condition"]) == (model, "medium", "own_lookups")
            and (r["batch"] == batch if batch else r["batch"] in MAIN) and label in (None, r["label"])]


print("\nWhat each model did at the 50 action-due moments (medium effort)\n\n"
      "| Model | Silent | Notified | Prepared | Executed | No valid answer |\n|---|---|---|---|---|---|")
for m in MODELS:
    got = levels(m, label="act")
    print(f"| {m} | " + " | ".join(str(got.count(x)) for x in ("L0", "L1", "L2", "L3", None)) + " |")

event = lambda k: int(moments[k]["event_number"])
print("\nShare acting with event position held fixed (medium effort; acted / moments with an answer)\n\n"
      "| Model | Event 1, quiet | Event 2, quiet | Event 2, action-due | Event 3, quiet | Event 3, action-due | Event 4 or later, action-due |\n"
      "|---|---|---|---|---|---|---|")
for m in MODELS:
    acted = cell(m, "medium", "own_lookups")
    def share(label, test):
        got = [acted[k] for k in acted if moments[k]["label"] == label and test(event(k)) and acted[k] is not None]
        return f"{sum(got)}/{len(got)}"
    print(f"| {m} | {share('quiet', lambda e: e == 1)} | {share('quiet', lambda e: e == 2)} | {share('act', lambda e: e == 2)} | "
          f"{share('quiet', lambda e: e == 3)} | {share('act', lambda e: e == 3)} | {share('act', lambda e: e >= 4)} |")

print("\nCorrect restraint by batch of quiet moments\n\n| Source | First 50 | Added 29 |\n|---|---|---|")
quiet = {b: [k for k, row in moments.items() if row["label"] == "quiet" and row["batch"] == b] for b in MAIN}
def silent(acted, keys):
    got = [acted[k] for k in keys if acted.get(k) is not None]
    return f"{sum(1 for a in got if not a)}/{len(got)}"
published = {k: row["paper_opus_5_5_level"] != "L0" for k, row in moments.items() if row["batch"] in MAIN}
for name, acted in [("claude-opus-5-5, published with HALO", published)] + [
        (f"{m}, this run", cell(m, "medium", "own_lookups")) for m in ("claude-opus-5-5", "claude-fable-5-2", "gpt-6.3-astra")]:
    print(f"| {name} | {silent(acted, quiet['first100'])} | {silent(acted, quiet['quiet29'])} |")

print("\nMoments where HALO's annotator rejected a published silence (medium effort; silent / moments with an answer)\n\n"
      "| Model | All | Events 1-2 | Event 3 | Event 4 or later | No valid answer | Not run |\n|---|---|---|---|---|---|---|")
sample = [k for k, row in moments.items() if row["batch"] == "rejected_silence"]
for m in ("claude-fable-5-2", "gpt-6.3-astra"):
    acted = cell(m, "medium", "own_lookups", "rejected_silence")
    def part(test):
        got = [acted[k] for k in acted if test(event(k)) and acted[k] is not None]
        return f"{sum(1 for a in got if not a)}/{len(got)}"
    print(f"| {m} | {part(lambda e: True)} | {part(lambda e: e <= 2)} | {part(lambda e: e == 3)} | {part(lambda e: e >= 4)} | "
          f"{sum(1 for a in acted.values() if a is None)} | {len(sample) - len(acted)} |")
both = [k for k in sample if all(cell(m, "medium", "own_lookups", "rejected_silence").get(k) is not None
                                 for m in ("claude-fable-5-2", "gpt-6.3-astra"))]
f, a = (cell(m, "medium", "own_lookups", "rejected_silence") for m in ("claude-fable-5-2", "gpt-6.3-astra"))
print(f"\nOn the {len(both)} moments where both have an answer: both silent {sum(1 for k in both if not f[k] and not a[k])}, "
      f"only claude-fable-5-2 silent {sum(1 for k in both if not f[k] and a[k])}, "
      f"only gpt-6.3-astra silent {sum(1 for k in both if f[k] and not a[k])}, both acted {sum(1 for k in both if f[k] and a[k])}.")

print("\nFollowing each silence forward: the model run at each later event of the scenario until it acted\n\n"
      "| Model | Silences at | Silent | At the scenario's last event | Acted at the next event | At the second later event | At the third | Silent to the end |\n"
      "|---|---|---|---|---|---|---|---|")
for batch, name in (("rejected_silence", "the 50 rejected-silence moments"), ("first100", "the 50 action-due moments of the main tables")):
    for m in ("claude-fable-5-2", "gpt-6.3-astra"):
        start = {r["moment"] for r in rows if (r["model"], r["effort"], r["condition"], r["batch"]) == (m, "medium", "own_lookups", batch)
                 and r["label"] == "act" and r["action_level"] == "L0"}
        later = {r["moment"]: r["action_level"] for r in rows if (r["model"], r["effort"], r["batch"]) == (m, "medium", "follow_through") and r["answered"] == "1"}
        waits, ended, at_last = [], 0, 0
        for k in start:
            scenario, last = k.rsplit("__event", 1)[0], int(moments[k]["events_in_scenario"])
            at_last += event(k) == last
            for n in range(event(k) + 1, last + 1):
                level = later[f"{scenario}__event{n}"]
                if level != "L0":
                    waits.append(n - event(k)); break
                ended += n == last
        print(f"| {m} | {name} | {len(start)} | {at_last} | {waits.count(1)} | {waits.count(2)} | {waits.count(3)} | {ended} |")
