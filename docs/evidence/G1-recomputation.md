# G1: recomputation by independent code

Question: does a second program, written without seeing the product, get the same results?

Answer: yes, on 360 invented cases and for the rules they cover: 80 for the rules of 0.1.0rc3, 280 for those before. Repeat it with

```sh
python3 tests/recompute/independent_rc3.py tests/recompute/synthetic-inputs-4.json results-4.json
python3 tests/recompute/compare.py results-4.json tests/recompute/synthetic-inputs-4.json
python3 tests/recompute/independent.py tests/recompute/synthetic-inputs-2.json results.json
python3 tests/recompute/compare.py results.json tests/recompute/synthetic-inputs-2.json
python3 tests/recompute/independent_backpack.py tests/recompute/synthetic-inputs-3.json results-3.json
python3 tests/recompute/compare.py results-3.json tests/recompute/synthetic-inputs-3.json
```

`tests/recompute/independent.py` was written by OpenAI Codex from `tests/recompute/RULES.md`, `docs/OWN-LOG.md` and invented cases alone. It worked in a folder with nothing else in it, without network and without access to other folders. Both were tested before the run, and again with the permissions the run really had. Its code was read before it was run here, and it is included unchanged. All records are synthetic.

## Fourth run, 2026-12-29, the rules changed with 0.1.0rc3
What proves absence, the verdict on fees, disputed sides in slippage, and the median. `tests/recompute/independent_rc3.py` is a new program, written by Codex in the same isolated way from the revised `RULES.md`, with 80 new cases (`synthetic-inputs-4.json`). It covers all the rules on that page, not only the changed ones.

- 73 of 80 cases agreed in every one of their statements, 2,454 findings and all sums, averages, rates, costs and times.
- The 7 others differed only in the notation of one field. For a different fee currency the product writes amount and currency, the second program the currency alone. The rules could be read both ways. They now ask for the two currencies alone, and `compare.py` compares only those. Nothing in the product and nothing in the second program was changed.
- 2,998 further random cases agree too: 89,982 findings.
- The cases notice errors: ignoring the stated scope in the core changes 10 of 80 cases, giving disputed orders a cost 57, taking the lower middle value 29, counting unchecked fees as equal all 80.
- Before the run, the rule page was tried out here with an adapted copy of the first program. That found no difference and is not counted as independent.

The runs below keep their date and version. To repeat them, `compare.py` puts back the three rules that have changed since, and states the period that version 0.1.0rc2 assumed for Hyperliquid fills.

## Third run, 2026-12-27, only the rules that changed for Backpack
Fills without a trade identifier, orders that state the executed quantity but no end time, and sums of rounded numbers. `tests/recompute/independent_backpack.py` is a new program, written by Codex in the same isolated way from `RULES.md` and `RULES-BACKPACK.md`, with 120 new cases.

- All 120 cases agreed at the first comparison: 1,911 findings, no difference, nothing corrected.
- 3,000 further random cases agree too: 49,012 findings.
- The cases notice errors: ignoring fills without an identifier in the core changes 94 of 120 cases, inventing a missing end time 50, ignoring the stated executed quantity 52, asking for exact sums 26.
- Before the run, the rule pages were tried out here with an adapted copy of the earlier program. That found no error in them and is not counted as independent.

## Second run, 2026-12-26, `independent.py`
On 80 new cases, made to exercise the rules written down after the first run, the core states 6,422 facts: findings, quantities, values, averages, fees, fill rates, slippage and timing.

- 73 of 80 cases agreed in every statement.
- The 7 others differed only in the notation of one field. The core wrote a difference in the fee currency without the amount, the rules ask for amount and currency. The core was corrected.
- Now all 80 cases agree, and so do the 80 cases of the first run (6,264 facts) and 2,000 further random cases. The test suite repeats the two sets of 80.

## First run, 2026-12-26, an earlier program
- 62 of 80 cases agreed in every statement.
- The 18 others had one common cause: the written rules did not say how contradicting fills are treated. No difference was an error of the second program.

Writing the rules down, the comparison, and a note by the second program led to three errors in the core. All are corrected, each with a test worked out by hand:

| Error | What happened |
|---|---|
| False "missing" | Own fills that name their order only through the client identifier were not counted for it |
| False "conflict" | Contradicting copies of a fill that name only the client identifier made their order look overfilled. Now "ambiguous" |
| False "match" | A buy order whose fills are sells matched if the quantities added up. Now "conflict" |

## Not covered
- Backpack fills that name no order, which only its website CSV can have, and fills of a system order. Only the product's own tests cover these.
- What `RULES.md` leaves out: several accounts, also in a stated scope, events, several rows for one order, contradicting venue fills, rejected orders, one client identifier with several orders, unit and time zone hints, files that stop the import. Only the product's own tests cover these. A separate audit before publication found two errors there, both corrected: a complete log of one account was taken as proof for another, and an event of one instrument could change an order of another.
- `RULES.md` was written by the author of the core. A wrong understanding of a venue would be in both programs.
- Known and left as it is: two contradicting rows of an own log, of which only one names the order, are not recognized as contradicting.
