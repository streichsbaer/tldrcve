"""Regression checks for the editorial workflow. Run python3 -m unittest discover -s tests."""
import html
import json
import re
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


class IncidentDates(unittest.TestCase):
    def test_timeline_and_kev_show_year_for_older_dates(self):
        page = json.loads((build.ROOT / "content/hmrc-breach.json").read_text())
        with patch.object(build, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 19)
            self.assertIn("since 10 Feb 2022)", build.checklist(page))
            timeline = build.timeline_pane(page)
            self.assertIn('datetime="2023-09-01">1 Sep 2023</time>', timeline)
            self.assertIn('datetime="2026-12-18">18 Dec</time>', timeline)
            clock.today.return_value = date(2027, 1, 1)
            self.assertIn('datetime="2026-12-18">18 Dec 2026</time>', build.timeline_pane(page))


class IncidentEvidence(unittest.TestCase):
    def test_possible_exposure_and_reported_entry_are_explicit_and_scoped(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        checks = page["incident"]["checks"]
        checks["taken"]["state"] = "possible"
        checks["entry"]["state"] = "reported"
        rendered = build.checklist(page)
        self.assertIn("Data exposure possible, theft unconfirmed", rendered)
        self.assertNotIn("Data exposed;", rendered)
        self.assertIn("Reported entry point remains unconfirmed", rendered)
        self.assertIn("Entry point reported", build.badge(page, lg=True))
        self.assertFalse(any("incident.checks" in w for w in build.editor_checks([page])))
        checks["taken"]["state"] = "part"
        checks["entry"]["state"] = "part"
        self.assertIn("Data exposed;", build.checklist(page))
        self.assertIn("Entry point named", build.badge(page, lg=True))
        checks["taken"]["state"] = "reported"
        checks["entry"]["state"] = "possible"
        checks["reach"] = {"state": "possible", "cite": [1]}
        warnings = build.editor_checks([page])
        for key in ("entry", "taken", "reach"):
            self.assertTrue(any(f"incident.checks.{key}" in w for w in warnings))

    def test_unconfirmed_is_distinct_from_partial_or_failed_containment(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        checks = page["incident"]["checks"]
        for state, label in (("unknown", "Containment unconfirmed"), ("part", "Partly contained"),
                             ("no", "Not contained"), ("yes", "Attackers shut out")):
            with self.subTest(state=state):
                checks["contained"]["state"] = state
                rendered = build.checklist(page)
                self.assertIn(label, rendered)
                self.assertFalse(any("incident.checks" in w for w in build.editor_checks([page])))
                if state == "unknown":
                    self.assertIn("Unknown: ", rendered)
                    self.assertNotIn("Partly contained", rendered)

    def test_unknown_reach_and_reported_containment_are_distinct(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        checks = page["incident"]["checks"]
        checks["reach"] = {"state": "unknown", "cite": [1]}
        checks["contained"] = {"state": "reported", "cite": [1]}
        rendered = build.checklist(page)
        self.assertIn("Further impact unknown", rendered)
        self.assertIn("Company reports containment", rendered)
        self.assertIn("Reported: </span><span>Company reports containment", rendered)
        self.assertIn("Unknown: </span><span>Further impact unknown", rendered)
        self.assertNotIn("May have reached others", rendered)
        self.assertNotIn("Attackers shut out", rendered)
        self.assertNotIn("Containment unconfirmed", rendered)
        self.assertFalse(any("incident.checks" in w for w in build.editor_checks([page])))
        checks["reach"]["state"] = "part"
        self.assertIn("May have reached others", build.checklist(page))
        checks["reach"]["state"] = "reported"
        self.assertTrue(any("incident.checks.reach" in w for w in build.editor_checks([page])))

    def test_mynaportal_containment_names_the_agency(self):
        page = json.loads((build.ROOT / "content/mynaportal.json").read_text())
        page["incident"]["checks"]["contained"]["state"] = "reported"
        rendered = build.checklist(page)
        self.assertIn("Reported: </span><span>Agency reports containment", rendered)
        self.assertNotIn("Company reports containment", rendered)
        other = build.checklist({**page, "slug": "other-incident"})
        self.assertIn("Company reports containment", other)
        self.assertNotIn("Agency reports containment", other)
        page["incident"]["checks"]["contained"]["state"] = "unknown"
        self.assertIn("Containment unconfirmed", build.checklist(page))

    def test_unknown_and_reported_states_require_evidence(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        for key, state in (("reach", "unknown"), ("contained", "reported")):
            with self.subTest(key=key):
                page["incident"]["checks"][key] = {"state": state, "cite": []}
                self.assertTrue(any(f"incident.checks.{key}" in w for w in build.editor_checks([page])))

    def test_unknown_entry_is_invalid_and_unknown_containment_requires_evidence(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        checks = page["incident"]["checks"]
        checks["entry"]["state"] = "unknown"
        checks["contained"] = {"state": "unknown", "cite": []}
        warnings = build.editor_checks([page])
        for key in ("entry", "contained"):
            self.assertTrue(any(f"incident.checks.{key}" in w for w in warnings))


class Urgency(unittest.TestCase):
    def test_public_exploit_does_not_imply_attacks(self):
        c = {"status": {"scare": 3.2, "attacks": "none", "exploit": "public"}}
        self.assertEqual(build.zone_for(c), ("Drop everything", "Working exploit code is public. Patch now."))
        c["status"]["attacks"] = "seen"
        self.assertEqual(build.zone_for(c), build.zone(3.2))


class Versions(unittest.TestCase):
    def test_grafana_card_shows_six_supported_lines(self):
        lines = [dict(key=k, line=k, latest=k + ".1") for k in ("13.4", "13.3", "13.2", "13.1", "13.0", "12.4")]
        product = dict(id="grafana", name="Grafana", lines=lines)
        card = cards.product_card(product, 1)
        for line in lines:
            self.assertIn(line["latest"], card)
        self.assertNotIn("+1 more", card)
        self.assertIn("+1 more", cards.product_card(dict(product, id="sample"), 1))

    def test_scheduled_release_keeps_all_builds_visible_until_verified(self):
        lines = [dict(key=k, line=k, latest=k + ".12") for k in ("8.6", "8.5", "8.4", "8.3", "8.2")]
        pending = {"line": "8.2 to 8.6", "keys": [l["key"] for l in lines], "pages": ["notice"],
                   "expected": "2026-12-17", "note": "Security release planned."}
        v = {"id": "php", "name": "PHP", "lines": lines,
             "unfixed": [pending, {"line": "8.1 and older", "pages": ["previous"], "note": "Unsupported."}]}
        card = cards.product_card(v, 2)
        self.assertIn("Current builds · Fixes due 17 Dec 2026", card)
        self.assertIn("8.1 and older</span><b>No fix", card)
        self.assertNotIn("more", card)
        self.assertEqual(card.count('class="chip pending"'), 5)
        self.assertEqual(build.safe_lines(v), [])
        self.assertIn("Due 17 Dec", build.version_rows(v, False))
        self.assertEqual(build.release_card_checks(v, card), [])
        for broken in (card.replace("8.2.12", ""), card.replace("chip pending", "chip fixed"),
                       card.replace("17 Dec 2026", ""), card + card):
            self.assertTrue(build.release_card_checks(v, broken))
        pending["keys"].remove("8.6")
        lines[0]["latest"] = "8.6.13"
        card = cards.product_card(v, 2)
        self.assertIn('class="chip fixed"><span>8.6</span><b>8.6.13</b>', card)
        self.assertEqual(card.count('class="chip pending"'), 4)
        self.assertEqual(build.safe_lines(v), lines[:1])
        v["unfixed"].remove(pending)
        card = cards.product_card(v, 2)
        self.assertEqual(card.count('class="chip fixed"'), 5)
        self.assertNotIn("Fixes due", card)
        self.assertNotIn("more", card)

    def test_scheduled_fix_requires_branches_and_matching_announcement(self):
        gap = {"line": "2", "keys": ["2"], "pages": ["notice"], "expected": "2026-12-17"}
        v = {"id": "sample", "lines": [{"key": "2", "latest": "2.1"}], "unfixed": [gap]}
        notice = {"slug": "notice", "do": [{"pending": {"expected": "2026-12-17"}}]}
        with patch.object(build, "VERSIONS", {"sample": v}):
            self.assertEqual(build.versions_checks([notice]), [])
            for change in ({"keys": []}, {"expected": None}, {"expected": "2026-12-18"}):
                with patch.dict(gap, change):
                    self.assertIn("scheduled fixes", build.versions_checks([notice])[0])

    def test_kernel_card_groups_releases_with_the_same_open_issues(self):
        v = {"id": "linux-kernel", "name": "Linux kernel", "checked": "2026-12-17",
             "lines": [{"key": line, "line": line, "latest": version}
                       for line, version in [("Debian 13", "6.12.1"), ("Debian 12", "6.1.1"),
                                             ("Ubuntu 24.04", "6.8.2"), ("Ubuntu 22.04", "5.15.2"),
                                             ("RHEL 9", "5.14.2")]],
             "unfixed": [{"keys": ["Ubuntu 24.04", "Ubuntu 22.04"], "pages": ["a"], "unconfirmed": True},
                         {"keys": ["Ubuntu 24.04", "Ubuntu 22.04", "Debian 12"], "pages": ["b"]},
                         {"keys": ["RHEL 9", "Debian 12"], "pages": ["b"]}]}
        card = cards.product_card(v, 3)
        self.assertIn("6.12.1</span><b>All 3 fixed", card)
        self.assertIn("6.1.1</span><b>1 open", card)
        self.assertIn("22.04 · 24.04</span><b>2 open", card)
        self.assertIn("9</span><b>1 open", card)
        self.assertNotIn("more", card)
        self.assertEqual(card.count('class="chip fixed"'), 1)

    def test_unverified_download_is_withheld_from_safe_releases(self):
        v = {"id": "sample", "name": "Sample", "checked": "2026-12-20",
             "lines": [{"key": "7.2", "line": "7.2", "latest": "7.2.12"}],
             "unfixed": [{"line": "7.2", "keys": ["7.2"], "pages": ["notice"],
                          "download_unverified": True, "note": "Ask the vendor for 7.2.13."}]}
        with patch.object(build, "VERSIONS", {"sample": v}):
            data = build.version_data("sample", [])
            self.assertEqual(data["lines"], [])
            self.assertTrue(data["unfixed"][0]["download_unverified"])
            self.assertIn("Download unverified", build.version_rows(v, False))
            self.assertNotIn("7.2.12", build.versions_embed(["sample"], "notice"))
            self.assertIn('class="chip pending"><span>7.2</span><b>7.2.12</b>', cards.product_card(v, 1))

    def test_related_advisory_keeps_first_fix_but_withholds_the_build(self):
        other = "GHSA-2222-3333-4444"
        gap = {"line": "Notifications", "keys": ["1.4"], "pages": ["folder"],
               "related_ghsa": other, "note": "The bundled app still needs a fix."}
        v = {"id": "sample", "name": "Sample", "filter": "sample", "checked": "2026-12-24",
             "lines": [{"line": "PyPI", "key": "1.4", "latest": "1.4.2"}], "unfixed": [gap]}
        c = {"slug": "folder", "do": [{"versions": ["sample"]}], "verdict": "if",
             "status": {"scare": 2.8}, "fixed_in": {"sample": {"1.4": "1.4.2"}},
             "ghsa": ["GHSA-5555-6666-7777"],
             "sources": [{"url": "https://github.com/example/sample/security/advisories/" + other}]}
        with patch.object(build, "VERSIONS", {"sample": v}):
            self.assertEqual(build.versions_checks([c]), [])
            data = build.page_data(c)
            self.assertEqual(data["fixed_in"]["sample"]["1.4"], "1.4.2")
            self.assertEqual(data["safe_versions"][0]["lines"], [])
            self.assertEqual(build.version_data("sample", [c])["lines"], [])
            self.assertNotIn("1.4.2", build.versions_embed(["sample"], "folder"))
            self.assertNotIn("1.4.2", build.product_search(v, []))
            self.assertIn('class="chip pending"><span>PyPI</span><b>1.4.2</b>', cards.product_card(v, 1))
            v["lines"][0]["latest"] = "1.4.1"
            self.assertIn("older than the fix", build.versions_checks([c])[0])
            v["lines"][0]["latest"] = "1.4.2"
            v["unfixed"].append({**gap, "related_ghsa": None})
            self.assertIn("also marked unfixed", build.versions_checks([c])[0])
            v["unfixed"].pop()
            c["sources"].append({"url": "https://github.com/advisories/" + c["ghsa"][0]})
            c["sources"].append({"url": "https://example.org/advisories/GHSA-8888-9999-cccc"})
            for invalid in (None, "GHSA-8888-9999-cccc", c["ghsa"][0]):
                gap["related_ghsa"] = invalid
                self.assertIn("also marked unfixed", build.versions_checks([c])[0])

    def test_partial_fixes_are_scoped_to_the_brief_and_product(self):
        v = {"id": "sample", "name": "Sample", "filter": "sample", "checked": "2026-12-17",
             "lines": [{"line": name, "key": name, "latest": ver}
                       for name, ver in (("A", "1.1"), ("B", "2.2"))],
             "unfixed": [{"line": "B", "keys": ["B"], "pages": ["partial"],
                          "unconfirmed": True, "note": "Still under review."}]}
        c = {"slug": "partial", "do": [{"versions": ["sample"]}], "verdict": "now",
             "fixed_in": {"sample": {"A": "1.1"}}, "status": {"scare": 3.1}}
        with patch.object(build, "VERSIONS", {"sample": v}):
            self.assertEqual(build.versions_checks([c]), [])
            self.assertIn("2.2", build.versions_embed(["sample"], "other"))
            self.assertNotIn("2.2", build.versions_embed(["sample"], "partial"))
            self.assertEqual([l["key"] for l in build.version_data("sample", [c])["lines"]], ["A"])
            self.assertEqual([l["latest"] for l in build.page_data(c)["safe_versions"][0]["lines"]], ["1.1"])
            rows = build.version_rows(v, False)
            self.assertIn("Unconfirmed", rows)
            self.assertNotIn(">2.2<", rows)
            card = cards.product_card(v, 1)
            self.assertIn("Current builds · Open issues", card)
            self.assertIn('class="chip pending"><span>B</span><b>2.2</b>', card)
            self.assertEqual(build.release_card_checks(v, card), [])
            self.assertNotIn("2.2", build.product_search(v, []))
            self.assertIn("1.1", build.product_search(v, []))
            for line in v["lines"]:
                line["released"] = "2026-12-15"
            with patch.object(build, "WEEKS", []):
                releases = build.week_data("2026-W51", [])["releases"]
                self.assertEqual([r[3]["key"] for r in releases], ["A"])
            c["fixed_in"]["sample"]["B"] = "2.2"
            self.assertIn("also marked unfixed", build.versions_checks([c])[0])
            v["unfixed"][0]["keys"] = ["typo"]
            self.assertIn("unknown unfixed key", build.versions_checks([c])[0])

    def test_help_and_invalid_flags_never_start_a_refresh(self):
        for flag, code in [("--help", 0), ("--chec", 2)]:
            with (patch("sys.argv", ["versions.py", flag]), patch("sys.stderr"),
                  patch("sys.stdout"), patch.object(versions, "DIR") as directory,
                  self.assertRaises(SystemExit) as result):
                versions.main()
            self.assertEqual(result.exception.code, code)
            directory.glob.assert_not_called()


class EvidenceLabels(unittest.TestCase):
    def setUp(self):
        self.page = {"slug": "sample", "name": "Sample", "product": "Test", "tile_line": "Example",
                     "verdict": "now", "cves": [], "disclosed": "2026-12-10", "tldr": "Sample.",
                     "summary": "Example.", "changes": [{"date": "2026-12-15", "text": "Published."}],
                     "status": {"exploit": "none", "attacks": "seen", "scare": 3.5, "kev": None}}

    def test_reported_incident_in_feeds_and_api(self):
        page = json.loads((build.ROOT / "content/abbott-cancer-breach.json").read_text())
        self.assertNotIn("attacks_label", build.index_row(page))
        page["incident"]["checks"]["confirmed"]["state"] = "no"
        page["status"].update(attacks="none", attack_reported=True)
        self.assertFalse(any("attack_reported" in w for w in build.editor_checks([page])))
        label = "Attack reported, confirmation pending"
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            build.write_feed([page], "/incidents", "Incidents", "Reports", weeks=False)
            feed = Path(tmp) / "incidents"
            rss = (feed / "feed.xml").read_text()
            item = json.loads((feed / "feed.json").read_text())["items"][0]
        self.assertIn(label, rss)
        self.assertIn(label, item["tags"])
        self.assertNotIn("Attacks seen in the wild", rss)
        self.assertNotIn("No attacks seen yet", rss)
        self.assertEqual(build.page_data(page)["attacks_label"], label)
        for row in (item["_tldrcve"], build.index_row(page)):
            self.assertEqual(row["attacks"], "none")
            self.assertTrue(row["attack_reported"])
            self.assertEqual(row["attacks_label"], label)

    def test_reported_incident_qualifies_the_meter_and_unknown_entry(self):
        page = json.loads((build.ROOT / "content/keychron-downloads.json").read_text())
        rendered = build.brief(page)
        self.assertIn("Attack reported, confirmation pending", rendered)
        self.assertIn("No confirmed entry point", rendered)
        self.assertNotIn("One organisation hit", rendered)
        self.assertNotIn("How they got in is unknown", rendered)
        del page["status"]["attack_reported"]
        ordinary = build.brief(page)
        self.assertIn("One organisation hit", ordinary)
        self.assertIn("How they got in is unknown", ordinary)

    def test_headlessx_password_warning_follows_the_safe_version(self):
        page = json.loads((build.ROOT / "content/headlessx.json").read_text())
        product = build.VERSIONS["headlessx"]
        warning = product["older"]
        self.assertIn("PostgreSQL", warning)
        self.assertIn(warning, cards.product_card(product, 1))
        self.assertIn(warning, build.versions_embed(["headlessx"]))
        self.assertEqual(warning, build.page_data(page)["safe_versions"][0]["older"])

    def test_reported_attack_is_only_for_unconfirmed_incidents(self):
        for slug, changes in (("abbott-cancer-breach", {"attacks": "none"}),
                              ("keychron-downloads", {"attacks": "seen"}),
                              ("keychron-downloads", {"attempts_only": True}),
                              ("keychron-downloads", {"suspected_attempts": True}),
                              ("onepassword-autofill", {"attacks": "none"}),
                              ("post-quantum", {"attacks": "none"})):
            with self.subTest(slug=slug, changes=changes):
                page = json.loads((build.ROOT / "content" / f"{slug}.json").read_text())
                page["status"].update(attack_reported=True, **changes)
                self.assertTrue(any("attack_reported" in w for w in build.editor_checks([page])))

    def test_attempts_are_qualified_on_page_and_in_feeds(self):
        self.assertIn("Attacks seen in the wild", build.checklist(self.page))
        self.page["status"].update(attacks="none", attempts_only=True)
        self.assertEqual(build.index_row(self.page)["attacks"], "none")
        label = "Probes seen, exploitation unconfirmed"
        self.assertIn(label, build.checklist(self.page))
        self.assertIn(("attacks", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        self.assertTrue(build.index_row(self.page)["attempts_only"])

    def test_lab_findings_are_scoped_across_page_feeds_and_api(self):
        page = json.loads((build.ROOT / "content/7-zip-zs.json").read_text())
        tests = ["CVE-2026-140114", "CVE-2026-140115", "CVE-2026-140116"]
        labels = {"exploit": "Public tests for three flaws, no code execution shown",
                  "attacks": "No attacks reported for these five flaws",
                  "kev": "None of these five on CISA’s exploited list"}
        checklist = build.checklist(page)
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            build.write_feed([page], "", "CVEs", "Reports", weeks=False)
            rss = (Path(tmp) / "feed.xml").read_text()
            item = json.loads((Path(tmp) / "feed.json").read_text())["items"][0]
        self.assertEqual(page["status"]["public_tests"], tests)
        for key, label in labels.items():
            self.assertIn(label, checklist)
            if key == "kev":
                self.assertNotIn('<category domain="kev">', rss)
                self.assertNotIn(label, item["tags"])
                self.assertIn(label, rss)
                self.assertIn(label, item["content_text"])
                self.assertIn(label, item["content_html"])
            else:
                self.assertIn(f'<category domain="{key}">{label}</category>', rss)
                self.assertIn(label, item["tags"])
            self.assertEqual(build.page_data(page)[key + "_label"], label)
            for row in (item["_tldrcve"], build.index_row(page)):
                self.assertEqual(row[key + "_label"], label)
                self.assertEqual(row["public_tests"], tests)
                self.assertEqual(row[key], page["status"][key])
        self.assertNotIn("No attacks seen yet", checklist)
        self.assertNotIn("Public exploit code is out", checklist)

    def test_lab_findings_reject_invalid_scope_and_never_hide_attacks(self):
        page = json.loads((build.ROOT / "content/7-zip-zs.json").read_text())
        cve = page["cves"][0]
        for change in ({"public_tests": []}, {"public_tests": True}, {"public_tests": [cve, cve]},
                       {"public_tests": ["CVE-2026-111497"]}, {"exploit": "public"},
                       {"attacks": "seen"}, {"kev": {"added": "2026-10-27", "due": "2026-11-10"}},
                       {"suspected_use": cve}, {"attempts_only": True}, {"exploit_unverified": True},
                       {"cisa_alert": True}):
            with self.subTest(change=change), patch.dict(page["status"], change):
                self.assertTrue(any("public_tests" in w for w in build.editor_checks([page])))
                self.assertFalse(build.public_test_labels(page))
        page["status"]["attacks"] = "seen"
        self.assertIn("Attacks seen in the wild", build.checklist(page))
        self.assertNotIn("No attacks reported", build.checklist(page))

    def test_suspected_use_names_only_the_implicated_cve(self):
        page = json.loads((build.ROOT / "content/keycloak-broker.json").read_text())
        cve = "CVE-2026-127227"
        label = f"Use of {cve} suspected, unconfirmed"
        self.assertIn(label, build.checklist(page))
        self.assertNotIn("no confirmed compromise", build.checklist(page))
        self.assertEqual(build.page_data(page)["attacks_label"], label)
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            build.write_feed([page], "", "CVEs", "Reports", weeks=False)
            rss = (Path(tmp) / "feed.xml").read_text()
            item = json.loads((Path(tmp) / "feed.json").read_text())["items"][0]
        self.assertIn(label, rss)
        self.assertIn(label, item["tags"])
        for row in (item["_tldrcve"], build.index_row(page)):
            self.assertEqual(row["suspected_use"], cve)
            self.assertEqual(row["attacks_label"], label)
            self.assertEqual(row["attacks"], "none")
            self.assertNotIn("suspected_attempts", row)

    def test_suspected_use_rejects_unknown_ids_and_conflicts(self):
        page = json.loads((build.ROOT / "content/keycloak-broker.json").read_text())
        for change in ({"suspected_use": "CVE-2025-9387"}, {"suspected_use": True},
                       {"attacks": "seen"}, {"attempts_only": True},
                       {"suspected_attempts": True}, {"attack_reported": True}):
            with self.subTest(change=change), patch.dict(page["status"], change):
                self.assertTrue(any("suspected_use" in w for w in build.editor_checks([page])))

    def test_suspected_attempts_are_distinct_from_observed_probes(self):
        self.page["status"].update(attacks="none", suspected_attempts=True)
        label = "Suspected attempts, no confirmed compromise"
        checklist = build.checklist(self.page)
        self.assertIn(label, checklist)
        self.assertNotIn("Probes seen", checklist)
        self.assertNotIn("No attacks seen", checklist)
        self.assertIn(("attacks", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        row = build.index_row(self.page)
        self.assertEqual(row["attacks"], "none")
        self.assertTrue(row["suspected_attempts"])
        self.assertNotIn("attempts_only", row)

    def test_suspected_attempts_exclude_confirmed_attacks_and_probes(self):
        self.page.update(updated="2026-12-15", sources=[{"title": "Vendor", "url": "https://example.org/"}],
                         status_cite={"attacks": [1], "exploit": [1], "kev": [1]}, affected=[], do=[])
        for attacks, probes in (("seen", False), ("none", True), ("none", False)):
            with self.subTest(attacks=attacks, probes=probes):
                self.page["status"].update(attacks=attacks, attempts_only=probes, suspected_attempts=True)
                warnings = build.editor_checks([self.page])
                self.assertEqual(any("suspected_attempts" in w for w in warnings), attacks == "seen" or probes)

    def test_suspected_attempts_exclude_incidents_and_topics(self):
        for slug in ("abbott-cancer-breach", "post-quantum"):
            with self.subTest(slug=slug):
                page = json.loads((build.ROOT / "content" / f"{slug}.json").read_text())
                page["status"].update(attacks="none", suspected_attempts=True)
                warnings = build.editor_checks([page])
                self.assertTrue(any("suspected_attempts" in w for w in warnings))

    def test_demonstration_with_unknown_code_availability(self):
        self.page["status"].update(exploit="demonstrated", attacks="none")
        self.assertIn("Shown working, code not public", build.checklist(self.page))
        self.page["status"]["code_availability_unknown"] = True
        label = "Shown working, code availability unknown"
        self.assertIn(label, build.checklist(self.page))
        self.assertNotIn("code not public", build.checklist(self.page))
        self.assertIn(("exploit", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        self.assertTrue(build.index_row(self.page)["code_availability_unknown"])

    def test_potential_lab_attacks_and_unknown_catalog_match(self):
        page = self.page
        page["do"] = []
        page["status"].update(exploit="demonstrated", code_availability_unknown=True,
                              potential_exploits_reproduced=True, kev_unconfirmed=True)
        lab = "Potential attacks reproduced in a lab, public code unknown"
        kev = "CISA listing unconfirmed"
        checklist = build.checklist(page)
        self.assertIn(lab, checklist)
        self.assertIn(kev, checklist)
        self.assertIn("check--unknown", checklist)
        self.assertNotIn("Not on CISA", checklist)
        self.assertIn("Attacks seen in the wild", checklist)
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            build.write_feed([page], "", "CVEs", "Reports", weeks=False)
            rss = (Path(tmp) / "feed.xml").read_text()
            item = json.loads((Path(tmp) / "feed.json").read_text())["items"][0]
        self.assertIn(f'<category domain="exploit">{lab}</category>', rss)
        self.assertNotIn('<category domain="kev">', rss)
        self.assertIn(lab, item["tags"])
        self.assertNotIn(kev, item["tags"])
        for row in (build.page_data(page), build.index_row(page), item["_tldrcve"]):
            self.assertEqual(row["exploit_label"], lab)
            self.assertEqual(row["kev_label"], kev)
            status = row.get("status", row)
            self.assertTrue(status["potential_exploits_reproduced"])
            self.assertTrue(status["kev_unconfirmed"])
            self.assertIsNone(status["kev"])

    def test_unconfirmed_listing_rejects_identifiers_and_confirmed_evidence(self):
        page = json.loads((build.ROOT / "content/onepassword-autofill.json").read_text())
        page["cves"] = []
        page["status"] = dict(self.page["status"], kev_unconfirmed=True)
        self.assertFalse(any("kev_unconfirmed" in w for w in build.editor_checks([page])))
        with patch.dict(page, cves=["CVE-2026-111497"]):
            self.assertTrue(any("kev_unconfirmed" in w for w in build.editor_checks([page])))
        for change in ({"kev": {"added": "2026-10-27", "due": "2026-11-10"}}, {"cisa_alert": True}):
            with self.subTest(change=change), patch.dict(page["status"], change):
                self.assertTrue(any("kev_unconfirmed" in w for w in build.editor_checks([page])))
                self.assertNotIn("CISA listing unconfirmed", build.checklist(page))
                self.assertNotIn("kev_label", build.index_row(page))

    def test_limited_exploit_search_is_opt_in_and_preserves_attacks(self):
        self.assertEqual(build.exploit_label(self.page), ("no", "No public exploit"))
        self.page["status"]["exploit_search_limited"] = True
        label = "No public exploit found in sources checked"
        self.assertIn(label, build.checklist(self.page))
        tags = build.feed_entries([self.page], weeks=False)[0]["tags"]
        self.assertIn(("exploit", label), tags)
        self.assertNotIn(("exploit", "No public exploit"), tags)
        self.assertIn(("attacks", "Attacks seen in the wild"), tags)
        self.assertTrue(build.index_row(self.page)["exploit_search_limited"])

    def test_temurin_label_keeps_the_link_change_and_open_question(self):
        page = json.loads((build.ROOT / "content/temurin-marketplace.json").read_text())
        label = "Download link changed, hostile use unconfirmed"
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            for channel in ("incidents", "all"):
                build.write_feed([page], "/" + channel, channel, "Reports", weeks=False)
                feed = Path(tmp) / channel
                rss = (feed / "feed.xml").read_text()
                item = json.loads((feed / "feed.json").read_text())["items"][0]
                self.assertIn(f'<category domain="attacks">{label}</category>', rss)
                self.assertIn(label, item["tags"])
                self.assertNotIn("No attacks seen yet", rss)
                self.assertNotIn("No attacks seen yet", item["tags"])
                self.assertEqual(item["_tldrcve"]["attacks_label"], label)
        for row in (build.page_data(page), build.index_row(page)):
            self.assertEqual(row["attacks_label"], label)
        self.assertEqual(build.index_row(page)["attacks"], "none")
        other = {**page, "slug": "other-incident"}
        self.assertNotIn("attacks_label", build.index_row(other))
        self.assertIn(("attacks", "No attacks seen yet"), build.feed_entries([other], weeks=False)[0]["tags"])
        page["status"]["attacks"] = "seen"
        self.assertNotIn("attacks_label", build.index_row(page))
        self.assertIn(("attacks", "Attacks seen in the wild"), build.feed_entries([page], weeks=False)[0]["tags"])

    def test_anacron_feed_label_distinguishes_delivery_from_use(self):
        page = json.loads((build.ROOT / "content/anacron.json").read_text())
        page["status"]["attacks"] = "none"
        label = "Backdoor shipped, use on affected systems unconfirmed"
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            for channel in ("incidents", "all"):
                build.write_feed([page], "/" + channel, channel, "Reports", weeks=False)
                feed = Path(tmp) / channel
                rss = (feed / "feed.xml").read_text()
                item = json.loads((feed / "feed.json").read_text())["items"][0]
                self.assertIn(f'<category domain="attacks">{label}</category>', rss)
                self.assertIn(label, item["tags"])
                self.assertNotIn("No attacks seen yet", rss)
                self.assertNotIn("No attacks seen yet", item["tags"])
                self.assertEqual(item["_tldrcve"]["attacks"], "none")
        other = {**page, "slug": "other-incident"}
        self.assertIn(("attacks", "No attacks seen yet"), build.feed_entries([other], weeks=False)[0]["tags"])
        page["status"]["attacks"] = "seen"
        tags = build.feed_entries([page], weeks=False)[0]["tags"]
        self.assertIn(("attacks", "Attacks seen in the wild"), tags)
        self.assertNotIn(("attacks", label), tags)

    def test_campaign_exploits_are_scoped_to_incident_feeds(self):
        self.page.update(kind="incident", cves=["CVE-2026-1"])
        self.assertIn(("exploit", "No public exploit"), build.feed_entries([self.page], weeks=False)[0]["tags"])
        self.page["status"]["campaign_used_public_exploits"] = True
        tags = build.feed_entries([self.page], weeks=False)[0]["tags"]
        self.assertIn(("exploit", "Campaign used public exploits"), tags)
        self.assertNotIn(("exploit", "No public exploit"), tags)
        self.assertTrue(build.index_row(self.page)["campaign_used_public_exploits"])

    def test_incident_without_a_named_flaw_has_no_exploit_tag(self):
        self.page.update(kind="incident", cves=["CVE-2026-1"])
        before = build.feed_entries([self.page], weeks=False)[0]
        self.assertIn(("exploit", "No public exploit"), before["tags"])
        self.page["cves"] = []
        entry = build.feed_entries([self.page], weeks=False)[0]
        self.assertNotIn("exploit", dict(entry["tags"]))
        self.assertIn(("attacks", "Attacks seen in the wild"), entry["tags"])
        self.assertEqual([entry[k] for k in ("id", "date", "text", "html")], [before[k] for k in ("id", "date", "text", "html")])
        self.page["status"]["exploit"] = "public"
        self.assertIn(("exploit", "Public exploit code is out"), build.feed_entries([self.page], weeks=False)[0]["tags"])
        self.page["status"]["exploit"] = "none"
        self.page["kind"] = "vulnerability"
        self.assertIn(("exploit", "No public exploit"), build.feed_entries([self.page], weeks=False)[0]["tags"])

    def test_not_contained_is_a_warning(self):
        page = json.loads((build.ROOT / "content" / "ai-hulud.json").read_text())
        self.assertEqual(page["incident"]["checks"]["contained"]["state"], "no")
        checklist = build.checklist(page)
        self.assertIn('check--alert"><span class="check__box" aria-hidden="true">!</span>'
                      '<span class="visually-hidden">Warning: </span><span>Not contained', checklist)
        page["incident"]["checks"]["contained"]["state"] = "yes"
        self.assertNotIn("check--alert", build.checklist(page))

    def test_exploit_qualifiers_reject_conflicting_status(self):
        for slug, key, changes in (
            ("servicenow-138442", "exploit_search_limited", {"exploit": "public"}),
            ("servicenow-138442", "exploit_search_limited", {"exploit_unverified": True}),
            ("ghostbroker", "exploit_search_limited", {}),
            ("onepassword-autofill", "code_availability_unknown", {"exploit": "public"}),
            ("onepassword-autofill", "campaign_used_public_exploits", {"exploit": "none", "attacks": "seen"}),
            ("ghostbroker", "code_availability_unknown", {"exploit": "demonstrated"}),
            ("onepassword-autofill", "potential_exploits_reproduced", {"exploit": "demonstrated"}),
            ("onepassword-autofill", "potential_exploits_reproduced", {"code_availability_unknown": True}),
            ("ghostbroker", "potential_exploits_reproduced", {"exploit": "demonstrated", "code_availability_unknown": True}),
            ("ghostbroker", "kev_unconfirmed", {}),
            ("ghostbroker", "campaign_used_public_exploits", {"attacks": "none"}),
            ("ghostbroker", "campaign_used_public_exploits", {"exploit_unverified": True}),
        ):
            with self.subTest(slug=slug, key=key, changes=changes):
                page = json.loads((build.ROOT / "content" / f"{slug}.json").read_text())
                page["status"] = dict(self.page["status"], **changes)
                page["status"][key] = True
                self.assertTrue(any(key in w for w in build.editor_checks([page])))

    def test_unverified_public_code_keeps_attack_status(self):
        self.page["status"]["exploit_unverified"] = True
        label = "Public code reported, working exploit unverified"
        self.assertIn(label, build.checklist(self.page))
        self.assertNotIn("No public exploit", build.checklist(self.page))
        self.assertIn(("exploit", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        row = build.index_row(self.page)
        self.assertTrue(row["exploit_unverified"])
        self.assertEqual(row["attacks"], "seen")

    def test_demonstrated_flaw_with_separate_unverified_public_code(self):
        self.page["status"].update(exploit="demonstrated", attacks="none", exploit_unverified=True)
        label = "Shown working, public code unverified"
        self.assertIn(label, build.checklist(self.page))
        self.assertNotIn("code not public", build.checklist(self.page))
        self.assertIn(("exploit", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        page = json.loads((build.ROOT / "content" / "confusedtcp.json").read_text())
        page["status"] = dict(self.page["status"])
        self.assertFalse(any("exploit_unverified" in w for w in build.editor_checks([page])))
        page["status"]["code_availability_unknown"] = True
        self.assertTrue(any("exploit_unverified" in w for w in build.editor_checks([page])))

    def test_catalog_due_date_and_listing_date_are_distinct(self):
        self.page["status"]["kev"] = {"added": "2026-12-17", "due": "2026-12-20"}
        with patch.object(build, "date", wraps=date) as clock:
            for day in (18, 20):
                clock.today.return_value = date(2026, 12, day)
                self.assertIn("CISA lists 20 Dec as the due date", build.checklist(self.page))
            clock.today.return_value = date(2026, 12, 21)
            self.assertIn("since 17 Dec", build.checklist(self.page))
            self.assertNotIn("20 Dec", build.checklist(self.page))

    def test_separate_catalog_deadlines(self):
        page = json.loads((build.ROOT / "content/mitel-micollab.json").read_text())
        later = "CVE-2026-133311"
        earlier = [c for c in page["cves"] if c != later]
        self.assertEqual(len(earlier), 4)
        expected = {c: "2026-11-28" for c in earlier}
        expected[later] = "2026-12-09"
        self.assertEqual(build.index_row(page)["kev"]["due_by_cve"], expected)
        events = build.upcoming([page], date(2026, 11, 28), date(2026, 12, 9))
        self.assertEqual([(e["date"], e["title"]) for e in events if e["kind"] == "deadline"],
                         [("2026-11-28", f"{', '.join(earlier)} (CISA catalog due date)"),
                          ("2026-12-09", f"{later} (CISA catalog due date)")])
        with patch.object(build, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 1)
            html_text = html.unescape(build.checklist(page))
            self.assertIn(f"{later} on CISA's exploited list (CISA lists 9 Dec as the due date)", html_text)
            self.assertIn(f"{', '.join(earlier)} on CISA's exploited list (since 25 Nov)", html_text)
            clock.today.return_value = date(2026, 12, 10)
            self.assertEqual(build.checklist(page).count("since 25 Nov"), 1)
        for invalid in ({later: "2026-12-09"}, {**expected, later: "2026-11-24"},
                        {**expected, later: "bad"}, dict.fromkeys(expected, "2026-12-09")):
            page["status"]["kev"]["due_by_cve"] = invalid
            self.assertTrue(any("due_by_cve" in warning for warning in build.editor_checks([page])))

    def test_deadline_search_only_matches_the_cves_due_on_that_date(self):
        page = json.loads((build.ROOT / "content/mitel-micollab.json").read_text())
        events = build.upcoming([page], date(2026, 11, 28), date(2026, 12, 9))
        rows = build.ahead_items([event for event in events if event["kind"] == "deadline"])
        fields = re.findall(r'data-date="([^"]+)" data-search="([^"]+)"', rows)
        self.assertEqual(len(fields), 2)
        for cve, due in page["status"]["kev"]["due_by_cve"].items():
            self.assertEqual([day for day, search in fields if cve.lower() in search], [due])
        for _, search in fields:
            self.assertIn("mitel micollab", search)
            self.assertIn("misa-2026-0012", search)
        self.assertIn("cve-2026-133311", build.page_search(page))

    def test_kev_scope_on_a_roundup(self):
        listed, other = "CVE-2026-123903", "CVE-2026-123910"
        self.page.update(cves=[listed, other], do=[])
        self.page["status"]["kev"] = {"added": "2026-12-15", "due": "2026-12-18", "cves": [listed]}
        label = f"{listed} on CISA's exploited list"
        self.assertIn(label, html.unescape(build.checklist(self.page)))
        self.assertIn(("kev", label), build.feed_entries([self.page], weeks=False)[0]["tags"])
        self.assertEqual(build.index_row(self.page)["kev"]["cves"], [listed])
        events = build.upcoming([self.page], date(2026, 12, 18), date(2026, 12, 18))
        event = next(e for e in events if e["title"] == f"{listed} (CISA catalog due date)")
        self.assertIn("deadline for each system", event["note"])
        self.assertEqual(event["date"], "2026-12-18")
        self.assertNotIn(other, build.checklist(self.page))
        self.assertNotIn(other.lower(), build.ahead_items([event]).lower())
        del self.page["status"]["kev"]["cves"]
        self.assertIn("On CISA's exploited list", html.unescape(build.checklist(self.page)))

    def test_trendnet_hardening_without_confirmed_attacks(self):
        page = json.loads((build.ROOT / "content/trendnet-tew-921dap.json").read_text())
        hint = "No verified fix. Restrict management access now."
        self.assertEqual(build.zone_for(page)[1], hint)
        self.assertEqual(build.badge_text(page), "Harden now")
        with patch.dict(page["status"], attacks="seen"):
            self.assertIn("Attacks are under way", build.zone_for(page)[1])
        with patch.dict(page["status"], mitigation_only=False):
            self.assertNotEqual(build.zone_for(page)[1], hint)
        with patch.dict(page, slug="another-page"):
            self.assertNotEqual(build.zone_for(page)[1], hint)

    def test_fprime_hint_only_for_check_today_without_a_fix(self):
        page = json.loads((build.ROOT / "content/nasa-fprime.json").read_text())
        hint = "No verified fix. Restrict incoming file transfers to trusted senders."
        self.assertEqual(build.zone_for(page), ("Check today", hint))
        self.assertEqual(build.badge_text(page), "Harden now")
        with patch.dict(page, slug="another-page"):
            self.assertEqual(build.zone_for(page), build.ZONES[-2][1:])
        for change in ({"mitigation_only": False}, {"attacks": "seen"}, {"scare": 1.5}):
            with self.subTest(change=change), patch.dict(page["status"], change):
                self.assertNotEqual(build.zone_for(page)[1], hint)

    def test_dlink_replacement_hint_without_confirmed_attacks(self):
        hint = "No verified fix. Replace the unsupported router."
        for slug, label in (("dlink-dir-868l", "Drop everything"), ("dlink-dir-882", "Check today")):
            with self.subTest(slug=slug):
                page = json.loads((build.ROOT / f"content/{slug}.json").read_text())
                self.assertEqual(build.badge_text(page), "Harden now")
                self.assertEqual(build.zone_for(page), (label, hint))
                with patch.dict(page["status"], attacks="seen", scare=3.1):
                    self.assertIn("Attacks are under way", build.zone_for(page)[1])
                with patch.dict(page["status"], mitigation_only=False):
                    self.assertNotEqual(build.zone_for(page)[1], hint)
                with patch.dict(page, slug="another-page"):
                    self.assertNotEqual(build.zone_for(page)[1], hint)

    def test_hardening_when_current_attack_activity_is_unknown(self):
        self.page["status"].update(mitigation_only=True, ongoing_unconfirmed=True)
        self.assertEqual(build.zone_for(self.page)[1], "Attacks observed. Apply the hardening steps now.")
        self.assertTrue(build.index_row(self.page)["ongoing_unconfirmed"])
        self.assertIn("No vendor fix has been verified.", build.how_page())
        del self.page["status"]["ongoing_unconfirmed"]
        self.assertEqual(build.zone_for(self.page)[1], "Attacks are under way. Apply the hardening steps now.")

    def test_ongoing_unconfirmed_requires_observed_attacks_and_hardening(self):
        page = json.loads((build.ROOT / "content/vshell.json").read_text())
        for change in ({"attacks": "none"}, {"mitigation_only": False}):
            with self.subTest(change=change), patch.dict(page["status"], change):
                self.assertTrue(any("ongoing_unconfirmed" in w for w in build.editor_checks([page])))

    def test_hardening_until_a_patch_is_available(self):
        self.page["advisory_id"] = "MISA-2026-0015"
        self.page["status"]["mitigation_only"] = True
        for output in (build.badge(self.page), cards.page_card(self.page), build.index_row(self.page)["verdict_label"]):
            self.assertIn("Harden now", output)
        self.assertIn("No public exploit described in the advisory", build.checklist(self.page))
        self.assertIn("MISA-2026-0015", cards.page_card(self.page))
        self.assertNotIn("Patch now", build.zone_for(self.page)[1])
        self.assertIn("MISA-2026-0015", build.feed_entries([self.page], weeks=False)[0]["title"])
        self.page["status"].pop("mitigation_only")
        self.page["cves"] = ["CVE-2026-12345"]
        self.assertIn("Patch now", build.badge(self.page))
        self.assertIn("Patch now", build.zone_for(self.page)[1])
        self.assertIn("CVE-2026-12345", cards.page_card(self.page))
        self.assertNotIn("MISA-2026-0015", cards.page_card(self.page))


class ProductFixes(unittest.TestCase):
    def setUp(self):
        self.page = json.loads((build.ROOT / "content/pickbucket.json").read_text())

    def test_table_and_jump_link_only_on_pages_with_fixes(self):
        page = self.page
        pane = build.product_fixes_pane(page)
        self.assertIn('href="#h-fixes"', build.tldr_pane(page))
        self.assertIn('id="h-fixes"', pane)
        self.assertEqual(pane.count('scope="row"'), len(page["product_fixes"]))
        for row in page["product_fixes"]:
            self.assertIn(html.escape(row["product"]), pane)
            self.assertIn(build.cite_marks(row), pane)
            if "cve" in row:
                self.assertIn(row["cve"], pane)
        del page["product_fixes"]
        self.assertEqual(build.product_fixes_pane(page), "")
        self.assertNotIn("#h-fixes", build.tldr_pane(page))

    def test_rows_need_evidence_and_a_matching_cve(self):
        row = self.page["product_fixes"][0]
        for field, value, message in (("cite", [], "needs product"), ("cite", [999], "cite out of range"),
                                      ("cve", "CVE-2026-0000", "CVE missing")):
            with self.subTest(field=field, value=value), patch.dict(row, {field: value}):
                warnings = build.editor_checks([self.page])
                self.assertTrue(any("product_fixes[0]" in w and message in w for w in warnings))


class Citations(unittest.TestCase):
    def test_only_long_consecutive_citations_collapse(self):
        self.assertIn(">37–53</a>", build.cite_marks({"cite": list(range(37, 54))}))
        self.assertIn(">1,2,3,5,6</a>", build.cite_marks({"cite": [1, 2, 3, 5, 6]}))
        self.assertIn(">1,2,3</a>", build.cite_marks({"cite": [1, 2, 3]}))


class Cards(unittest.TestCase):
    def test_roundup_counts_once_on_index_and_shared_cards(self):
        base = dict(product="Example", name="Example", tile_line="Check your version.",
                    status={"scare": 2}, disclosed="2026-12-15", verdict="if")
        ids = ["CVE-2026-12345", "CVE-2026-12346", "CVE-2026-12347"]
        pages = [dict(base, slug="roundup", cves=ids, bugs=[{"cve": ident} for ident in ids]),
                 dict(base, slug="unassigned", cves=[]),
                 dict(base, slug="incident", kind="incident", cves=["CVE-2026-12348"]),
                 dict(base, slug="topic", kind="topic", cves=["CVE-2026-12349"])]
        with patch.multiple(build, WEEKS=[], VERSIONS={}, INSIGHTS=[]):
            docs = cards.documents(pages)
        self.assertIn("2 vulnerabilities people are actually asking about.", build.cves_page(pages))
        self.assertIn("2 CVEs and 1 incident covered so far.", docs["default"])
        self.assertIn("<h1>2 CVEs</h1>", docs["cves"])
        self.assertIn("3 CVEs · 15 Dec", docs["roundup"])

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


class WeeklyReviews(unittest.TestCase):
    def test_weekly_search_distinguishes_coverage_from_catalog(self):
        for wk in build.WEEKS:
            with self.subTest(week=wk["week"]):
                page = build.week_page(wk, [])
                if wk.get("kev_review"):
                    self.assertIn('placeholder="Search site coverage"', page)
                    self.assertIn('>Search site coverage</label>', page)
                    self.assertIn('href="#kev-entries"', page)
                    self.assertEqual(page.count('id="kev-entries"'), 1)
                    self.assertNotIn("Nothing this week matches", page)
                else:
                    self.assertNotIn("#kev-entries", page)
                    self.assertIn("Nothing this week matches", page)

    def test_week_50_chart_and_card_use_the_same_entries(self):
        wk = next(w for w in build.WEEKS if w["week"] == "2026-W50")
        pages = [json.loads(p.read_text()) for p in build.CONTENT.glob("*.json")]
        page = build.week_page(wk, pages)
        self.assertIn("14 new vulnerability pages · 4 incidents · 19 pages updated", page)
        self.assertIn("See all 12 entries and sources", page)
        self.assertIn('href="/vite-dev-server/"', page)
        self.assertIn('href="https://www.cve.org/CVERecord?id=CVE-2026-144435"', build.week_page(wk, []))
        for output in (page, cards.weekly_card(wk)):
            self.assertIn("11 of 12", output)
            self.assertIn(wk["kev_review"]["headline"], output)
            self.assertIn('<b>6</b><svg', output)
            self.assertIn('<b>0</b><svg', output)
        self.assertNotIn('class="week-signal', build.week_page(build.WEEKS[0], pages))

    def test_weekly_incidents_stack_on_the_page_and_card(self):
        wk = next(w for w in build.WEEKS if w["week"] == "2026-W50")
        rows = [{"slug": "posthog-breach", "public": "2026-12-08"}, {"slug": "hexpm-break-in", "public": "2026-12-11"}]
        stacked = dict(wk, kev_review=dict(wk["kev_review"], incidents=rows))
        with patch.object(build, "WEEKS", [stacked]):
            page = build.week_page(stacked, [])
        for output in (page, cards.weekly_card(stacked)):
            self.assertIn("11 vs 1", output)
            self.assertIn("Fri: 1 added by CISA, 1 incident", output)
            self.assertIn("Incidents we covered", output)
        busy = dict(stacked["kev_review"], entries=[dict(wk["kev_review"]["entries"][0], cve=f"CVE-2026-{10000 + i}") for i in range(65)])
        bars = build.weekly_chart(dict(stacked, kev_review=busy), 72)[1]
        self.assertNotIn('height="0"', bars.replace('<svg width="100%" height="0">', ""))
        self.assertNotIn('>1</text>', bars)  # too short for a number, still in the label and table
        self.assertIn("Fri: 0 added by CISA, 1 incident", bars)
        self.assertIn('href="/posthog-breach/"', page)
        with patch.object(build, "PAGES", {p.stem: json.loads(p.read_text()) for p in build.CONTENT.glob("*.json")}):
            self.assertEqual(build.weekly_review_checks(stacked), [])
            for bad in ([rows[0], rows[0]], [dict(rows[0], public="2026-12-14")], [dict(rows[0], public="20261208")],
                        [dict(rows[0], slug="nemesiis")], [dict(rows[0], slug="no-such-page")]):
                self.assertTrue(build.weekly_review_checks(dict(wk, kev_review=dict(wk["kev_review"], incidents=bad))))

    def test_kev_entries_require_distinct_cves_in_the_right_week(self):
        wk = next(w for w in build.WEEKS if w["week"] == "2026-W50")
        review = wk["kev_review"]
        row = review["entries"][0]
        for entries in ([row, row], [dict(row, added="2026-12-06")], [dict(row, due="2026-12-01")], []):
            self.assertTrue(build.weekly_review_checks(dict(wk, kev_review=dict(review, entries=entries))))

    def test_weekly_details_keep_paragraphs_and_link_sources(self):
        wk = {"week": "2026-W50", "tldr": "Check both updates.",
              "intro": "See [IIS](/iis-access-bypass/).\n\nA & B.",
              "sources": [{"title": "Dates & scope", "url": "https://example.org/?a=1&b=2"}]}
        with patch.object(build, "WEEKS", [wk]):
            page = build.week_page(wk, [])
        self.assertIn('<p>See <a href="/iis-access-bypass/">IIS</a>.</p><p>A &amp; B.</p>', page)
        self.assertIn('<a href="https://example.org/?a=1&amp;b=2">Dates &amp; scope</a>', page)

    def test_weekly_sources_need_a_title_and_https_url(self):
        for source in ({"title": "Example", "url": "http://example.org"}, {"url": "https://example.org"}):
            wk = {"week": "2026-W50", "sources": [source]}
            with patch.object(build, "WEEKS", [wk]):
                self.assertTrue(any("source title and HTTPS URL" in w for w in build.editor_checks([])))


class Insights(unittest.TestCase):
    def test_insight_calendar_and_points_work_without_javascript(self):
        cal = {"caption": "Fridays", "hint": "Select one.", "start": "2026-11-20", "quarters": [
            {"label": "Oct to Dec", "fridays": [
                {"date": "2026-11-20", "count": 2, "products": ["A & B", "C"]},
                {"date": "2026-11-27", "count": 0, "products": []}]}]}
        output = build.insight_calendar(cal)
        self.assertEqual(output.count("<button"), 2)
        self.assertEqual(output.count('aria-pressed="true"'), 1)
        self.assertIn("<strong>1/2</strong>", output)
        self.assertIn('role="status">20 November: 2 due Monday, 23 November. A &amp; B, C.</p>', output)
        self.assertIn("<li>20 November: 2 due Monday, 23 November. A &amp; B, C.</li>", output)
        self.assertIn("27 November: nothing added that day was due on Monday.", output)
        points = build.insight_points([{"title": "One", "text": "Two", "cite": [1]}, {"title": "Three", "text": "Four"}])
        self.assertEqual(points.count("<li>"), 2)
        self.assertEqual(points.count('class="cite"'), 1)

    def test_insight_checks_cover_calendar_and_points(self):
        article = json.loads((build.ROOT / "insights" / "new-year-2026.json").read_text())
        self.assertEqual(build.insight_checks([article]), [])
        for change in (lambda s: s["points"][0].update(cite=[99]) if "points" in s else None,
                       lambda s: s["calendar"].update(start="2026-11-21") if "calendar" in s else None):
            broken = json.loads(json.dumps(article))
            for section in broken["sections"]:
                change(section)
            self.assertTrue(build.insight_checks([broken]))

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
        article = {"title": "How many?", "headline": "Example", "card_line": "A summary", "snapshot": "2026-12-12"}
        self.assertEqual(cards.insight_card(article),
                         cards.text_card("tldrcve.com/insights", "Insights", "Example", "A summary"))
        article["figure"] = {"stat": "75%", "title": "of entries matched",
                             "rows": [["A & B", 1200], ["Neither", 400]]}
        output = cards.insight_card(article)
        self.assertIn('<span class="kick">INSIGHTS</span><span class="url">', output)
        self.assertIn('<p class="q">How many?</p>', output)
        self.assertIn("<b>75%</b><span>of entries matched</span>", output)
        self.assertIn('<span style="flex:1200">1,200</span>', output)
        self.assertIn('<span>A &amp; B</span><span>Neither</span>', output)
        article["figure"] = {"stat": "5.5 days", "title": "Median", "bars": [["Q1", 33], ["Q4", 5.5]]}
        output = cards.insight_card(article)
        self.assertIn('<em>33</em><i style="height:50.00%"></i><small>Q1</small>', output)
        self.assertIn('<em>5.5</em><i style="height:8.33%"></i>', output)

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

    def test_comparison_rows_and_headers(self):
        article = next(a for a in build.INSIGHTS if a["slug"] == "kev-publication-age")
        output = build.insight_page(article)
        self.assertIn('<th scope="col">Median</th>', output)
        self.assertIn('<th scope="row">1 Oct–11 Dec</th><td>76 of 96</td><td>79.2%</td><td>5.5 days</td>', output)
        self.assertIn('<th scope="row">2026</th><td>89,835</td><td>213</td>', output)
        section = next(s for s in article["sections"] if "comparison" in s)
        broken = {**section["comparison"], "rows": [["2026"]]}
        self.assertTrue(build.insight_checks([{**article, "sections": [{**section, "comparison": broken}]}]))

    def test_annual_chart_uses_both_scales_and_keeps_the_data_table(self):
        article = next(a for a in build.INSIGHTS if a["slug"] == "kev-publication-age")
        output = build.insight_page(article)
        self.assertEqual(output.count('class="insight-trend"'), 1)
        self.assertIn('<details><summary>View as table</summary><table', output)
        self.assertEqual(output.count('<line class="listed"'), 4)
        self.assertEqual(output.count('<line class="published"'), 4)
        self.assertIn('x2="100%" y2="25.1375%"', output)  # 89,835 of 120,000
        self.assertIn('x2="100%" y2="11.2500%"', output)  # 213 of 240
        self.assertIn('>120k</text>', output)
        self.assertIn('>240</text>', output)
        self.assertIn('>89,835</text>', output)
        self.assertIn('>213</text>', output)

    def test_annual_chart_requires_consecutive_years_and_valid_counts(self):
        article = next(a for a in build.INSIGHTS if a["slug"] == "kev-publication-age")
        section = next(s for s in article["sections"] if "axis_max" in s.get("comparison", {}))
        table = section["comparison"]
        for change in ({"axis_max": [120000, 200]}, {"axis_max": [0, 240]}, {"axis_max": [120000]},
                       {"rows": table["rows"][::2]}, {"rows": table["rows"][:1]},
                       {"rows": [["2022", "20,62", "82"], table["rows"][1]]}):
            with self.subTest(change=change):
                broken = {**section, "comparison": {**table, **change}}
                self.assertTrue(build.insight_checks([{**article, "sections": [broken]}]))

    def test_figure_draws_bars_or_rows_without_images(self):
        for article in build.INSIGHTS:
            output = build.insight_figure(article)
            self.assertNotIn("<img", output)
            self.assertIn(f'<strong>{article["figure"]["stat"]}</strong>', output)
        bars = next(a for a in build.INSIGHTS if a["slug"] == "kev-publication-age")
        output = build.insight_figure(bars)
        self.assertIn('<ol class="insight-columns">', output)
        self.assertIn('<strong>5.5 <span class="visually-hidden">days</span></strong>', output)
        both = {**bars, "figure": {**bars["figure"], "rows": [["A", 1]]}}
        self.assertTrue(build.insight_checks([both]))
        flagged = {**bars, "figure": {**bars["figure"], "bars": [["A", 0]]}}
        self.assertTrue(build.insight_checks([flagged]))

    def test_invalid_source_and_chart(self):
        article = build.INSIGHTS[0]
        self.assertEqual(build.insight_checks([article]), [])
        self.assertTrue(build.insight_checks([article, article]))
        self.assertTrue(build.insight_checks([{**article, "cite": [0]}]))
        self.assertTrue(build.insight_checks([{**article, "sources": []}]))
        section = {**article["sections"][0], "charts": [{"title": "Test", "rows": [["Example", -1]]}]}
        self.assertTrue(build.insight_checks([{**article, "sections": [section]}]))


class Redirects(unittest.TestCase):
    def rules(self, pages):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "OUT", Path(tmp)):
            build.write_redirects(pages)
            return (Path(tmp) / "_redirects").read_text().splitlines()

    def test_each_id_redirects_and_patterns_come_last(self):
        rules = self.rules([{"slug": "a", "cves": ["CVE-2026-1"], "ghsa": ["GHSA-aaaa-bbbb-cccc"]}])
        self.assertEqual(rules[:4], ["/CVE-2026-1 /a/ 301", "/cve-2026-1 /a/ 301",
                                     "/GHSA-aaaa-bbbb-cccc /a/ 301", "/ghsa-aaaa-bbbb-cccc /a/ 301"])
        self.assertEqual(rules[4], "/CVE-:id/ /CVE-:id 301")
        self.assertEqual(len(rules), 8)

    def test_build_stops_above_the_cloudflare_limit(self):
        at_limit = [{"slug": "a", "cves": [f"CVE-2026-{n}" for n in range(build.MAX_STATIC_REDIRECTS // 2)]}]
        self.assertEqual(len(self.rules(at_limit)), build.MAX_STATIC_REDIRECTS + 4)
        with self.assertRaises(SystemExit):
            self.rules(at_limit + [{"slug": "b", "cves": ["CVE-2027-1"]}])
