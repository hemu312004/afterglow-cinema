# NETFLIX CLONE — integrated streaming platform

An independent Netflix-style streaming portfolio project. Unofficial independent portfolio demo. Not affiliated with Netflix. The local application uses its own real Python/SQLite backend; never enter an actual Netflix password. Its public browser-only counterpart is available free at https://hemu312004.github.io/afterglow-cinema/ and does not provide remote accounts or server persistence.

This media library contains **24 distinct eight-second original silent previews** (12 original animations and 12 silent photographic motion edits), 48 licensed photographs, English and eight translated metadata collections, descriptive English WebVTT captions, 3 original anthology series with 2 seasons and 4 distinct episodes each, and 12 standalone previews. It is not a library of commercial movies or television episodes.

## Run locally

Requirements: Python 3.10+, FFmpeg/ffprobe for verification, transcodes and ingestion; Pillow for validated artwork upload. No payment or cloud account.

```bash
python -m pip install -r requirements.txt
python master_server.py
```

Visit http://127.0.0.1:8766. Use **Explore as guest** for an isolated temporary workspace, or create your own local account. Recovery requires the one-time code displayed at signup. Never reuse real service credentials. Windows: `start_windows.bat`.

Create a local administrator with a hidden password prompt:

```bash
python accounts.py --db afterglow-master.sqlite create-admin studio_admin
```

No default administrator is installed. A legacy local-only demo login can be enabled explicitly using `--demo-login` (viewer / afterglow-demo; disabled by default); the guest button is preferred.

## Media and actual functionality

- Accounts, secure session/CSRF and recovery, per-account profile state, kids filters/PIN, device/session management, privacy export/delete, and simulated memberships.
- Catalog metadata, search/suggestions/history/filter/sort, recommendations based on stored activity, series seasons and episodes, likes, My List, resume and history.
- Native video controls, actual English captions, available rendition selection, signed short-lived HLS URLs, membership checks and diagnostics. 60 real HLS/MP4 renditions use source-bounded 240/360/480p; no upscaling or fabricated 1080p.
- The advanced local ZIP contains the generated `media-streams/` tree. For GitHub source without derived files, regenerate:
```bash
python build_ladders.py web/assets/clips media-streams
```
  The original MP4 playback is the fallback when renditions are absent.
- Admin catalog/series/seasons/episodes/genres CRUD, artwork, schedule, moderation of local accounts, analytics, audit, atomic bulk metadata, simulated membership changes, private authorized silent-video ingestion job API. Ingestion processes to a private ready-for-review area; no automatic publication or commercial media.
- Database and registered media backup/restore, integrity tools, OpenAPI schema, health and local system metrics. See OPS_README.md for operations.

## QA and limitations

Run:
```bash
python -m unittest -v test_accounts test_advanced test_locale_migration test_master_http test_stream_http test_master_discovery_patch test_master_ui_audit test_enterprise_http test_afterglow_ops test_media
python -m unittest discover -s tests -v
node --check web/app.js
```

When HLS renditions are absent, generate them before the streaming tests. See QA_RESULTS.md, FEATURE_COMPLIANCE.md, PHOTO_CREDITS.md and ASSET_LICENSE.md for evidence, provenance and explicit limitations. The original browser/legacy demo sources and their tests are preserved in the earlier verified V2.3 release archive and Git history; the integrated tests supersede prior session-only contracts.

## Deployment and safety

The server binds loopback only and refuses public-mode startup. Public GitHub Pages is a separate static application. No durable authenticated free server hosting has been verified, and no public production backend has been deployed. A production deployment requires reviewed transport/TLS/security, durable storage, appropriately authorized media and recovery/identity integrations. No payments, paid trials, actual Netflix accounts, Google OAuth, email service, protected film/audio, DRM or unauthorized IPTV are configured. Optional integrations are not advertised as working.

Independent AI-assisted portfolio development; not client work.
