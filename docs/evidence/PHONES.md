# The whole workflow on phone profiles

Status 2026-12-26: works on both profiles tested. One real phone, an iPhone 15 with Safari, was used by the owner on 2027-01-01.

Tests: `web/tests/phone.spec.ts` and every test in `web/tests/workflow.spec.ts`, on the production build in continuous integration.

| Profile | Engine | Screen |
|---|---|---|
| iPhone 15 | WebKit | 393 px wide, touch |
| Pixel 7 | Chromium | 412 px wide, touch |

`phone.spec.ts` starts with a tap on the invented data, answers the question, opens each kind of finding with its original row, states a period and saves the report. At every step it measures the page:
- nothing is wider than the screen, and no box hides a part that is cut off
- every control is at least 44 px high
- no value is squeezed into a column narrower than 60 px

## What was wrong
Seen on screenshots at 375 and 412 px, then corrected. On the old layout the test fails.
- The metrics tables broke words and numbers letter by letter. On a small screen each row is now a list with its own labels.
- Half of the summary table was cut off, with no sign that it scrolls. It is now a list too.
- Buttons, links and date fields were 30 to 39 px high.

## One real iPhone
2027-01-01, iPhone 15, Safari, the published preview of 0.1.0rc3, invented data only. Carried out and told by the project's owner, who knows the product.

- The invented example was opened, its question answered, and the full result saved as JSON. The saved file is byte for byte the one that the command line calculates from the same files, and its hash verifies.
- The saved result was chosen again with the phone's file picker. The app asked for the original files, as it should. A screenshot of this step was looked at: the whole question is readable, nothing is cut off, and no file name is shown.
- No cut off or unreadable place was noticed in the other steps.
- Not recorded: the versions of iOS and Safari, the loading time, and whether the saved report (HTML) was opened.

This is one phone and one person. It says nothing about whether others understand the app.

## Not tested
A real Android phone, choosing CSV files on a phone, a phone's memory limit with large files, the first load of about 14 MB over a mobile network, screen readers, and landscape. A profile is a desktop engine with the size, touch input and identification of a phone.
