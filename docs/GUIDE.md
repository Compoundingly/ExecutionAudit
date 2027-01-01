# Guide for new users

You need no account here, no exchange key and no programming. Your files are read on your own device and are sent nowhere. This is a preview, tested mostly on invented records. Do not use it for tax or accounting.

**Before your own files:** press "Try it with invented data" and open one finding of each kind.

## 1. Download a file from your exchange
| Exchange | Where | Choose |
|---|---|---|
| Kraken | your profile, "Documents" (on Kraken Pro "Statements"), new export | type Trades, format CSV. It can take from minutes up to a week until the file is ready |
| Backpack | your profile, "Settings", "Statements" | export type Trades, then "Download CSV" |
| Hyperliquid | no website download is supported here | only fills and orders in the JSON form of the public API |

The menus were taken from the exchanges' help pages in December 2026 and may have moved. One real Backpack CSV was opened successfully so far, and no real Kraken CSV yet. If yours stops with a question, please report the question, see below. Do not change the file, and do not open and save it in a spreadsheet program: this can change numbers and times. If you get a ZIP file, unpack it first.

## 2. Add your own order log, if you have one
A list your bot or program wrote itself, as CSV. If its columns are unknown, the app asks what each one means. Without an own log you see prices, fees and duplicates, but nothing is compared with a second source.

## 3. Load the files together and answer the questions
The app asks instead of guessing. It does not show file names, because they can hold your name or account: it calls the files "Input 1", "Input 2" in the order you chose them. If you do not know an answer, do not guess. You can [report](#report-a-problem-without-sending-records) which question it was.

## 4. Read the result
| Outcome | Meaning | What to do |
|---|---|---|
| Match | Both files have the record, and they agree | nothing, unless it says "Fee not checked": then the fee was not compared, and the reason is given |
| Conflict | Both have it, but for example the price differs | open it and compare the two original rows |
| Missing | You stated that the other file is complete for that time and market, and it does not have it | check that your statement is right, then look into it |
| Ambiguous | It may belong to more than one record, or has no identifier | nothing is proven. Look at the possible partners |
| Not covered | The other file cannot show whether it should have it | not an error. If you know that the file is complete, state for which period and markets under "What each file can prove" |

"Missing" appears only after you state that a file is complete, for a period and for all markets or some. Do this only if you are sure: the app cannot see whether an export was filtered.

## 5. Save it
"Save report" gives a page for reading, "Save full result as JSON" a file to continue with later. Both contain prices, sizes, times, identifiers and original rows of your trades. Keep them to yourself.

## Report a problem without sending records
Open a [bug report](https://github.com/Compoundingly/ExecutionAudit/issues/new/choose). It is public. Write:
- the version at the bottom of the page, your browser and device
- what you did, what you expected and what happened
- the text of the question or message, after replacing every number, identifier and name that comes from your file

Never send: the file, a screenshot of a result, a saved report, identifiers, prices or amounts from your account. If it can only be explained with rows, invent two or three that show the same thing. Report security problems [privately](../SECURITY.md).
