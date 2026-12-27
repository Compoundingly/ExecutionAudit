# Feasibility, 2026-12-26: yes, with limits

Question: can order and fill records that users really get be reconciled, and which metrics do they support?

## Real records: Hyperliquid public API
Script: `hyperliquid_orders_vs_fills.py` in this folder. It samples addresses from recent public trades, so every run differs; addresses were not saved.
The script was rewritten for this repository after those runs; the exploratory version sampled two more coins and is not kept here.
Last of three runs: 12 accounts, 19,879 fills, 11,940 distinct orders. No API key used.
Both lists come from the same venue, so this tests the method, not independence.

- Of orders whose creation time falls inside the window covered by both lists, all 1,473 "filled" and all 5,612 cancelled orders agreed with their fills in quantity.
- 49 of the 1,473 had status "filled" with an unfilled remainder. A naive "filled = full quantity" rule would report 49 false errors.
- 2,600 orders with fills had no row in the order list, which is capped at 2,000 rows. In a sample of 40, a direct lookup found 19; the venue answered "unknownOid" for 21. So "missing" must mean "not covered" unless coverage is proven.
- An earlier run had 45 cancelled orders whose quantities did not add up. Not reproduced in the other two runs. For the cause of such cases see `R1-cancelled-orders.md`.
- Fees appeared in several currencies in some accounts.

## Formats read
| Source | Order list | Fill to order link | Notes |
|---|---|---|---|
| Hyperliquid API | yes, 2,000 newest | `oid`, `tid`, `cloid` | 10,000 newest fills; docs |
| Kraken trades CSV | not exportable as a file; API has closed orders | `ordertxid`, `txid` | fee may differ from the ledger, per Kraken support; layout confirmed on 18 public fixture rows, whose origin (real or invented) is unknown |
| Backpack API | yes | `orderId`, `tradeId` (optional), `clientId` | read from a third-party copy of the spec, later compared with the official documentation; needs a key. CSV export exists on the Trades tab, its columns are NOT verified |
| Binance spot trade CSV | separate order file | none: Date, Pair, Side, Price, Executed, Amount, Fee | cannot be linked with certainty; layout from third-party files |
| IBKR Flex | not checked | `orderID`, `execID`, `tradeID` | seen in a third-party parser only |

## Speed of a pure-Python core (synthetic data)
200,000 fills, 66,667 orders, exact decimals, parse + group + VWAP: 0.8 s in CPython, 1.6 s in Pyodide under Node (14 MB package, 1.8 s load). Not yet measured in a real browser.
