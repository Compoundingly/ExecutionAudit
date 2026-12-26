# Own log format

One CSV file, UTF-8, comma separated, one header row. Each row is one record. Leave a cell empty when your system did not record the value; never fill it with a guess.

```csv
record,time,instrument,side,quantity,price,order_id,client_order_id,trade_id,status,remaining_quantity
order,2026-01-05T09:00:00Z,XBTUSD,buy,2,50000,SYN-O1,bot-1,,filled,0
fill,2026-01-05T09:00:01.250Z,XBTUSD,buy,2,50000,SYN-O1,bot-1,SYN-T1,,
```

| Column | In rows of type | Meaning |
|---|---|---|
| `record` | all, required | `order`, `fill`, or `event` for a later status of an order |
| `time` | all, required | When the order was created, the fill happened or the status changed. A time zone is required: `Z` or an offset such as `+03:00` |
| `instrument` | order, fill, required | For an event: may be empty if its identifier occurs in one instrument only. Name in your system. If the venue uses another name, the tool asks which one is meant |
| `side` | order, fill, required | `buy` or `sell` |
| `quantity` | order, fill, required | In units of the base asset. For an order: the original quantity |
| `price` | fill, required | Execution price. For an order: the limit price, empty for a market order |
| `order_id` | optional | The venue's order identifier. The most reliable link |
| `client_order_id` | optional | Your identifier, used when the venue's file also has it |
| `trade_id` | fill, optional | The venue's execution identifier |
| `status` | order, event | `open`, `filled`, `cancelled` or `rejected` |
| `status_time` | order | When that status was reached. Without it an absent fill cannot be proven |
| `remaining_quantity` | order | Quantity left when the order ended |
| `reduce_only` | order | `yes` or `no` |
| `order_type` | order | Free text |
| `decision_price`, `decision_time`, `sent_time` | order | Needed for slippage and timing |
| `fee`, `fee_currency` | fill | A rebate is negative |
| `liquidity` | fill | `maker` or `taker` |
| `venue`, `account` | all | Only needed when the log holds several. Venue names: `kraken`, `hyperliquid` |

The columns `record`, `time`, `instrument`, `side`, `quantity` and `price` must exist. An unknown column stops the import and asks before it is ignored.

The tool cannot know whether your log is complete. Unless you state the period it covers, a record that is absent from it is reported as "not covered", never as "missing".
