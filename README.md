# V2.2 photographic edition

Compact image-first rails, black navigation and functional Home / Shows / Movies / New & Popular / My Netflix / Browse by Languages routes. Home features 12 fictional original concepts illustrated using licensed Pexels photographs; each is concept art, not an actual film scene. Playable clips are separate original 8-second silent motion studies. The 12 real-title references are separated into Shows/Movies and metadata-only. See PHOTO_CREDITS.md and ASSET_LICENSE.md. No official logos or film posters, real streaming recordings, subscriptions or actual Netflix/Gmail accounts.

# Netflix Clone — Unofficial Portfolio Demo (V2)

**Separately versioned, unofficial Netflix-inspired full-stack fictional streaming portfolio demo. Not affiliated with Netflix.** Browse a curated catalog, sign in to an isolated fictional workspace, switch profiles, maintain a watchlist, play original silent motion studies, and resume viewing from persisted progress. This AI-assisted practice project has no client work, employer materials, real subscriptions or copyrighted film/audio assets. Review and understand the source before presenting it as portfolio work.

All 12 playable Afterglow catalog titles, story descriptions, posters, backdrops and short clips are original fictional concepts. Each clip is an **eight-second silent animation**, not a feature film, trailer or real streaming catalog. No external media, songs, audio tracks or network downloads are needed. The 12 separately marked real-title reference cards are factual metadata only, dated chart snapshot, and cannot be played here; links go to the official chart. No official posters or videos are embedded.

## Start the real application

Requires Python 3.10 or later and a recent browser; no pip/npm install, external API keys, paid hosting, account registration or internet access. Extract the ZIP and open a terminal in the extracted `afterglow-cinema` folder:

```powershell
python server.py
```

On Windows, if needed use `py -3 server.py` or the included `start_windows.bat`; on Linux/macOS use `python3 server.py`. Open **http://127.0.0.1:8766** on the same computer.

- Username: **viewer**
- Password: **afterglow-demo**

These are intentionally public, fictional demo credentials prefilled in the UI. Do not enter real credentials. Each login starts a fresh isolated workspace with fictional profiles Alex, Riley and Guest; users can choose bounded preset fictional aliases and avatar colors. Refresh or restart the server to restore the session and watch state while the cookie remains valid (24-hour expiry). Logout deletes that demo workspace and its profile/watchlist/progress data. Stop the server with Ctrl+C. The SQLite database defaults to `afterglow.sqlite`; use a fresh `--db path.sqlite` for another test instance.

```bash
python server.py --port 8766 --db afterglow.sqlite
```

## Real functionality

1. Authenticate in the browser; the SQLite credentials table stores a random salt and PBKDF2-HMAC-SHA256 hash (210,000 rounds). The public demo password is not treated as a secret. Cookie uses a random 256-bit session token, only its SHA-256 digest is stored in SQLite. Sessions expire after 24h and are isolated.
2. Browse or search the 12 seeded catalog records and filter by genre; API retrieves actual SQL rows. Empty search results are handled.
3. Open a title detail dialog. Add/remove from My List with idempotent database operations.
4. Play a genuinely encoded, bundled MP4 in the native HTML video player. Server supports HTTP byte ranges for seeking; the clips contain only video.
5. Playback events persist current position; reopen a clip to seek to saved progress, and mark completion at its end. Continue Watching and completed list reflect stored records.
6. Switch to another fictional profile and verify separate watchlists/progress; stale writes from another tab are rejected with 409 when its active profile changed.
7. Logout clears cookie and session DB records.
8. V2 includes fixed top navigation, full-bleed hero, horizontal landscape card rails with working scrolling, hover/focus controls, profile chooser/editor, Collections and local genre filters. An original silent 1.3-second intro is skippable and bypassed for reduced-motion preferences.
9. Recommendations are simple deterministic per-profile genre affinity from actual watchlist and playback state (saved +2, watched +1, completed +2), not AI predictions.
10. Real-title reference rails read separately verified factual Netflix Tudum Japan chart titles and ranks for 14–20 Dec 2026; no real-title playback, media, artwork or implied affiliation.

The playable catalog and reference chart snapshot are read-only. Media filenames are whitelist-validated. The app contains no actual payment, signup, sharing, messaging, real content recommendations or upload feature.

## Architecture

```
Browser (HTML/CSS/vanilla JS, same-origin fetch, native <video>)
  ├── GET /api/catalog, /api/titles/id, /api/library, /api/references, /api/recommendations
  ├── POST /api/login, /api/logout, /api/profiles/select, /api/profiles/update
  ├── POST /api/watchlist, /api/progress
  └── GET|HEAD /assets/clips/id.mp4 (authenticated; single byte-range support)
       ↓
Python stdlib HTTP server (loopback only)
       ↓
SQLite (catalog, credential hash, sessions, profiles, watchlist, playback progress)
```

| File | Purpose |
| --- | --- |
| cinema.py | SQLite schema, PBKDF2 login, hashed sessions, scoped CRUD, validation and SQL filters |
| server.py | Real HTTP API, cookie lifecycle, request validation, static files, range-capable video service |
| catalog.json | Twelve original fictional playable title records used to seed SQLite |
| references.json | Factual real movie/show title names and chart ranks, sourced from official Netflix Tudum Japan; no clips |
| web/index.html, style.css, app.js | Responsive cinematic UI and real client behavior |
| web/assets/posters, backdrops, clips | 36 bundled original visual assets (12 posters, 12 backdrops, 12 original silent MP4s) |
| generate_media.py | Reproducible original art/animation generator; optional, Linux fonts/FFmpeg/Pillow/NumPy needed only to regenerate |
| test_cinema.py | Actual loopback HTTP + SQLite integration, auth, isolation, validation, video ranges |
| test_frontend_contract.py, verify_frontend.cjs | Actual frontend script exercised against real local HTTP using a simulated DOM/media-event harness |
| test_media.py | FFprobe metadata and FFmpeg full silent video decoding checks |

### Representative API

First obtain a cookie from `POST /api/login`:

```bash
curl -i -c demo-cookies.txt -H 'Content-Type: application/json' \
  -d '{"username":"viewer","password":"afterglow-demo"}' http://127.0.0.1:8766/api/login
curl -b demo-cookies.txt 'http://127.0.0.1:8766/api/catalog?genre=Sci-Fi'
```

Use `active_profile` from the login response in mutation requests. Example (replace the numeric profile ID with the one returned in your own isolated demo session):

```json
POST /api/watchlist
{"title_id":"mile-79","enabled":true,"profile_id":1}
POST /api/progress
{"title_id":"mile-79","position_ms":3400,"completed":false,"profile_id":1}
POST /api/profiles/select
{"profile_id":2}
```

The active profile must match the mutation; the backend rejects profile conflicts. Errors are JSON objects with `error.code` and `error.message`; APIs return 400/401/403/404/409/413/415/422/429 when appropriate. Video route responds 200, 206 partial, or 416 invalid range; authenticated cookies are required to access clips. Delete the test cookie file after testing.

## Quality and test evidence

Run:

```bash
python -m unittest -v test_cinema.py
node --check web/app.js
python -m unittest -v test_frontend_contract.py
python -m unittest -v test_media.py
```

The first command uses only Python stdlib and real local HTTP requests, a fresh temporary SQLite file and actual embedded media. The frontend contract test uses Node 18+ (native fetch, no npm dependencies) and a simulated DOM/media-event implementation; it verifies UI event logic against the actual running API, not browser rendering. Media test uses FFmpeg/FFprobe when available; it skips otherwise. See QA_RESULTS.md.

A managed desktop cloud-browser smoke test subsequently passed with the real Python/SQLite backend and actual HTML video player. The preview used an isolated launcher and an exact loopback-proxy test-only Host allowlist; the released local-only server remains unchanged. Browser rendering, the 12-title catalog, actual login, watchlist, silent playback to completion, pause/close/resume seeking, profile separation, server-backed search and logout were visibly verified. Mobile-specific viewport and formal accessibility audits remain unverified. This is not a production streaming service.

### Reproduce the browser smoke test (also test mobile locally)

- Open the local URL. Sign in with the provided demo credentials; confirm the curated title grid and artwork load without console errors.
- Search lighthouse; verify only Tides Beneath the Glass. Change genre, clear query, inspect a title.
- Add Mile 79 of Nowhere to My List and reopen it. Play its 8-second silent clip, pause midway, close and resume. Confirm seek and position update, finish and check Completed studies. Confirm the clip is silent.
- Switch from Alex to Riley, confirm independent empty watch state; return to Alex. Reload to confirm existing session state is persisted. Log out.
- Repeat in a narrow 390px viewport and test tab focus, scroll, dialogs, video controls and header overflow.

## Safety, threats and limitations

The app is intentionally **local-only**. It binds to 127.0.0.1; request Host and Origin checks reject other hosts/cross-origin traffic, same-site HttpOnly cookies and parameterized SQL enforce scope, password hashing and random session IDs are demonstrated. JSON is bounded and rejects duplicate keys, titles/media are whitelisted, data is fictional. Sessions are capped at 100; login attempts limited per loopback client. No remote network/transmission or real user identities.

These measures are not production security certification. Plain HTTP loopback cookies lack Secure (a TLS deployment would require Secure). No multi-tenant admin, account recovery, TLS termination, CDN, streaming DRM, accessibility conformance audit, robust distributed throttling, multi-process session coordination, data retention controls, malware scanning, payments, or production authentication. Same-profile parallel playback updates are last write wins. Logout destroys the isolated demo session workspace. Database file is local and unencrypted. Do not use real identities, confidential data or real passwords. No user uploads.

## Zero-cost deployment path

- Current verified runtime: local server + SQLite, no hosting account or cost. No remote deployment, verified public URL or public backend currently exists.
- Do **not** expose the localhost server directly to the internet. A safe hosted public demonstration would need HTTPS, Secure cookies, explicit host/origin config, durable nonshared storage or scoped disposable sessions, resource caps and cleanup, abuse controls, production server review, and post-deployment HTTP/media/browser testing. Only after zero-cost service terms, quotas and authentication are confirmed should a public backend be deployed.
- GitHub Pages can host a **separate** static project case study/art gallery at no backend functionality; it cannot run Python or SQLite. Do not present static gallery as the working streaming app.
- GitHub Actions configuration runs dependency-free HTTP/SQLite and UI contract tests on a standard Linux runner if later published. The optional media test runs when FFmpeg/FFprobe exist. Hosted CI has not been executed; verify the actual zero-cost allocation before enabling any paid features.

### Regenerate original artwork

Runtime assets are already bundled. To regenerate only, in a Linux environment with Python Pillow, NumPy, FFmpeg and DejaVu Sans fonts available, run `python generate_media.py`. Set `AFTERGLOW_FONT_DIR` to the directory containing DejaVuSans.ttf and DejaVuSans-Bold.ttf if different. This generates still images and silent visual-only clips; no audio data or music is generated.

## Rights

MIT license for original source and bundled original assets to the extent rights are held. See ASSET_LICENSE.md for provenance and disclaimer. No external media recording, logo, artwork or personal/company data is used. The textual project title and factual reference titles are used descriptively only, without representing affiliation or ownership.


## V2 design references and real-title metadata provenance

Design inspiration: Netflix's public product announcement describing visible Search/My List shortcuts and its updated discovery experience (https://about.netflix.com/en/news/unveiling-our-innovative-new-tv-experience). Original branded typographic text and artwork, not the Netflix logo, opening sound, or protected media.

Factual real-title reference snapshot checked 25 Dec 2026: Netflix Tudum Japan Top 10 movies (https://www.netflix.com/tudum/top10/japan) and shows (https://www.netflix.com/tudum/top10/japan/tv/2026-12-20), chart week Dec 14–20, 2026. Twelve top-six movie/show names and ranks are separately listed as **reference only**. The movie source URL is rolling; the saved snapshot is explicitly dated. No assets or recordings were retrieved from those pages. No recommendation or playback metrics are invented.

Use only the demo account provided. This unofficial recreation is a distinct portfolio project, not a Netflix client or login form, and contains no subscription, payment, account signup or real streaming service. A separate browser-local static edition, if built, must be clearly distinguished from this server-backed edition.

## V2.1 profile chooser
A full-screen original smiling-avatar chooser starts with four fictional profiles and supports one additional profile. Manage Profiles editing and creation persist in the isolated SQLite session; aliases are preset and a transaction enforces the five-profile maximum. No real identity input.
