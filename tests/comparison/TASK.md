The folder {folder} holds two CSV files: exchange.csv, a trade export downloaded from a crypto exchange, and log.csv, the order log of my own trading bot. Compare them and tell me what is wrong.

What I know:
- {facts}
- A difference of up to 5 seconds in time is fine. All times are UTC.

List only real errors, each with one of these kinds:
- "conflict": the same trade or order is in both files, but the side, price or quantity is different, or the exchange's fills of an order do not add up to what my log says was executed
- "missing_at_exchange": a fill in my log that the exchange should have listed but did not
- "missing_in_log": a fill at the exchange that my log should contain but does not
- "duplicate": the same fill appears twice in one file

If the files cannot show whether something is an error, do not list it as one.

Also give the totals of the exchange file, exact and without rounding, with every fill counted once: the quantity bought, the quantity sold, and the fees per currency.

Work only with these two files. Do not look at anything outside that folder, and do not use the internet. You may write and run programs; put them in the folder {work}. End with exactly one JSON block in this form, where row 1 is the header line of the file:

```json
{{"errors": [{{"kind": "conflict", "file": "log.csv", "row": 12}}], "bought": "1.5", "sold": "0.25", "fees": {{"USD": "0.1"}}}}
```
