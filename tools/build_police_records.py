#!/usr/bin/env python3
"""Build police-records.html, the Arizona police records section.

Reads data/police-records.json (final AZPOST Board actions copied from official
meeting minutes) and writes police-records.html. The record list is written into
the page, so it can be read without JavaScript; police-records/police-records.js
adds search and filters.

Usage:
  python3 tools/build_police_records.py          # write police-records.html
  python3 tools/build_police_records.py --check  # exit 1 if the page is out of date
"""
import html
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "police-records.json"
OUT = ROOT / "police-records.html"

NAV_ITEMS = [
    ("/", "Home"), ("/about.html", "About"), ("/tools.html", "Tools"), ("/search.html", "Search"),
    ("/civic-watch.html", "Civic Watch"), ("/public-dollars.html", "Public Dollars"),
    ("/ai-legislation.html", "AI Legislation"), ("/police-records.html", "Police Records"), ("/paper-checks/", "Paper Checks"),
    ("/congressional-trades/", "Congressional Stock Trades"), ("/errors-and-questions.html", "Errors and Questions"), ("/support.html", "Support"),
    ("/contact.html", "Contact"),
]
VR = "Voluntary relinquishment"
ACTION_ORDER = ["Revocation", "Suspension", "Temporary denial", "Permanent denial", VR]


def e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def nav():
    items = []
    for href, label in NAV_ITEMS:
        cur = ' aria-current="page"' if href == "/police-records.html" else ""
        items.append('<li><a href="%s"%s>%s</a></li>' % (href, cur, label))
    return '<nav aria-label="Main"><ul>' + "".join(items) + "</ul></nav>"


def rid(r):
    return r.get("id") or "case-%s-%s" % (r["caseNumber"].replace("/", "-"), r["meetingDate"])


def search_text(r):
    parts = [r["officer"], r["caseNumber"], r["agency"], r["action"], r["actionDetail"],
             r.get("conduct") or "", r["meetingLabel"]]
    return " ".join(parts).lower()


def card(r):
    vol = r["action"] == VR
    h = ['<li class="pr-card%s" id="%s" data-agency="%s" data-action="%s" data-text="%s">'
         % (" pr-vol" if vol else "", e(rid(r)), e(r["agency"]), e(r["action"]), e(search_text(r)))]
    h.append('<p class="pr-badge" data-action="%s">%s</p>' % (e(r["action"]), e(r["action"])))
    h.append("<h3>%s</h3>" % e(r["officer"]))
    h.append('<p class="pr-meta">%s · Case %s · Board meeting %s</p>'
             % (e(r["agency"]), e(r["caseNumber"]), e(r["meetingLabel"])))
    h.append('<p class="pr-detail">%s</p>' % e(r["actionDetail"]))
    if vol:
        h.append('<p class="pr-volnote">Voluntary relinquishment: the minutes state that certification was relinquished without admitting to any misconduct. This is not a revocation or a finding of misconduct.</p>')
    if r.get("conduct"):
        h.append('<div class="pr-conduct"><span>Conduct described in the AZPOST Integrity Bulletin</span><p>%s</p></div>'
                 % e(r["conduct"].strip()))
    elif not vol:
        h.append('<p class="pr-noconduct">No conduct description is available for this case.</p>')
    links = ['<a href="%s" rel="noopener">Official minutes%s, %s (PDF)</a>' % (e(r["minutesUrl"]), " (draft)" if "draft" in r["minutesUrl"].lower() else "", e(r["meetingLabel"].replace(" (draft minutes)", "")))]
    if r.get("bulletinUrl"):
        links.append('<a href="%s" rel="noopener">%s (PDF)</a>' % (e(r["bulletinUrl"]), e(r.get("bulletinLabel") or "Integrity Bulletin")))
    links.append('<a href="#%s" class="pr-perm">Link to this record</a>' % e(rid(r)))
    h.append('<p class="pr-links">' + " ".join(links) + "</p>")
    h.append("</li>")
    return "".join(h)


def build():
    d = json.loads(DATA.read_text())
    recs = d["records"]
    cov = d["coverage"]
    meetings = cov["meetingsIncluded"]
    counts = Counter(r["action"] for r in recs)
    disc = [r for r in recs if r["action"] != VR]
    vol = [r for r in recs if r["action"] == VR]
    agencies = sorted({r["agency"] for r in recs}, key=lambda s: s.lower())
    actions = [a for a in ACTION_ORDER if counts.get(a)]
    n_meet_total = cov.get("meetingsReviewed")
    desc = ("Search final actions by the Arizona Peace Officer Standards and Training Board (AZPOST): "
            "suspensions, denials, revocations and voluntary relinquishments, each linked to the official minutes.")
    title = "Arizona Police Records | Desert Sunlight Project"

    o = []
    A = o.append
    A("<!doctype html>")
    A('<html lang="en">')
    A("<head>")
    A('<meta charset="utf-8">')
    A('<meta name="viewport" content="width=device-width, initial-scale=1">')
    A("<title>%s</title>" % title)
    A('<meta name="description" content="%s">' % e(desc))
    A('<link rel="canonical" href="https://desertsunlightproject.org/police-records.html">')
    A('<meta name="theme-color" content="#1f1d3d">')
    A('<link rel="icon" href="/favicon.svg" type="image/svg+xml">')
    A('<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">')
    A('<link rel="apple-touch-icon" href="/apple-touch-icon.png">')
    A('<meta property="og:type" content="website">')
    A('<meta property="og:site_name" content="Desert Sunlight Project">')
    A('<meta property="og:title" content="%s">' % title)
    A('<meta property="og:description" content="%s">' % e(desc))
    A('<meta property="og:url" content="https://desertsunlightproject.org/police-records.html">')
    A('<meta property="og:image" content="https://desertsunlightproject.org/img/og.jpg">')
    A('<meta name="twitter:card" content="summary_large_image">')
    A('<link rel="stylesheet" href="/site.css">')
    A('<link rel="stylesheet" href="/police-records/police-records.css">')
    A("</head>")
    A('<body id="top">')
    A('<a class="skip" href="#main">Skip to main content</a>')
    A('<header class="site"><div class="wrap bar">')
    A('<a class="brand" href="/"><img src="/favicon.svg" alt="" width="34" height="34">Desert Sunlight Project</a>')
    A(nav())
    A("</div></header>")
    A("")
    A('<div class="page-head"><div class="wrap"><h1>Arizona Police Records</h1>'
      "<p>Final actions on peace officer certification by the Arizona Peace Officer Standards and Training Board (AZPOST), from the Board’s official meeting minutes.</p></div></div>")
    A('<main id="main" class="pr"><div class="wrap">')
    A("")
    A('<div class="pr-notice" role="note">')
    A("<p><strong>This is a partial set, not a complete record.</strong> It lists %d final actions from %d Board meetings held in 2025 and 2026, and only records whose officer name, agency, case number and final action could be read clearly in the minutes. "
      "The minutes do not include employment history, so this page cannot show where an officer worked before or after, or officers moving between departments. "
      "A name match is not proof that two records are the same person. Always check the linked official minutes.</p>"
      % (len(recs), len(meetings)))
    A("<p>Voluntary relinquishments are listed in their own section below. The minutes state that they were made without admitting to any misconduct, so they are kept separate from disciplinary actions and are not revocations.</p>")
    A("</div>")
    A("")
    A('<form class="pr-controls" id="pr-form" role="search" action="/police-records.html" method="get">')
    A('<div class="pr-field pr-q"><label for="pr-q">Search by officer, case number or keyword</label>')
    A('<input type="search" id="pr-q" name="q" autocomplete="off" enterkeyhint="search" placeholder="For example: a last name, 2024-246, or DUI"></div>')
    A('<div class="pr-field"><label for="pr-agency">Agency</label><select id="pr-agency" name="agency"><option value="">All agencies</option>')
    for a in agencies:
        A('<option value="%s">%s</option>' % (e(a), e(a)))
    A("</select></div>")
    A('<div class="pr-field"><label for="pr-action">Action</label><select id="pr-action" name="action"><option value="">All actions</option>')
    for a in actions:
        A('<option value="%s">%s (%d)</option>' % (e(a), e(a), counts[a]))
    A("</select></div>")
    A('<div class="pr-buttons"><button type="submit" class="btn">Search</button> <button type="button" class="btn pr-reset" id="pr-reset">Reset</button></div>')
    A("</form>")
    A('<p class="pr-status" id="pr-status" role="status" aria-live="polite">%d records: %d disciplinary actions and %d voluntary relinquishments.</p>'
      % (len(recs), len(disc), len(vol)))
    A("")
    A('<section class="pr-group" id="disciplinary" aria-labelledby="disc-h" data-group="disc">')
    A('<h2 id="disc-h">Disciplinary actions <span class="pr-n">(%d)</span></h2>' % len(disc))
    A('<p class="pr-groupnote">Suspensions, temporary and permanent denials, and revocations of peace officer certification, as recorded in the minutes.</p>')
    A('<ol class="pr-list">')
    for r in disc:
        A(card(r))
    A("</ol>")
    A('<p class="pr-empty" hidden>No disciplinary actions match.</p>')
    A("</section>")
    A("")
    A('<section class="pr-group pr-volgroup" id="relinquishments" aria-labelledby="vol-h" data-group="vol">')
    A('<h2 id="vol-h">Voluntary relinquishments <span class="pr-n">(%d)</span></h2>' % len(vol))
    A('<p class="pr-groupnote">The Board accepted these relinquishments of certification. The minutes state that each was made <strong>without admitting to any misconduct</strong>. A voluntary relinquishment is not a revocation and is not a finding of misconduct.</p>')
    A('<ol class="pr-list">')
    for r in vol:
        A(card(r))
    A("</ol>")
    A('<p class="pr-empty" hidden>No voluntary relinquishments match.</p>')
    A("</section>")
    A("")
    A('<section class="pr-sources" aria-labelledby="src-h">')
    A('<h2 id="src-h">Sources and limits</h2>')
    A("<p>Every record links to the official AZPOST minutes of the meeting where the Board took the action. Conduct descriptions, where shown, are quoted from the AZPOST Integrity Bulletins and matched by case number. Board listing: <a href=\"%s\" rel=\"noopener\">AZPOST board agendas and minutes</a>.</p>" % e(d["boardListingUrl"]))
    A("<h3>Meetings included</h3>")
    A("<ul>")
    for m in meetings:
        n = sum(1 for r in recs if r["meetingDate"] == m["date"])
        A('<li><a href="%s" rel="noopener">%s minutes%s (PDF)</a>: %d record%s</li>' % (e(m["minutesUrl"]), e(m["label"].replace(" (draft minutes)", "")), " (draft)" if "draft" in m["minutesUrl"].lower() else "", n, "" if n == 1 else "s"))
    A("</ul>")
    if cov.get("meetingsNotIncluded"):
        A("<h3>Meetings not included</h3>")
        A("<ul>")
        for m in cov["meetingsNotIncluded"]:
            A("<li>%s: %s</li>" % (e(m["label"]), e(m["reason"])))
        A("</ul>")
    A("<h3>What is left out</h3>")
    A("<ul>")
    for note in cov.get("publicNotes", []):
        A("<li>%s</li>" % e(note))
    A("</ul>")
    A('<p class="note">This page is an information resource built from public records. It is not legal advice. Records are copied as the Board published them; spelling follows the minutes.</p>')
    A("</section>")
    A("</div></main>")
    A('<footer class="site"><div class="wrap row">')
    A("<p>Desert Sunlight Project is being organized as an Arizona nonprofit corporation. It is not yet recognized as tax-exempt by the IRS.</p>")
    A("<p>Mesa, Arizona · Founded by D.A. Williams</p>")
    A("</div></footer>")
    A('<a class="to-top" href="#top" aria-label="Back to top" title="Back to top"><span class="arw" aria-hidden="true">&#8593;</span><span class="lbl">Back to top</span></a>')
    A('<script src="/site.js" defer></script>')
    A('<script src="/police-records/police-records.js" defer></script>')
    A("</body>")
    A("</html>")
    return "\n".join(o) + "\n"


def main():
    text = build()
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text() == text
        print("police-records.html is up to date" if ok else "police-records.html is out of date")
        return 0 if ok else 1
    OUT.write_text(text)
    print("wrote", OUT.name, len(text), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
