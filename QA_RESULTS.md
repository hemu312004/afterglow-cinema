# Verification report

Test environment: Python 3.12.16, Node.js 24.24.0, FFmpeg/FFprobe 7.1.6, Linux cloud workspace.

## Real backend integration — 8/8 passed
- Actual served app assets and auth-gated catalog/media.
- Salted PBKDF2 hash and wrong-password handling; random cookie with HttpOnly and SameSite.
- Actual SQL catalog (12), filters, query, all poster/media HEAD routes.
- Idempotent watchlist, distinct login sessions and independent profiles; stale-profile mutation rejected.
- Playback position/continue/completed state and recovery from an independently reopened SQLite store.
- Authenticated MP4 full content, explicit byte ranges, suffix range, invalid/multiple ranges and HEAD.
- Logout cascades session data; expired session denied; SQLite integrity check.
- Host and cross-origin denial, malformed JSON, request-size/schema validation, unknown media path denial.

## Actual frontend script / simulated DOM & media events — 1 test suite, 6 scenarios passed
- Login and catalog rendering; live search/filter empty states.
- Watchlist writes and My List view via actual local API.
- Title detail and real same-origin original clip URL.
- Simulated media events save progress and verify continuation/resume seek.
- Completion and profile separation; logout revokes session.
- Node syntax validation.

## Actual media verification — 12/12 clips passed
FFprobe confirmed each original clip: H.264, 640×360, 96 video frames at 12 fps, exactly 8 seconds, one video stream **and zero audio streams**. FFmpeg performed full decoding of all 12 clips without errors. All 12 corresponding posters and backdrop files exist. No stock recordings, copyrighted music or external media fetched.

## Limits
The initial local Chromium launcher lacked its binary. A later managed cloud-browser preview of the actual Python server passed a desktop smoke test, detailed below. Mobile viewport and formal accessibility/focus audits remain unverified. No hosted CI, public deployment or production security claims. The DOM contract harness is not a browser engine. All datasets and title names/description/artwork are fictional.


## Actual managed desktop browser smoke test — passed

A separate preview-only checkout ran the actual Python HTTP server and SQLite backend. The managed preview proxy uses loopback port 4173 while the app server uses port 3000; the isolated preview copy permitted precisely this loopback Host/Origin in addition to the backend port. The production/local release source was not altered to allow external hosting.

Observed through the actual browser:
- Cinematic homepage and full twelve-title collection rendered, including all original poster artwork.
- Prefilled fictional login succeeded; active profile Alex shown.
- Adding Mile 79 of Nowhere produced a saved confirmation and the title appeared in My List.
- Native video source was the bundled mile-79.mp4; readyState was 4, duration 8 seconds, currentTime advanced from ~0.22 to ~4.32 to exactly 8.00; ended=true and browser UI reported “Clip completed · saved”. The Completed studies shelf showed 100% watched.
- Replaying and closing mid-clip produced 43% watched in Continue Watching. Pressing Resume sought to ~3.68 seconds at readyState 4; actual progress persisted.
- Switching to fictional profile Riley yielded “No playback history,” while Alex's history had been present.
- Searching “lighthouse” through the actual UI yielded one match, Tides Beneath the Glass.
- Logout returned to the login screen and reported the isolated demo session ended.
- Desktop homepage and player screenshots were visually inspected. No persistent image file was created from the browser; the separate artwork contact sheet contains actual generated posters and is explicitly not a screenshot.

The temporary preview was stopped after QA. It was not publicly published.


# V2 isolation and verification

V2 is a separate streaming-interface revision; the original verified Afterglow release is unchanged. It uses the same original media and actual backend, new black/red unofficial Netflix Clone typographic identity, fixed shortcuts, full-bleed hero, 16:9 landscape rails and functional chevrons/hover, profile chooser/editor, silent skippable intro, real-title references (metadata only), and local genre recommendations.

Final automated verification: 12 test cases passed (10 real HTTP/SQLite, 1 frontend suite with 8 scenarios against actual HTTP, 1 media suite validating and decoding all 12 silent clips). New tests verify reference endpoint contains 12 dated factual entries marked playable=false with no clip routes and scoped preset fictional profile edits + actual genre-based recommendation isolation.

Managed browser V2 smoke test:
- Actual original silent intro appeared with Skip intro, then automatically closed into the three-profile chooser. Reduced-motion preferences skip via matching media query; that preference was code-reviewed but not separately emulated in browser.
- Red NETFLIX CLONE typographic text alongside visible Unofficial portfolio demo and fictional labels, with real Home/Collections/My List/search/profile controls, original full-bleed hero and landscape rails.
- Real rail geometry measured 1.78 width/height (16:9); first rail scrollLeft changed 0 to 730 after clicking right chevron and left arrow became enabled. Hover on an in-progress card visibly exposed the real action controls and opacity reached 1.
- Actual Collections > Sci-Fi showed exactly three matching fictional titles.
- Final home DOM showed six rails, 12 factual real title reference cards, and zero play controls on those references. AnyMart reference opened explicit “NOT PLAYABLE” detail and the official chart link.
- Actual edit changed Alex to preset alias Sky and avatar red; profile chooser and header reflected it. Adding Mile 79 to My List yielded a profile-specific recommendation rail based on actual saved/viewed genre (2 matching Thriller studies).
- Actual native player loaded original MP4 with readyState 4 and duration 8s. Closing mid-clip showed Continue Watching at 81%; Resume sought to approximately 6.67s in the real video element. Logout returned to clearly marked fictional demo login.
- Final homepage and actual player visually inspected in desktop managed browser. No public deployment performed. Preview stopped.
- The resting card now also has an always-visible red progress bar overlay, while hover still reveals explicit controls. This final markup adjustment is covered by the automated DOM suite; the existing live hover and progress path was browser-smoked prior to that small change. Mobile viewport and formal accessibility audits remain unverified.

## V2.1 isolated profile chooser follow-up
- 13 suites passed (11 real HTTP/SQLite, actual frontend DOM contract, FFmpeg decode).
- New fifth-profile creation endpoint uses a transaction, preset alias/color validation, uniqueness and cap; HTTP test verified invalid alias (422), duplicate/limit (409), cross-session ID rejection (404), preservation of active profile and fresh profile history.
- DOM test verifies Add Profile updates the chooser to five tiles, removes Add control and leaves prior profile activity isolated; existing edit, select, login/logout, play/resume and recommendations remain green.
- Updated original gradient profile chooser desktop/mobile layout is a reference-inspired original UI. V2 browser playback results above describe V2; separate V2.1 browser visual QA not yet performed.
