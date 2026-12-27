# Changes for Backpack's files

This page comes on top of `RULES.md`. Where the two differ, this page counts. It covers only what is new with Backpack's fills and order history: fills without a trade identifier, orders that state the executed quantity but no end time, and sums of rounded numbers (section "Sums" of `RULES.md`).

**Output only the findings of the rules F1, F2, F3, F4 and O3.** Each case gives `{"findings": [...]}`. No O1, O2 or O4, no numbers. O1 is still needed to know which own orders O3 leaves out of `own_log_against_venue`.

Not covered: the website's CSV export, fills that name no order, fills of a system order, rejected orders, and fills with one trade identifier but different content.

## Input
`backpack-fills.json` and `backpack-orders.json` are the venue's files, `own.csv` is the own log. In a JSON list the first record is row 1.

| File | Fields |
|---|---|
| `backpack-fills.json` | `tradeId` trade identifier: null and 0 both mean that there is none. `orderId` order identifier, always given. `clientId` client identifier, a number or null. `symbol` instrument. `side` Bid is buy and Ask is sell. `price`, `quantity`, `timestamp` in UTC. `fee`, may be negative, and `feeSymbol` its currency. `isMaker` true is maker and false is taker |
| `backpack-orders.json` | `id` order identifier, `clientId`, `symbol`, `side`, `createdAt` creation time in UTC, `price` limit price, `status`. `quantity` can be null: then the order's quantity is not given. `executedQuantity` is the executed quantity as the venue states it, null if not given. There is no remaining quantity in the file, and no time for the status |

An identifier is a text: the number 71 and the text `71` are the same identifier. Status: `Filled` is filled, `Cancelled` and `Expired` are cancelled, both final. `New` and `PartiallyFilled` are open, not final.

Neither file proves absence unless `complete` states a period for it, not even `backpack-fills.json`.

## Fills without a trade identifier
- They are never copies of each other. If two agree in every field, both stay and both count.
- They cannot be linked under F1. They take part in F2, F3 and F4 like the fills in `kraken.csv` or `fills.json` that no own fill claims.
- An own fill **with** a trade identifier that no venue fill has may still be one of them. In these cases it is treated as if it had no trade identifier, so F2 or F3 decides, and never F4 by its trade identifier alone:
  - its order identifier is certain, and the venue has at least one fill without a trade identifier for this instrument and order, on either side;
  - its order identifier is not certain, and the venue has a fill without a trade identifier of the same instrument and side, at most 5 s away.
- In F2 the other side is, as before, all venue fills of the order that are not linked under F1, with and without a trade identifier.

## Orders that state the executed quantity
For the quantity of an order against its fills (O3):
- If `executedQuantity` is given, E is this number. Nothing is subtracted, and it does not matter whether the order's quantity is given. For "Sums", E is then one number with the decimals of `executedQuantity`.
- If it is not given, the order has no remaining quantity either: line 3 applies. Without a quantity of the order the outcome is then `not_covered`.
- Line 1 needs the order's quantity. Leave it out if the quantity is not given.
- Line 6 is unchanged, and it applies to every order of `backpack-orders.json` that gets this far, because the file states no status time.

Own orders in `own.csv` follow `RULES.md` as before.
