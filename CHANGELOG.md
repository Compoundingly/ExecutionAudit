# Changelog

Until version 1.0, a result can change between versions. A line that begins with **Result** says when this happens.

## 0.1.0, not released yet
Release candidate: 0.1.0rc3. Public previews since 2026-12-26: 0.1.0.dev4, dev5, dev6, 0.1.0rc1 and 0.1.0rc2.

### Reads
- Kraken trades export (CSV), Hyperliquid fills and order history (JSON), Backpack trades export (CSV), Backpack fills and order history (JSON)
- own order log, in the documented form or with any columns after naming them once; the names can be saved and used again

### Does
- compares fills and orders by written rules, with five outcomes: match, conflict, missing, ambiguous, not covered
- shows the original row, the file hash and the rule for every finding
- calculates average prices, fees per currency, duplicates, fill rate, slippage and timing where the data allows it
- saves a report (HTML) and a full result (JSON), with a hash that is the same for the same files, settings and version
- continues an earlier result with more files and lists what is new or changed
- works in the browser without sending records, on the command line, and through a [Python API](docs/PYTHON-API.md)

### Changed with 0.1.0rc3
- **Result:** Hyperliquid fills are no longer taken to be complete between their first and last row. A filtered file gave a false "missing". Reader version 2
- **Result:** a stated period proves absence only together with its scope: kinds of record, accounts, and instruments or "not filtered". An older saved result with a period alone gives "not covered" until the scope is stated
- **Result:** slippage leaves out orders whose side the files dispute, and lists every order it leaves out with the reason. Before, a disputed order had a cost with a guessed sign
- **Result:** the fee of linked fills has its own verdict: equal, different, or not checked with a reason. Before, a fee that could not be compared looked like an agreement
- **Result:** the median time is the point halfway between the two middle values if their number is even. Before, it was the lower one
- file names are not shown, saved or named in messages, for any file. Saved results of older versions still hold them
- before saving, the app and the command line say that the files hold private records
- continuing a result of an older version says why a conclusion can change

### Changed before that
- **Result:** a log with fewer decimals than the venue no longer gives a false conflict when several fills are added up
- **Result:** fills that a venue's system order caused, such as a liquidation, are shown apart and stay out of fill rate, slippage and timing
- **Result:** Backpack: a negative fee keeps its sign and is no longer called a rebate, because the venue does not document the sign
- Backpack trades export: two forms found in a real file are read: `USER` as an ordinary fill, and the venue's six system order types in capitals with underscores. The report names the basis
- a file that the venue cut off is marked as incomplete and proves no absence
- user, subaccount and client identifiers, and the name of such a file, reach no report, result or message
- phone layout: readable tables and larger controls

### Not proven
One real Backpack website export was imported by its owner. No real Kraken export, no comparison of an own log with a venue's file, both real, and no real phone was tried. The full list: [what version 0.1 does not prove](docs/evidence/NOT-VERIFIED.md).
