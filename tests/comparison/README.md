# G3: is this better than asking a general language model?

Written and committed before the first run of a language model. All records are invented. The product's author wrote the cases, so they can favour the product without anyone wanting it. Read the result with that in mind.

## Files
`make_cases.py` writes three cases, always the same bytes, and beside each one the planted errors (`truth.json`). The truth comes from planting, not from the product.

| Case | Files | What makes it hard |
|---|---|---|
| A | Kraken trades export, 60 fills, and an own log | a repeated export row, rounded prices in the log, a log that starts later than the export |
| B | Backpack website export, 120 fills, and an own log | cut off by the exchange with a warning row, fills without an order, a liquidation, quantities with 24 decimals, the log adds up some orders |
| C | Kraken trades export, 4,000 fills, and an own log with orders and fills | size, orders cancelled after a part, the same kinds of error as in A |

## What building the cases already showed
The product had a fault of its own. If the log had fewer decimals than the exchange, sums over several fills differed by rounding and were called a conflict. The independent recomputation had not found it, because the written rules asked for exact sums. Rule and code were corrected before this comparison was committed (`tests/recompute/RULES.md`, "Sums"; tests in `tests/test_cases.py`).

## Runs
- The product: every case three times, with the files in another order.
- The language model: every case three times, each time a fresh start with the text in `TASK.md` and the two files, no other knowledge. It may write and run programs. The model is Claude Opus 5.6, the strongest general model that the build environment offers. That is the strongest way in which a person would use one.
- Afterwards the record of every run is read for files outside its folder. A run that opened one is reported and does not count.
- No second try, no hint, no change of the text after the first run. An answer that cannot be read counts as empty.

## Scoring, by `score.py`
1. **Correct findings:** share of the planted errors that are listed with the right kind, and of the figures (bought, sold, fees per currency) that are exact.
2. **False alarms:** listed errors that were not planted. A record that the files cannot decide is a false alarm if it is called an error. Not mentioning it costs nothing. One liquidation in case B, which the bot did not place, counts neither way.
3. **Same answer when repeated:** the three runs of a case list the same errors and figures.

## Pass line
The advantage is clear only if both hold:
- The product finds everything in every run (100 percent), without a false alarm, with the same answer each time.
- The language model is behind on at least two of the three measures: on average fewer than 95 percent correct; on average one false alarm or more per run; another answer when repeated in at least two of the three cases.

Otherwise the advantage is not clear. Then no further feature is built before the owner has seen the result.
