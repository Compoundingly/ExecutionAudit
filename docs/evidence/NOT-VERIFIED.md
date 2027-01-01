# What version 0.1 does not prove

Status 2027-01-01, version 0.1.0rc4. This page collects what is open, so that nothing has to be read between the lines. Something leaves this list only with a linked result.

## Never tried with real data
| Requirement | What exists instead |
|---|---|
| Import of a real Kraken trades export | Columns from the help page, layout seen in a public test file, invented records |
| An own log compared with a venue's file, both real | Invented records only. The public Hyperliquid records are the venue's own two lists against each other, which is not an independent reconciliation |

## Tried with one real file only
Backpack's trades export (CSV): one real file, imported by its owner on the owner's computer on 2026-12-28, without network and without permission to write. Before that it stopped twice with a question about the system order type, and version 0.1.0rc2 reads both forms. It has not been repeated with a later version. The import worked, gave the same result twice, and showed no private identifier in the report, the saved result or any row. This does not show
- that the calculated numbers are right for that file. They were not compared with the venue or another tool
- that a file of another account, another period or a file that was cut off can be read
- anything about the browser app or a phone, because the command line was used

## Rests on what the user states
- whether a file is complete, for which period and for which markets. The app cannot see that an export was filtered. A wrong statement gives a wrong "missing"
- fees: Kraken's file names no currency, so none of its fees is compared. With an own log without fees nothing is compared either. The result counts these as not checked
- times: the own system and the venue have two clocks. A time from sending to fill can be wrong by their difference

A matching hash shows only that a saved result was not changed, not that its files are genuine or complete.

## Backpack's website export: not documented by the venue
The app asks, says "unknown" or names its basis at these points.
- what the columns mean. They are read like the fields of the same name in the venue's API
- the system order type. A real file holds `USER`, and writes the types of the venue's API in capitals with underscores, such as `FUTURE_EXPIRY` for `FutureExpiry`. The venue explains `USER` for its [order stream](https://docs.backpack.exchange/) and the types for its API, neither for this file. The app reads them in that sense and says so in the report. An empty field is shown as unknown, any other word stops the import
- why an order identifier can be empty, and what a negative fee means
- the text and form of the warning row of a file that was cut off. The recognition is tested on invented rows. A last row that is neither a fill nor a recognized warning stops the import with a question. If the venue cut a file without any warning row, the app could not notice

## Not tried by people or on their devices
- **pending:** a real Android phone, Safari on a Mac, an ordinary laptop. Tested are the three browser engines and two phone profiles in continuous integration, and [one real iPhone](PHONES.md#one-real-iphone) with the invented example
- a screen reader. An automatic test goes from the first page to an open finding with the keyboard only, and checks that the focus is on the next step after every answer. This does not show what a screen reader says
- whether people without programming knowledge understand the result. Nobody outside the project has reported on it yet, and no test with invited people is planned
- whether anyone uses it more than once

## Not independently checked
- An independent audit read version 0.1.0.dev3 and found three blocking errors and several smaller ones. All were corrected before publication. A targeted review confirmed the three; the corrections of the smaller ones are checked by the project's own tests only. The code added since then has not been audited by anyone outside its own development: the Backpack readers, the neutral names for accounts and orders, the mapping of columns, adding files to an earlier result, the changes of 0.1.0rc3 apart from their rules, which were [recomputed](G1-recomputation.md), and the first page and keyboard focus of 0.1.0rc4
- The independent recomputation leaves out what [its page](G1-recomputation.md) lists, among it fills that name no order and fills of a system order
- The advantage over a general language model in finding errors: [compared, not clear](G3-language-model.md)

## Not tried in operation
- a rehearsal of the [review rules](../REVIEW.md) with a suspicious test contribution in a disposable environment. It was planned, and no result is recorded
- the published copy beyond the [reported live check](R4-privacy.md#on-a-published-preview) of a controlled preview of 0.1.0rc3: working offline there, Firefox, WebKit and the iPhone profile, and a repetition by the product side. The final address needs its own check
- a pull request from another account. The settings that should hold it back were read back, and the first genuine outside contribution is the test: before anything is approved, its workflow runs must be waiting and it must not be mergeable by its author
- speed in the browser since version 0.1.0.dev4, and at any time with a Backpack website export, a mapped log or an earlier result. Natively, an invented Backpack export of 200,000 fills took 6.5 seconds

## Not decided
- the final name, and the search in the official trademark registers that belongs to it. ExecutionAudit is a temporary name until then
