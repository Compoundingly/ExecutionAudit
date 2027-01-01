# R4: do records stay on the device?

Status 2026-12-29, 0.1.0rc3: yes, in every case tested. Tests: `web/tests/privacy.spec.ts`, run on the production build in continuous integration, in Chromium 153, Firefox 155 and WebKit 26.6 (the engine of Safari, not Safari itself).

| Check | How | Result |
|---|---|---|
| 1. Own origin only | Every file, the Python runtime included, comes from the app's origin. The security policy allows no other destination, in the page and as a server header | Fetch, beacon, socket, image, frame and script to another address are all refused |
| 2. Network recording | All requests of the page and its workers are recorded while a file with marker values goes through the whole workflow, saving included | No request after the import. No marker in any request or address |
| 3. Offline | After loading, the server is stopped and the network switched off, then the whole workflow runs. In WebKit only the server is stopped, because the test tool's offline switch there also blocks reading the chosen files | Works |
| 4. Storage | After closing the tab: local and session storage, cookies, databases, caches, service workers and private files | Empty |
| 5. Names of files and protected columns | Markers in the names of an export, an own log and an unreadable file, and in the protected columns. The page's text, all its attributes and what a screen reader is told are searched before the first answer, after a stop, while a file is removed, with an open finding and while an earlier result is continued, and so are both saved files | No marker anywhere. Until 0.1.0rc2 the list of chosen files showed the names |
| 6. Notice before saving | The notice stands before both buttons and is read out with each of them | Yes |
| 7. Negative control | A separate test build sends the file name to its own server | The recording catches it |

## On a published preview
Status 2026-12-31: a controlled preview of 0.1.0rc3 (commit `1930344`) is online at an unlisted address. The website side ran the live check of this repository there and reported 24 of 24 tests passed. This is their report. It was not repeated by the product side, which cannot reach the address from its test environment.

- The number fits: the suite has 26 tests for Chromium and the Android profile, and two of them run only on a local build.
- Included: every served file equals the built one, the security headers, checks 1, 2, 4, 5 and 6 above, and the whole workflow with invented data.
- Not included: working offline (check 3) and the negative control (check 7), which need a local server. Firefox, WebKit and the iPhone profile. The Chromium used was older than the one this repository pins.

## Not covered
- Browser extensions, the operating system, other programs, and copies of files the user saves.
- The browser's own services, for example spelling or synchronisation.
- The policy allows requests to the app's own origin, because the runtime loads from there. That the app sends nothing there after loading is shown by check 2, not enforced by the policy.
- What the host of a published copy adds. Some hosts, Cloudflare among them, send the headers `NEL` and `Report-To`. With these a browser that supports them can tell the host about a failed connection to the page: its address, the kind of error, and as with every request the visitor's network address. The app cannot switch this off, its security policy does not apply to it, and the recording in check 2 does not see it. Such a report holds no record, because the app never puts one into a request or an address.
- A changed copy of the app on someone else's server.
- Memory: the test does not check whether the browser or the system writes memory to disk.
