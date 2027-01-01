# Roadmap

No dates are promised. What works today is in the [readme](../README.md).

An independent product review of 0.1.0rc2 set this order. The numbers are criteria for a decision, not deadlines. Open points and their state: [what version 0.1 does not prove](evidence/NOT-VERIFIED.md).

## 1. Correct first: no false accusation, no known disclosure
Done in 0.1.0rc3.
- a file proves absence only for a period and a scope that the user states
- no slippage for an order whose side is disputed
- a fee that could not be compared is shown as not checked
- the usual definition of the median
- no file names on the page or in saved files, and a notice before saving
- a new independent program agrees with the changed rules, see [G1](evidence/G1-recomputation.md)

Real files are for people to try only after this step.

## 2. Try it with real records and real people
Nothing in this step is done yet. The web preview it needs is online since 2026-12-31. The first round uses invented records only. After that, everyone keeps their files on their own device. A defect is reported with invented rows that show the same thing.
- the whole workflow on a real iPhone and a real Android phone
- a real Backpack export against an own log that was recorded independently, and a current real Kraken export
- five people who trade: at least four finish the first check without help and can say why "not covered" is not "missing"
- the whole workflow with a keyboard and with a screen reader
- the time it takes, compared with a spreadsheet. Proposed line: the median person saves 30 percent. The [comparison with a language model](evidence/G3-language-model.md) is recorded whatever it shows
- at least three of five people who have a new export come back and use it again

If a line is missed, the cause is corrected or the scope is reconsidered. No function is added to make up for it.

## 3. Make it easy to reach
- a page that shows an example with invented records, how to prepare an own log, and the limits before a result from one file only
- the published copy is compared with the tested build, records leave no trace on it, and it works offline once loaded. Reported as passed for a controlled, unlisted preview of 0.1.0rc3, except offline, see [R4](evidence/R4-privacy.md#on-a-published-preview). To be repeated at the final address
- a host that adds no error reports of its own, or a sentence about them on the page
- the final name, and the release itself, are decisions of the project's owner

## 4. Grow only with repeat use
More venues, records from a blockchain, market benchmark, conversion of fees, much larger files and an MCP server wait until people come back to use what exists. The next sources would follow [this list](evidence/NEXT-INTEGRATIONS.md).

Not planned: trading, access to accounts or keys, custody, uploading of private records, usage statistics.

## Known risks
| Risk | Response |
|---|---|
| Venues change their export formats | Unknown columns stop the import; every adapter carries the date it was checked |
| False alarms destroy trust | "Not covered" is separate from "missing"; every rule has a false-alarm test |
| A harmful contribution or dependency | [Review rules](REVIEW.md) and automatic checks |
