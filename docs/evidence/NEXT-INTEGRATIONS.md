# What to integrate after Backpack

Status 2026-12-26. A ranked list of three, judged by four questions. None is started before Backpack has been checked with a real file. Nobody has asked for any of them yet, so the order can change with the first request.

| Rank | Source | Export without a key | Clear public format | Real records for a test | A user who asked |
|---|---|---|---|---|---|
| 1 | Bybit, order and trade history | yes: the venue's help article "How to Self-Export My Account Data" describes a CSV download on the website | partly: a public tax tool reads a Bybit file with `Trade ID` and `Order ID`; the venue publishes no column list that we found | none public; needs a user's file | none |
| 2 | Interactive Brokers, Flex Query | yes: several guides show a trades file being made and downloaded in the client portal | partly: public parsers list order, execution and trade identifiers; the user chooses the columns, so files differ | none public; needs a user's file | none |
| 3 | Hyperliquid, CSV from its website | yes: tax guides describe "Export as CSV" in the trade history | no: we found no column list, and it is open whether the file has identifiers | the best of the three: the same fills are public through the API and can be compared | none |

Left out: Binance's spot trades file. Its known columns are date, pair, side, price, executed, amount and fee, with no identifier. Records without one can only be shown as "ambiguous".

Why the website's own files matter: the Hyperliquid and Backpack formats read today come from an API. A person who does not program cannot easily get them.

Read for this list: search excerpts of the Bybit article and of guides for the other two, because those pages could not be opened from the build environment; `docs/evidence/FEASIBILITY.md`; column names in the public parsers of BittyTax (AGPL-3.0; names only, no code or text copied).
