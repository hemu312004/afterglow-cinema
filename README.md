# Afterglow Cinema

An original full-stack streaming experience with a cinematic catalogue, personal profiles, watchlists and real video playback.

## Features
- 12 fictional film concepts with original posters, backdrops and short silent motion clips.
- Search, genre filtering and title details.
- Session login, profile switching, saved lists and resume playback backed by SQLite.
- Native video seeking with authenticated HTTP byte-range support.

## Run locally

```bash
python server.py
```

Open http://127.0.0.1:8766 and use the fictional demo login `viewer` / `afterglow-demo`. No real credentials are needed.

```bash
python -m unittest -v test_cinema.py test_frontend_contract.py test_media.py
```

Ten automated test cases passed, including eight actual HTTP/SQLite cases, frontend controller checks and decoding all 12 original silent clips. A browser smoke test verified login, catalogue, watchlist, native playback, completion, resume seeking, profile isolation and search.

**Stack:** Python, SQLite, JavaScript, HTML, CSS, original silent MP4 media.

All titles and media are original fictional demos; the clips are eight-second silent animations, not feature films. Server is local-only. [Architecture and testing](docs/implementation.md) · [Asset provenance](ASSET_LICENSE.md). Independent AI-assisted portfolio project, not client work.
