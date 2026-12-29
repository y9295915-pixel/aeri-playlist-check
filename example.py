"""Generate an isolated test library and run the CLI on it."""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture(base, migrations=None):
    folder = base / "Music"
    folder.mkdir()
    (folder / "present.mp3").touch()
    paths = [folder / "present.mp3", folder / "lost.mp3", folder / "USB" / "a.mp3",
             folder / "USB" / "b.mp3", base / "outside.mp3", base / "queue-only.mp3"]
    db = base / "library.db"
    con = sqlite3.connect(db)
    with con:
        if migrations:
            for script in sorted(migrations.glob("*.sql")):
                con.executescript(script.read_text(encoding="utf8"))
        else:
            con.executescript("""
                CREATE TABLE root(id INTEGER PRIMARY KEY,path BLOB);
                CREATE TABLE track(id INTEGER PRIMARY KEY,path BLOB,size,mtime_ns,missing);
                CREATE TABLE playlist(id INTEGER PRIMARY KEY,name,position);
                CREATE TABLE playlist_entry(id INTEGER PRIMARY KEY,playlist_id,position,track_id);
                CREATE TABLE queue(position INTEGER PRIMARY KEY,entry_id,track_id);
            """)
        con.executemany("INSERT INTO root(path) VALUES (?)",
                        [(os.fsencode(folder),), (os.fsencode(folder / "USB"),)])
        con.executemany("INSERT INTO track(id,path,size,mtime_ns,missing) VALUES(?,?,0,0,?)",
                        [(i, os.fsencode(p), int(i == 1)) for i, p in enumerate(paths, 1)])
        con.execute("INSERT INTO playlist(id,name,position) VALUES (1,'Mix',0),(2,'Road',1)")
        con.executemany("INSERT INTO playlist_entry(playlist_id,position,track_id) VALUES(?,?,?)",
                        [(1,i,i) for i in range(1,6)] + [(2,1,2)])
        con.execute("INSERT INTO queue(position,track_id) VALUES(0,6)")
    con.close()
    return db, paths


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        db, _ = fixture(Path(tmp).resolve())
        result = subprocess.run([sys.executable, Path(__file__).with_name("playlist_check.py"), db])
        if result.returncode != 1:
            raise SystemExit("Expected missing tracks")
