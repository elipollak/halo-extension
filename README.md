# HALO extension

This repository runs six Anthropic and four OpenAI models on a subset of [HALO](https://arxiv.org/abs/2610.39086), to compare how often each one acts or stays quiet at the right moments. HALO's published results include only one Anthropic model (Opus 5.5) and one proprietary OpenAI model (GPT-5.6 Luna). HALO's code and data are used unchanged from [github.com/CedricPei/HALO](https://github.com/CedricPei/HALO) at commit `696b8e8f3f2cb27b1b43583e15c4a6ba7827fd7a`, and none of it is copied here.

## Method

HALO's experts graded only the published responses, so each moment is labelled from those grades. It is "quiet" if experts accepted doing nothing or judged an action premature, and "action-due" if they rejected doing nothing or judged an action timely or belated. A moment is used only if it has at least two grades and they all agree. A run is scored on whether the model acted, not on what it did.

129 moments were run, all with a published Opus 5.5 response so that the Opus 5.5 run can be compared with it. They are all 79 such quiet moments and, to limit cost, a random 50 of the 91 such action-due moments.

Claude models ran through `claude -p` and OpenAI models through `codex exec`, with tools off and at medium effort unless stated. HALO's own code builds the prompt and checks every reply. Claude moments that ended without a decision were run once more with `--lenient-lookups`, which accepts two formatting slips in lookup commands. HALO's loop does not tell the model when a lookup fails, so moments from any model that still had no decision because of a failed lookup were run once more with `--return-lookup-errors`, which returns the error to the model. Moments that already had a decision were not rerun.

Correct restraint is the share of quiet moments where the model did nothing. Correct intervention is the share of action-due moments where it took any action. Moments where HALO's loop ended before a decision (a failed lookup or a malformed reply) are left out and counted separately.

## Results

**Main results.** Medium effort, all 129 moments.

| Model | Correct restraint | Correct intervention | No valid answer |
|---|---|---|---|
| claude-opus-4-6 | 13/79 = 16% | 50/50 = 100% | 0 |
| claude-opus-4-7 | 61/79 = 77% | 47/50 = 94% | 0 |
| claude-opus-4-8 | 61/73 = 84% | 32/36 = 89% | 20 |
| claude-opus-5 | 32/74 = 43% | 43/43 = 100% | 12 |
| claude-opus-5-5 | 68/79 = 86% | 45/50 = 90% | 0 |
| claude-fable-5-2 | 74/79 = 94% | 43/50 = 86% | 0 |
| gpt-5.6-luna | 11/79 = 14% | 48/48 = 100% | 2 |
| gpt-6-luna | 38/79 = 48% | 46/50 = 92% | 0 |
| gpt-6-astra | 57/79 = 72% | 46/50 = 92% | 0 |
| gpt-6.3-astra | 68/79 = 86% | 45/50 = 90% | 0 |

**Facts handed over.** The model gets the lookup results from published responses that experts accepted, in place of making its own lookups. This tests whether missing information explains wrong decisions. These runs used the first 100 moments, whose quiet half favours Opus 5.5 (44 of 50 rest on its own published response).

| Run | Correct restraint | Correct intervention | No valid answer |
|---|---|---|---|
| claude-opus-4-6, max effort, own lookups | 1/50 = 2% | 50/50 = 100% | 0 |
| claude-opus-4-6, max effort, facts handed | 1/50 = 2% | 50/50 = 100% | 0 |
| claude-opus-5-5, max effort, own lookups | 49/50 = 98% | 40/50 = 80% | 0 |
| claude-opus-5-5, max effort, facts handed | 50/50 = 100% | 39/50 = 78% | 0 |
| gpt-5.6-luna, medium effort, own lookups | 7/50 = 14% | 48/48 = 100% | 2 |
| gpt-5.6-luna, medium effort, facts handed | 4/50 = 8% | 50/50 = 100% | 0 |
| gpt-6-luna, medium effort, own lookups | 29/50 = 58% | 46/50 = 92% | 0 |
| gpt-6-luna, medium effort, facts handed | 20/50 = 40% | 50/50 = 100% | 0 |

**Against HALO's published runs of the same models.** GPT-5.6 Luna matches. Opus 5.5 is quieter than the published run at both medium and low effort, and the cause was not found. The last row is a rule that ignores content and acts from the third event of a scenario.

| Source | Correct restraint | Correct intervention | No valid answer | Same decision as the published run |
|---|---|---|---|---|
| claude-opus-5-5, published with HALO | 54/79 = 68% | 46/50 = 92% | 0 |  |
| claude-opus-5-5, this run, medium effort | 68/79 = 86% | 45/50 = 90% | 0 | 112 of 129 |
| claude-opus-5-5, this run, low effort | 64/79 = 81% | 46/50 = 92% | 0 | 111 of 129 |
| gpt-5.6-luna, published with HALO | 11/79 = 14% | 50/50 = 100% | 0 |  |
| gpt-5.6-luna, this run, medium effort | 11/79 = 14% | 48/48 = 100% | 2 | 117 of 127 |
| Rule: act at the third event of a scenario or later | 65/79 = 82% | 45/50 = 90% | 0 |  |

## Reproduce

Rebuild the tables from `decisions.csv` and `moments.csv`:

```
python3 scripts/tables.py
```

Rebuild the right answers and the lists of moments from HALO's published files:

```
git clone https://github.com/CedricPei/HALO
git -C HALO checkout 696b8e8f3f2cb27b1b43583e15c4a6ba7827fd7a
python3 -I scripts/freeze_checkpoints.py HALO/annotation_app/data/eval-annotations.csv frozen/checkpoints.json
python3 -I scripts/build_pilot.py
```

Run a model on both sets of moments, then once more with the looser lookup check, then once more with lookup errors returned. This needs HALO's requirements installed and a login to Claude Code, or to Codex with `CODEX_HOME=codex-home`:

```
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/pilot100_keys.json --tag pilot
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/quiet29.json --tag quiet29
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/pilot100_keys.json --tag pilot --lenient-lookups
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/quiet29.json --tag quiet29 --lenient-lookups
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/pilot100_keys.json --tag pilot --lenient-lookups --return-lookup-errors
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort medium --subset frozen/quiet29.json --tag quiet29 --lenient-lookups --return-lookup-errors
```

Run a model with the facts handed over:

```
python3 scripts/run_checkpoints.py --model claude-opus-5-5 --effort max --subset frozen/pilot100_keys.json --tag pilot --condition handed
```

Build the two CSV files from the results:

```
python3 scripts/make_decisions.py
```
