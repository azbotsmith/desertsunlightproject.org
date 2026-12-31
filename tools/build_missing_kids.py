#!/usr/bin/env python3
"""Build the Missing Migrant Children tracker.

Sources: missing-kids/data/counts.csv, cases.csv, policy.csv (copied verbatim
from the research folder), missing-kids/data/gaps.csv (public table only) and
missing-kids/data/cases-claude.json (Claude's MK-001 case
table, after a docket check). Child-labor cases and the claims timeline come from
missing-kids/data/child-labor-cases.csv and claims-timeline.csv (Mimir's MK-002, checked).

Run:   python3 tools/build_missing_kids.py
Check: python3 tools/build_missing_kids.py --check
"""
import argparse, csv, html, json, re, sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
DATA = SITE / "missing-kids" / "data"
OUT = SITE / "missing-kids" / "index.html"

ap = argparse.ArgumentParser()
ap.add_argument("--check", action="store_true")
args = ap.parse_args()

BANNED = re.compile(r"(nytimes\.com|cnn\.com|msnbc\.com|ms\.now|foxnews\.com|snopes\.com|politifact\.com|adl\.org)", re.I)
dropped = []

def readcsv(name):
    with open(DATA / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

counts = readcsv("counts.csv")
cases = readcsv("cases.csv")
policy = readcsv("policy.csv")
claude = json.loads((DATA / "cases-claude.json").read_text())

def e(s):
    return html.escape(str(s or ""), quote=True)

def fmt(fig):
    fig = str(fig)
    return f"{int(fig):,}" if fig.isdigit() else fig

def status_class(s):
    s = s.lower()
    if s.startswith("confirmed"): return "mk-confirmed"
    if s.startswith("disputed"): return "mk-disputed"
    if s.startswith("claimed"): return "mk-claimed"
    return "mk-claimed"

def badge(s):
    return f'<span class="mk-badge {status_class(s)}">{e(s)}</span>'

def link(url, label="Source"):
    if not url:
        return ""
    if BANNED.search(url):
        dropped.append(url)
        return ""
    return f'<a href="{e(url)}">{e(label)}</a>'

def extra_links(note):
    urls = re.findall(r"https?://[^\s)]+", note or "")
    return urls

SECONDARY = ("worthynews.com", "washingtonstand.com")

def source_cell(url, note=""):
    parts = [link(url)]
    if any(d in (url or "") for d in SECONDARY):
        parts.append('<span class="mk-badge mk-secondary">Secondary source</span>')
    for u in extra_links(note):
        u = u.rstrip(".,;")
        if u != url:
            parts.append(link(u, "Related record"))
    return '<span class="sl">' + '</span> <span class="sl">'.join(p for p in parts if p) + "</span>"

def td(label, content, th=False):
    if th:
        return f'<th scope="row" data-label="{e(label)}">{content}</th>'
    return f'<td data-label="{e(label)}">{content}</td>'

def table(caption, headers, rows, cls=""):
    h = "".join(f'<th scope="col">{e(x)}</th>' for x in headers)
    body = "\n".join("<tr>" + "".join(r) + "</tr>" for r in rows)
    return (f'<div class="mk-scroll" tabindex="0" role="region" aria-label="{e(caption)}">'
            f'<table class="mk-table {cls}"><caption>{e(caption)}</caption>'
            f"<thead><tr>{h}</tr></thead><tbody>\n{body}\n</tbody></table></div>")

# ---------- 2. claims vs records ----------
claim_rows = [r for r in counts if r["metric"].startswith("CLAIM:")]
claims_html = table(
    "Public claims about missing, found, rescued or recovered children, and what the records show",
    ["Claim", "Figure", "Date", "Who said it", "Status", "What the records show", "Source"],
    [[td("Claim", e(r["metric"].replace("CLAIM: ", "")), th=True),
      td("Figure", e(fmt(r["figure"]))),
      td("Date", e(r["date"])),
      td("Who said it", e(r["who"])),
      td("Status", badge(r["status"])),
      td("What the records show", e(r["note"])),
      td("Source", source_cell(r["source_url"], r["note"]))] for r in claim_rows])

# ---------- 3. real counts ----------
ref = {r["period"]: r for r in counts if r["metric"] == "Children referred to ORR by DHS"}
rel = {r["period"]: r for r in counts if r["metric"] == "Children released to sponsors (national total)"}
years = ["FY2019", "FY2020", "FY2021", "FY2022", "FY2023", "FY2024", "FY2025", "FY2026"]
maxv = max(int(ref[y]["figure"]) for y in years)
bars = []
for y in years:
    a, b = int(ref[y]["figure"]), int(rel[y]["figure"])
    bars.append(
        f'<div class="mk-bar-row"><span class="mk-bar-year">{y}</span>'
        f'<span class="mk-bar-pair">'
        f'<span class="mk-bar-line"><span class="mk-bar mk-bar-ref" style="width:{a / maxv * 100:.1f}%"></span><span class="mk-bar-val">{a:,} referred</span></span>'
        f'<span class="mk-bar-line"><span class="mk-bar mk-bar-rel" style="width:{b / maxv * 100:.1f}%"></span><span class="mk-bar-val">{b:,} released</span></span>'
        f"</span></div>")
chart = ('<figure class="mk-chart" aria-labelledby="chart-cap"><figcaption id="chart-cap">Children referred to ORR by DHS, and children released to sponsors, by fiscal year. '
         'The same numbers are in the table below.</figcaption>'
         '<p class="mk-legend-inline"><span class="mk-key mk-bar-ref"></span> Referred to ORR <span class="mk-key mk-bar-rel"></span> Released to sponsors</p>'
         + "\n".join(bars) + "</figure>")

fy_rows = []
for y in years + ["FY2027 (Oct 1-Nov 30 2026)"]:
    a, b = ref.get(y), rel.get(y)
    def cell(r, label):
        if not r:
            return td(label, "Not posted yet")
        note = f'<div class="mk-note">{e(r["note"])}</div>' if r["note"] else ""
        return td(label, f'<a href="{e(r["source_url"])}">{e(fmt(r["figure"]))}</a>{note}<div>{badge(r["status"])}</div>')
    fy_rows.append([td("Fiscal year", e(y), th=True), cell(a, "Referred to ORR"), cell(b, "Released to sponsors")])
fy_table = table("Referrals to ORR and releases to sponsors by fiscal year (national)",
                 ["Fiscal year", "Referred to ORR by DHS", "Released to sponsors"], fy_rows)

def counts_table(caption, rows):
    return table(caption, ["Measure", "Figure", "Date", "Period", "Who", "Status", "Note", "Source"],
        [[td("Measure", e(r["metric"]), th=True),
          td("Figure", e(fmt(r["figure"]))),
          td("Date", e(r["date"])),
          td("Period", e(r["period"])),
          td("Who", e(r["who"])),
          td("Status", badge(r["status"])),
          td("Note", e(r["note"])),
          td("Source", source_cell(r["source_url"], r["note"]))] for r in rows])

prs = [r for r in counts if r["metric"].startswith("Share of released children referred")]
summ = [r for r in counts if r["metric"] == "Children released to sponsors FY2021-FY2024"]
oig = [r for r in counts if ("OIG" in r["who"])]
backlog = [r for r in counts if r["who"] in ("HHS via Sen. Grassley", "ORR fraud memo", "ORR Acting Director Angie Salazar", "Rep. Andy Biggs at House Oversight hearing")]

# ---------- 4. enforcement ----------
def fix36(s):
    return s

agg_rows = []
for r in cases:
    status = r["status"]
    note = r["note"]
    if "36 investigations accepted for prosecution" in status:
        note = note + ' Wording note: HHS\'s "36 prosecutions" means U.S. Attorneys accepted 36 investigations for prosecution. It does not mean 36 cases were filed or 36 people were convicted.'
    agg_rows.append([
        td("Date", e(r["date"]), th=True),
        td("Who or what", e(r["defendants"])),
        td("What it covers", e(r["charges"])),
        td("Agency or court", e(r["court_district"])),
        td("Result reported", e(status)),
        td("Sentence", e(r["sentence"])),
        td("Children", e(r["child_count_if_stated"])),
        td("Administration", e(r["administration_period"])),
        td("Note", e(note)),
        td("Source", source_cell(r["source_url"], r["note"]))])
agg_table = table("Official and reported enforcement tallies (totals, not individual defendants)",
                  ["Date", "Who or what", "What it covers", "Agency or court", "Result reported", "Sentence", "Children", "Administration", "Note", "Source"], agg_rows)

def case_group(g):
    rows = []
    for r in g["rows"]:
        links = " ".join(f'<span class="sl">{link(u, l)}</span>' for l, u in r["links"])
        rows.append([
            td("Defendant", e(r["defendant"]), th=True),
            td("Date", e(r["date"])),
            td("Charges", e(r["charges"])),
            td("Court", e(r["court"])),
            td("Status", e(r["status"])),
            td("Sentence", e(r["sentence"])),
            td("Children", e(r["children"])),
            td("Administration", e(r["admin"])),
            td("Docket check", e(r["check"])),
            td("Source", links)])
    n = sum(2 if " and " in r["defendant"] and g["id"] == "charged" else 1 for r in g["rows"])
    return (f'<h3 id="cases-{g["id"]}">{e(g["title"])} ({n} defendant{"s" if n != 1 else ""})</h3><p>{e(g["intro"])}</p>'
            + table(f'{g["title"]}: case-by-case list',
                    ["Defendant", "Date", "Charges", "Court", "Status", "Sentence", "Children", "Administration", "Docket check", "Source"], rows))

case_groups = "\n".join(case_group(g) for g in claude["groups"])


labor = readcsv("child-labor-cases.csv")
timeline = readcsv("claims-timeline.csv")

def status_badges(value):
    parts = [x.strip() for x in value.split("; ")]
    return " ".join(badge(x) for x in parts)

def links_cell(r):
    parts = []
    for i, (label, url) in enumerate(json.loads(r["links"])):
        part = link(url, label)
        if r["source_type"] == "Secondary" and i == 0:
            part += ' <span class="mk-badge mk-secondary">Secondary source</span>'
        if part:
            parts.append('<span class="sl">' + part + "</span>")
    return " ".join(parts)

def anchor(r):
    return "claim-" + r["id"][1:]

def labor_table(rows, caption):
    out = []
    for r in rows:
        result = e(r["outcome"])
        if r["id"] == "A02":
            result += '<div class="mk-note">' + e(r["criminal_record"]) + "</div>"
        out.append([
            td("Company", e(r["company"]) + '<div class="mk-note">' + e(r["date"]) + "</div>", th=True),
            td("Location", e(r["location"])),
            td("Children", e(r["children"])),
            td("What the record shows", result),
            td("Were the children migrants?", e(r["migration_status"])),
            td("Source", links_cell(r))])
    return table(caption, ["Company", "Location", "Children", "What the record shows", "Were the children migrants?", "Source"], out, "mk-labor")

labor_known = [r for r in labor if not r["migration_status"].startswith("Unconfirmed")]
labor_unknown = [r for r in labor if r["migration_status"].startswith("Unconfirmed")]
gao_url = "https://files.gao.gov/reports/GAO-26-107722/index.html"
mimir_html = (
    f'<p>This selected list has {len(labor)} civil cases brought by the federal Labor Department or by states. '
    'A civil case is not a criminal conviction. These cases are kept separate from the individual defendants listed above, '
    'and nobody named here is added to those totals.</p>'
    '<p>Do not add the numbers of children together. Some children worked for more than one contractor. '
    'None of these records says how many of the children were unaccompanied minors released by the Office of Refugee Resettlement.</p>'
    f'<h4>Cases where a record says migrant or undocumented children were involved ({len(labor_known)})</h4>'
    + labor_table(labor_known, "Child-labor cases involving migrant or undocumented children")
    + f'<h4>Cases where the children\'s immigration status is unconfirmed ({len(labor_unknown)})</h4>'
    + labor_table(labor_unknown, "Child-labor cases: children's immigration status unconfirmed")
    + f'<p>The <a href="{gao_url}">Government Accountability Office report of September 2026</a> describes limits in federal child-labor data and in checking young workers.</p>'
)

def timeline_table(rows, caption):
    out = []
    for r in rows:
        out.append([
            '<th scope="row" data-label="Date" id="' + anchor(r) + '">' + e(r["date"]) + "</th>",
            td("Who said it", e(r["who"])),
            td("Claim or finding", e(r["claim"])),
            td("Status", status_badges(r["status"])),
            td("What the records show", e(r["records"])),
            td("Source", links_cell(r))])
    return table(caption, ["Date", "Who said it", "Claim or finding", "Status", "What the records show", "Source"], out, "mk-timeline")

tl_biden = [r for r in timeline if r["administration"].startswith("Biden")]
tl_trump = [r for r in timeline if r["administration"].startswith("Trump")]
timeline_html = (
    '<h3 id="claims-timeline">Timeline of official claims, 2023 to 2026</h3>'
    f'<p>This selected timeline lists {len(timeline)} statements and government reports during the Biden and Trump administrations, including statements by members of Congress. '
    'The same test is used throughout: does the record show that the children were actually missing, found safe, or rescued?</p>'
    '<p>Do not subtract one official number from another. Officials gave different starting numbers, such as 300,000, 450,000 and 476,000, and did not show that they were counting the same children. '
    'HHS is the U.S. Department of Health and Human Services. DHS is the U.S. Department of Homeland Security. ICE is Immigration and Customs Enforcement.</p>'
    '<h4>During the Biden administration</h4>'
    + timeline_table(tl_biden, f"Official claims during the Biden administration ({len(tl_biden)})")
    + '<h4>During the Trump administration</h4>'
    + timeline_table(tl_trump, f"Official claims during the Trump administration ({len(tl_trump)})")
    + '<p>When the government has not released a breakdown, that alone does not prove an official deliberately gave false information, and it does not prove every child was safe. '
    'There is still no public count showing how many different children were reached in person, how many were reached only through a sponsor, how many were removed from danger, and how many remain unlocated.</p>'
)

# ---------- 5. policy ----------
pol_rows = []
for r in policy:
    pol_rows.append([
        td("Date", e(r["date"]), th=True),
        td("Administration", e(r["administration"])),
        td("Change", e(r["change"])),
        td("Effect", e(r["effect"])),
        td("Status", badge(r["status"])),
        td("Source", source_cell(r["source_url"], r["effect"]))])
policy_table = table("Policy changes under the Biden and Trump administrations",
                     ["Date", "Administration", "Change", "Effect", "Status", "Source"], pol_rows)


combined = []
for r in policy:
    d = r["date"]
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", d)
    key = f'{m.group(1)}-{m.group(2)}-{m.group(3) or "01"}' if m.group(2) else f'{m.group(1)}-04-01'
    combined.append((key, [
        td("Date", e(d), th=True),
        td("Administration in office", e(r["administration"])),
        td("Type", "Policy or oversight event"),
        td("What happened", '<strong>' + e(r["change"]) + '</strong><div class="mk-note">' + e(r["effect"]) + '</div>'),
        td("Status", badge(r["status"])),
        td("Source", source_cell(r["source_url"], r["effect"]))]))
for r in timeline:
    combined.append((r["sort_date"], [
        td("Date", '<a href="#' + anchor(r) + '">' + e(r["date"]) + '</a>', th=True),
        td("Administration in office", e(r["administration"].replace(" administration period", ""))),
        td("Type", "Official claim or report"),
        td("What happened", '<strong>' + e(r["who"]) + '</strong><div>' + e(r["claim"]) + '</div>'),
        td("Status", status_badges(r["status"])),
        td("Source", links_cell(r))]))
combined.sort(key=lambda x: x[0])
combined_table = table("Policy changes and official claims in date order",
    ["Date", "Administration in office", "Type", "What happened", "Status", "Source"], [c[1] for c in combined], "mk-combined")

# ---------- 6. gaps ----------
# Public table only. Do not copy the private research notes into the site.
gap_rows = []
for r in readcsv("gaps.csv"):
    gap_rows.append([td("#", e(r["number"])), td("Missing number", e(r["missing_number"]), th=True),
                     td("Who holds it", e(r["who_holds_it"])), td("Why it matters", e(r["why_it_matters"]))])
gaps_table = table("Numbers the public cannot get, and which agency holds them",
                   ["#", "Missing number", "Who holds it", "Why it matters"], gap_rows)

# ---------- 7. Arizona ----------
az = [r for r in counts if r["metric"].startswith(("Arizona", "Maricopa", "Pima"))]
az_table = counts_table("Arizona, Maricopa County and Pima County: children released to sponsors", az)

# ---------- sources list ----------
all_urls = []
for r in counts + policy:
    for u in [r["source_url"]] + extra_links(r.get("note", "") + " " + r.get("effect", "")):
        u = u.rstrip(".,;")
        if u not in all_urls and not BANNED.search(u):
            all_urls.append(u)
for r in cases:
    if r["source_url"] not in all_urls:
        all_urls.append(r["source_url"])
for g in claude["groups"]:
    for r in g["rows"]:
        for _, u in r["links"]:
            if u not in all_urls:
                all_urls.append(u)
for r in labor + timeline:
    for _, u in json.loads(r["links"]):
        if u not in all_urls and not BANNED.search(u):
            all_urls.append(u)
if gao_url not in all_urls:
    all_urls.append(gao_url)
for r in readcsv("smuggling-cases.csv"):
    for u in (r["source_url"], r.get("news_url", ""), r.get("docket_url", "")):
        if u and u not in all_urls and not BANNED.search(u):
            all_urls.append(u)
    if r.get("related_dockets"):
        for _, u in json.loads(r["related_dockets"]):
            if u and u not in all_urls and not BANNED.search(u):
                all_urls.append(u)
sources_list = "\n".join(f'<li><a href="{e(u)}">{e(u)}</a></li>' for u in all_urls)

smuggling = readcsv("smuggling-cases.csv")
smuggling_parts = []
for r in smuggling:
    sid = "smuggling-" + re.sub(r"[^a-z0-9]+", "-", r["id"].lower()).strip("-")
    sources = [link(r["source_url"], "Justice Department")]
    if r.get("docket_url"):
        sources.append(link(r["docket_url"], r.get("docket_label") or "Court docket"))
    if r.get("related_dockets"):
        for label, url in json.loads(r["related_dockets"]):
            sources.append(link(url, label))
    if r.get("news_url"):
        sources.append(link(r["news_url"], r.get("news_label") or "News report") + ' <span class="mk-badge mk-secondary">Secondary source</span>')
    if r.get("docket_note"):
        sources.append(e(r["docket_note"]))
    charges = "".join("<p>" + e(line) + "</p>" for line in r["charges"].splitlines() if line.strip())
    smuggling_parts.append(
        '<article class="mk-case" id="' + sid + '">'
        '<p class="mk-case-label">' + e(r["category"]) + '</p>'
        '<h3>' + e(r["title"]) + '</h3>'
        '<p class="mk-note">' + e(r["location"]) + '. Announced ' + e(r["announced"]) + '.</p>'
        '<p><strong>' + e(r["classification"]) + '</strong></p>'
        '<p>' + e(r["summary"]) + '</p>'
        '<h4>What agents found</h4><p>' + e(r["found"]) + '</p>'
        '<h4>Charges</h4>' + charges +
        '<p><strong>Status:</strong> ' + e(r["status"]) + '</p>'
        '<p><strong>Sources:</strong> ' + " ".join('<span class="sl">' + x + '</span>' for x in sources) + '</p>'
        '</article>'
    )
smuggling_html = "\n".join(smuggling_parts)

NAV_OLD = '<li><a href="/congressional-trades/">Congressional Stock Trades</a></li>'
NAV_NEW = NAV_OLD + '<li><a href="/missing-kids/" aria-current="page">Human Trafficking and Smuggling</a></li>'

shell = (SITE / "congressional-trades" / "index.html").read_text()
head = shell[: shell.index("<main")]
tail = shell[shell.index("</main>") + len("</main>"):]
head = head.replace('<li><a href="/congressional-trades/" aria-current="page">Congressional Stock Trades</a></li>',
                    '<li><a href="/congressional-trades/">Congressional Stock Trades</a></li>')
head = head.replace('<li><a href="/missing-kids/">Human Trafficking and Smuggling</a></li>', '')
head = head.replace('<li><a href="/congressional-trades/" aria-current="page">Congressional Stock Trades</a></li>', '<li><a href="/congressional-trades/">Congressional Stock Trades</a></li>')
if NAV_NEW not in head:
    head = head.replace(NAV_OLD, NAV_NEW, 1)
if '<li><a href="/support.html">Support</a></li>' not in head:
    head = head.replace('<li><a href="/contact.html">Contact</a></li>', '<li><a href="/support.html">Support</a></li><li><a href="/contact.html">Contact</a></li>', 1)
head = re.sub(r"<title>.*?</title>", "<title>Human Trafficking and Smuggling: Claims and Records | Desert Sunlight Project</title>", head)
head = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="Human trafficking and smuggling claims and records: unaccompanied migrant children, official counts and government policy, plus smuggling cases in Arizona labeled by the actual charges.">', head)
head = head.replace('<link rel="canonical" href="https://desertsunlightproject.org/congressional-trades/">',
                    '<link rel="canonical" href="https://desertsunlightproject.org/missing-kids/">')
head = head.replace('content="Buy Low, Legislate High | Desert Sunlight Project"', 'content="Human Trafficking and Smuggling: Claims and Records | Desert Sunlight Project"')
head = re.sub(r'<meta property="og:description" content="[^"]*">', '<meta property="og:description" content="Human trafficking and smuggling claims and records: unaccompanied migrant children, official counts and government policy, plus smuggling cases in Arizona labeled by the actual charges.">', head)
head = head.replace('<meta property="og:url" content="https://desertsunlightproject.org/congressional-trades/">', '<meta property="og:url" content="https://desertsunlightproject.org/missing-kids/">')
head = head.replace('<link rel="stylesheet" href="/congressional-trades/trades.css">', '<link rel="stylesheet" href="/missing-kids/missing-kids.css">')
head = re.sub(r'<div class="page-head">.*?</div></div>\n',
              '<div class="page-head"><div class="wrap"><h1>Human Trafficking and Smuggling: Claims and Records</h1><p>Public claims about unaccompanied migrant children set next to the government records, followed by separate smuggling and trafficking cases in Arizona.</p></div></div>\n',
              head, flags=re.S)
tail = tail.replace('<script src="/congressional-trades/trades.js" defer></script>\n', "")

legend = """<div class="note mk-legend" id="legend"><h2 id="legend-h" class="mk-legend-h">How to read the status labels</h2>
<ul>
<li><span class="mk-badge mk-confirmed">Confirmed</span> An official government record states this figure or action.</li>
<li><span class="mk-badge mk-claimed">Claimed</span> An official said it, but the data behind it has not been released.</li>
<li><span class="mk-badge mk-disputed">Disputed</span> The figure is contested, or it counts something different from what the claim says.</li>
<li><span class="mk-badge mk-secondary">Secondary source</span> The link is a news report or a transcript published outside the government, not the official record itself.</li>
</ul>
<p>Some rows carry a longer status, such as "Confirmed (report exists); findings Disputed". That means the document exists, but what it concludes is disputed.</p>
</div>"""

content = f"""<main id="main"><div class="wrap mk">
<nav class="mk-jump" aria-label="On this page"><a href="#missing-migrant-children">Missing migrant children</a><a href="#arizona-smuggling">Smuggling and trafficking cases in Arizona</a><a href="#claims">Claims vs. records</a><a href="#counts">The real counts</a><a href="#enforcement">Enforcement outcomes</a><a href="#labor">Child-labor cases</a><a href="#policy">Policy timeline</a><a href="#gaps">What nobody will tell us</a><a href="#arizona">Arizona</a><a href="#method">Method and sources</a></nav>
<div id="missing-migrant-children" class="mk-part"><h2 class="mk-part-h">Missing migrant children</h2></div>
<p>This tracker puts public claims about unaccompanied migrant children next to the government records. It holds the Biden administration and the Trump administration to the same standard. It lays out facts and open questions. It does not reach verdicts about anyone.</p>
{legend}

<section aria-labelledby="claims"><h2 id="claims">1. Claims vs. records</h2>
<p>Officials have described large numbers of children as missing, found, rescued or recovered. The table shows each claim, who made it, and what the records show about what the number counts.</p>
{claims_html}
<p>The detailed timeline below adds official records for these figures: <a href="#claim-10">300,000</a>, <a href="#claim-21">450,000</a>, <a href="#claim-13">476,000 and 22,000</a>, <a href="#claim-16">62,000</a>, <a href="#claim-18">129,143</a> and <a href="#claim-23">146,000</a>. DHS wrote to Congress that 145,967 children had been "accounted for," which does not mean 146,000 were rescued from danger.</p>
{timeline_html}
</section>

<section aria-labelledby="counts"><h2 id="counts">2. The real counts</h2>
<h3 id="counts-fy">Referrals and releases by fiscal year</h3>
<p>The federal fiscal year runs from October 1 to September 30. Releases can be higher than referrals in a year because children referred late in the prior year are released later.</p>
{chart}
{fy_table}
{counts_table("Children released to sponsors, FY2021-FY2024 total", summ)}
<h3 id="counts-prs">Follow-up help after release</h3>
{counts_table("Share of released children referred for post-release services", prs)}
<h3 id="counts-oig">Inspector General findings</h3>
{counts_table("DHS and HHS Inspector General figures", oig)}
<h3 id="counts-backlog">Backlog, fraud and lost-contact figures</h3>
{counts_table("HHS backlog and other reported figures", backlog)}
</section>

<section aria-labelledby="enforcement"><h2 id="enforcement">3. Enforcement outcomes</h2>
<p>Being charged is not the same as being convicted. A person who is charged is presumed innocent unless convicted.</p>
<h3 id="tallies">Official and reported tallies</h3>
{agg_table}
<h3 id="case-list">Case-by-case list</h3>
<p>This is a targeted search of public releases and court records, not a full sweep of every court, so treat each count as a minimum. State cases are the biggest gap. Each row was checked against the Justice Department release or court record linked in it on {e(claude["checked"])}.</p>
<p>Across the three lists below there are 14 convictions: 9 sentenced, and 5 who pleaded guilty with no sentence found. Five defendants are charged only. Douglas Price, Gladys Marina Caal Chen and Dianne Guadian are updated from court minute entries that were relayed for this page. Those three dockets were not rechecked here.</p>
{case_groups}
<h3 id="labor">Child-labor cases</h3>
{mimir_html}
</section>

<section aria-labelledby="policy"><h2 id="policy">4. Policy timeline, both administrations</h2>
<p>This timeline puts policy changes and official claims in date order. For each claim, select the date to see what the records show. The administration listed is the one in office at the time.</p>
{combined_table}
</section>

<section aria-labelledby="gaps"><h2 id="gaps">5. What nobody will tell us</h2>
<p>These are the numbers that would show whether children are safe, and which agency holds each one. None of them has been published.</p>
{gaps_table}
</section>

<section aria-labelledby="arizona"><h2 id="arizona">6. Arizona and Maricopa County</h2>
<p>The county table lists only counties with 50 or more releases in a year. No Arizona prosecution outcome for a sponsor was found in the sources checked.</p>
{az_table}
</section>

<section aria-labelledby="arizona-smuggling" class="mk-part"><h2 id="arizona-smuggling" class="mk-part-h">Smuggling and trafficking cases in Arizona</h2>
<p>Smuggling and trafficking are different crimes. Smuggling means moving people across the border illegally. Trafficking means forcing or tricking people into labor or sex, or using coercion to do so. Each case below is labeled by the actual charges filed. These cases are separate and are not included in any of the counts about missing migrant children above.</p>
{smuggling_html}
</section>

<section aria-labelledby="method"><h2 id="method">7. Method and sources</h2>
<ul>
<li>Counts, tallies, policy changes and gaps come from official data and records where possible: the Office of Refugee Resettlement (ORR), the DHS and HHS Inspectors General, the Justice Department, and congressional letters and hearings. Figures are shown as published.</li>
<li>Each figure links to its source and shows its status. The labels are explained at the top of the page.</li>
<li>The case-by-case list was built from Justice Department releases and checked against court records and later releases. Where a news report describes an outcome that no official record confirms, the row says so and the person is not counted as convicted.</li>
<li>The child-labor cases and the 2023 to 2026 claims timeline were checked against their linked sources on December 30, 2026. The criminal outcomes in the Fayette child-labor case come from the Labor Department's Inspector General report.</li>
<li>The Arizona smuggling and trafficking cases are checked against Justice Department releases. Where a court docket was found, the case links to it. Where the docket could not be retrieved, the case says the docket link is pending. Where a news report gives an additional detail, the case marks that report as a secondary source.</li>
<li>Records can change, and later releases may update outcomes.</li>
</ul>
<h3 id="sources">Sources</h3>
<ol class="mk-sources">
{sources_list}
</ol>
<p>Found an error? Write to <a href="mailto:hello@azbotsmith.com">hello@azbotsmith.com</a> and name the row.</p>
</section>

<p class="mk-nofund"><strong>No fundraising.</strong> This section is a free public record. It is kept separate from any donation or support request.</p>
</div></main>
"""

page = head + content + tail
if args.check:
    if OUT.exists() and OUT.read_text() == page:
        print("up to date"); sys.exit(0)
    print("out of date"); sys.exit(1)
OUT.write_text(page)
print("wrote", OUT, "dropped banned:", dropped)
