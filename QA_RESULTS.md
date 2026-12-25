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

## Final targeted correction, December 25, 2026

Issues reproduced in the previous live browser: duration <=7 and >=9 always produced no matches (all existing playable previews are eight seconds); Activity Centre was RAM-only; no validated workspace import/export; free search omitted year and existing Portuguese/Telugu/cross-language metadata options were incomplete. Master account/admin branding inconsistent with public. Player race regression reproduced stale title A overwriting newer title B and a delayed grant after close; fixed latest-request generation, cancellation and resource cleanup.

Public correction local QA: 16 UI contracts passed, 8 new storage tests, migration, discovery/player helpers, player race/cancellation, and all 80 project-relative HTTP resource URLs returned 200. Real seven-width simulated browser test 360/390/430/768/1024/1440/1920: zero horizontal page overflow and header collisions, detail/player/profile fit. Found 360px Settings overflow, fixed and retested all seven. Actual browser Film + photographic batch returned six, adding Hindi metadata returned three, typo search 'last light expres' returned one, Spanish interface changed, Like generated actual unread Activity; Mark all read succeeded. No speculative public trend data. All 72 binary assets byte-identical to the previous audited public edition.

Local correction real browser: 27 database records (24 playable + 3 anthology parents), combined Film + Mystery + German metadata returned one, reset restored full collection, Saved filter unavailable until the active profile actually saved a title, combined saved/liked showed only actual saved/liked title. Instant search/suggestion and persisted Spanish local UI preference. Actual protected eight-second HLS played readyState 4. Seven exact same-origin iframe viewport simulations (360/390/430/768/1024/1440/1920): initial small-screen header collision and hover card action clipping fixed; retested main Home, detail/player/settings/chooser, account and admin, no horizontal page or internal dialog overflow; admin table scroll is contained. Keyboard Escape closed active dialogs. Original uploaded private cover screenshot assets never included in public or main.

Server seed migration: legitimate Telugu ZWNJ/ZWJ accepted only for localized display text, other control/bidi characters rejected. Additive localization migration retains prior admin edits, archives and intentional removals. UI locale migration widens existing profile preference CHECK atomically while preserving prior data. Native source media unchanged. Existing local account/security transport restrictions unchanged.

Frozen final public branch deployment: commit 5d030c6a0a1d812a8f8b2c5b466d87ced0cf0ced; GitHub static CI 51711770212 and Pages deployment 51711769043 passed. Actual hosted verification separately recorded in final delivery report.

## Verified correction results (December 25, 2026 JST)

- Public: sixteen UI checks, eight persistent storage tests, actual combined filters/typo/history, seven viewport simulations including 430, 80 project-relative HTTP resources, actual hosted playback and activity persistence (unread→read→refresh). A later live audit caught adjacent-transposed typo Atals; corrected bounded edit distance, added regression for Atals and observatroy, exact year search preserved. Public branch follow-up b97d400e370199545994cfbee43e5804f3ff1e9a is tracked separately in the final deployment verification.
- Main: 38 direct regression test groups and 30 catalog/media/ingestion groups (68 total) passed with real covered storage and HTTP; subsequent actual UI contract rerun passed after fuzzy helper correction. 24 original video files independently decoded, 60 derived MP4/HLS renditions validated. Actual browser combined Film/Mystery/German metadata filter produced one result; reset returned full collection; saved/liked actual state, instant title search/suggestion, persisted Spanish UI; authenticated 8-second protected HLS playback. All seven simulated viewport widths (360/390/430/768/1024/1440/1920) for Home, detail/player/settings/profile chooser, account and admin showed no page/internal dialog overflow after mobile header/card corrections; admin tables scroll within their own wrapper. Escape key actual close controls verified. No physical device claim.
- Eight interface languages EN/JA/HI/TE/ES/KO/FR/DE; metadata English 24, six translated records each ES/TE/FR/PT/JA/DE/HI/KO (9 metadata languages). No audio/dubbed language claim.
- Exactly 24 playable original previews, 48 licensed photographic source assets, all 72 binary original assets unchanged. Separate local account and admin use the descriptive NETFLIX CLONE brand and exact unofficial disclaimer. No official mark or authorized commercial episode claims.
- Current branch architecture preserved; public static browser-local workspace data and genuine local Python/SQLite backend independent. No public backend deployment, no account secrets, no paid services.

