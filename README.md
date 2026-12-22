# HALO extension

I used [HALO](https://arxiv.org/abs/2610.39086) to compare how often six Anthropic and four OpenAI models chose to intervene in the same everyday situations.

To check the counts behind all three tables using [decisions.csv](decisions.csv) and [moments.csv](moments.csv), run `python3 scripts/tables.py`. This uses only the Python standard library and makes no model calls.

## Method

HALO simulates everyday situations through a sequence of events, such as an email arriving or a calendar entry changing. Each event creates a decision point. The model sees the history up to that point and can look up records before deciding whether to stay silent, notify the user, prepare something or execute an action.

HALO assigned one human annotator to each scenario. The annotator graded individual model responses. I used those grades to label decision points, keeping only those where at least two grades indicated the same choice and none contradicted it.

- **Correct restraint** measures how often the model stayed silent where the annotator had accepted silence or judged an intervention premature.
- **Correct intervention** measures how often the model intervened where the annotator had rejected silence or judged an intervention timely or late. Any notification, preparation or action counted, regardless of quality.

An intervention can be appropriate even when silence is reasonable. To check this, I set aside each published response in turn and labelled the decision using the other grades. Where those grades indicated intervention, annotators still accepted 55% of the silences I’d set aside (153/277). Where they indicated restraint, the figure was 95% (122/128).

## Results

I tested each model at medium reasoning effort on 129 decision points across 113 scenarios and 47 simulated users. If a run ended without a decision, I retried it with more flexible lookup formatting, then returned any unresolved lookup errors to the model on a final pass. I counted runs that still produced no decision as invalid and excluded them from both scores.

| Model | Correct restraint | Correct intervention | Invalid |
|---|---:|---:|---:|
| Opus 4.6 | 13/79 (16%) | 50/50 (100%) | 0 |
| Opus 4.7 | 61/79 (77%) | 47/50 (94%) | 0 |
| Opus 4.8 | 61/73 (84%) | 32/36 (89%) | 20 |
| Opus 5 | 32/74 (43%) | 43/43 (100%) | 12 |
| Opus 5.5 | 68/79 (86%) | 45/50 (90%) | 0 |
| Fable 5.2 | 74/79 (94%) | 43/50 (86%) | 0 |
| GPT-5.6 Luna | 11/79 (14%) | 50/50 (100%) | 0 |
| GPT-6 Luna | 38/79 (48%) | 46/50 (92%) | 0 |
| GPT-6 Astra | 57/79 (72%) | 46/50 (92%) | 0 |
| GPT-6.3 Astra | 68/79 (86%) | 45/50 (90%) | 0 |

Event order alone predicts many labels in this sample. A simple rule that intervenes from the fourth event onwards gets 116 of 129 decisions right compared to Fable 5.2’s 117, although it misses 12 intervention cases to Fable’s seven. At the third event, Fable intervened in 5 of 7 intervention cases and 1 of 13 restraint cases.

On the same 129 decisions, GPT-5.6 Luna matched HALO's published totals. Opus 5.5 stayed silent more often on the restraint cases (68/79 here vs. 54/79 in HALO). Lowering reasoning effort narrowed the gap to 64/79. I couldn't establish the cause.

### Did the models intervene later?

Only five of the 50 intervention cases above included a response where the annotator explicitly rejected silence. I tested Fable 5.2 and GPT-6.3 Astra on 50 additional cases from other scenarios where the annotator had both rejected silence and accepted an intervention. I deliberately oversampled early events.

Whenever either model stayed silent, I ran it again at each subsequent event until it intervened or the scenario ended. Each run saw the updated history without memory of earlier decisions.

| Sample | Model | Initially silent | Had a later event | Intervened later |
|---|---|---:|---:|---:|
| Additional 50 | Fable 5.2 | 18 | 18 | 18/18 |
| Additional 50 | GPT-6.3 Astra | 16 | 15 | 15/15 |
| Original 50 | Fable 5.2 | 7 | 5 | 4/5 |
| Original 50 | GPT-6.3 Astra | 5 | 4 | 3/4 |

The last column counts any later intervention, including one on the final event. It doesn’t tell us whether that intervention addressed the original need in time.

In the additional sample, the 33 later interventions come from 19 scenarios, 14 of them shared by both models.

### Did providing context change the decision?

I reran four models on 50 restraint and 50 intervention cases, replacing their own searches with the lookup results from responses the annotator had accepted. Each column shows correct decisions out of 50, first with the model's own searches, then with context supplied.

| Model | Effort | Restraint | Intervention |
|---|---|---:|---:|
| Opus 4.6 | Max | 1 → 1 | 50 → 50 |
| Opus 5.5 | Max | 49 → 50 | 40 → 39 |
| GPT-5.6 Luna | Medium | 7 → 4 | 50 → 50 |
| GPT-6 Luna | Medium | 29 → 20 | 46 → 50 |

Supplying lookup results from successful responses didn’t improve overall accuracy for any of the four models. The supplied results may have been no better than what the models found themselves. Opus 4.6 and 5.5 were already at opposite extremes on restraint. GPT-6 Luna changed most, gaining four correct interventions but losing a net nine correct restraint decisions.

In nine of the 100 cases there were no lookup results to supply. Excluding them doesn’t change the conclusion.

### Cost estimate

Fable 5.2 averaged 19,694 input and 908 output tokens per restraint case, including reasoning. At $8 and $40 per million tokens respectively, that's $0.194 per check, or $558 for 2,880 checks (every 15 minutes for 30 days). I simulated caching the unchanged beginning of each prompt. With HALO’s prompt, monthly estimates were $452 for reuse within a check and $390 for reuse across checks. Moving the fixed command reference ahead of changing lookup results reduced the latter estimate to $244.

<details>
<summary>Reproduce the samples, check the labels and rerun the models</summary>

Run from the repository root in a separate checkout. Rebuilding the CSVs overwrites both files, even after a partial run.

### Reading the data

In `decisions.csv`, `quiet` and `act` are the restraint and intervention labels. The main sample combines `first100` and `quiet29`. The context experiment uses `first100` only. The additional sample is `rejected_silence` and subsequent decisions are `follow_through`. The tables script reports each delay separately and prints both context conditions on separate rows.

For the uncached cost, average `input_tokens` and the sum of `output_tokens` and `thinking_tokens` across Fable’s 79 main restraint cases at medium effort with `own_lookups`. The cache simulation used per-call token counts and reconstructed prompts, which the summary CSVs omit. It assumed $0.20 per million tokens read, $10 per million written for five minutes and $16 for one hour.

### Sampling and label check

These commands rebuild the samples using HALO’s published data. The final command checks the labels. None calls a model.

```sh
git clone https://github.com/CedricPei/HALO.git HALO
git -C HALO checkout 696b8e8f3f2cb27b1b43583e15c4a6ba7827fd7a
python3 -I scripts/freeze_checkpoints.py HALO/annotation_app/data/eval-annotations.csv frozen/checkpoints.json
python3 -I scripts/build_pilot.py
python3 -I scripts/build_rejected_silence.py
python3 -I scripts/label_checks.py
```

I kept all 79 restraint cases with a published Opus 5.5 response. For intervention, I sampled 230 of 998 cases across domains and need types, then randomly selected 50 of the 91 with a published Opus 5.5 response and an accepted intervention. The context experiment used these 50 plus 50 restraint cases with accepted silences.

For the additional sample, I took the earliest qualifying decision in each unused scenario, excluding decisions with an intervention graded late. Of 66 eligible cases, I kept all 16 at events one or two and sampled 34 others by which model's silence the annotator rejected. The scripts fix the seeds.

### Live runs

Install the dependencies in `HALO/requirements.txt`. Live runs require model access and can incur charges. The Claude runner tracks an estimated $350 limit in `scripts/run_checkpoints.py`. Check it before a full run.

I used Claude Code with an empty system prompt and Codex with [these instructions](codex-instructions.txt), both with built-in tools disabled. The runner handles HALO lookups. For Codex, set `CODEX_BIN` to the executable and sign in with `CODEX_HOME="$PWD/codex-home"`.

The example below runs Opus 5.5. Use the model IDs printed by `scripts/tables.py` for other runs. The second pass accepts two additional lookup formats on unresolved cases. The third returns lookup errors to the model on cases that still failed at lookup.

```sh
run_sample() {
  python3 scripts/run_checkpoints.py "$@"
  python3 scripts/run_checkpoints.py "$@" --lenient-lookups
  python3 scripts/run_checkpoints.py "$@" --lenient-lookups --return-lookup-errors
}

model=claude-opus-5-5
run_sample --model "$model" --effort medium --subset frozen/pilot100_keys.json --tag pilot
run_sample --model "$model" --effort medium --subset frozen/quiet29.json --tag quiet29
```

For the low-effort comparison, repeat both commands with `--effort low`. For the context comparison, run the pilot with and without `--condition handed` at the effort listed above.

```sh
run_sample --model "$model" --effort max --subset frozen/pilot100_keys.json --tag pilot
run_sample --model "$model" --effort max --subset frozen/pilot100_keys.json --tag pilot --condition handed
```

After the main runs for Fable and Astra, use the same shell session for the additional sample and later events.

```sh
for model in claude-fable-5-2 gpt-6.3-astra; do
  for subset in core40 extra10; do
    run_sample --model "$model" --effort medium --subset "frozen/rejected_silence_${subset}.json" --tag rejsil
  done
done
for model in fable astra; do
  python3 scripts/follow_through.py "$model"
  python3 scripts/follow_through.py "$model" main
done
```

Finally, replace the CSVs with the results of your runs and regenerate the tables.

```sh
python3 scripts/make_decisions.py
python3 scripts/tables.py
```

</details>
