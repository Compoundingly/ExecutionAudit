# ExecutionAudit

Checks your own trading records against the exchange's records, and shows the original row behind every finding.

You load an exchange export and your own order log in the browser. The app reports which records agree, conflict, are missing, are ambiguous, or are not covered by the files. You can save the result as a report with a hash. The same files and settings give the same hash again. Your files stay on your device.

**Status: release candidate 0.1.0rc3, not released.** ExecutionAudit is a temporary name. It works from file to report, but it has been tested mostly on invented records, and formats can still change. Do not base tax or accounting decisions on it.

## What it reads
| Source | Files | Tested on |
|---|---|---|
| Hyperliquid | fills and order history, JSON | invented records, and public records of 106 accounts (108,895 orders, 187,230 fills), the venue's own two lists against each other |
| Kraken | trades export, CSV | invented records only |
| Backpack | the website's trades export, CSV; fills and order history as JSON, in the form of the venue's API | CSV: one real file, imported by its owner on the owner's computer. This shows that it can be read, not that its numbers were checked against another source. The venue does not document the columns. JSON: invented records only |
| Your own log | [documented CSV](docs/OWN-LOG.md), or any CSV whose columns you name in the app | invented records only |

File names are not shown and not saved. In Backpack's CSV, the columns with user, subaccount and client identifiers never reach a report or saved result; accounts and orders get neutral names. To see only whether a file imports, without any record in the answer: `PYTHONPATH=src python3 -m execution_audit --check FILE`.

It calculates average prices, fees per currency and duplicates from fills, and fill rate, slippage and timing where your log has the data. What is missing is shown as "not available", never as zero.

It says "missing" only if you state that the other file is complete, for which period, and that it was not filtered or which markets it holds. A fee that cannot be compared, such as every fee in Kraken's file, which names no currency, is counted as not checked.

To go on later, save the full result as JSON and load it together with its files and the new ones: the app keeps your answers and lists what is new or changed.

It never asks for exchange keys, places orders, gives trading signals or sends your data anywhere.

## Try it
In the browser, with Node 22.12 or newer. "Try it with invented data" needs no file of yours.

```sh
git clone https://github.com/Compoundingly/ExecutionAudit.git
cd ExecutionAudit/web
npm ci --ignore-scripts
npm run build
npm run preview    # then open http://localhost:4173
```

On the command line, in the repository's main folder, with Python 3.13 or newer and nothing to install:

```sh
PYTHONPATH=src python3 -m execution_audit examples/synthetic-kraken-trades.csv examples/synthetic-own-log.csv --instrument SYN/USD SYNUSD --html report.html --json result.json
```

Both saved files hold prices, sizes, times, identifiers and original rows of your records. Keep them private.

To state that a file is complete: `--complete FILE FROM TO --scope FILE fills in-file all`. Exit codes: 0 nothing wrong found, 1 conflicts or missing records, 2 stopped, 3 a question needs an answer. From your own program: [Python API](docs/PYTHON-API.md).

New here? [One-page guide](docs/GUIDE.md): which file to download where, and what the five outcomes mean.

## Why trust a finding
- The calculation core uses only the Python standard library, exact decimals and no AI.
- Eleven written [guarantees](docs/SPEC.md#guarantees-and-how-they-are-checked) are tied to tests. For each one, the code is broken once on purpose to show that a test notices.
- Two programs, written by another AI model from the rules alone, [gave the same results on 280 invented cases](docs/evidence/G1-recomputation.md). They do not cover every rule, and the rules changed with 0.1.0rc3 still wait for a new one.
- It has been [compared with a general language model](docs/evidence/G3-language-model.md) on three invented cases. The advantage was not clear: the model, writing its own programs, pointed at every planted error too. Here the answer was the same every time; the model's changed in two cases.
- Automated tests record the browser's requests, and run the app offline, to show that [records stay on the device](docs/evidence/R4-privacy.md).

What was tested is in [docs/evidence](docs/evidence). What this version does not prove is on [one page](docs/evidence/NOT-VERIFIED.md).

## Take part
Bug reports, venue adapters and independent checks are welcome: [contributing](CONTRIBUTING.md), [security](SECURITY.md), [specification](docs/SPEC.md), [roadmap](docs/ROADMAP.md). Never attach real trading records.

## License
Copyright 2026 Compoundingly. [Apache License 2.0](LICENSE). Sources and dependencies are listed in [docs/PROVENANCE.md](docs/PROVENANCE.md).

Not affiliated with, endorsed by or sponsored by any exchange or protocol. No investment advice.
