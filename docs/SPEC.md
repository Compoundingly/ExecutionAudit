# Product specification

Version 1, 2026-12-26. It describes release 0.1. What already works is in the readme.

## Purpose
Help traders and small trading teams learn whether their records agree with the venue's records, what execution cost them, and what needs a closer look, in a way another person can repeat.

## Users
1. Algorithmic traders with their own order log. They get the full value: reconciliation.
2. Individual traders with only an exchange export. They get fees, average prices, duplicates and data quality. The product tells them plainly that one file cannot be reconciled.
3. Research and trading teams that need repeatable reports.

## What must be better than uploading a file to a general LLM
- the same input and settings always give the same result
- venue rules are tested, not improvised
- large files are processed completely
- every finding leads to the original row and the rule applied
- repeat use: adding a new file shows only what is new or changed
- a report another person can regenerate and compare

This was measured on invented files: the same answer every time was confirmed, a clear advantage in finding errors was not (`docs/evidence/G3-language-model.md`). The product is not an LLM wrapper and works fully without one.

## Release 0.1
In:
- CSV and JSON import, with the original file kept unchanged and hashed
- adapters for Kraken, Hyperliquid and Backpack, and a column-mapping screen for the user's own log
- normalization to the canonical model
- reconciliation with the five outcomes below
- supported metrics only
- browser interface: import, findings, evidence, metrics, report
- deterministic HTML and JSON report
- documented Python API, versioned JSON result format, command line with useful exit codes

Out: exchange connections, credentials, order placement, live monitoring, profit and tax accounting, Parquet, Binance matching, accounts, payments, MCP.

## Canonical model
Fields that the source does not give stay empty; they are never filled with a guess.
- Order: venue, account label, venue order id, client order id, instrument, side, type, time in force, original quantity, limit price, created time, final status as given, normalized status, remaining quantity, decision price if recorded
- Order event: order reference, status, time, source
- Fill: venue, account label, trade id, order id, client order id, instrument, side, price, quantity, maker or taker, time
- Fee: amount, currency, kind. A fill can carry several. The sign stays as the source gives it.
- Provenance on every record: file hash, row number or JSON path, adapter name and version, raw values
- Coverage per file: the period and the scope (kind of record, accounts, instruments) for which the user stated that it is complete, and any known row limit. The first and last time in a file are shown as facts and prove nothing

Identifiers are compared only inside the same venue, account and instrument namespace.

## Outcomes
| Outcome | Meaning |
|---|---|
| Match | Linked by a reliable identifier and all comparable fields agree. A fee that could not be compared is named beside it |
| Conflict | Linked by a reliable identifier and at least one field disagrees beyond the source's own rounding |
| Missing | Absent from a file that the user stated to be complete for that time, kind of record, account and instrument |
| Ambiguous | More than one possible partner, or no reliable identifier |
| Not covered | The other file cannot prove it should contain the record |

Rules learned from real records:
- "Filled" does not always mean the full quantity. Compare original minus remaining with the sum of fills.
- A record absent from a row-limited list is "not covered", never "missing".
- An export does not show whether it was filtered. So no file is taken to be complete because of its first and last record. The user states the period, the kinds of record, the accounts and the instruments, or that the file was not filtered. What is not stated is unknown, and a period without a scope proves nothing. One file has to cover the whole question: two files never fill each other's gaps.
- The same proof is needed wherever a result rests on absence: a missing fill or order, totals of an order that are too small, and an order whose fills are too few. Links by identifier and differences that were seen need no such proof.
- A fee has its own verdict: equal, different, or not checked with a reason. Compared are the amounts charged, with their sign, and only if every linked fill gives one and both sides name one same currency. Nothing is converted. A missing fee is not zero, and a negative amount is not called a rebate.
- Original minus remaining is not always the executed quantity. A reduce-only order can shrink without a fill, whether it ends cancelled or filled, so for these the quantity check is "not available" unless the source gives an executed quantity.
- A fill that names only a client identifier belongs to the order this identifier is tied to elsewhere in the files. If a fill cannot be tied to one order, an order that seems to lack a fill at that time is "ambiguous", not "missing".
- Fills that share a trade identifier but differ in content are not trusted: they are left out of the totals, and their order is "ambiguous".
- A venue can list a fill without a trade identifier. An own fill that may be this one is compared per order or shown as ambiguous, never called missing.
- A file can give no order for some fills. These are linked to no order and counted. While one of them may be the fill in question, nothing is called missing or in conflict.
- Fills that a system order of the venue caused are shown apart and stay out of fill rate, slippage and timing. An unknown type of system order is a question.
- A file that the venue cut off proves no absence, and nobody can state that it is complete.
- Fills on the other side of their order are a conflict, even if the quantities add up.
- Ambiguous records are never linked automatically. Candidates are shown to the user.

## Metrics
| Metric | Needs |
|---|---|
| Quantity-weighted average price, fees per currency, duplicates | fills |
| Fill rate, quantity checks | orders with original quantity, and fills |
| Slippage against decision price | a recorded decision price, and a side that no file disputes |
| Execution timing | recorded send or decision time |
| Market benchmark cost | external market data (after 0.1) |
| One total for fees in several currencies | an explicit conversion source (after 0.1) |

Slippage is the value of the fills minus the value of the same quantity at the decision price, with the sign turned for sales, so positive is worse. Orders are weighted by their value at the decision price. An order counts if exactly one venue order or its fills are linked to it, the fills are proven complete, no system order is involved, and nothing disputes whether it was a buy or a sell. Another difference, such as the limit price, does not remove it. Orders with a decision price that do not count are listed with their number, reason and rows.

Timing is from the sent or decision time to the earliest fill, in milliseconds, with the number of orders and the smallest, median and largest value. The median is the middle value, and with an even number the point halfway between the two middle ones, exact. The own system and the venue have two clocks, so a value can be wrong by their difference and even be negative.

Anything else shows "not available" together with the missing input. It never shows zero.

## Reproducibility
The report contains file hashes, adapter and rule versions, settings, software version and all findings in a fixed order. Generation time and machine details stay outside the hashed part. Importing the same file twice changes nothing. A hash shows that a result was not changed. It does not show that the files are complete, genuine or right.

## Guarantees and how they are checked
What a user may rely on. Each line has tests marked with its number, and a second check that does not rely on those tests. `tests/test_guarantees.py` fails if a guarantee loses its tests, and it breaks the core on purpose, once per guarantee, to show that the tests notice.

| No. | Guarantee | Second check | Limit |
|---|---|---|---|
| GA-1 | "Missing" is said only if one other file is stated to be complete for that time, kind of record, account and instrument | Random records with planted differences; public records in R1 | What the user states is believed. Nothing in a file can show that it is wrong |
| GA-2 | Two records are linked only by an identifier, inside one venue, account and instrument. Doubt gives "ambiguous" | Random records with removed identifiers | Relies on the venue's identifiers being unique there |
| GA-3 | When own fills are compared with venue fills, every fill ends in exactly one finding or is named as a copy | Counted again at the end of every such run; if it fails, there is no result | Shows that nothing was lost, not that the outcome is right. With fills on one side only there is nothing to compare, and the result says so |
| GA-4 | The same files and settings give the same content hash, whatever the file order, file names, machine or environment. The saved files are identical too | Browser and command line compared in continuous integration | Only for the same software version |
| GA-5 | Quantities, prices, values and fees are exact decimals. Only averages and ratios are rounded, to 16 digits | Recomputed with fractions in the tests; by a program that Codex wrote from the rules alone, see G1 | The tests' second calculation has the same author as the core |
| GA-6 | Every finding names the file hash, the row and the rule, and shows the original record | The saved result is compared with the source file | |
| GA-7 | A crafted file is stopped or shown as plain text. It runs nothing and changes no other result | Random damage to valid files; hostile text in a real browser | Tested attacks only |
| GA-8 | Records never leave the device | Network recording, offline run and a deliberate leak, see R4 | Not browser extensions or the operating system |
| GA-9 | An unknown field, status, unit or instrument name stops the import with a question | Random damage | A known name whose meaning the venue changed is not noticed |
| GA-10 | A venue's own lists checked against each other are never presented as an independent reconciliation | Label is part of the hashed result | |
| GA-11 | A fee that could not be compared is counted as not checked, with the reason, never as an agreement | Second calculation in `tests/recompute` | Kraken's file does not name the currency, so its fees are never checked |

What has to be trusted: the browser or Python itself, its decimal, CSV and JSON modules, Pyodide as built by its project, and the venue's export. The calculation part has no other dependency, which keeps this list short.

Formal proof is not used. The core only reads files and holds no money, its rules are small, and the larger risk is a wrong assumption about a venue's data, which a proof would take over unchanged. Reconsider if the tool ever acts on its findings.

## Architecture
- **Core:** Python standard library only. No database, no server.
- **Browser app:** React and TypeScript. The core runs in a web worker through Pyodide. All files, Pyodide included, are served from the app's own origin.
- **Command line and Python package:** the same core.
- **Adapters:** one module per source with a data contract: expected columns or fields, units, time zone, row limits, status meanings, link to the public documentation and date checked.
- **Why:** no installation for non-programmers, records stay local, one implementation of the calculations. The cost is a first download of about 14 MB. Polars or Rust come later only if a measured limit requires them.

## Privacy
Imported records are processed on the device only. The app sends no request that contains, or is caused by, user data. The app has no analytics, remote fonts, content networks or error reporting. The host of a published copy can add technical reports about failed connections, see [R4](evidence/R4-privacy.md). Nothing is stored after the tab closes unless the user chooses to save. This is enforced by a browser security policy and by tests, not only promised.

The names of files can hold a person or an account. They are not shown, not saved and not passed to the calculation: the app calls the files "Input 1", "Input 2" in the order they were chosen, and "File 1", "File 2" in a result. A saved report or result holds prices, sizes, times, identifiers, settings and original rows. The app and the command line say so before anything is saved.

If a file has columns that identify a person, an account or a client's order, their values reach no report, saved result, page or message. Before anything is compared, accounts and orders get neutral names such as "account A" and "order 12" in all files of that analysis. A message about such a file names the row and the column, not the value.

## Adding files to an earlier analysis
A saved result holds the settings and the hash of every file, not the files. To go on, the user gives the saved result, the same files and the new ones. A missing file is described by its format, its number of records, its first and last day and its hash. The result is the one that all files at once give, in any order. What is new or changed against the earlier result is shown beside it and is not part of it.

## Untrusted input
Every imported file may be crafted to cause harm.
- Limits on file size, row count, field length and nesting, with a clear message when one is reached
- Content is never executed or interpreted, and never opens another file or address
- Text from a file is escaped in the app and in the HTML report; exported tables neutralize spreadsheet formulas
- A broken file stops its own import and changes no other result

## Origin of the code
- Built from public specifications and independently developed code, with sources recorded in `docs/PROVENANCE.md`. No dependency on private code.
- Private tools can use the documented Python API, command line or JSON format, like everyone else.

## Independence and community
- Its own repository, identity, documentation, roadmap and releases.
- Import, reconciliation, metrics, interface, report and API stay open and usable without any paid service.
- New venues are the easiest contribution: adapter template, synthetic sample, automatic conformance test.
- From the first public release it welcomes issues, feature requests, pull requests, adapters, documentation, and independent tests and reproductions. See `CONTRIBUTING.md`.
- Every outside contribution is reviewed as untrusted, by the rules in `docs/REVIEW.md`. Contributors get no write access and nothing merges automatically.
- Changes are listed in `CHANGELOG.md`. The dependency licenses are listed in `docs/PROVENANCE.md`.
- Cooperation with venues is welcome after a working adapter exists. A sponsor never influences a rule, finding or ordering, every support is disclosed, and volume-based broker programs are avoided.

## Agents
The JSON result format and Python API come first. A thin MCP server follows after 0.1, so that an agent can read verified findings and their evidence. The agent never calculates them.
