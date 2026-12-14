"""Regression tests for the copy that reaches readers."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build
from tools import cards


class Voice(unittest.TestCase):
    def test_contrast_is_a_review_note_for_pages_and_cards(self):
        for kind in ("page", "social card"):
            with self.subTest(kind=kind), patch("sys.stdout", new_callable=io.StringIO) as notes:
                build.check_voice({"sample": "<p>It&#39;s not <b>X</b>. It’s Y.</p>"}, kind)
                self.assertIn(f"{kind} sample: review the contrast", notes.getvalue())
        with patch("sys.stdout", new_callable=io.StringIO) as notes:
            build.check_voice({"sample": "Update Office, not just Windows."}, "page")
            build.check_voice({"sample": "<summary>Why it isn't urgent</summary><p>A fix exists, but check the version.</p>"}, "page")
            self.assertEqual(notes.getvalue(), "")

    def test_copy_and_html_entities(self):
        for dash in ("\u2014", "\u2e3a", "\u2e3b", "\ufe31", "\ufe58", "&mdash;", "&#8212;", "&#x2014;"):
            with self.subTest(dash=dash), self.assertRaisesRegex(SystemExit, "line 2: no em dashes"):
                build.check_voice({"example": f"<h1>Example</h1>\n<p>Check{dash}update.</p>"}, "page")
        build.check_voice({"example": "7\u201313 Dec. CVE-2026-146431. Internet-facing systems."}, "page")

    def test_article_template_cannot_replace_previous_site_with_bad_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            out.mkdir()
            previous = out / "index.html"
            previous.write_text("previous")
            with (patch.multiple(build, OUT=out, PAGES={}, ROUNDUP_OF={}),
                  patch.object(build, "insight_page", return_value="<p>Check\u2014update.</p>"),
                  patch("sys.argv", ["build.py"]), patch("sys.stdout", new_callable=io.StringIO),
                  self.assertRaisesRegex(SystemExit, "page insights/.*no em dashes")):
                build.main()
            self.assertEqual(previous.read_text(), "previous")

    def test_card_template_stops_both_render_and_build(self):
        with (patch.object(cards, "default_card", return_value="<h1>Update&mdash;now</h1>"),
              patch.object(cards, "find_browser") as browser):
            with self.assertRaisesRegex(SystemExit, "social card default"):
                cards.main()
            browser.assert_not_called()
            with self.assertRaisesRegex(SystemExit, "social card default"):
                cards.expected_keys([])
