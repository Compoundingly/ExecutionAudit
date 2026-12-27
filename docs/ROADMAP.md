# Roadmap

No dates are promised. What works today is in the [readme](../README.md).

## Around release 0.1
Open points and their state: [what version 0.1 does not prove](evidence/NOT-VERIFIED.md).
- a comparison of Backpack's website export with an own log, both real
- no new functions: in a [comparison with a general language model](evidence/G3-language-model.md) on invented files, this tool was not clearly better at finding errors. The test with users has to show whether the same answer every time, and files that stay on the device, are enough
- a test with real users, and with a current real Kraken export

## After that
- the next sources, in the order of [this list](evidence/NEXT-INTEGRATIONS.md), larger files, market benchmark for execution cost
- a thin MCP server, so that an agent can read verified findings and their evidence

## Known risks
| Risk | Response |
|---|---|
| Venues change their export formats | Unknown columns stop the import; every adapter carries the date it was checked |
| False alarms destroy trust | "Not covered" is separate from "missing"; every rule has a false-alarm test |
| A harmful contribution or dependency | [Review rules](REVIEW.md) and automatic checks |
