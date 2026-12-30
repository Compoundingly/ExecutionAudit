# Rules for an independent recomputation

This page describes the calculations completely enough to program them again without seeing the product's code (see `docs/evidence/G1-recomputation.md`). If a sentence can be read in two ways, that is a finding: write it down, choose one reading and say which.

This is the version for 0.1.0rc3, changed on 2026-12-29: what proves absence, the verdict on fees, disputed sides in slippage, and the median. `independent.py` follows the version of 2026-12-26, `independent_backpack.py` that of 2026-12-27, `independent_rc3.py` this one; `compare.py` states what it puts back to repeat them.

Not covered here: events, several rows for one order, contradicting venue fills, identical fills without a trade identifier, unit and time zone hints, and files that stop the import. The product's own tests cover those.

## Input
`synthetic-inputs.json` holds `cases`. Each case has a `name`, `files` (file name to the file's text) and `complete` (file name to what the user states about it, may be empty): `from` and `to`, and `scope`, which is null or holds `records`, a list of `fill` and `order`, and `instruments`, either `all` or a list of names. Everything is invented.

Row numbers: in a CSV file the header is row 1 and the first record is row 2. In a JSON list the first record is row 1. Refer to a record as `file name:row`.

| File | Side | Records |
|---|---|---|
| `kraken.csv` | venue | one fill per row: `txid` trade identifier, `ordertxid` order identifier, `pair` instrument, `time` in UTC, `type` side, `price`, `vol` quantity, `fee` with an unknown currency |
| `fills.json` | venue | fills: `tid` trade identifier, `oid` order identifier, `cloid` client identifier or null, `coin` instrument, `side` B is buy and A is sell, `px` price, `sz` quantity, `time` in milliseconds since 1970 UTC, `fee`, `feeToken` currency, `crossed` true is taker and false is maker |
| `orders.json` | venue | `order` with `oid`, `cloid`, `coin`, `side`, `limitPx`, `origSz` quantity, `sz` remaining quantity, `timestamp` creation time, `reduceOnly`; beside it `status` and `statusTimestamp`, the time of that status |
| `own.csv` | own log | see `OWN-LOG.md`. `record` says whether the row is a fill or an order. An empty cell means "not given" |

Status: `filled` is filled, `canceled` is cancelled, `open` is open. Filled and cancelled are final, open is not. In the own log the words are `filled`, `cancelled`, `open`.

All records belong to one venue and one account. Every own order has an order identifier or a client identifier, and no two own orders mean the same venue order. The instrument names agree. Two records are only ever linked inside the same instrument.

Use exact decimal arithmetic. Only a division is rounded: to 16 significant digits, half to even.

## Copies
Two fills of one side with a trade identifier that agree in every field are copies. Keep the one with the lowest row and leave the others out of everything, including the output. The own log has no copies of orders.

Fills of one side that have the same trade identifier, order identifier (as written, or both without) and buy or sell side but differ in another field contradict each other. None of them is trusted: they still get their finding under F1 to F4, but O3 calls their order `ambiguous`, and they are left out of `fills` under Numbers.

## When a file proves absence
The tolerance is 5 seconds. Only an entry in `complete` with a scope lets a file prove that a record is absent, and only if all of the following hold.
- The kind of the record, fill or order, is in `records`.
- `instruments` is `all`, or the record's instrument is in the list.
- start + 5 s <= t <= end - 5 s for the time t in question.

A file without an entry, or with an entry whose `scope` is null, proves nothing. The first and the last record of a file say nothing about completeness, because the file may have been filtered. In the rules below, "proves absence at a time" always means: for a record of this kind and instrument.

## The same number, written with fewer decimals
"Agree" for price, quantity, limit price and remaining quantity means: equal, or all of the following.
- The decimals of a file for a field are the largest number of digits after the point, as written, among its records of that kind (fill or order) and instrument. Take the smaller value d of the two files.
- The smaller of the two absolute values is not zero, and its digits before the point plus d are at least 5. (For a value below 1, digits before the point is 0 for 0.5, -1 for 0.05 and so on.)
- The two values differ by less than one unit of decimal d, and at least one of them has no digits beyond decimal d.

## Sums
Added on 2026-12-27; `independent.py` was written before and compares sums exactly. When F2 or O3 compares two sums x and y of quantities, they are the same if they are equal, or if all of the following hold.
- Each side has its own number of decimals, counted as above: for fills their quantity, for an order the largest of the quantity and, if it is not zero, the remaining quantity that go into its side, or of a stated executed quantity alone. The two numbers of decimals differ. Take the smaller, d.
- The smaller of the two absolute sums is not zero, and its digits before the point plus d are at least 5.
- x and y differ by less than n units of decimal d, where n is how many numbers went into the sum on the side with the smaller number of decimals.

F2: with sums that are the same but not equal, each average is taken with its own sum of quantity, and only a distance of one unit of decimal d of the own prices or more is a difference.

## Order identifier of a record
A record's order identifier if given. Otherwise, if it has a client identifier, every order identifier that appears together with that client identifier in any record of any file of the case. Exactly one is a certain identifier. None or several is not.

## Comparing fills: `own_log_against_venue`
Only if both sides have fills. Every fill that is not a copy ends in exactly one finding.

**F1.** An own fill with a trade identifier is linked to the venue fill with that identifier.
- Exactly one own fill claims the venue fill: outcome `match`, or `conflict` if there is a difference. Differences: `price`, `quantity` if they do not agree; `side`, `order_id`, `client_id`, `liquidity` if both are given and differ; `time` if more than 5 s apart; and the fee, see below.
- Several own fills claim it: each of them is `ambiguous` under F3, and so is the venue fill, unless F2 takes it.
- No such venue fill: F4.

**F2.** Own fills without a trade identifier but with a certain order identifier are taken together per order. The other side is all venue fills of that order that are not linked under F1.
- There are none: F4 for each own fill.
- The sums of quantity are not the same: difference `quantity`. `conflict` if the side with less proves absence at the time of every fill of the side with more, otherwise `not_covered`. Nothing else is compared.
- The sums are the same: compare the sums of price times quantity. If they differ, compare the quantity-weighted average prices, each rounded as above. Let d be the largest number of decimals of the own log's fill prices for this instrument. `average price` differs if the averages are apart by one unit of decimal d or more, or if the digits before the point of the venue's average plus d are below 5. Also compare `side`, and the fee. `conflict` if anything differs, otherwise `match`.

**Fee.** Every F1 and F2 finding with records on both sides gets a verdict in `fee`: `equal`, `different`, or `unchecked` with a reason. Take the first line that applies:
1. F2 with sums of quantity that are not the same: `unchecked`, `quantities_differ`.
2. No fill on either side has a fee: `unchecked`, `neither_gives_fee`. Only the own fills have none: `own_gives_no_fee`. Only the venue fills have none: `venue_gives_no_fee`.
3. A fill on any side has no fee: `unchecked`, `not_every_fill`. A fee of 0 is a fee, an empty cell is not.
4. Some fee has no known currency: `unchecked`, `neither_names_currency` if this is so on both sides, otherwise `own_names_no_currency` or `venue_names_no_currency`.
5. A side has more than one currency: `unchecked`, `several_currencies`.
6. The two currencies differ: `different`, with the difference `fee_currency`.
7. The sums, with their signs, are exactly equal: `equal`. Otherwise `different`, with the difference `fee`.

An `unchecked` fee is no difference and does not change the outcome. The verdict stands beside any outcome, also beside a conflict in another field.

**F3.** An own fill without a trade identifier and without a certain order identifier is `ambiguous`. Every venue fill of the same instrument and side, at most 5 s away, that is not linked under F1 and not taken under F2 is `ambiguous` too, once, in a finding of its own.

**F4.** Every remaining fill: `missing` if the other side proves absence at its time, otherwise `not_covered`.

In a finding `left` holds own fills and `right` venue fills. An ambiguous own fill has an empty `right`, an ambiguous venue fill an empty `left`.

## Comparing orders: `own_log_against_venue`
Only if both sides have orders.

**O1.** An own order with an order identifier means the venue order with that identifier. Without one, it means the venue orders whose identifier is among those found through its client identifier. One such order: `match` or `conflict`. Several: `ambiguous`, with only the own order. Differences: `quantity`, `limit_price` if both are given and do not agree; `side`; `reduce_only` if both are given and differ; if both states are final, `status`, and `remaining` if the own log gives it and it does not agree; `time` if the creation times are more than 5 s apart.

**O2.** An own order that means no venue order, and a venue order that no own order means: `missing` if the other side proves absence of orders at its creation time, otherwise `not_covered`.

## Quantity of an order against its fills
**O3.** Done for three pairs:

| Comparison | Orders | Fills | Only if |
|---|---|---|---|
| `venue_against_itself` | venue | venue | both exist |
| `own_log_against_itself` | own | own | both exist |
| `own_log_against_venue` | own, except those that O1 linked or called ambiguous | venue | both exist |

The fills of an order are those with the same certain order identifier. If the order has no certain identifier the outcome is `ambiguous`; in the own log against itself, an order with only a client identifier that leads to no order identifier takes the own fills with that client identifier instead. Let F be the sum of the fills and E the order's quantity minus its remaining quantity. Take the first line that applies:
- Some of the fills contradict each other, see Copies: `ambiguous`, no difference, empty `right`.
- Not all fills are on the order's buy or sell side: `conflict`, difference `side` (order's side, the fills' sides joined as in F2).
1. F is above the order's quantity and not the same: `conflict`, difference `quantity` (order's quantity, F).
2. The status is not final or not given: `not_covered`.
3. The remaining quantity is not given: `match` if F and the order's quantity are the same, otherwise `not_covered`.
4. E and F are the same: `match`.
5. In all following lines the difference is `executed quantity` (E, F). E is below F: `conflict`.
6. The file with the fills does not prove absence of fills at both the creation time and the status time of the order, or there is no status time: `not_covered`.
7. The order is known to be reduce-only: `not_covered`.
8. Among the fills on the same side of the comparison there is one of the order's instrument and buy or sell side, without a certain order identifier, not earlier than 5 s before the creation time and not later than 5 s after the status time: `ambiguous`. Leave aside a fill that has a client identifier leading to no order identifier, if the order has a different client identifier.
9. No fills: `missing`. Otherwise `conflict`.

`left` holds the order, `right` its fills. If the order has no certain identifier, `right` is empty.

**O4.** `venue_against_itself`, if the venue has orders and fills: for each order identifier found in fills but not in the order list, one `not_covered` finding with an empty `left` and all those fills in `right`.

## Numbers
Per side and instrument, over all fills that are not copies and do not contradict each other: for buys and for sells the number of `fills`, the sum of `quantity`, the sum of price times quantity as `notional`, and `average_price`, the second divided by the first. `null` if there are none, also for an instrument whose fills all contradict each other. `fees` is the sum per currency, `null` as the name of an unknown currency. Fills without a fee are not counted as zero, they are simply absent.

Orders with an O3 outcome of `match` are "checked".
- `fill_rate` per comparison and instrument, over checked orders with a final status: number of `orders`, sum of their quantity as `ordered`, sum of their fills as `executed`, `rate` = executed divided by ordered.
- For slippage and timing, use pairs of an own order and venue fills: checked own orders of `own_log_against_venue`, and own orders that O1 linked to a venue order that is checked in `venue_against_itself`, with that venue order's fills.
- `slippage` and `slippage_left_out` need a side that nothing disputes. A pair is disputed if the own order, the venue order or one of its fills is part of any finding, of any rule and comparison, with a difference named `side`, or if one of its fills is on another side than the own order.
- `slippage` per instrument, over pairs with fills and a decision price that are not disputed: `cost` = sum over orders of the value of the fills minus decision price times filled quantity, with the sign turned for sells, so that positive is worse. `basis_points` = cost times 10,000 divided by the sum of decision price times filled quantity.
- `sent_to_first_fill`, over pairs with fills and a sent time, all instruments together: number of `orders`, and `smallest`, `median` and `largest` time in milliseconds from the sent time to the earliest fill. With an even number the median is the point halfway between the two middle values, exactly. A disputed side does not matter here.
- `slippage_left_out` per instrument: every own order with a decision price that is not counted in `slippage`, once, under the first reason that applies: `disputed` (the order is part of a finding with a difference `side`, or its pair is disputed), `no_fills` (its pair has no fills), `not_proven` (all others, also orders that are in no pair).

## Output
One JSON object: case name to

```json
{
  "findings": [
    {"rule": "F1", "comparison": "own_log_against_venue", "outcome": "conflict",
     "left": ["own.csv:6"], "right": ["kraken.csv:4"], "differences": [["price", "101.3", "101.2"]],
     "fee": ["unchecked", "venue_names_no_currency"]}
  ],
  "fills": {"venue": {"SYNUSD": {"buy": {"fills": 1, "quantity": "2", "notional": "201", "average_price": "100.5"}, "sell": null,
                                 "fees": [["0.32", null]]}}, "own": {}},
  "fill_rate": {"own_log_against_venue": {"SYNUSD": {"orders": 1, "ordered": "2", "executed": "2", "rate": "1"}}},
  "slippage": {"SYNUSD": {"orders": 1, "cost": "0.2", "basis_points": "9.9601593625498"}},
  "slippage_left_out": {"SYNUSD": [["disputed", ["own.csv:3", "own.csv:9"]]]},
  "sent_to_first_fill": {"orders": 1, "smallest": "300", "median": "300", "largest": "300"}
}
```

`match` findings are listed too. `fee` is only in F1 and F2 findings with records on both sides; `equal` and `different` have `null` in place of a reason. `slippage_left_out` is `{}` if no order was left out. The order of findings, of rows and of differences does not matter. Numbers are texts in plain notation without needless zeros. In `differences` the own log's value, or the order's, comes first; times are written like `2026-01-05T10:15:00.04Z`, yes and no as `true` and `false`, and a status as its own file writes it. A `fee` difference is written as amount, space, currency, and a `fee_currency` difference as the two currencies alone. `side` in F2 joins several sides with `/`, in alphabetical order. A side without fills is `{}`, a comparison without checked final orders is left out, and `slippage` and `sent_to_first_fill` are `null` if there is nothing to report. The values in this example are invented and belong to no case.
