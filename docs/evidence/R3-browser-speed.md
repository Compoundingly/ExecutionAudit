# R3: speed in a real browser

Status 2026-12-26: done. The target is met for 200,000 fills in one file. The architecture stays.

Script: `web/bench/speed.mjs`. It opens the built app in a fresh browser, hands it synthetic files and waits for the findings on the page. So the time covers reading, import, reconciliation, metrics and display. Each line is five runs, median / worst. "Longest pause" is the longest time in which the page could not react. Memory is the highest size of the Python runtime's memory, not of the whole tab.

## Two engines, GitHub-hosted runners with 2 cores and 8 GB
| Browser | Venue fills | Load, s | File to findings, s | Longest pause, ms | Memory, MB |
|---|---|---|---|---|---|
| Chromium 153 | 10,000 | 3.5 / 4.9 | 0.4 / 0.5 | 21 | 38 |
| Chromium 153 | 50,000 | 3.3 / 3.7 | 1.2 / 1.3 | 21 | 101 |
| Chromium 153 | 200,000 | 3.4 / 3.5 | 4.7 / 4.8 | 20 | 325 |
| Chromium 153 | 10,000 and an own log of the same length | 3.4 / 3.6 | 0.7 / 0.7 | 44 | 54 |
| Chromium 153 | 50,000 and an own log of the same length | 3.4 / 3.5 | 3.0 / 3.0 | 39 | 196 |
| Chromium 153 | 200,000 and an own log of the same length | 3.3 / 3.4 | 12.1 / 12.1 | 38 | 671 |
| Firefox 155 | 10,000 | 2.6 / 2.8 | 0.3 / 0.4 | 35 | 38 |
| Firefox 155 | 50,000 | 2.7 / 3.0 | 1.4 / 1.4 | 33 | 101 |
| Firefox 155 | 200,000 | 2.7 / 3.4 | 5.3 / 5.3 | 36 | 325 |
| Firefox 155 | 10,000 and an own log of the same length | 2.6 / 3.0 | 0.7 / 0.7 | 52 | 54 |
| Firefox 155 | 50,000 and an own log of the same length | 2.6 / 2.9 | 3.3 / 3.4 | 32 | 196 |
| Firefox 155 | 200,000 and an own log of the same length | 2.6 / 2.6 | 13.2 / 13.7 | 42 | 672 |

Processors: Intel Xeon Platinum 8573C for Chromium, AMD EPYC 9V74 for Firefox. The two engines ran on different processors, so the table does not rank them.

## Reading it
- 200,000 fills from file to findings: worst case 4.8 s and 5.3 s, below the 10 s target.
- With an own log of the same length, 398,000 records in total (every hundredth fill is left out of the log): worst case 12.1 s and 13.7 s. That is above 10 s and well below the 30 s at which the architecture would have been reconsidered.
- The page kept responding in every run. The longest pause was 52 ms.

## Not measured
An ordinary laptop, Safari, phones, a slow connection for the first load of about 14 MB, and files where most records differ.
