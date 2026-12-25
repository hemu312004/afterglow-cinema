# Afterglow Cinema: Local reliability and release checklist

**Local-only**. No public service, persistent cloud storage, payment provider, CDN, real live broadcasts or commercial media are configured. No fake admin credentials. The existing stdlib server deliberately binds to loopback; never expose it directly.

## Operations

Place `afterglow_ops.py` and `test_afterglow_ops.py` alongside the integrated master server. The tools use Python 3.10+ standard library. Run on the computer that holds the actual database and registered assets, with a separate private backup location. For example:

```bash
python master_server.py --db afterglow-master.sqlite --port 8766
python afterglow_ops.py health --port 8766
python afterglow_ops.py audit --db afterglow-master.sqlite --assets web/assets
python afterglow_ops.py backup --db afterglow-master.sqlite --assets web/assets --out backups/dec25
python afterglow_ops.py verify-backup --bundle backups/dec25
python afterglow_ops.py restore --bundle backups/dec25 --out recovered/dec25 --confirm /absolute/path/to/recovered/dec25
```

Create parent backup/recovered directories yourself first. **Restore always writes a new destination only**, refuses existing targets and requires the exact resolved absolute destination, never replaces running data. A new backup contains a SQLite online backup (includes committed WAL data), only registered media, and a manifest of SHA-256/bytes. Restore the application from a private copy of source; stop that copy, use its restored database and copy restored media into its private `web/assets` location. Do not mix restored and live assets. Reauthenticate and validate with a test account. The operation does not overwrite active servers. The CLI tests use disposable databases only.

Exit code 0 = pass, 2 = error or integrity failure. Audit reads a consistent SQLite snapshot, checks constraints/relationships, asset paths, magic signatures, hashes and sizes, unresolved user state, duplicate active clip groups, unused registered assets and unregistered files. Unused/unregistered counts are warnings; no automatic deletion. Hashes validate against the registry, not license or absence of tampering by an actor who can replace the entire backup. FFprobe/full decodes are a distinct media test. Concurrent new artwork uploads may leave files not included in the DB snapshot; backup validates every registered file copied. Stop writes or take a separate maintenance window if a fully frozen cross-system snapshot is required. The backup contains private account hashes and active session metadata: store encrypted/private with least permissions, NEVER commit or upload a backup to public GitHub, and rotate sessions after recovery if exposure is suspected. This utility does not encrypt backups, configure schedules or rotate/revoke sessions. Windows ACLs must be secured independently. Use a separate encrypted storage volume and test restoration periodically. No user database or media was externally transferred.

## Verification and CI

```bash
python -m unittest -v test_afterglow_ops.py
python -m unittest discover -v
node --check web/app.js
node --check web/account.js
node --check web/admin.js
node --check web/player.js
python -m unittest -v test_media.py
```

Run the test against the integrated `master_server.py` and actual registered media. Python 3.10+; Node 18+ for legacy frontend contract; FFmpeg/FFprobe for codec/decoding checks; Pillow only for admin image upload. Test account values are synthetic and disposable. Existing legacy smoke tests are not proof of the new integrated frontend. Every requested user journey still requires actual browser evidence. Configure GitHub Actions on free repository only: Python 3.10/3.12 matrix, Node 22 syntax/contract, install FFmpeg and Pillow from reputable packages, run actual integration and media suite, run OpenAPI regeneration/diff and verify backup drill. Do not publish build databases/cookie files or screenshots containing passwords/recovery keys.

## Release gates

- Database migrations idempotent; incompatible versions fail safely; fresh and repeated initialize, logout/relogin and restart retain persistent state.
- Admin role/CSRF/Origin checks, session protection, signed-out byte-range denial, cross-account/profile isolation; no unsafe uploads. Keep loopback only until secure production transport is implemented and independently verified.
- Actual media playback and unique original media per asset. Check license manifest, ffprobe duration/codec, full decode, WebVTT, keyboard and mobile controls.
- Real-browser 20 journey evidence (register, login/logout, profiles, browse, search, detail, play/pause/seek/progress, My List, continue, episode navigation, admin CRUD, responsive layouts, errors, refresh/restart, protected routes); track untested separately.
- Public deployment requires TLS, Secure cookie, explicit host, durable database/assets, secret provisioning, login/reset abuse protections and monitoring, rollback/recovery drill, no insecure demo credentials, no production claims before review. No verified zero-cost durable backend authorization. Render Free loses local DB/media on restart/spindown, its free PostgreSQL expires, and outbound SMTP is blocked; GitHub Pages only serves static files. See [official Render Free docs](https://render.com/docs/free) and [GitHub Pages docs](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages).

## Enterprise feature status for this module

| Feature | Implementation | Verification | Limitation/dependency |
|---|---|---|---|
| Backup/restore and recovery drill | Implemented | Five real-schema unittest cases passed | Manual invocation; no scheduling/remote encryption |
| Integrity and duplicate/orphan detection | Implemented | Tests valid schema, tampered media, wrong schema, path traversal | Audit read-only; no automatic garbage collection |
| Disk usage | Implemented | Actual byte totals in audit | Not continuously monitored |
| Health/readiness | CLI health request to real API health route | Integrated smoke should be run while local app is active | One-shot latency only; no persistent metrics dashboard |
| OpenAPI JSON | Generated from inspected actual routes | JSON parses, regeneration deterministic | Not exhaustive response schemas; API URL versioning not implemented |
| Other enterprise modules | Not assessed by this module | Pending independent integrated feature evidence | No claims of job queue, HLS/DASH, DRM, CDN, live streams, payment, email, notifications, account export/deletion, analytics or regional licensing |

## Integrated advanced phase 2 API extension

The regenerated `openapi.json` now reflects the inspected integrated advanced dispatchers: persistent own-account settings/export/delete, device and session revocation, parental PIN, simulated memberships and admin memberships; profile UI preferences, discovery, search filters/trending, diagnostic events, recommendation feedback, season watched/progress removal, scheduled availability, atomic bulk metadata edits, analytics/audit; signed session/profile-bound HLS/MP4 grants and media routes. Memberships are illustrative only, no payment or email provider. Grant lifetime 600 seconds; each request rechecks authorization, and process restart invalidates prior signatures. No DRM or CDN. Use real HTTP integration test `python -m unittest -v test_stream_http.py test_advanced.py`; the latter may use direct stores for advanced account features; check test source and separately verify browser UI. Existing backup snapshot includes all SQLite tables, including future additive schemas, and registered artwork/source clips only; the generated `media-streams` renditions are **not** included because they are not registered in catalog_assets. Preserve/regenerate those separately from approved source media using the integrated project's documented transcoder, then verify HTTP stream grant and affected playback. No claims for unintegrated engagement or video ingestion. The JSON lists methods/paths and request fields; response models remain intentionally broad except the stream grant. Do not deploy publicly based on API documentation alone.
