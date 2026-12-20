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


def cell(model, effort, condition, batch=None):
    return {r["moment"]: (r["action_level"] != "L0") if r["answered"] == "1" else None for r in rows
            if (r["model"], r["effort"], r["condition"]) == (model, effort, condition) and batch in (None, r["batch"])}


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
    theirs = {k: row[column] != "L0" for k, row in moments.items()}
    lines.append((f"{m}, published with HALO", theirs)); same.append("")
    for effort in efforts:
        ours = cell(m, effort, "own_lookups")
        both = [k for k in theirs if ours[k] is not None]
        lines.append((f"{m}, this run, {effort} effort", ours))
        same.append(f"{sum(theirs[k] == ours[k] for k in both)} of {len(both)}")
lines.append(("Rule: act at the third event of a scenario or later", {k: int(row["event_number"]) >= 3 for k, row in moments.items()}))
same.append("")
table("Runs here against the published runs, on the same 129 moments", "Source", lines,
      ("Same decision as the published run", same))
