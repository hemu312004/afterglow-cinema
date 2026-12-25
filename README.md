# Netflix Clone — Unofficial Browser Preview Edition

Netflix Clone is a descriptive name for an independent, unofficial streaming-style portfolio application. It uses no official Netflix logo, account login, streams or proprietary artwork. **This edition is a truly static browser application**, suitable for GitHub Pages project URL /afterglow-cinema/. It has no server authentication, remote account, Python API, or SQLite runtime. A local static HTTP server is only a development convenience; production hosting is static.

## What works
- 24 distinct motion previews, all real playable video-only H.264 MP4 (eight seconds). Twelve original animated visual studies, twelve original cinematic motion edits from credited licensed photos. 48 locally hosted artwork crops. Each card visibly identifies its preview; there are no full-length films/episodes and no soundtrack.
- Home rotating feature with pause/arrows, combinable format, genre, year, metadata language, actual latest photo batch and profile-activity filters; fuzzy title/genre/description/year/localized search, suggestions, relevance and actual local history, recent and actual local-profile activity collections, progressive browsing, a title detail modal, real saved/liked titles and progress.
- Browser-local profile chooser and preferences, reduced motion, optional hover previews and directional TV keyboard navigation. English, Japanese, Hindi, Telugu, Spanish, Korean, French and German interface (main nav/search/settings); actual catalog metadata in English and six titles each in Japanese, Hindi, Telugu, Spanish, Korean, French, German and Portuguese. No dub/caption claims.
- Real local playback controls, seek, completion, resume, full-screen/PiP only where browser APIs support. Audio controls are not shown for video-only assets; no invented tracks.
- Separate metadata-only reference page (factual names, no official cover art, media or play button).
- Existing V2.3 browser storage key preserved; older public demo workspaces can be migrated locally. Confirmed reset clears only this product's demo keys. No profile data is synchronized between devices.
- Persistent profile-private Activity Centre (read, mark all, clear), validated versioned workspace backup/export/import with explicit replacement confirmation; local-only data, no real personal identity.
- No actual external analytics, subscriptions, payment or account sign-in; local activity trends reflect this browser profile's real actions rather than invented global metrics.

## Run or deploy

Serve this directory as static files. For local development: python -m http.server 8000, then navigate http://127.0.0.1:8000/. GitHub Pages: deploy these exact root-level runtime files to the project's static publishing directory. All asset URLs are relative, including CSS, scripts, JSON, poster/backdrop and video clip paths. Do not run server.py on GitHub Pages.

The genuine authenticated Python/SQLite/HLS master is separately deployed or run locally under its original product identity. Do not replace that backend or claim the browser demo has real remote accounts.

## Tests and provenance

- node --check app.js && node --check discovery.js && node --check browser-store.js && node --check player.js
- node test_discovery.cjs (actual ranking/filter/schedule/localization/keyboard helper assertions)
- node tests/test-player.cjs (time, seek, configured range, episode helper tests)
- node test_storage_audit.cjs (8 persistence, privacy, validation, filtering and recovery groups)
- node tests/test-player-race.cjs app.js public (latest-play wins, cancel late response)
- node verify_browser.cjs (real local adapter/app script with simulated DOM/player event contract)
- python -m unittest -v test_static_paths (real project-subpath static HTTP asset checks)
- QA evidence in ADVANCED_QA.log and audit notes when present. Actual video decode was independently verified for all 24 MP4 files in the V2.3 full-stack suite.

Software MIT; photographic assets and derived preview edits use verified Pexels photos under their separate license. See PHOTO_CREDITS.md and ASSET_LICENSE.md. Real-title metadata comes only from dated public references; no copyrighted recordings or official cover art is included.
