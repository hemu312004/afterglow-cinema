# Afterglow Cinema

A local full-stack streaming platform and independent Netflix-style portfolio project. The account service is branded Afterglow; original silent preview media and licensed photographs are used throughout. The free public browser demo is a separate edition at https://hemu312004.github.io/afterglow-cinema/.

## Start

Python 3.10+; Pillow for validated JPEG uploads (open source). FFmpeg/FFprobe for media verification.

```bash
python -m pip install -r requirements.txt
python master_server.py
```

Open http://127.0.0.1:8766, explore as a guest or create a local account. Guest workspaces expire; registered accounts retain profiles, ratings, My List and watch progress across sessions. Recovery uses a one-time recovery code; no email is sent. Windows: start_windows.bat.

Create an administrator yourself using a hidden password prompt (no default admin):

```bash
python accounts.py --db afterglow-master.sqlite create-admin studio_admin
```

Then sign in and select Studio admin. Use a fresh test database with `--db path.sqlite` if needed. Data files are excluded from Git.

## Features supported

- SQLite-backed catalog: 24 distinct playable original previews and 3 anthology series; 2 seasons and 4 episodes per anthology, 27 catalog records, 48 licensed/cropped photographs and descriptive WebVTT captions.
- Registered and guest accounts, salted PBKDF2 hashes, recovery code, session cookie, CSRF, role authorization and profile-isolated watch state.
- Real search, media byte ranges, recommendations from profile activity, likes/ratings, My List and Continue Watching.
- Native media player with custom speed/seek, episode control, captions, stored playback progress and accessible fallback.
- Protected studio: validated title/artwork/catalog, season/episode CRUD, account controls and actual statistics.
- Database integrity, backup and restore CLI; local OpenAPI document.

## Regression tests

```bash
python -m unittest -v test_accounts test_master_http test_media test_afterglow_ops
python -m unittest discover -s tests -v
node --check web/app.js
```

See QA_MASTER.md for observed results and limitations. Source/media credits: PHOTO_CREDITS.md and ASSET_LICENSE.md. Independent AI-assisted portfolio development; not a client project.

## Hosting

The integrated server binds loopback only. It intentionally rejects public-mode startup. No public backend deployment, third-party payments, Google sign-in, or production DRM is configured. For commercial hosting, use a reviewed production transport, HTTPS, durable database/storage, proper secrets, monitoring and account recovery delivery. See OPS_README.md. The static browser demo does not claim server persistence.
