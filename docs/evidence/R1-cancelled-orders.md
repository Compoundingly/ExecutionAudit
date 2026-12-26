# R1: orders that do not add up with their fills

Status 2026-12-26: done. The likely cause written down earlier is confirmed in part and extended.

Rule tested: original minus remaining quantity equals the sum of the order's fills.
Script: `r1_reduce_only.py`. It uses the product's own adapters and rules on public Hyperliquid records, without a key. Both lists come from one venue, so this is not an independent reconciliation.

## Answer
Reduce-only orders lose quantity without a fill, because the venue cuts them to what they can still reduce. The first explanation, "the position got smaller while the order rested", is only one of the cases:

| What the quantity was cut to | Cancelled | Filled |
|---|---|---|
| The size of the position | 17 | 23 |
| The position minus one or all other reduce-only orders resting at the same time | 70 | 0 |
| Not explained | 15 | 1 |

- 110 of 126 cases are explained by exact equality of quantities. As a control, the same test was run on the 126 numbers changed by one unit of their last decimal: 1 of them was "explained", so the agreement is not chance.
- New: it also happens to orders that end as "filled". A stop order larger than the position closes the position, and the venue then shows nothing remaining. Our own rule covered only cancelled orders and would have reported 24 false errors. It was corrected in the specification and the core.
- The 16 unexplained cases are all reduce-only too. Several come from accounts with many such orders resting at once, where the script does not try every combination.

## Ordinary orders
106 accounts, 108,895 orders, 187,230 fills. The accounts come from recent public trades in ten markets; two accounts sampled twice were left out.

| Orders that are not reduce-only | Agree | Disagree | Not covered by the list of fills |
|---|---|---|---|
| Cancelled | 47,917 | 0 | 220 |
| Filled | 16,470 | 0 | 2,475 |

No order of any kind was reported as conflict or missing.

## Also found in these records
- A status that the venue's documentation did not list on that day, `tooManyOpenOrdersRejected`. The import stopped and named it, as intended. It is now known to the adapter.
- Fills at price 0 when an outcome market settles worthless. The adapter refused them at first and now accepts them.

## Test
`tests/test_cases.py`, `test_reduce_only_order_that_shrank`: cancelled and filled reduce-only orders that shrank are not errors, the same numbers on an ordinary order are.

## Not known
- Whether the 45 orders of the first observation had the same cause. Their raw data was not saved.
- Whether other venues behave the same way. The venue's pages do not describe the behaviour.
- The sample is recent, active accounts at one venue. The raw records were kept outside the repository, under random labels, and are not published.
