# Roadmap

No dates are promised. What works today is in the [readme](../README.md).

## Before release 0.1
- Backpack's website export, once its columns are known
- a screen to map the columns of any order log
- adding files to an earlier analysis
- documented Python API and changelog
- a comparison with a general language model on the same files with planted errors: correct findings, false alarms, same answer when repeated. If this tool is not clearly better, its scope is reconsidered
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
