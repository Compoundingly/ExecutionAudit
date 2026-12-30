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

## Not covered
- Browser extensions, the operating system, other programs, and copies of files the user saves.
- The browser's own services, for example spelling or synchronisation.
- The policy allows requests to the app's own origin, because the runtime loads from there. That the app sends nothing there after loading is shown by check 2, not enforced by the policy.
- A changed copy of the app on someone else's server.
- Memory: the test does not check whether the browser or the system writes memory to disk.
