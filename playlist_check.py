"""Read-only playlist file check for a trusted, closed Aeri library snapshot."""
import argparse
import json
import os
import queue
import sqlite3
import stat
import threading
from collections import Counter
from contextlib import closing
from pathlib import Path


def local_path(raw):
    if not isinstance(raw, bytes) or b"\0" in raw:
        raise ValueError("Expected a native Aeri path blob")
    path = Path(os.fsdecode(raw))
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Use a snapshot from this OS with absolute local paths")
    return path


def snapshot(db):
    for suffix in ("-wal", "-journal", "-shm"):
        try:
            os.lstat(str(db) + suffix)
        except FileNotFoundError:
            continue
        raise ValueError("Database sidecar present. Use a closed, consistent backup.")
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        roots = {local_path(row[0]) for row in con.execute("SELECT path FROM root")}
        entries = [(i, name, local_path(path)) for i, name, path in con.execute("""
            SELECT p.id, p.name, t.path FROM playlist_entry e
            LEFT JOIN playlist p ON p.id=e.playlist_id
            LEFT JOIN track t ON t.id=e.track_id
            ORDER BY p.position, p.id, e.position, e.id
        """)]
        if any(i is None or not isinstance(name, str) for i, name, _ in entries):
            raise ValueError("Invalid playlist reference")
        queued = [local_path(row[0]) for row in con.execute("""
            SELECT t.path FROM queue q LEFT JOIN track t ON t.id=q.track_id
            WHERE q.track_id IS NOT NULL
        """)]
    return roots, entries, queued


def probe(path, roots, folders):
    try:
        if stat.S_ISREG(path.stat().st_mode):
            return None
    except (FileNotFoundError, NotADirectoryError):
        pass
    place = next((p for p in path.parents if p in roots), path.parent)
    if place not in folders:
        try:
            with os.scandir(place) as children:
                folders[place] = next(children, None) is not None
        except (FileNotFoundError, NotADirectoryError):
            folders[place] = False
    return ("gone", path) if folders[place] else ("unavailable or empty", place)


def audit(db):
    roots, entries, queued = snapshot(db)
    results, folders = {}, {}
    for path in [p for _, _, p in entries] + queued:
        if path not in results:
            try:
                results[path] = probe(path, roots, folders)
            except OSError:
                results[path] = ("unknown", path)

    counts = Counter((i, name, results[p]) for i, name, p in entries if results[p])
    lines = []
    code = 0
    for (i, name, (reason, location)), n in counts.items():
        code = max(code, 2 if reason == "unknown" else 1)
        count = f" ({n} entries)" if n > 1 else " (1 entry)"
        lines.append(f"[{i}] {json.dumps(name, ensure_ascii=False)}: {reason}: "
                     f"{json.dumps(str(location), ensure_ascii=False)}{count}")
    return lines, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=
        "Lists gone files and counts unavailable folders per playlist. Exit 0 clean, 1 findings, 2 incomplete.")
    parser.add_argument("database", type=Path)
    parser.add_argument("--timeout", type=float, default=30, help="overall time limit in seconds")
    args = parser.parse_args(argv)
    if not 0 < args.timeout <= threading.TIMEOUT_MAX:
        parser.error("Choose a positive, finite timeout")
    answer = queue.Queue()

    def worker():
        try:
            answer.put(audit(args.database.resolve(strict=True)))
        except Exception as exc:
            answer.put(exc)

    threading.Thread(target=worker, daemon=True).start()
    try:
        result = answer.get(timeout=args.timeout)
    except queue.Empty:
        parser.error("Check timed out. No complete result.")
    if isinstance(result, Exception):
        parser.error(str(result))
    lines, code = result
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
