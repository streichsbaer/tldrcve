"""Render the link-preview images (1200x630) that X, Slack and LinkedIn show for each page.

  python3 tools/cards.py            # render every card that is missing or out of date
  python3 tools/cards.py --all      # render them all again

Writes assets/og/<slug>.png, assets/og/default.png and assets/og/cards.json (what each card was drawn from).
Needs a desktop browser for the screenshots: Google Chrome, Chromium, Firefox or Zen.
Set TLDRCVE_BROWSER to its executable if it isn't found. The build itself never needs a browser.
"""
import hashlib, html, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402  (reuses the site's own verdict labels and scare zones)

OUT = ROOT / "assets" / "og"
W, H = 1200, 630
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@800'
         '&family=Instrument+Sans:wght@500;700&family=IBM+Plex+Mono:wght@600&display=block">')
BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Firefox.app/Contents/MacOS/firefox",
    "/Applications/Zen.app/Contents/MacOS/zen",
    "google-chrome", "chromium", "chromium-browser", "firefox",
]
VERDICT_COLORS = {"now": ("#b3261e", "#ffe1dc"), "if": ("#8a5a00", "#fff0c2"),
                  "cycle": ("#22663f", "#dff3e4"), "watch": ("#4b5563", "#eceef1")}
TOPIC_COLORS = ("#0b5d66", "#d7eff1")  # --topic and --topic-bg in site.css
METER = ["#8fd19e", "#ffd84d", "#ff9f43", "#ff5e57"]

# Editorial labels for incident previews. Describe what happened without inferring a cause.
INCIDENT_TYPES = {
    "37signals-breach": "Customer data breach",
    "abbott-cancer-breach": "Patient data breach",
    "agent-framework-pypi": "Supply chain attack",
    "ai-hulud": "Supply chain attack",
    "alberta-breach": "Government data breach",
    "anacron": "Supply chain attack",
    "ansible-galaxy-breach": "Unauthorised access",
    "apexx-breach": "Third-party data breach",
    "au10tix-breach": "Third-party data breach",
    "avant-breach": "Lender data breach",
    "azure-apim-secrets": "Secret exposure",
    "blackboard-outage": "Unauthorised access",
    "booking-id-breach": "Third-party data breach",
    "bunnings-breach": "Customer data breach",
    "china-payment-hack": "Business payment theft",
    "cia-odni-breach": "Reported intelligence system breach",
    "citrix-cem-breach": "Customer data breach",
    "coinbase-deposit-bug": "Company funds stolen",
    "deloitte-breach": "Payroll data breach",
    "dicker-data": "Unauthorised access",
    "entra-device-code-phishing": "Device code phishing",
    "fidelity-uk-breach": "Customer data breach",
    "fortigate-backdoor": "Hidden firewall admins",
    "foxit-breach": "Customer credential theft",
    "france-cadastre-breach": "Government data breach",
    "github-fake-fixes": "Malware in issue replies",
    "google-gemini-code": "Model code theft",
    "hashicorp-ci-hack": "Unauthorised access",
    "hexpm-break-in": "Unauthorised access",
    "ghostbroker": "Mobile malware",
    "hmrc-breach": "Customer data breach",
    "hostelworld-breach": "Booking data breach",
    "india-bank-attacks": "Cyber incidents at banks",
    "ivanti-itsm-breach": "Customer credential theft",
    "keenadu-android": "Supply chain attack",
    "keychron-downloads": "Download risk reported",
    "konami-style-breach": "Online store breach",
    "korea-customs-breach": "Traveller data breach",
    "lantern-vpn-breach": "App signing key exposed",
    "latitude-sh-incident": "Infrastructure compromise",
    "linktree-breach": "Third-party data breach",
    "lithuania-breach": "Government data breach",
    "mailbird-malware": "Supply chain attack",
    "mcmaster": "Personal data breach",
    "mistral-vibe-breach": "Cloud workspace breach",
    "monoprix-breach": "Customer data breach",
    "mynaportal": "Government application breach",
    "naver-cloud-breach": "Cloud provider breach",
    "nexi-breach": "Payment card breach",
    "nhg-health-breach": "Patient data breach",
    "nuclei-templates": "Security test gone wrong",
    "onepassword-breach": "Customer data breach",
    "optimizely-malware": "Supply chain attack",
    "oscar-health-breach": "Health insurer breach",
    "p7-iphone-malware": "Mobile malware",
    "plaud-breach": "Customer data breach",
    "popup-maker": "Supply chain attack",
    "posthog-breach": "API key theft",
    "prisma-breach": "Payment card breach",
    "pymilvus": "Supply chain attack",
    "q-dir-desktopok-trojan": "Supply chain attack",
    "qubole-breach": "Supplier access misused",
    "quest-diagnostics-breach": "Patient data breach",
    "react2keys": "Mass credential theft",
    "redis-cloud-breach": "Customer data breach",
    "rogers-breach": "Customer data breach",
    "runa-gift-cards": "Gift card supplier breach",
    "sap-github-incident": "Suspicious activity",
    "scylladb-cloud": "Customer data breach",
    "second-street-japan": "Payment card breach",
    "singapore-pools-breach": "Customer data breach",
    "sompo-japan": "Third-party data breach",
    "spain-tax-agency": "Taxpayer data breach",
    "temurin-marketplace": "Download link changed",
    "todoist-breach": "Customer data breach",
    "turntag": "Controller tampering",
    "us-unemployment-hacks": "Attacks on jobless systems",
    "userway-widget": "Supply chain attack",
    "vimms-lair": "Malicious downloads",
    "vodafone-uk-breach": "Customer data breach",
    "voya-financial": "Personal data breach",
    "woolworths-breach": "Customer data breach",
    "wyoming-breach": "Government data breach",
    "yotpo-breach": "Third-party data breach",
    "zapier-breach": "Customer data breach",
    "zoho-breach": "Customer data breach",
    "zurich-life-japan": "Customer data breach",
}

CSS = """
*{box-sizing:border-box}
html,body{margin:0;width:1200px;height:630px;overflow:hidden;background:#fbf7ee;color:#17150f}
body{padding:56px 72px 130px;display:flex;flex-direction:column;gap:34px;font-family:"Instrument Sans",sans-serif}
/* X lays the page title over the bottom-left of the image, so the bottom 130px stays empty */
.top{display:flex;align-items:center;justify-content:space-between}
.mark{display:flex;align-items:center;gap:14px}
.tldr{font:800 50px/1 "Schibsted Grotesk";letter-spacing:-0.04em;background:#ffe066;padding:5px 14px 10px;border-radius:10px;
  transform:rotate(-3deg);border:3px solid #17150f;box-shadow:5px 5px 0 #17150f}
.cve{font:600 32px/1 "IBM Plex Mono";letter-spacing:0.06em;color:#e4572e}
.url{font:600 24px/1 "IBM Plex Mono";color:#7d7567}
.main{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:18px}
h1{font:800 96px/1 "Schibsted Grotesk";letter-spacing:-0.035em;margin:0;white-space:nowrap}
.ids{font:600 28px/1 "IBM Plex Mono";color:#4a443a}
.line{font:500 36px/1.3 "Instrument Sans";color:#4a443a;margin:0}
.bottom{display:flex;align-items:center;gap:22px}
.verdict{font:700 30px/1 "Instrument Sans";padding:14px 24px;border-radius:999px;display:flex;align-items:center;gap:12px}
.verdict::before{content:"";width:16px;height:16px;border-radius:50%;background:currentColor}
.meter{display:flex;gap:6px}
.meter i{width:44px;height:20px;border-radius:5px;border:2.5px solid #17150f;background:#fff}
.zone{font:700 30px/1 "Instrument Sans"}
.tag{font:500 46px/1.3 "Instrument Sans";color:#4a443a;margin:0;max-width:960px}
.tag b{color:#17150f}
.kick{font:600 28px/1 "IBM Plex Mono";color:#7d7567;text-transform:uppercase;letter-spacing:0.06em}
.chips{display:flex;flex-wrap:wrap;gap:12px;max-width:1056px}
.chip{display:inline-flex;border:2.5px solid #17150f;border-radius:10px;overflow:hidden;font:600 28px/1 "IBM Plex Mono"}
.chip span{padding:10px 12px;background:#f3eee3;color:#4a443a;font:700 26px/1 "Instrument Sans"}
.chip b{padding:10px 14px;background:#dff3e4;color:#22663f}
.chip.nofix b{background:#ffe1dc;color:#b3261e;font-family:"Instrument Sans"}
.more{font:600 28px/1 "IBM Plex Mono";color:#7d7567;align-self:center}
"""


def header(right, center=None):
    label = f'<span class="kick">{html.escape(center)}</span>' if center else ""
    return (f'<div class="top"><div class="mark"><span class="tldr">tl;dr</span><span class="cve">CVE</span></div>'
            f'{label}<span class="url">{html.escape(right)}</span></div>')


def topic_card(c):
    """A topic: the Topic badge, the action meter in topic zones and the tile line. No CVE line unless it has CVEs."""
    scare = c["status"]["scare"]
    label, _ = build.zone_for(c)
    filled = next((i + 1 for i, (limit, _, _) in enumerate(build.TOPIC_ZONES) if scare < limit), len(build.TOPIC_ZONES))
    meter = "".join(f'<i style="background:{METER[i] if i < filled else "#fff"}"></i>' for i in range(4))
    ids = " · ".join([c["product"], *c["cves"][:2]]) + (f" +{len(c['cves']) - 2} more" if len(c["cves"]) > 2 else "")
    return f"""{header("tldrcve.com/" + c["slug"])}
<div class="main"><div class="ids">{html.escape(ids)}</div><h1>{html.escape(c["name"])}</h1>
<p class="line">{html.escape(c["tile_line"])}</p></div>
<div class="bottom"><span class="verdict" style="color:{TOPIC_COLORS[0]};background:{TOPIC_COLORS[1]}">Topic</span>
<span class="meter">{meter}</span><span class="zone">{html.escape(label)}</span></div>"""


def page_card(c):
    if build.is_topic(c):
        return topic_card(c)
    fg, bg = ("#5b3fa0", "#ece6f8") if build.is_incident(c) else VERDICT_COLORS[c["verdict"]]
    scare = c["status"]["scare"]
    label, _ = build.zone_for(c)
    filled = next((i + 1 for i, (limit, _, _) in enumerate(build.ZONES) if scare < limit), len(build.ZONES))
    meter = "".join(f'<i style="background:{METER[i] if i < filled else "#fff"}"></i>' for i in range(4))
    if build.is_incident(c):
        incident_type = INCIDENT_TYPES.get(c["slug"], "Security incident")
        heading = f"{incident_type} · {build.long_date(c['disclosed'])}".upper()
    elif c.get("bugs"):  # a release roundup: count every bug instead of listing IDs
        heading = f"{build.cve_list(c)} · {build.nice_date(c['disclosed'])}"
    else:
        heading = " · ".join(c["cves"][:2]) + (f" +{len(c['cves']) - 2} more" if len(c["cves"]) > 2 else "") or c.get("advisory_id", "No CVE yet")
    return f"""{header("tldrcve.com/" + c["slug"])}
<div class="main"><div class="ids">{html.escape(heading)}</div><h1>{html.escape(c["name"])}</h1>
<p class="line">{html.escape(c["tile_line"])}</p></div>
<div class="bottom"><span class="verdict" style="color:{fg};background:{bg}">{html.escape(build.badge_text(c))}</span>
<span class="meter">{meter}</span><span class="zone">{html.escape(label)}</span></div>"""


def count(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def default_card(n_cve, n_inc):
    return f"""{header("tldrcve.com")}
<div class="main"><p class="tag">The vulnerabilities and attacks everyone's talking about, <b>in plain English.</b>
How scary is it, are you affected, and what to do.</p>
<p class="line">{count(n_cve, "CVE")} and {count(n_inc, "incident")} covered so far.</p></div>"""


def text_card(right, kicker, title, line):
    return f"""{header(right)}
<div class="main">{f'<div class="kick">{html.escape(kicker)}</div>' if kicker else ""}<h1>{html.escape(title)}</h1>
<p class="line">{html.escape(line)}</p></div>"""


# Only include these styles in the chart cards so their layout can change independently.
# The question leads, the answer sits beside one bold number, and only the number, question and chart values are bold.
INSIGHT_CSS = """
.top{display:grid;grid-template-columns:1fr auto 1fr}
.top .url{justify-self:end}
.main.research{gap:16px}
.research .q{font:800 56px/1.02 "Schibsted Grotesk",sans-serif;letter-spacing:-0.035em;margin:0;text-wrap:balance}
.research .answer{display:flex;align-items:center;gap:26px}
.research .answer b{flex:none;font:800 84px/1 "Schibsted Grotesk",sans-serif;letter-spacing:-0.045em;white-space:nowrap}
.research .answer span{font:500 31px/1.18 "Instrument Sans",sans-serif;color:#4a443a;text-wrap:balance}
.breakdown,.legend{display:flex;color:#17150f}
.breakdown{height:68px;border:3px solid;font:700 34px/1 "Instrument Sans",sans-serif}
.breakdown span{display:grid;place-items:center;background:var(--color)}
.breakdown span+span{box-shadow:inset 3px 0 currentColor}
.legend{justify-content:space-between;font:500 26px/1 "Instrument Sans",sans-serif;color:#4a443a}
.legend span{display:flex;align-items:center;gap:10px}
.legend span::before{content:"";width:20px;height:20px;border:2px solid #17150f;border-radius:4px;background:var(--color)}
:is(.breakdown,.legend) span:nth-child(1){--color:#dbcdfa}
:is(.breakdown,.legend) span:nth-child(2){--color:#ffe066}
:is(.breakdown,.legend) span:nth-child(3){--color:#87d6c0}
:is(.breakdown,.legend) span:nth-child(4){--color:#e7e0d2}
.columns{display:flex;align-items:flex-end;gap:22px;height:150px}
.columns div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;height:100%;gap:8px}
.columns i{flex:none;display:block;background:#dbcdfa;border:3px solid #17150f;border-radius:6px 6px 0 0}
.columns div:last-child i{background:#17150f}
.columns em{font:700 30px/1 "Instrument Sans",sans-serif;font-style:normal;text-align:center}
.columns small{font:500 22px/1 "Instrument Sans",sans-serif;text-align:center;color:#4a443a}
"""


def insight_card(article):
    figure = article.get("figure")
    if not figure:
        return text_card("tldrcve.com/insights", "Insights", article["headline"], article["card_line"])

    if "rows" in figure:  # counts that make up one whole, in the same order as the legend
        segments = "".join(f'<span style="flex:{count}">{count:,}</span>' for _, count in figure["rows"])
        legend = "".join(f'<span>{html.escape(label)}</span>' for label, _ in figure["rows"])
        chart = f'<div class="breakdown">{segments}</div><div class="legend">{legend}</div>'
    else:  # one value per period, scaled to the largest
        top = max(v for _, v in figure["bars"])
        chart = '<div class="columns">' + "".join(
            f'<div><em>{v:g}</em><i style="height:{50 * v / top:.2f}%"></i><small>{html.escape(label)}</small></div>'
            for label, v in figure["bars"]) + "</div>"
    return f"""{header("tldrcve.com/insights", center="INSIGHTS")}
<style>{INSIGHT_CSS}</style>
<div class="main research">
  <p class="q">{html.escape(article["title"])}</p>
  <div class="answer"><b>{html.escape(figure["stat"])}</b><span>{html.escape(figure["title"])}</span></div>
  {chart}
</div>"""


WEEK_CSS = """
.week-days{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:clamp(5px,1vw,13px);padding:0;margin:0;list-style:none;font-family:var(--sans);font-variant-numeric:tabular-nums}
.week-days li{text-align:center;min-width:0}
.week-days div{height:110px;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;border-bottom:2px solid var(--ink)}
.week-days b{font-size:19px;line-height:1.2;margin-bottom:5px}
.week-days svg{overflow:visible;display:block}
.week-days rect{stroke:var(--ink);stroke-width:2;fill:#dbcdfa}
.week-days .post rect{fill:#ffe066}
.week-days span{display:block;margin-top:6px;font-size:14px;color:var(--ink-2)}

:root{--ink:#17150f;--ink-2:#4a443a;--sans:"Instrument Sans",sans-serif}
.top{display:grid;grid-template-columns:1fr auto 1fr}
.top .url{justify-self:end}
body{gap:0}
.main{justify-content:center;gap:37px;padding-top:36px}
h1{font-size:56px;letter-spacing:-.03em}
.chart-row{display:grid;grid-template-columns:410px 1fr;align-items:center;gap:42px}
.stat{font:800 98px/.96 "Schibsted Grotesk";letter-spacing:-.035em;word-spacing:4px}
.blurb{font:500 32px/1.2 var(--sans);margin:18px 0 0;color:var(--ink-2)}
.week-days div{height:148px;border-width:3px}
.week-days b{font-size:30px}
.week-days span{font-size:23px;margin-top:10px}
"""


STACK_CSS = """
.week-days div{height:176px}
.week-days .listed,.week-key .listed{fill:#dbcdfa;background:#dbcdfa}
.week-days .incident,.week-key .incident{fill:#ff9b73;background:#ff9b73}
.week-days text{font:700 22px/1 var(--sans);text-anchor:middle;fill:#17150f}
.week-key{display:flex;gap:26px;margin:0 0 26px;font:500 23px/1.2 var(--sans);color:var(--ink-2)}
.week-key span{display:flex;align-items:center;gap:10px}
.week-key i{width:20px;height:20px;border:2px solid var(--ink);border-radius:4px}
"""


def weekly_card(wk):
    review = wk["kev_review"]
    stat, bars = build.weekly_chart(wk, height=96)
    css, blurb = WEEK_CSS, f'new CISA KEV entries came after {html.escape(review["event"])}.'
    if review.get("incidents"):
        css, blurb = WEEK_CSS + STACK_CSS, f'CISA listings vs incidents made public after {html.escape(review["event"])}.'
    return f"""{header(build.week_label(wk["week"]), center=build.week_title(wk["week"]).upper())}
<style>{css}</style>
<div class="main"><h1>{html.escape(review["headline"])}</h1>
<div class="chart-row"><div><div class="stat">{stat}</div>
<p class="blurb">{blurb}</p></div>{bars}</div></div>"""


def kernel_card(v, n_bugs):
    """Show how many issues still lack a confirmed fix on each tracked kernel."""
    groups = {}
    for line in reversed(v["lines"]):
        family, _, release = line["line"].partition(" ")
        unresolved = build.open_issues(v, line["key"])
        # Debian uses package versions. Group the other distributions by release
        # when they have the same outstanding issues.
        label, value = (line["line"], line["latest"]) if family == "Debian" or not release else (family, release)
        groups.setdefault(label, {}).setdefault(frozenset(unresolved), []).append(value)

    rows = []
    for label, buckets in reversed(groups.items()):
        chips = []
        for issues, values in buckets.items():
            status = f"{len(issues)} open" if issues else f"All {n_bugs} fixed"
            color = "pending" if issues else "fixed"
            chips.append(f'<span class="chip {color}"><span>{html.escape(" · ".join(values))}</span>'
                         f'<b>{status}</b></span>')
        rows.append(f'<div class="dist"><strong>{html.escape(label)}</strong>{"".join(chips)}</div>')

    checked = build.nice_date(v["checked"])
    return f"""{header("tldrcve.com/versions/" + v["id"])}
<style>
.kernel {{gap:9px;padding-bottom:8px}}
.kernel h1 {{font-size:80px}}
.kernel .heading {{display:flex;align-items:center;justify-content:space-between;margin-bottom:7px}}
.kernel .kick {{text-align:right;font-size:26px}}
.kernel .kick small {{display:block;margin-top:9px;font-size:22px;letter-spacing:0;text-transform:none}}
.kernel .dist {{display:flex;gap:14px;align-items:center}}
.kernel strong {{flex:0 0 190px;font:700 32px/1 "Instrument Sans"}}
.kernel .chip {{white-space:nowrap}}
.kernel .chip span {{font:600 29px/1 "IBM Plex Mono"}}
.kernel .chip b {{font:700 29px/1 "Instrument Sans"}}
.kernel .pending b {{background:#fff0c2;color:#815100}}
.kernel .fixed b {{background:#dff3e4;color:#22663f}}
</style>
<div class="main kernel">
<div class="heading"><h1>{html.escape(v["name"])}</h1><div class="kick">Safe versions<small>{n_bugs} tracked issues · {checked}</small></div></div>
{"".join(rows)}</div>"""


def release_card(v):
    """Show current builds separately from the recommendation for each group."""
    groups = {}
    for line in v["lines"]:
        gaps = [u for u in v.get("unfixed", []) if line["key"] in u.get("keys", [])]
        if not gaps:
            label = "Latest safe versions"
        else:
            dates = sorted({u["expected"] for u in gaps if u.get("expected")})
            label = "Current builds · Open issues"
            if dates:
                label = "Current builds · Fixes due " + ", ".join(map(build.long_date, dates))
        state = "pending" if gaps else "fixed"
        groups.setdefault(label, []).append(
            f'<span class="chip {state}"><span>{html.escape(line["line"])}</span><b>{html.escape(line["latest"])}</b></span>')
    rows = "".join(f'<div class="label">{label}</div><div class="chips">{"".join(chips)}</div>'
                   for label, chips in groups.items())
    older = "".join(f'<span class="chip nofix"><span>{html.escape(u["line"])}</span><b>{build.fix_label(u)}</b></span>'
                    for u in v.get("unfixed", []) if not u.get("keys"))
    compact = " compact" if len(groups) > 1 else ""
    return f"""{header("tldrcve.com/versions/" + v["id"])}
<style>
.releases {{gap:14px}}
.releases.compact {{gap:7px}}
.releases.compact h1 {{font-size:64px}}
.releases.compact .label {{font-size:28px}}
.releases .heading {{display:flex;align-items:center;justify-content:space-between}}
.releases .label {{font:700 35px/1.15 "Instrument Sans"}}
.releases .chip {{white-space:nowrap}}
.releases .chip span {{padding:11px 10px}}
.releases .chip b {{padding:11px 12px}}
.releases .pending b {{background:#fff0c2;color:#815100}}
</style>
<div class="main releases{compact}">
<div class="heading"><h1{h1_size(v["name"])}>{html.escape(v["name"])}</h1><div class="kick">Safe versions</div></div>
{rows}<div class="chips">{older}</div></div>"""


def product_card(v, n_bugs):
    if v["id"] == "linux-kernel":
        return kernel_card(v, n_bugs)
    if build.show_current_builds(v):
        return release_card(v)
    lines = [(l["line"], l["latest"], False) for l in build.safe_lines(v)] + [(u["line"], build.fix_label(u), True) for u in v.get("unfixed", [])]
    fixed = [x for x in lines if not x[2]]
    nofix = [x for x in lines if x[2]]
    limit = 6 if v["id"] == "grafana" else 5
    shown = fixed[:4] + nofix[:1] if nofix else fixed[:limit]
    chips = "".join(f'<span class="chip{" nofix" if nf else ""}"><span>{html.escape(a)}</span><b>{html.escape(b)}</b></span>'
                    for a, b, nf in shown)
    if len(lines) > len(shown):
        chips += f'<span class="more">+{len(lines) - len(shown)} more</span>'
    note = f'<p class="line">{html.escape(v["older"])}</p>' if v["id"] == "headlessx" else ""
    return f"""{header("tldrcve.com/versions/" + v["id"])}
<div class="main"><div class="kick">Latest safe versions</div><h1{h1_size(v["name"])}>{html.escape(v["name"])}</h1>
<div class="chips">{chips}</div>{note}</div>"""


def h1_size(name: str) -> str:
    """Long product names get a smaller title so they fit on one line (about 0.56 em per character at 96px)."""
    size = min(96, int((W - 144) / (0.56 * len(name))))
    return "" if size == 96 else f' style="font-size:{size}px"'


def find_browser():
    for b in [os.environ.get("TLDRCVE_BROWSER")] + BROWSERS:
        if b and (Path(b).exists() or shutil.which(b)):
            return b
    sys.exit("No browser found. Set TLDRCVE_BROWSER to Chrome, Chromium, Firefox or Zen.")


def shoot(browser, html_file, png, profile):
    if "chrom" in browser.lower():
        cmd = [browser, "--headless=new", "--hide-scrollbars", "--force-device-scale-factor=1",
               f"--window-size={W},{H}", f"--screenshot={png}", "--virtual-time-budget=5000", html_file.as_uri()]
    else:
        cmd = [browser, "--headless", "-no-remote", "--profile", profile,
               f"--window-size={W},{H}", "--screenshot", str(png), html_file.as_uri()]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, check=False)
    # A failed browser can leave a partial screenshot, even on a zero exit.
    data = png.read_bytes() if png.is_file() else b""
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"\0\0\0\0IEND\xaeB`\x82")):
        sys.exit(f"The browser didn't finish writing {png}")


def documents(all_c):
    n_inc = sum(1 for c in all_c if build.is_incident(c))
    n_cve = sum(1 for c in all_c if not build.is_incident(c) and not build.is_topic(c))
    cards = {"default": default_card(n_cve, n_inc), **{c["slug"]: page_card(c) for c in all_c}}
    talked = "The ones people are actually talking about, in plain English."
    cards["cves"] = text_card("tldrcve.com/cves", None, count(n_cve, "CVE"), talked)
    cards["incidents"] = text_card("tldrcve.com/incidents", None, count(n_inc, "incident"), talked)
    cards["topics"] = text_card("tldrcve.com/topics", None, count(sum(1 for c in all_c if build.is_topic(c)), "topic"),
                                "What's true, and how much you should do.")
    cards["insights"] = text_card("tldrcve.com/insights", None, "Insights",
                                  "Original research on vulnerabilities, incidents and the software we use.")
    for article in build.INSIGHTS:
        cards[f'insights/{article["slug"]}'] = insight_card(article)
    cards["how-we-rate"] = text_card("tldrcve.com/how-we-rate", "How we rate", "The scare-o-meter",
                                     "Attacks, exploits and exposure count. A scary CVSS score alone doesn't.")
    cards["versions"] = text_card("tldrcve.com/versions", "Safe versions", "Latest safe versions",
                                  "The newest release on each line, with every bug we cover fixed.")
    for pid, v in build.VERSIONS.items():
        cards[f"versions/{pid}"] = product_card(v, len(build.product_pages(pid, all_c)))
    if build.WEEKS:
        cards["week"] = text_card("tldrcve.com/week", "Weekly review", "Every week",
                                  "New pages, what changed, and the patch days coming up.")
    for wk in build.WEEKS:
        w = wk["week"]
        if wk.get("kev_review"):
            cards[f"week/{build.week_slug(w)}"] = weekly_card(wk)
            continue
        d = build.week_data(w, all_c)
        cards[f"week/{build.week_slug(w)}"] = text_card(f"tldrcve.com/week/{build.week_slug(w)}", f"{build.week_title(w)}: Weekly review",
                                                        build.week_label(w),
                                                        f'{len(d["new"])} new, {len({c["slug"] for _, c, _ in d["changed"]})} updated, {len(d["ahead"])} dates coming up.')
    return {slug: f'<!doctype html><html><head><meta charset="utf-8">{FONTS}<style>{CSS}</style></head><body>{body}</body></html>'
            for slug, body in cards.items()}


def expected_keys(all_c):
    """What each card should be drawn from right now. build.py compares this with cards.json."""
    return {slug: hashlib.sha256(doc.encode()).hexdigest()[:16] for slug, doc in documents(all_c).items()}


def main():
    all_c = [json.loads(f.read_text()) for f in sorted((ROOT / "content").glob("*.json"))]
    cards = documents(all_c)
    keys = expected_keys(all_c)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_file = OUT / "cards.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
    browser = find_browser()
    done = 0
    with tempfile.TemporaryDirectory() as tmp:
        for slug, doc in cards.items():
            key = keys[slug]
            png = OUT / f"{slug}.png"
            if "--all" not in sys.argv and manifest.get(slug) == key and png.exists():
                continue
            png.parent.mkdir(parents=True, exist_ok=True)
            src = Path(tmp) / f"{slug.replace('/', '__')}.html"
            src.write_text(doc)
            # Render on the destination filesystem so replacement is atomic.
            # A timeout must leave the last working preview intact.
            with tempfile.TemporaryDirectory(dir=png.parent) as staging:
                candidate = Path(staging) / png.name
                shoot(browser, src, candidate, tmp)
                candidate.replace(png)
            manifest[slug] = key
            done += 1
            print(f"rendered {png.relative_to(ROOT)}")
    for slug in set(manifest) - set(cards):  # pages that were removed
        manifest.pop(slug)
        (OUT / f"{slug}.png").unlink(missing_ok=True)
    manifest_file.write_text(json.dumps(dict(sorted(manifest.items())), indent=2) + "\n")
    print(f"{done} card(s) rendered, {len(cards) - done} already up to date")


if __name__ == "__main__":
    main()
