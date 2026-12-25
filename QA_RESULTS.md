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

## Advanced integration verification (December 25, 2026)

| Check | Result |
|---|---|
| Full advanced Python regression | 34 groups passed (accounts, advanced accounts, 4 HTTP core groups, 2 signed HLS + membership groups, integrated discovery HTTP/script, 2 enterprise admin/ingest groups, 5 operations checks and independent media decode) |
| Catalog and media module regressions | 23 passed, including normalized catalog/advanced search/analytics/scheduling/bulk, local ingestion jobs and all 60 HLS/MP4 rendition pairs. Deliberately malformed MP4 fixtures caused expected FFmpeg diagnostic output and were correctly rejected. |
| Actual advanced account/admin desktop | Signup/device, personal and viewing preferences, kids PIN deny/unlock, simulated plan change/cancel/renew, session/device controls, JSON export without secrets, scheduling/bulk/audit, administrator member controls, confirmed synthetic account deletion tested. |
| Actual integrated HLS desktop | Signed HLS master, actual 8s playback, WebVTT visible, 480p switch preserved 1.6s, valid cached 240KB Blob playback/delete/resave, close and resume persisted, actual episode countdown/Next, logout cleared cached sample. Observed 15 signed playlist, 25 signed segment, 3 signed MP4 requests succeeded, actual quality selection 240→480p and 240→360p; measured desktop 1363×936. |
| Signed-stream security | HTTP actual master/variant/segment requests, 206 bytes, missing/tampered grant rejected, profile switch invalidated grant, logged-out rejected. |
| Enterprise ingestion/monitoring APIs | Real HTTP admin metrics + API version, viewer denied; explicit authorization, queued existing silent MP4, async FFmpeg processing ready, not automatically published, retry of ready job rejected. |
| Public release prior to audit polish | Verified live 24 unique title IDs, 10 shelves after load-more, 55 decoded photographs and no broken image in checked viewport, rich details. Final public audited release deployed and actual browser verified (see below). |
| Responsive six widths | Dedicated simulated iframe viewport checks completed for public views and local account/admin; no physical-device claim. |
| Public backend | None. Secure public durable hosting remains unavailable; current application deliberately binds loopback. |

Separate optional engagement backend passed 7 HTTP tests, but is a separate extension, not integrated in the audited core UI. Private watch parties/notifications should not be claimed as end-to-end UI complete. Optional enterprise integrations are tracked in FEATURE_COMPLIANCE.md.

### Six-width viewport audit
Actual managed Chrome same-origin iframe simulations of account Membership and admin Movies & titles at 360/390/768/1024/1440/1920 px: every requested iframe width was observed, and document clientWidth equals scrollWidth (345/375/753/1009/1425/1905 with the 15 px scrollbar). Initial 360 px admin title cells were compressed; added a contained 680 px table width and specific minimum column widths, then repeated all six admin widths successfully. The table scrolls within its own wrapper on mobile, not the page. This was a disposable same-origin QA-only harness; production frame denial remains unchanged. Physical mobile devices not tested. Main browsing/player separately tested at actual desktop viewport.

Public static final six-width QA: 360/390/768/1024/1440/1920 (real same-origin Chrome iframe viewport simulations) home widths matched client/scroll widths, 16:9 thumbnails, no header collision or failed image/HTTP status. Actual 360/390 title-detail overflow found and fixed with constrained artwork and wrapping actions; all six detail dialogs retested fit, and all six native playback dialogs fit with real 8-second MP4 readyState 4. Profile chooser fits all six. Desktop hero rotation and muted hover demonstrated; hover video removed on pointer exit. No app-origin errors observed in browser dev logs. Public detail CSS correction mirrored in local master, with local account/admin six-width browser evidence separately above. Physical-device testing not claimed.

### Final live deployment
Commit bbda9e452586a38d42b464bc6292be1fd0d66b75; Pages build/deployment 51709449621 passed; public static regression 51709450964 passed. Actual public browser opened the current audit24 scripts/styles, title Netflix Clone / Unofficial demo, 24 unique title detail buttons, 32 decoded images initially plus lazy assets pending, zero observed failed images. Actual Mile 79 detail, then MP4 at the project-relative HTTPS asset path played at readyState 4 (640×360, duration 8 seconds, currentTime 3.2975); player close succeeded. Local project-prefix audit: all 80 requested HTML/CSS/JS/catalog/media paths returned HTTP 200. No visible app errors; full live performance/console telemetry unavailable.
