# Provenance

Where everything in this repository comes from. Add a line in the same pull request that brings something in.

| Item | Source | Terms |
|---|---|---|
| Specification, code, tests, evidence scripts | Written for this project by Compoundingly with Claude, from public documentation | Apache-2.0 |
| Reduce-only behaviour in R1 | own measurement on public records | Apache-2.0 |
| `LICENSE` | Apache Software Foundation text | as published |
| Hyperliquid record fields, statuses and limits | public API documentation of the venue, pages "Info endpoint" and "Subscriptions", read 2026-12-26 | facts only, no text copied |
| Kraken export columns | Kraken support page "Trades History FAQ"; layout seen in a public test file, not copied. Not yet checked against a current export | facts only |
| Where to download the exports, in `docs/GUIDE.md` | Backpack help page "Export Statements", read 2026-12-27; Kraken help pages "Export Your Account History" and "Download Documents on Kraken Pro", 2026-12-27, only as shown by a search engine, not opened | facts only |
| Files in `examples/` and all test data, `tests/recompute/synthetic-inputs*.json` included | invented for this project | Apache-2.0 |
| Backpack record fields, statuses and times | public API documentation of the venue, "Get fill history" and "Get order history", read 2026-12-26; one status from its client library `bpx-api-types` 0.23.0 (Apache-2.0) | facts only, no text or code copied. Not yet compared with a real file |
| Backpack website export, "Trades" CSV | header line and general form (UTC, plain decimals, `true` and `false`, empty identifiers) read by the owner from one real export, no record passed on; help page "Export Statements" of the venue, read 2026-12-27: fills only, UTC, a row limit with a warning row at the end, the subaccount in the file name | facts only. The venue documents no columns. One real file was imported by its owner on 2026-12-28, on the owner's computer; only the printed answer of the check was passed on |
| Meaning of the client identifier, the system order type and the order identifier of a Backpack fill | public API documentation of the venue, "Get fill history", read 2026-12-27: `clientId` is the client id of the order; `systemOrderType` is the type of system order that triggered the fill, one of six, or null; `orderId` is always given. The fee is described only as the fee charged on the fill, so no meaning is given to a negative one | facts only |
| `USER` and the spelling of the system order types in the Backpack website export | seen in one real export and reported by its owner; the meaning of `USER` from the public API documentation of the venue, origin `O` of the order update stream, read 2026-12-28. The venue explains neither for the export | facts only |
| Binance, Bybit and Interactive Brokers columns | public third-party parsers and examples, BittyTax (AGPL-3.0) among them, no code copied | facts only |
| `tests/recompute/independent.py`, `independent_backpack.py`, `independent_rc3.py` | written by OpenAI Codex for this project, from the rules in `tests/recompute/`, `docs/OWN-LOG.md` and invented cases | Apache-2.0 |

Build dependency: `actions/checkout` by GitHub, MIT, pinned to a commit. Community files and `tools/` were written for this project.

Runtime dependencies of the browser app, unchanged from the npm registry and pinned with hashes in `web/package-lock.json`. The core and the command line have none.

| Package | Version | License | Why |
|---|---|---|---|
| pyodide, with CPython and its standard library | 314.0.8 | MPL-2.0; Python PSF-2.0 | runs the core in the browser |
| react, react-dom, scheduler | 19.3.1, 19.3.1, 0.28.0 | MIT | interface |

Pyodide's npm package also lists `ws` and `@types/emscripten` (both MIT); the app does not ship them.

Build and test only: TypeScript 7.1.2 (Apache-2.0), Vite 8.4.6 (MIT), Playwright 1.66.1 (Apache-2.0), React type definitions (MIT). Their transitive packages carry MIT, ISC, BSD-3-Clause, Apache-2.0 or MPL-2.0 according to the lock file. Install scripts are switched off.

General verification ideas in `docs/SPEC.md` (state guarantees and assumptions openly, tie them to checks, keep the trusted part small) were considered after reading the public readme pages of `aeyakovenko/percolator` and `aeyakovenko/percolator-lean`, both Apache-2.0. No text, code, terms or structure were taken.

No file here comes from a private repository.
