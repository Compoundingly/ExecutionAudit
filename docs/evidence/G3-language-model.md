# G3: comparison with a general language model

**Result: the advantage is not clear.** The pass line, committed before the first run (`f99bb1e`), was not met. The product did its part. The language model was behind on one of the three measures, and the line asked for two.

All records are invented. Three cases, three runs each, on 2026-12-27. Cases, task text, scoring and pass line: `tests/comparison/`. The product's author wrote the cases.

| Measure | This product | Claude Opus 5.6 | Needed for "behind" | Behind? |
|---|---|---|---|---|
| Correct findings and figures, average | 100 % | 97.9 % | under 95 % | no |
| False alarms per run, average | 0 | 0.78 (7 in 9 runs) | 1 or more | no |
| Cases with another answer when repeated | 0 of 3 | 2 of 3 | 2 or more | yes |

| Case | Product, each run | Model, run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| A, 60 fills | 11 of 11 | 11 of 11 | 10 of 11, 1 false alarm | 11 of 11 |
| B, 120 fills, export cut off | 10 of 10 | 10 of 10, 1 false alarm | 10 of 10, 1 false alarm | 10 of 10, 1 false alarm |
| C, 4,000 fills | 30 of 30 | 30 of 30 | 27 of 30, 3 false alarms | 30 of 30 |

## What the model got right
- It pointed at every planted error in every run, and every total was exact, also with 24 decimals. It wrote its own programs for this.
- It left undecided records undecided, except one in case B, and it explained its doubts in plain words.

## Where it differed
- **Cases A and C:** four log rows that the exchange does not have were called "missing at the exchange" in two runs and "duplicate" in the third. The model said each time that both readings are possible. So this is another name for the same row, not an overlooked error. The scoring still counts it twice, as one wrong kind and one false alarm. Without these the model would have 100 % and 0.33 false alarms per run.
- **Case B:** one log row was called missing although the export is cut off and does not say which rows it left out. The model did so in all three runs, and said each time that this was its own reading and not proven by the file.

## Limits of this comparison
- Small: three cases, one model, nine runs. It says nothing about other models or about real files.
- The task text named the kinds of error, stated which period each file covers and asked for exact figures. A person without that knowledge would ask less precisely. That was not tested.
- Each run was started with a short instruction to read the task text, to stay in its folder and to end with the JSON block. That instruction is not part of the committed text.
- **One planned check could not be done.** The full record of each run was to be read for files opened outside its folder. The environment did not keep these records. Instead, the scripts that the runs left behind were read: they open only the two files of their own case. The planted errors were not on the disk during the runs, but the program that makes the cases was, in another folder. No sign that a run opened it was found, and it cannot be excluded.
- `tests/comparison/answers/` holds the JSON block of each answer, not the text around it. `python3 tests/comparison/make_cases.py CASES && python3 tests/comparison/score.py CASES tests/comparison/answers` repeats the scores.

## What follows
The comparison does not support the claim that this product finds more errors than a strong language model that writes programs. What it does show is the same answer every time and no guess where the files cannot decide. Two further differences follow from the design and were not measured here: the files stay on the person's computer, and every finding carries its rule and source rows.

As written down before the runs, no further feature was built until the scope was decided. Decision of 2026-12-27: version 0.1 is finished with the existing functions, and claims only what was shown.
