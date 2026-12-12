"""Regression checks for the editorial workflow. Run python3 -m unittest discover -s tests."""
import json
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import build
from tools import cards, versions


class Rechecks(unittest.TestCase):
    def test_due_date_is_a_reminder(self):
        page = {"slug": "sample", "recheck": "2026-12-15"}
        self.assertEqual(build.recheck_notes(page, date(2026, 12, 14)), ([], []))
        for day in (15, 16):
            errors, notes = build.recheck_notes(page, date(2026, 12, day))
            self.assertFalse(errors)
            self.assertIn("2026-12-15", notes[0])

    def test_published_promise_requires_matching_date(self):
        page = {"slug": "sample", "do": [{"text": "We'll check again by 2 Dec 2026."}]}
        today = date(2026, 12, 1)
        self.assertTrue(build.recheck_notes(page, today)[0])
        for value in ("2026-12-03", "2026-02-31", "20261202", None):
            page["recheck"] = value
            self.assertTrue(build.recheck_notes(page, today)[0])
        page["recheck"] = "2026-12-02"
        self.assertEqual(build.recheck_notes(page, today), ([], []))


class Versions(unittest.TestCase):
    def test_help_and_invalid_flags_never_start_a_refresh(self):
        for flag, code in [("--help", 0), ("--chec", 2)]:
            with (patch("sys.argv", ["versions.py", flag]), patch("sys.stderr"),
                  patch("sys.stdout"), patch.object(versions, "DIR") as directory,
                  self.assertRaises(SystemExit) as result):
                versions.main()
            self.assertEqual(result.exception.code, code)
            directory.glob.assert_not_called()


class Cards(unittest.TestCase):
    def test_failed_render_preserves_previous_card_and_manifest(self):
        def render(cmd, **kwargs):
            dest = Path(cmd[cmd.index("--screenshot") + 1])
            dest.write_bytes(b"\x89PNG\r\n\x1a\n")
            if timeout:
                raise subprocess.TimeoutExpired(cmd, 120)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = root / "default.png"
            manifest = root / "cards.json"
            old.write_bytes(b"old card")
            manifest.write_text('{"default":"previous"}')
            with (patch.multiple(cards, ROOT=root, OUT=root),
                  patch.object(cards, "find_browser", return_value="firefox"),
                  patch.object(cards, "documents", return_value={"default": "new"}),
                  patch.object(subprocess, "run", side_effect=render)):
                for timeout in (True, False):
                    with self.assertRaises(subprocess.TimeoutExpired if timeout else SystemExit):
                        cards.main()
                    self.assertEqual(old.read_bytes(), b"old card")
                    self.assertEqual(json.loads(manifest.read_text()), {"default": "previous"})
                    self.assertEqual(set(root.iterdir()), {manifest, old})
