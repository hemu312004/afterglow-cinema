# NETFLIX CLONE — main branch UI correction and QA

## Scope and corrections
- Active master is an authenticated local-only Python/SQLite app; copied into an isolated source audit directory. No public backend deployment, no security weakening, no changes to database identifiers or storage prefixes.
- Replaced visible Afterglow branding on main login, browse, profile chooser, intro, account, admin, player controls and error page with NETFLIX CLONE text-only original branding. Exact disclaimer: "Unofficial independent portfolio demo. Not affiliated with Netflix." Local credentials explicitly distinguished from actual Netflix credentials. No official wordmark/font or proprietary film assets.
- Removed three unhelpful duration choices. Added count-backed real format, year, genre, metadata-language and independent recent/recommended/saved/liked/watched/unwatched filters; zero-count unchecked activity disabled and nonzero facet choices supplied by genuine catalog endpoints. Reset restores unfiltered catalog. Search uses actual server suggestions and debounced catalogue query; unfiltered-only library/discovery calls avoid unnecessary refresh work. Keyboard suggestions and native modal Escape handling verified.
- Existing 24 distinct 8-second playable previews and 3 actual fictional series parents retained. Card and detail labels separate preview length from series collections. Account, CSRF, persistent SQLite profile state and existing real administration remain unchanged. Added actual interface dictionaries en/ja/hi/te/es/ko/fr/de and metadata filter labels including Portuguese when translated metadata exists.
- Red wordmark/progress (#e50914), dark backdrop, compact header, five wide landscape cards on desktop with existing system sans. Narrow 360/390 testing found collision with focused search and tiny hover-control overlay. Corrected to compact single-row header, expanded full-width mobile search below navigation, readable in-flow card actions. Preserved earlier contained admin table scroll.
- Integrated the separately verified player asynchronous request generation/cancellation fixes (latest-open wins, close during delayed stream grant, pending title cancellation) and forced 401 cleanup of authorized sample caches and player resources. Existing explicit logout/profile cache cleanup preserved.

## Actual integrated browser evidence
Chrome on disposable same-origin preview with real SQLite and synthetic administrator. No public backend and no real user credentials. Temporary frame permissions only in disposable QA copy; production framing remains denied.
- Film + Mystery + German metadata filter returned one actual title. Reset restored unfiltered hero. Saved and liked initially disabled when no count, then enabled after real save/like, combined result only Mile 79 of Nowhere. Instant search yielded single matching actual title and genuine suggestion.
- Actual protected silent preview: duration 8.000001 sec, readyState 4, playing, 426×240 rendition. Escape closed player and detail/profile/settings dialogs. Spanish setting switched live; other language persistence checked over actual HTTP.
- Requested widths 360, 390, 430, 768, 1024, 1440, 1920: actual same-origin iframe width checks. After observed narrow-header fixes, no page horizontal overflow or header element collisions even with expanded search. Card actions no horizontal clipping. Poster aspect ratio 16:9. Detail, player, settings, profile chooser each no internal horizontal overflow at seven widths. Account membership and admin Movies & titles page no full-page horizontal overflow at all seven; admin tables intentionally scroll internally at <=430.
- Desktop screenshot showed NETFLIX CLONE red original wordmark, live cinematic hero and controls; 1348 document client/scroll 1348. No native physical mobile-device testing performed.

## Automated checks
- Existing account/advanced tests 19/19.
- Existing catalog tests 20/20; separate correction suite completed by catalog owner.
- Existing master HTTP suite 4/4.
- New test_master_ui_audit.py 3/3 verifies branded routes, actual 24+3 catalog, all nine metadata locale codes, combined count-backed facets and reset, year/genre/localized title search, actual saved/liked/watched filtering, ES/KO/FR/DE persistent settings.
- Existing test_master_discovery_patch.py 1/1 wrapping previous actual-HTTP/actual frontend VM harness; maintained all prior assertions including real account authorization, searches, locale/TV/hover prefs and guest confirmation/logout; added facet/reset and Spanish persistence checks.
- Player race regression harness passed rapid open winner, delayed close, pending title cancellation.
- Changed JS files syntax checked. No preview harness or temporary test DB belongs in publication.

## Remaining scope
Static public branch has its own independent test/audit and deployment verification. Backend is local only. Native physical device/casting tests not available. No official Netflix logo, protected films/audio, real billing or public account service. Distinct full-length episodes are not claimed; actual series relationships group authorized short previews. Some UI/localization strings remain English; locale labels describe metadata, not dubbed audio availability. The main activity centre retains current in-session notices; persistent independent public activity is handled by static branch. Optional engagement add-on not included.
