# Baseline verification

Verified on December 25, 2026. All data was disposable, no real user information.

| Check | Result |
|---|---|
| Account/security SQLite | 9 tests passed: signup, hash, token rotation/expiry, CSRF, scoped profiles, persistence, recovery, admin and migration |
| Catalog SQLite/API | 11 tests passed: 24 distinct clips, 3 anthologies and episode navigation, permissions, rating/history, admin CRUD and validated artwork |
| Real local HTTP integration | 4 test groups passed: signup, profile isolation and relogin persistence, real MP4 Range/HEAD/416 and VTT, database search, protected admin CRUD, invalid requests |
| Actual media decoding | 24 independently decoded 8-second video-only H.264 clips |
| Backup/restore | 5 tested scenarios passed, including restored account/watch/progress and corrupt media rejection |
| Actual desktop browser | Signup/recovery, add kids profile, switch isolation, search, details, genuine playback and pause at 4.65 seconds, speed and caption selection, saved progress, next distinct episode, account logout/relogin persistence, role denied viewer, admin create/rename/archive series |
| Main dropdown logout | Simplified after browser check; follow-up browser test pending |
| Responsive/mobile | Layout implemented; actual device verification pending |
| Public backend | Not deployed; free durable backend access remains unverified |

This is a tested local full-stack baseline. Advanced account, adaptive streaming, discovery, offline sample and enterprise modules are being developed separately. No production scale or DRM claims.
