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


## 2. Try it with real records
Done so far: the invented example on [one real iPhone](evidence/PHONES.md#one-real-iphone). The app was also operated from the first page to a finding [with the keyboard only](evidence/NOT-VERIFIED.md#not-tried-by-people-or-on-their-devices), by an automatic test. The rest of this step is open. Everyone keeps their files on their own device. A defect is reported with invented rows that show the same thing.
- the whole workflow on a real Android phone, and with own files on an iPhone
- a real Backpack export against an own log that was recorded independently, and a current real Kraken export
- the whole workflow with a screen reader

Nobody is invited to test. Whoever finds the project can use it, and what they report voluntarily is the evidence. The app collects no usage data, so what is not reported stays unknown and is not claimed.

## 3. Make it easy to reach
- done in 0.1.0rc4: the first page explains the files, an own log with an example to save, the five outcomes and the limits
- the published copy is compared with the tested build, records leave no trace on it, and it works offline once loaded. Reported as passed for a controlled, unlisted preview of 0.1.0rc3, except offline, see [R4](evidence/R4-privacy.md#on-a-published-preview). To be repeated at the final address
- a host that adds no error reports of its own, or a sentence about them on the page
- the final name, and the release itself, are decisions of the project's owner

## 4. Grow only with repeat use
More venues, records from a blockchain, market benchmark, conversion of fees, much larger files and an MCP server wait until people use what exists and say so. The next sources would follow [this list](evidence/NEXT-INTEGRATIONS.md).

Not planned: trading, access to accounts or keys, custody, uploading of private records, usage statistics.

## Known risks
| Risk | Response |
|---|---|
| Venues change their export formats | Unknown columns stop the import; every adapter carries the date it was checked |
| False alarms destroy trust | "Not covered" is separate from "missing"; every rule has a false-alarm test |
| A harmful contribution or dependency | [Review rules](REVIEW.md) and automatic checks |
