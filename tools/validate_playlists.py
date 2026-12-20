#!/usr/bin/env python3
"""
Offline, deterministic validator for OhrwurmOrakel playlists in index.html.

Zero network calls. Verifies:
  1. Valid JS syntax of all <script> blocks in index.html via `node --check`.
  2. Runtime execution of <script> block 1 in `node` to load `PLAYLISTS`, plus
     isolated evaluation of `const PLAYLIST_ICONS = { ... };` from block 2.
  3. 17 active playlists (14 existing + foo-fighters, dj-bobo, queen) with exact
     names and non-fallback ('🎵') PLAYLIST_ICONS entries.
  4. Exact parity between JS runtime `PLAYLISTS` and `check_youtube_links.parse_songs`.
  5. Schema invariants for every song across all playlists (11-char ID, `' - '`
     separator with non-empty artist & song matching `splitTitle()`, int year).
  6. New playlist counts (`foo-fighters == 50`, `queen == 50`, `25 <= dj-bobo <= 35`),
     zero within-playlist duplicate IDs, normalized titles, or base titles.
  7. Cross-playlist `same_song()` collision check: zero collisions involving any
     new playlist, and only the pre-existing `Urw-iutHw5E` baseline allowed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = ROOT / "index.html"
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import check_youtube_links as cyl  # noqa: E402

SCRIPT_RE = re.compile(r"<script(?:\s[^>]*)?>(.*?)</script>", re.DOTALL | re.IGNORECASE)
PLAYLIST_ICONS_RE = re.compile(
    r"(const\s+PLAYLIST_ICONS\s*=\s*\{.*?\};)", re.DOTALL
)
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

EXPECTED_PLAYLIST_COUNT = 17
NEW_PLAYLISTS = {
    "foo-fighters": {"name": "Foo Fighters", "min": 50, "max": 50},
    "dj-bobo": {"name": "DJ BoBo", "min": 25, "max": 35},
    "queen": {"name": "Queen", "min": 50, "max": 50},
}
BASELINE_ALLOWED_DUPES = {"Urw-iutHw5E"}


def js_split_title(full_title: str) -> tuple[str, str]:
    """Mirror `splitTitle(fullTitle)` in index.html."""
    parts = full_title.split(" - ")
    if len(parts) < 2:
        return "", full_title
    return parts[0], " - ".join(parts[1:])


def base_song_title(song_title: str) -> str:
    """Strip trailing parenthetical suffixes repeatedly and normalize."""
    stripped = song_title.strip()
    while True:
        nxt = re.sub(r"\s*\([^()]*\)\s*$", "", stripped).strip()
        if nxt == stripped:
            break
        stripped = nxt
    return cyl.normalize(stripped)


def same_song(x: dict, y: dict) -> bool:
    """Mirror `same_song(x, y)` from tools/check_youtube_links.py."""
    a = f"{x['artist']} {re.sub(r'[(].*?[)]', '', x['song'])}"
    b = f"{y['artist']} {re.sub(r'[(].*?[)]', '', y['song'])}"
    return cyl.coverage(a, b) >= 0.6 and cyl.coverage(b, a) >= 0.6


def run_node_check(script_code: str, label: str, tmpdir: Path) -> None:
    tmp_file = tmpdir / f"{label}.js"
    tmp_file.write_text(script_code, encoding="utf-8")
    proc = subprocess.run(
        ["node", "--check", str(tmp_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"node --check failed for {label}:\n{proc.stderr or proc.stdout}"
        )


def eval_playlists_in_node(block1: str, tmpdir: Path) -> list[dict]:
    runner = tmpdir / "eval_playlists.js"
    runner.write_text(
        block1 + "\nprocess.stdout.write(JSON.stringify(PLAYLISTS));\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["node", str(runner)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Failed to execute <script> block 1 in node:\n{proc.stderr or proc.stdout}"
        )
    return json.loads(proc.stdout)


def eval_playlist_icons_in_node(block2: str, tmpdir: Path) -> dict[str, str]:
    m = PLAYLIST_ICONS_RE.search(block2)
    if not m:
        raise AssertionError("Could not find `const PLAYLIST_ICONS = { ... };` in <script> block 2")
    snippet = m.group(1)
    runner = tmpdir / "eval_icons.js"
    runner.write_text(
        snippet + "\nprocess.stdout.write(JSON.stringify(PLAYLIST_ICONS));\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["node", str(runner)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Failed to evaluate PLAYLIST_ICONS in node:\n{proc.stderr or proc.stdout}"
        )
    return json.loads(proc.stdout)


def validate() -> list[str]:
    errors: list[str] = []

    if not HTML_PATH.exists():
        raise AssertionError(f"Missing {HTML_PATH}")

    html_text = HTML_PATH.read_text(encoding="utf-8")
    scripts = SCRIPT_RE.findall(html_text)
    if len(scripts) != 2:
        raise AssertionError(f"Expected 2 <script> blocks in index.html, found {len(scripts)}")

    with tempfile.TemporaryDirectory() as td:
        tmpdir = Path(td)
        for idx, code in enumerate(scripts, 1):
            run_node_check(code, f"script_{idx}", tmpdir)

        playlists = eval_playlists_in_node(scripts[0], tmpdir)
        icons = eval_playlist_icons_in_node(scripts[1], tmpdir)

    # 1. Playlist count and new playlist metadata + icons
    if len(playlists) != EXPECTED_PLAYLIST_COUNT:
        errors.append(
            f"Expected {EXPECTED_PLAYLIST_COUNT} active playlists, found {len(playlists)}"
        )

    by_pid = {}
    for pl in playlists:
        pid = pl.get("id")
        if pid in by_pid:
            errors.append(f"Duplicate playlist id in PLAYLISTS: {pid!r}")
        by_pid[pid] = pl

    for pid, spec in NEW_PLAYLISTS.items():
        if pid not in by_pid:
            errors.append(f"Missing new playlist id {pid!r} in PLAYLISTS")
            continue
        pl = by_pid[pid]
        if pl.get("name") != spec["name"]:
            errors.append(
                f"Playlist {pid!r} name mismatch: expected {spec['name']!r}, got {pl.get('name')!r}"
            )
        icon = icons.get(pid)
        if not icon or icon == "🎵":
            errors.append(
                f"PLAYLIST_ICONS[{pid!r}] missing or using fallback '🎵': {icon!r}"
            )

    # 2. Parity with check_youtube_links.parse_songs()
    parsed_songs = cyl.parse_songs(HTML_PATH)
    js_flat = []
    for pl in playlists:
        for song in pl.get("songs", []):
            js_flat.append({
                "playlist_id": pl.get("id"),
                "playlist": pl.get("name"),
                "id": song.get("id"),
                "title": song.get("title"),
                "year": song.get("year"),
            })

    if len(js_flat) != len(parsed_songs):
        errors.append(
            f"Parity mismatch: JS PLAYLISTS has {len(js_flat)} songs, "
            f"check_youtube_links.parse_songs() has {len(parsed_songs)} songs"
        )
    else:
        for idx, (js_s, py_s) in enumerate(zip(js_flat, parsed_songs)):
            for field in ("playlist_id", "playlist", "id", "title", "year"):
                if js_s[field] != py_s[field]:
                    errors.append(
                        f"Parity mismatch at index {idx} (line {py_s['line']}) field {field!r}: "
                        f"JS={js_s[field]!r} vs parse_songs={py_s[field]!r}"
                    )

    # 3. Validate all song entries across all playlists
    for pl in playlists:
        pid = pl.get("id", "?")
        for idx, song in enumerate(pl.get("songs", [])):
            sid = song.get("id")
            title = song.get("title")
            year = song.get("year")
            if not isinstance(sid, str) or not YT_ID_RE.match(sid):
                errors.append(f"[{pid} #{idx}] Invalid YouTube ID: {sid!r}")
            if not isinstance(title, str) or " - " not in title:
                errors.append(f"[{pid} #{idx}] Title missing ' - ' separator: {title!r}")
            else:
                artist, song_part = js_split_title(title)
                if not artist.strip() or not song_part.strip():
                    errors.append(
                        f"[{pid} #{idx}] Empty artist or song from splitTitle({title!r}): "
                        f"artist={artist!r}, song={song_part!r}"
                    )
            if type(year) is not int or not (1900 <= year <= 2030):
                errors.append(f"[{pid} #{idx}] Invalid integer year: {year!r}")

    # 4. New playlist count bounds & within-playlist uniqueness
    for pid, spec in NEW_PLAYLISTS.items():
        if pid not in by_pid:
            continue
        songs = by_pid[pid].get("songs", [])
        n = len(songs)
        if not (spec["min"] <= n <= spec["max"]):
            errors.append(
                f"[{pid}] Song count {n} outside expected range [{spec['min']}, {spec['max']}]"
            )

        seen_ids: dict[str, int] = {}
        seen_norm_titles: dict[str, int] = {}
        seen_base_titles: dict[str, int] = {}

        for idx, song in enumerate(songs):
            sid = song["id"]
            title = song["title"]
            year = song["year"]
            if type(year) is int and not (1970 <= year <= 2026):
                errors.append(f"[{pid} #{idx}] Year {year} outside [1970, 2026]")

            if sid in seen_ids:
                errors.append(
                    f"[{pid}] Duplicate video ID {sid!r} at indices {seen_ids[sid]} and {idx}"
                )
            else:
                seen_ids[sid] = idx

            norm_t = cyl.normalize(title)
            if norm_t in seen_norm_titles:
                errors.append(
                    f"[{pid}] Duplicate normalized title {norm_t!r} ({title!r}) "
                    f"at indices {seen_norm_titles[norm_t]} and {idx}"
                )
            else:
                seen_norm_titles[norm_t] = idx

            _, song_part = js_split_title(title)
            base_t = base_song_title(song_part)
            if base_t in seen_base_titles:
                errors.append(
                    f"[{pid}] Duplicate base song title {base_t!r} ({title!r}) "
                    f"at indices {seen_base_titles[base_t]} and {idx}"
                )
            else:
                seen_base_titles[base_t] = idx

    # 5. Cross-playlist same_song() collision check
    songs_by_id: dict[str, list[dict]] = {}
    for s in parsed_songs:
        songs_by_id.setdefault(s["id"], []).append(s)

    dupes = {
        vid: lst
        for vid, lst in songs_by_id.items()
        if any(not same_song(lst[0], other) for other in lst[1:])
    }

    for vid, lst in sorted(dupes.items()):
        involved_pids = {s["playlist_id"] for s in lst}
        touches_new = bool(involved_pids & set(NEW_PLAYLISTS))
        if touches_new or vid not in BASELINE_ALLOWED_DUPES:
            desc = "; ".join(f"{s['playlist_id']}:Z.{s['line']} {s['title']}" for s in lst)
            errors.append(f"Cross-playlist same_song() collision for {vid}: {desc}")

    return errors


def main() -> int:
    try:
        errors = validate()
    except Exception as exc:
        print(f"VALIDATION ERROR: {exc}", file=sys.stderr)
        return 1

    if errors:
        print(f"VALIDATION FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    parsed = cyl.parse_songs(HTML_PATH)
    counts: dict[str, int] = {}
    for s in parsed:
        counts[s["playlist_id"]] = counts.get(s["playlist_id"], 0) + 1

    print(
        f"OK: {len(counts)} playlists, {len(parsed)} total songs validated "
        f"(foo-fighters={counts.get('foo-fighters')}, "
        f"dj-bobo={counts.get('dj-bobo')}, "
        f"queen={counts.get('queen')}; "
        f"node --check passed; JS/parse_songs parity 100%; 0 new collisions)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
