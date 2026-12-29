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
| `fee`, `fee_currency` | fill | The amount that was charged, in the currency it was charged in. A rebate is negative. If your log only has a converted value, leave both empty. A fee without a currency is not compared |
| `liquidity` | fill | `maker` or `taker` |
| `venue`, `account` | all | Only needed when the log holds several. Venue names: `kraken`, `hyperliquid`, `backpack` |

The columns `record`, `time`, `instrument`, `side`, `quantity` and `price` must exist. An unknown column stops the import and asks before it is ignored.

The tool cannot know whether your log is complete. Unless you state for which period, kinds of record, accounts and instruments it is complete, a record that is absent from it is reported as "not covered", never as "missing".

## A log with other columns
You do not have to rewrite your log. Load it in the browser app: if the columns are not the ones above, the app shows them with a few of their values and asks what each one means, which sign separates them, how times are written, in which time zone, and what words such as `L` or `done` mean. Every column needs an answer, "not needed" included. Nothing is filled in for you, and an answer that does not fit the file leads to a question.

You can save the answers as a small file and load it the next time, or use it on the command line with `--mapping LOG MAPPING.json`. It holds the names of your columns and the words you explained, no record.

Read this way: CSV in UTF-8, separated by comma, semicolon, tab or vertical bar; dates with a four-digit year in any of three orders, with date and time in one column or two; or seconds, milliseconds, microseconds or nanoseconds since 1970; decimal point or decimal comma. Not read: separators for thousands, times without minutes, negative quantities for sales, and one file whose local time changes between summer and winter.
