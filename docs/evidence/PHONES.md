# The whole workflow on phone profiles

Status 2026-12-26: works on both profiles tested. No real phone has been used yet: this is pending, also after the web preview went online on 2026-12-31.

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

## Not tested
A real iPhone or Android phone, the phone's own file picker and download dialog, a phone's memory limit with large files, the first load of about 14 MB over a mobile network, screen readers, and landscape. A profile is a desktop engine with the size, touch input and identification of a phone.
