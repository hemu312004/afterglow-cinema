# Final functionality audit register

Public means the independent GitHub Pages browser edition. Local means real authenticated Python/SQLite master. Contract means automated UI/API checks against actual storage or HTTP, not necessarily a physical browser journey. Verified browser evidence is in QA_RESULTS.md. The audit covers 24 existing previews, not commercial movies.

| # | Requested journey | Public browser edition | Local full stack |
|---:|---|---|---|
| 1 | Home navigation | Actual final public 24-title gallery, 10 collections, hero control and progressive loading | Actual browser hero/catalog, authenticated API |
| 2 | Shows | UI contract: real filtered collection | Actual 3 series parents and episode data, authenticated UI |
| 3 | Movies | UI contract: filtered preview concepts | Actual catalog DB classification/filter |
| 4 | New and Popular | UI contract; actual local activity only | Actual availability/activity discovery API |
| 5 | My Library | UI contract; local profile scoped | Actual browser separate watchlists/history |
| 6 | Browse by Languages | Actual Japanese metadata smoke, UI locale/filter regression | Real persisted Telugu/TV/hover settings; actual localized metadata API |
| 7 | Search | UI contract, suggestions and history | Actual browser Atlas result, API fuzzy/filter/history |
| 8 | Genre filtering | UI contract backed by real local catalog | Actual DB filter combinations |
| 9 | Title details | Actual public rich detail and photo | Actual browser hero/details, actual series seasons/episodes |
| 10 | My List | Local storage + UI/adapter tests | Actual browser add/list and relogin persistence |
| 11 | Continue Watching | Local stored progress/resume tests | Actual browser 58%/20% progress and resume |
| 12 | Profile selection | Actual public chooser | Actual browser profile selection |
| 13 | Profile creation | Actual earlier browser plus UI regression | Actual browser create Kids/profile account |
| 14 | Profile editing | Actual earlier browser plus UI regression | Actual browser profile update |
| 15 | Profile switching | Local state isolation tests | Actual browser Main vs Kids separation, PIN controls |
| 16 | Settings | Persisted UI/adapter checks | Actual browser settings and protected personal account |
| 17 | Reduced motion | UI/adapter persistence and accessible controls | Actual preference persistence from account/UI |
| 18 | Reset | Browser-local version reset regression | Confirmed guest reset vs persistent-account sign-out; account deletion explicitly protected |
| 19 | Playback | Original clips actual native browser play, custom controls audited | Actual MP4/HLS protected playback, captions and quality |
| 20 | Playback progress | Local progress/resume adapter and earlier actual browser | Actual browser pause/seek and backend DB, resume after close/relogin |
| 21 | Logout | Local guest-workspace reset contract (no actual remote account) | Actual account page signout/relogin; main direct signout integrated HTTP UI contract, actual player logout removed caches |
| 22 | Page refresh | Actual local profile and list persisted in earlier browser test | Actual browser persisted login/library after refresh/relogin |
| 23 | Mobile navigation | Actual six-width iframe viewport audit passed; mobile title overflow fixed/retested | Account/admin six simulated widths passed; desktop browsing/player actual, physical mobile not verified |
| 24 | Error handling | No results and invalid request UI contract, relative asset 200 audit | 400/401/403/404/409/413/415/416 validation tests, unauthorized media/CSRF, grace on unavailable player feature |

## Asset base paths and integration

- Public project-relative assets resolve under /afterglow-cinema/; local full-stack rooted routes are served from the separate loopback application.
- Public browser storage is local only; no remote API claims, no server credential forms.
- Public 24 unique silent clips and 48 photos are served from its own Pages origin; local title assets use actual server routes and authorization where applicable.
- Authorization and preview labels remain visible. Real commercial content references are never playable in the demo. The user's private uploaded-cover visual study is not published.
- Final public version deployed at GitHub Pages commit bbda9e452586a38d42b464bc6292be1fd0d66b75. Pages workflow 51709449621 and browser CI 51709450964 passed. Live audit confirmed v=audit24 asset URLs, 24 unique previews, 32 decoded images with zero observed failures, 640×360 actual original 8-second playback readyState 4, and the requested descriptive Netflix Clone / Unofficial demo title. Full browser console/network telemetry was unavailable; tested local deployment-path HTTP resources (80/80) and browser-origin error checks are documented separately.
