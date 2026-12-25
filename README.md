# V2.2 photographic edition

Compact image-first rails, black navigation and functional Home / Shows / Movies / New & Popular / My Netflix / Browse by Languages routes. Home features 12 fictional original concepts illustrated using licensed Pexels photographs; each is concept art, not an actual film scene. Playable clips are separate original 8-second silent motion studies. The 12 real-title references are separated into Shows/Movies and metadata-only. See PHOTO_CREDITS.md and ASSET_LICENSE.md. No official logos or film posters, real streaming recordings, subscriptions or actual Netflix/Gmail accounts.

# Netflix Clone — unofficial Browser edition

An AI-assisted original portfolio demonstration inspired by streaming catalog interfaces. **Not affiliated with Netflix.** This is a separately-labelled browser-only edition; it has no server, login, SQLite, service account, subscription or payment. Do not enter real personal information. The full-stack local Python/SQLite version lives separately.

Features: fictional original cinematic catalog with 12 original silent eight-second video studies; real playback and per-profile resume; saved list, search, genre collections, detail pages and deterministic recommendations based on saved/watched genres. Four default fictional profiles, optional fifth; Manage Profiles edits preset aliases and original avatar colors. Browser localStorage persists the workspace; reset clears it. Real-title reference cards are metadata only, not playable, and link to official chart information. All playable video is original, silent and contains no third-party footage/music.

## Run locally
Requires a modern browser. Serve through an ordinary static HTTP server rather than opening as file:// (the JSON files load via relative fetch):
```sh
python -m http.server 8000
```
Open http://localhost:8000/. No package installation required. For GitHub Pages, upload this root directory to the Pages publishing branch; use the branch root as publishing directory. Every asset uses relative paths, including project-subpath deployment. The static host may log ordinary web requests, but no application account/personal identity is collected. Only fictional demo activity is stored in this browser. Storage is not encrypted, not cross-device synced, and can be cleared by browser settings. This edition is not an authentication or security boundary. Simultaneous tabs may overwrite local state; use one tab. No paid API, subscription, external assets or analytics.

## Verification
`node verify_browser.cjs` exercises actual frontend code against the real localStorage adapter (using in-memory browser storage and simulated DOM/video events), including profile create/edit/isolation, title references, search/list, resume, completion, recommendations and reset. The 12 original bundled clips are the same video-only H.264 files decoded in the full-stack suite. Full browser visual/native playback smoke test for this *specific* edition is pending; the prior full-stack V2 was independently browser-tested.

Assets: see ASSET_LICENSE.md. Software MIT. Real-title references from Netflix's official weekly Japan chart for 14–20 December 2026, names supplied solely for metadata context with no third-party images, media or copied logo.
