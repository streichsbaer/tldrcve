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
    def test_incident_headings_use_type_and_disclosure_date_even_with_cves(self):
        for path in (build.ROOT / "content").glob("*.json"):
            page = json.loads(path.read_text())
            if not build.is_incident(page):
                continue
            with self.subTest(slug=page["slug"]):
                self.assertIn(page["slug"], cards.INCIDENT_TYPES)
                label = cards.INCIDENT_TYPES[page["slug"]]
                heading = f"{label} · {build.long_date(page['disclosed'])}".upper()
                self.assertIn(f'<div class="ids">{heading}</div>', cards.page_card(page))

    def test_incident_labels_do_not_replace_vulnerability_ids(self):
        page = {"slug": "example", "name": "Example", "tile_line": "Example", "verdict": "if",
                "status": {"scare": 2.5}, "disclosed": "2026-12-01", "cves": ["CVE-2026-12345"]}
        self.assertIn('<div class="ids">CVE-2026-12345</div>', cards.page_card(page))
        self.assertIn('<div class="ids">No CVE yet</div>', cards.page_card({**page, "cves": []}))
        self.assertIn('<div class="ids">SECURITY INCIDENT · 1 DEC 2026</div>',
                      cards.page_card({**page, "kind": "incident"}))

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


class Insights(unittest.TestCase):
    def test_home_features_newest_insight_and_links_to_archive(self):
        newest = build.INSIGHTS[0]
        with patch.object(build, "INSIGHTS", [newest, {**newest, "slug": "older"}]):
            output = build.home_insights()
        self.assertIn('href="/insights/"', output)
        self.assertIn(f'href="/insights/{newest["slug"]}/"', output)
        self.assertNotIn('/insights/older/', output)
        self.assertIn(f'<mark>{newest["figure"]["stat"]}</mark>', output)
        self.assertIn(f'datetime="{newest["published"]}"', output)

    def test_home_without_figures_or_articles(self):
        with patch.object(build, "INSIGHTS", []):
            self.assertEqual(build.home_insights(), "")
        with patch.object(build, "INSIGHTS", [{"slug": "example", "published": "2026-12-13",
                                              "title": "A & B", "headline": "A < B"}]):
            output = build.home_insights()
        self.assertNotIn("<mark>", output)
        self.assertIn("A &amp; B", output)
        self.assertIn("A &lt; B", output)

    def test_social_card_uses_figure_data_when_available(self):
        article = {"headline": "Example", "card_line": "A summary", "snapshot": "2026-12-12"}
        self.assertEqual(cards.insight_card(article),
                         cards.text_card("tldrcve.com/insights", "Insights", "Example", "A summary"))
        article["figure"] = {"stat": "75%", "title": "of entries matched",
                             "rows": [["A & B", 1200], ["Neither", 400]]}
        output = cards.insight_card(article)
        self.assertIn('<span class="kick">INSIGHTS</span><span class="url">', output)
        self.assertIn("<h1>75%</h1>", output)
        self.assertIn("<time>12 Dec 2026</time>", output)
        self.assertIn('<span style="flex:1200">1,200</span>', output)
        self.assertIn('<span>A &amp; B</span><span>Neither</span>', output)

    def test_index_and_method_links(self):
        overview = build.insights_page()
        self.assertIn('data-list-filter', overview)
        self.assertIn('href="/how-we-rate/#insights"', overview)
        self.assertIn('data-tabpanel="insights" id="insights"', build.how_page())
        for article in build.INSIGHTS:
            self.assertIn(f'href="/insights/{article["slug"]}/"', overview)
            self.assertIn(f'data-disclosed="{article["published"]}"', overview)

    def test_chart_values_are_in_html_without_scripts(self):
        article = build.INSIGHTS[0]
        output = build.insight_page(article)
        self.assertIn('id="sources"', output)
        self.assertIn(f'href="/insights/{article["slug"]}.json"', output)
        for section in article["sections"]:
            for chart in section.get("charts", []):
                for label, count in chart["rows"]:
                    self.assertIn(f'<strong>{count:,}</strong>', output)
        self.assertNotIn('style="', output)

    def test_invalid_source_and_chart(self):
        article = build.INSIGHTS[0]
        self.assertEqual(build.insight_checks([article]), [])
        self.assertTrue(build.insight_checks([article, article]))
        self.assertTrue(build.insight_checks([{**article, "cite": [0]}]))
        self.assertTrue(build.insight_checks([{**article, "sources": []}]))
        section = {**article["sections"][0], "charts": [{"title": "Test", "rows": [["Example", -1]]}]}
        self.assertTrue(build.insight_checks([{**article, "sections": [section]}]))
