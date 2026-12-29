import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from example import fixture
from playlist_check import audit


class Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        upstream = os.environ.get("AERI_MIGRATIONS")
        directory = Path(upstream) if upstream else None
        if directory:
            self.assertEqual(len(list(directory.glob("*.sql"))), 10)
        self.db, self.paths = fixture(self.base, directory)

    def cli(self):
        return subprocess.run([sys.executable, Path(__file__).with_name("playlist_check.py"),
                               self.db], capture_output=True, timeout=5)

    def test_report(self):
        before = self.db.read_bytes()
        result = self.cli()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count(b"lost.mp3"), 2)
        self.assertIn(b"outside.mp3", result.stdout)
        self.assertIn(b"USB", result.stdout)
        self.assertIn(b"2 entries", result.stdout)
        for name in (b"present.mp3", b"queue-only", b"a.mp3", b"b.mp3"):
            self.assertNotIn(name, result.stdout)
        self.assertEqual(self.db.read_bytes(), before)

    def test_empty_and_return(self):
        folder = self.paths[2].parent
        folder.mkdir()
        self.assertIn(b"2 entries", self.cli().stdout)
        self.paths[2].touch()
        self.assertIn(b"b.mp3", self.cli().stdout)
        for p in self.paths[:5]:
            p.touch()
        self.assertEqual(self.cli().returncode, 0)

    def test_queue_probed(self):
        from playlist_check import probe
        with patch("playlist_check.probe", wraps=probe) as calls:
            audit(self.db)
        self.assertEqual({c.args[0] for c in calls.call_args_list}, set(self.paths))
        self.assertEqual(calls.call_count, 6)

    def test_moved(self):
        con = sqlite3.connect(self.db)
        con.execute("UPDATE track SET path=? WHERE id=2", (os.fsencode(self.base/"new.mp3"),))
        con.commit()
        con.close()
        result = self.cli()
        self.assertIn(b"new.mp3", result.stdout)
        self.assertNotIn(b"lost.mp3", result.stdout)

    def test_io_errors(self):
        with patch("playlist_check.probe", side_effect=PermissionError):
            lines, code = audit(self.db)
        self.assertEqual(code, 2)
        self.assertNotIn("gone", str(lines))

    def test_wal_rejected(self):
        Path(str(self.db)+"-wal").touch()
        self.assertEqual(self.cli().returncode, 2)

    def test_stalled_worker(self):
        script = """import playlist_check as p, time, sys
p.probe=lambda *args: time.sleep(30)
sys.exit(p.main([sys.argv[1], '--timeout', '0.2']))"""
        result = subprocess.run([sys.executable, "-c", script, self.db], timeout=4,
                                cwd=Path(__file__).resolve().parent, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"timed out", result.stderr)

    def test_duplicate_entries(self):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO playlist_entry(playlist_id,position,track_id) VALUES(1,6,2)")
        con.commit()
        con.close()
        lines, code = audit(self.db)
        self.assertEqual(code, 1)
        self.assertEqual(sum("2 entries" in line for line in lines), 2)

    def test_dangling_reference(self):
        con = sqlite3.connect(self.db)
        con.execute("DELETE FROM track WHERE id=2")
        con.commit()
        con.close()
        self.assertEqual(self.cli().returncode, 2)

    def test_outside_empty_folder(self):
        outside = self.base / "Other"
        outside.mkdir()
        con = sqlite3.connect(self.db)
        con.execute("UPDATE track SET path=? WHERE id=5", (os.fsencode(outside/"single.mp3"),))
        con.commit()
        con.close()
        lines, _ = audit(self.db)
        self.assertTrue(any("Other" in line and "unavailable" in line for line in lines))
        (outside / "keep").touch()
        lines, _ = audit(self.db)
        self.assertTrue(any("single.mp3" in line and "gone" in line for line in lines))
