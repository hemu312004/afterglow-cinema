# Final public static release audit

**Identity:** descriptive Netflix Clone, small Unofficial demo marker, no real Netflix logo/account credentials or third-party movie/episode/audio. Original authenticated account product is maintained separately. All playable assets are original short silent video studies or original edits of legitimately licensed photographs, visibly labelled 8s PREVIEW.

## Genuine project-path resource checks

A temporary ordinary HTTP static host served the exact nested project path /afterglow-cinema/. The entry and **80 unique resource/script/style/catalog/image/video paths returned HTTP 200** (HEAD). HTML/CSS assets and JS media/data strategy are relative. Browser app uses the local BrowserCinema adapter, never actual Python API fetches. Actual Chrome managed preview also loaded the nested URL correctly and played a relative-path MP4, with no failed image or HTTP resource status observed at any audited size. Browser dev error log filtered to application origin was empty; the only logged errors were unrelated browser extension metadata warnings.

## Six exact viewport simulations (actual desktop Chrome iframes, not physical devices)

The disposable QA harness used CSS-width same-origin iframes and inspected child DOM clientWidth/scrollWidth, layout boxes, image aspect ratios and open dialogs. Mobile nav is intentionally independently horizontally scrollable. No horizontal page overflow or brand/navigation/header action collisions.

| Requested viewport px | Measured innerWidth | Document clientWidth | Document scrollWidth | Header collision | Poster ratio |
|---:|---:|---:|---:|---|---:|
|360|360|345|345|none|1.782|
|390|390|375|375|none|1.787|
|768|768|753|753|none|1.784|
|1024|1024|1009|1009|none|1.779|
|1440|1440|1425|1425|none|1.782|
|1920|1920|1905|1905|none|1.776|

At all six: profile chooser fully fits and has no internal horizontal overflow. The detail modal initially overflowed at 360/390 due to min-height with 16:9 aspect ratio imposing an intrinsic extra width; corrected by forcing artwork/content width to 100%, allowing wrapping action buttons, and one-column related previews below 420px. **Retested: all six detail dialogs fit, zero internal horizontal overflow.** Measured dialog widths 311/341/719/975/1060/1060px respectively.

Native MP4 video with enhanced custom controls was actually played within the project path; readyState 4, playing, intrinsic 640×360, duration 8 seconds. All six player dialogs fit and show no horizontal overflow; rendered video boxes 311×175, 341×192, 719×404, 975×527, 1000×527, 1000×527px (height cap and contain-fit preserve media aspect). Volume/track controls not claimed for silent video. A pointer-dwell hover video loaded genuine Mile 79 MP4 with muted=true, paused=false, readyState4 and main player closed; on pointer exit zero hover videos remained. Manual featured carousel control changed Mile 79 to A Thousand Lanterns. Mobile Home/chooser/corrected detail/player and desktop hero visually inspected. No physical Smart TV/device tests.

## Automated checks

- 14 actual app-script and BrowserCinema adapter workflows passed in simulated DOM/media environment: workspace/catalog, separated real-name metadata references (no playable media), category/localized routes, finite progressive shelves, stored likes, fuzzy/year/history search, empty search/reset, saved list, title/player/resume/completion, fifth profile creation, profile-isolated recommendations/state, four-interface language helper plus actual Telugu/TV/hover preferences, history clear confirmation, workspace reset.
- Pure discovery assertions passed including bounded fuzzy, locale, filters/sorting, actual activity ranking and score, schedule-only availability, four languages, keyboard spatial focus.
- Player helper tests passed, including time/seek bounds, speed/range/adjacent episode helper. Existing public browser storage migration checks passed: prior key retained/migrated without history loss, explicit reset cannot resurrect legacy workspace and doesn't clear private-edition key.
- All 24 video assets are byte-identical to the tested optimized V2.3 release; FFmpeg had previously decoded each with no audio. Photo credits and licenses are documented.
- A public deployment must be verified separately after publication; this audit used exact static project-path local serving and actual UI.
