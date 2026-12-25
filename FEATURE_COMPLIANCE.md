# Feature compliance and audit register

Scope is the four user-supplied build/audit briefs. This register intentionally distinguishes verified implementation, limited/local behavior, optional separate modules, and unavailable external services. No commercial-media, paid subscription or remote backend claim.

Status: **PASS** = included and tested using actual relevant code/data; **LIMITED** = implemented with a specific constraint or partial/browser QA; **EXTENSION** = separately tested module, not necessarily connected to the stable UI; **NOT IMPLEMENTED** = absent; **BLOCKED** = required external authorization/infrastructure/rights not available.

## Core application / data / design

| Feature | Status | Evidence / limit |
|---|---|---|
| Two distinct execution modes | PASS | Public GitHub Pages static state, genuine local Python/SQLite; separate deploy and source checks |
| Original authenticated product brand | PASS | NETFLIX CLONE account/admin UI; public descriptive unofficial Netflix-style demo title per user's latest naming correction |
| Real media/catalog | PASS | 24 distinct video-only H.264 previews, 48 licensed image assets, actual FFmpeg decoding |
| Series/seasons/episodes | PASS | 3 anthology parents, 2 seasons and 4 distinct episodes each; real API episode and browser Next behavior |
| Accounts/signup/login/logout/protected routes | PASS | HTTP and real browser, salted PBKDF2, session digests, strict cookie, host/origin and CSRF |
| Persistent DB user/profile/My List/progress | PASS | SQLite test, HTTP logout/login and browser persistence |
| Recovery/password reset | PASS | Hashed one-time recovery code, expiry/rotation/session revoke; no email delivery |
| Google/Gmail login and real email reset | BLOCKED | Needs authorized OAuth client and secure provider; no real credentials collected |
| Profiles create/edit/delete/select, avatars, separate activity | PASS | SQLite, HTTP and account/profile browser tests |
| Kids mode + PIN | PASS | Profile restriction and admin guards, direct wrong/correct PIN and cross-profile access checks |
| Account name/email/preferences | PASS | Optional unverified email stored locally; no messages sent |
| Registered sessions/devices/login activity/signout/revocation | PASS | Persistent opaque session IDs scoped to account; not hardware fingerprinting |
| Privacy export/delete | PASS | Actual JSON export no secrets; confirmed disposable user delete + revoke |
| Simulated subscription/plan/cycle/cancel/renew/history | PASS | Real SQLite simulated state, no payments, browser account QA |
| Device/quality/offline entitlements | PASS | Session cap, signed rendition manifest and route authorization; qualities only from actual source |
| Real billing, ads, promotions, payment sandbox, revenue report | NOT IMPLEMENTED | No real payment provider or financial transactions |
| Homepage hero/navigation/genre/shelves | PASS | Browser interaction tests and actual public 24-title catalog |
| Hero rotation/hover previews/TV keyboard | LIMITED | Discovery transport/controls implemented; actual responsive/hover QA separate |
| Search title/genre/year/actor/director/fuzzy/locale/rating/duration/sort | PASS | Actual catalog DB filtering and suggestions, UI search filter/history contract |
| Search history/clear and trending | PASS | Actual saved searches, protected aggregate threshold; no raw private-query disclosure |
| Watchlist/recent/continue/complete/hide feedback | PASS | Actual stored profile data and HTTP tests |
| Recommendation score / personalized suggestions | PASS | Real genre/rating/activity weights, no fake match percentage |
| Dynamic trending 24h/7d/Top Picks/hidden gems/coming/leaving | PASS | Stored activity and schedules, empty when no matching events; no fake trends |
| Collaborative filtering | NOT IMPLEMENTED | Not enough genuine multi-account activity |
| Four-language main interface and JP/HI metadata | LIMITED | EN/JA/HI/TE interface dictionary; six actual JA/HI metadata translations, no claim all copy or audio localized |
| Responsive UI and dialog keyboard/reduced-motion | LIMITED | Actual desktop QA, responsive validation separately recorded |
| Detail title artwork/year/genres/classification/type/similar/rating | PASS | Actual catalog, rich detail and related content; no invented real actor identities |
| Real cast/crew and trailer | LIMITED | Editable actual text fields and authorized trailer asset path, no invented credits; seeded content provides playable previews |
| Profile review text and public watchlist sharing | NOT IMPLEMENTED | Rating works, not public social reviews/sharing |
| Private watch party/in-app notifications | EXTENSION | 7 genuine HTTP tests in separate optional module; stable UI must be tested before enabling |

## Media / playback / delivery

| Feature | Status | Evidence / limit |
|---|---|---|
| Real HTML5 playback, play/pause/seek/progress | PASS | Actual desktop browser on local master, MP4 Range 206 and 416, pause/relogin resume |
| Next/prev episode and completion | PASS | Actual distinct episodes in browser, DB state scoped |
| Speed, bounded skip, keyboard, loading/errors | PASS | Real video/player browser checks and native fallback |
| Actual captions | PASS | English descriptive WebVTT served with authorized content; no dialogue or lyric invention |
| Multiple audio/vol/mute | LIMITED | Silent video-only media; unsupported audio controls hidden; native media controls where applicable |
| Fullscreen/PiP/casting | LIMITED | Feature-detected controls; managed browser fullscreen permission denied, graceful fallback; PiP/casting not verified |
| Automatic adaptive HLS | PASS / LIMITED | 60 measured source-bounded renditions, actual native HLS/browser playback, HLS.js fallback present but not browser-network-adaptation tested |
| Manual quality switch and source position | PASS | Actual browser preserved position, available resolutions only (240/360/480) |
| Profile-bound expiring stream tokens | PASS | Actual HTTP grant/playlist/segment/range, tamper and profile change denial. Session authorization rechecked; not DRM |
| Playback diagnostics and buffered seconds | PASS | Real video metadata/buffer, optional measured events; seek position not watch-minute claim |
| Autoplay countdown and theatre | PASS | Actual browser next countdown and theatre, opt-in |
| Intro/recap/credits markers | LIMITED | Only when configured with actual ranges; original shorts do not claim arbitrary markers |
| Offline authorized sample playback | LIMITED | Real permitted small MP4 CacheStorage, progress/save/play/delete verified in browser harness; no background download/PWA offline-reload/private-media promise |
| HLS/DASH, quality higher than source, live DRM | LIMITED | HLS only; DASH/DRM/commercial live/CDN integrations not configured, no upscaling |
| Cross-device progress | PASS | Real server account persistence across independent sessions; no public remote host |
| Live channels/EPG/catch-up/authorized live test | NOT IMPLEMENTED | No authorized live stream source configured |

## Admin / reliability / enterprise

| Feature | Status | Evidence / limit |
|---|---|---|
| Admin RBAC, user/profile/status, catalog/series/season/episode/genre CRUD | PASS | Real role-protected routes; browser draft create/rename/archive |
| Upload validated artwork | PASS | JPEG magic/dimensions/re-encode, size/path and role checks |
| Bulk metadata and schedule/content windows | PASS | Atomic rollback, admin audit, browser draft, current availability enforced in detail/media |
| Admin membership/analytics/audit | PASS | Browser real data, null empty metrics; no fabricated watch totals |
| Admin media processing API | PASS / LIMITED | Authorized silent MP4 upload (2 MiB), queued job, FFmpeg variants and thumbnail, actual ready/failure/retry tests; ready output private, no automatic publication; UI not advertised unless tested |
| Video source validation/duplicate/processing diagnostics | PASS | Existing authorized silent clips, local job and duplicate SHA checks |
| Moderation/notification/email | LIMITED | Separate engagement module persistent in-app notification + parties HTTP tests; no external email and no public moderation claim |
| Protected media URL, rate limit, session/CSRF | PASS | Scope and actual HTTP tests, no production internet listener |
| Backup/restore/integrity/registered asset check | PASS | Actual online SQLite backup + restore into new dir + corrupt media detection; derived HLS is rebuildable |
| Migration/idempotent seed | PASS | Real account migration and persistent catalog edits/deletion on restart |
| Ops/health/API response metrics | PASS | Admin-only in-memory route counters and actual DB quick check; no user query/token logs |
| API docs/versioning | PASS / LIMITED | Local OpenAPI document, /api/v1 alias, centralized errors; no live Swagger UI claimed |
| CI regression and secret hygiene | PASS / LIMITED | Verified baseline GitHub regression, current advanced local suite and source exclusions; public hosted backend absent |
| Deployment with production-grade TLS and durable DB | BLOCKED | Loopback transport deliberately refuses public mode; no no-cost durable authenticated provider verified |
| Regional content licensing/DRM/real billing/casting | BLOCKED / NOT IMPLEMENTED | No legitimate rights/configuration/provider; no fake restrictions or costs |
| Docker, production scaling/CDN, external alerting | NOT IMPLEMENTED | Local reproducible Python setup and documented deployment gates |

## Final audit checklist

See QA_RESULTS.md for the 24-journey state, public resource-path audit, actual test commands and responsive widths. Independent browser verification and automated tests are distinct evidence. A feature absent or not browser-tested is never presented as fully verified production functionality.
