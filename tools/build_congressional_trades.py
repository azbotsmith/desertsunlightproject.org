#!/usr/bin/env python3
"""Build the local draft Congressional Stock Trades section.

QC hook: /workspace/research/congress-trades/qc-odin.csv
Preferred columns: rank,member,trade_date,ticker,verdict
verdict: keep | cut | weak | blank (pending)
Also accepted: flag_id from congressional-trades/qc-template.csv.
Run: python3 tools/build_congressional_trades.py
"""
import argparse, collections, copy, csv, hashlib, html, json, os, re, sys
from pathlib import Path
from urllib.parse import urlparse

SITE = Path(__file__).resolve().parents[1]
OUT = SITE / "congressional-trades"
ap = argparse.ArgumentParser()
ap.add_argument("--source", type=Path, default=Path("/workspace/research/congress-trades"))
ap.add_argument("--qc", type=Path, default=None)
ap.add_argument("--output", type=Path, default=OUT)
args = ap.parse_args()
SRC = args.source.resolve()
DEST = args.output.resolve()
QC = args.qc or SRC / "qc-odin.csv"
sys.path.insert(0, str(SRC))
os.chdir(SRC)
from fix_mccaul_9115664 import apply as apply_first
from correct_mccaul_v5 import apply as apply_v5

def load(name):
    return json.loads((SRC / name).read_text())

def readcsv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

original = load("trades_combined.json")
trades = copy.deepcopy(original)
apply_first(trades)
apply_v5(trades)
assert len(trades) == len(original)
import importlib.util
_spec = importlib.util.spec_from_file_location("correct_mccaul_spouse_sales", SITE / "tools/correct_mccaul_spouse_sales.py")
mccaul_sales = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mccaul_sales)
mccaul_sales_indices = mccaul_sales.apply(trades)
# v5 remains the snapshot assigned to Mimir. v6 reflects Claude's corrections.
FLAG_VERSION = "v6" if (SRC / "flags_v6.csv").exists() else "v5"
flags = readcsv(SRC / f"flags_{FLAG_VERSION}.csv")
individual = load(f"flags_{FLAG_VERSION}_all.json")["flags"]
stats = load(f"screen_stats_{FLAG_VERSION}.json")

def direction(t):
    t = t or ""
    if t.startswith("P"): return "buy"
    if t.startswith("S"): return "sell"
    if t.startswith("E"): return "exchange"
    return "unknown"

def groupkey(t):
    return (t.get("bioguide") or t["member_name"], t["trade_date"], direction(t.get("type")))

def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()

def ticker(s):
    return str(s or "").strip().upper().replace(".", "-")

def stable_id(r):
    parts = [r["member"], r["trade_date"], direction(r["type"])]
    return "ct-" + hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]

groups = collections.OrderedDict()
for f in individual:
    groups.setdefault(groupkey(f["t"]), []).append(f)
G = []
for fs in groups.values():
    fs.sort(key=lambda f: (-f["score"], abs(f["gap"])))
    G.append(fs)
G.sort(key=lambda fs: (any(f["note"] for f in fs), -fs[0]["score"], abs(fs[0]["gap"])))
assert len(G) == len(flags)

def tkey(t):
    return (t["member_name"], t["trade_date"], t.get("ticker") or "",
            t.get("type") or "", t.get("amount") or "", t["filing_url"])

lookup = collections.defaultdict(list)
for i, t in enumerate(trades):
    lookup[tkey(t)].append(i)

# Current Arizona delegation as of December 29, 2026.
AZ_CURRENT = {
 "K000377": ("Mark Kelly", "Senate"),
 "G000574": ("Ruben Gallego", "Senate"),
 "S001183": ("David Schweikert", "House, District 1"),
 "C001132": ("Elijah Crane", "House, District 2"),
 "A000381": ("Yassamin Ansari", "House, District 3"),
 "S001211": ("Greg Stanton", "House, District 4"),
 "B001302": ("Andy Biggs", "House, District 5"),
 "C001133": ("Juan Ciscomani", "House, District 6"),
 "G000606": ("Adelita S. Grijalva", "House, District 7"),
 "H001098": ("Abraham J. Hamadeh", "House, District 8"),
 "G000565": ("Paul A. Gosar", "House, District 9"),
}

members, member_ids = [], {}
for t in trades:
    k = t.get("bioguide") or t["member_name"]
    if k not in member_ids:
        member_ids[k] = len(members)
        members.append(dict(name=t["member_name"], aliases=[], chamber=t["chamber"],
                            state=t["state"], party=t.get("party") or "",
                            district=t.get("district") or "", az=k in AZ_CURRENT))
    m = members[member_ids[k]]
    if t["member"] != m["name"] and t["member"] not in m["aliases"]:
        m["aliases"].append(t["member"])
member_by_name = {m["name"]: i for i, m in enumerate(members)}

for r, fs in zip(flags, G):
    x = fs[0]
    assert (r["member"], r["trade_date"], r["ticker"], r["event_url"]) == (
        x["t"]["member_name"], x["t"]["trade_date"], x["t"]["ticker"], x["e"]["url"])
    r["_id"] = stable_id(r)
    r["_fs"] = fs
assert len({r["_id"] for r in flags}) == len(flags)

def colname(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").strip().lower()).strip("_")

def get(q, *names):
    for n in names:
        if q.get(n, "").strip():
            return q[n].strip()
    return ""

legacy = {}
def legacy_row(version, rank):
    fn = {"v3": "flags_v3.csv", "v4": "flags_v4.csv", "v5": "flags_v5.csv", "3": "flags_v3.csv",
          "4": "flags_v4.csv", "5": "flags_v5.csv", "v6": "flags_v6.csv", "6": "flags_v6.csv"}.get(version.lower())
    if not fn:
        raise SystemExit("QC error: unknown version " + version)
    if fn not in legacy:
        legacy[fn] = {r["rank"]: r for r in readcsv(SRC / fn)}
    return legacy[fn].get(rank)

def match_qc(q, line):
    verdict = get(q, "verdict", "decision", "qc_verdict", "odin_verdict", "qc", "odin_qc")
    v = norm(verdict)
    if v in ("", "pending", "unreviewed", "pending review"):
        v = "pending"
    if v not in ("keep", "cut", "weak", "pending"):
        raise SystemExit(f"QC line {line}: unknown verdict {verdict!r}")

    fid = get(q, "flag_id", "id")
    rank = get(q, "rank", "v5_rank", "flag_rank", "rank_v5")
    version = get(q, "version", "source_version")
    member = get(q, "member", "member_name", "lawmaker", "name")
    date = get(q, "trade_date", "transaction_date", "date")
    tick = get(q, "ticker", "symbol")
    filing = get(q, "filing_url", "source_url")
    event = get(q, "event_url")
    typ = get(q, "type", "direction", "trade_type")
    has_identity = any([member, date, tick, filing])

    candidates = flags
    if fid:
        candidates = [r for r in candidates if r["_id"] == fid]
    elif version and rank:
        old = legacy_row(version, rank)
        if not old:
            raise SystemExit(f"QC line {line}: rank {rank} not found in {version}")
        candidates = [r for r in flags if r["_id"] == stable_id(old)]
        if not event:
            event = old["event_url"]
    elif not has_identity and rank:
        candidates = [r for r in flags if r["rank"] == rank]
    elif not has_identity:
        raise SystemExit(f"QC line {line}: no flag identifier")

    def matches(r, t, e=None):
        mid = member_by_name.get(r["member"])
        names = [r["member"]]
        if mid is not None:
            names += members[mid]["aliases"]
        if member and norm(member) not in [norm(n) for n in names]:
            # Surname-only identifiers are accepted only if unique after other filters.
            if norm(member) != norm(t.get("last")):
                return False
        if date and date != t["trade_date"]: return False
        if tick and ticker(tick) != ticker(t.get("ticker")): return False
        if filing and filing != t["filing_url"]: return False
        if typ and direction(typ) != direction(t.get("type")) and norm(typ) not in (
                {"buy": ["purchase", "buy", "bought"], "sell": ["sale", "sell", "sold"]}.get(direction(t.get("type")), [])):
            return False
        if event and event != (e["url"] if e else r["event_url"]): return False
        return True

    found = [r for r in candidates if matches(r, r["_fs"][0]["t"])]
    if not found and has_identity:
        found = [r for r in candidates if any(matches(r, f["t"], f["e"]) for f in r["_fs"])]
    if len(found) > 1 and rank:
        narrowed = [r for r in found if r["rank"] == rank]
        if len(narrowed) == 1:
            found = narrowed
    if len(found) != 1:
        raise SystemExit(f"QC line {line}: matched {len(found)} flags; expected exactly one. No output written.")
    return found[0]["_id"], v

def event_matches(reviewed, f):
    m=re.match(r"(\d{4}-\d{2}-\d{2}):\s*(.*)",reviewed,re.S)
    if not m:
        return False
    day,title=m.groups()
    current=f["e"]["title"] or ""
    if day != f["e"]["date"]:
        return False
    def clean(x):
        x=re.sub(r"^Executive Order\s+\d+,\s*","",x,flags=re.I)
        return re.sub(r"[^a-z0-9]+"," ",x.casefold()).strip()
    a,b=clean(title),clean(current)
    return a==b or (min(len(a),len(b))>=20 and (a.startswith(b) or b.startswith(a)))

secondary_cuts=set()
qc_reasons={}
qc_log=[]

def match_reviewed_id(q,line):
    # Review rows with an explicit ID refer to the original reviewed group.
    v=norm(q.get("verdict")) or "pending"
    if v not in ("keep","cut","weak","pending"):
        raise SystemExit(f"QC line {line}: unknown verdict {v!r}")
    fid=q["flag_id"]
    current=[r for r in flags if r["_id"]==fid]
    def same(t,e):
        return (norm(t["member_name"])==norm(q["member"]) and t["trade_date"]==q["trade_date"]
                and ticker(t.get("ticker"))==ticker(q["ticker"])
                and event_matches(q["event"],{"e":e}))
    if current:
        r=current[0]
        top=r["_fs"][0]
        if same(top["t"],top["e"]):
            if q.get("reason") and v not in ("pending",):
                qc_reasons.setdefault(fid,[])
                if q["reason"] not in qc_reasons[fid]:
                    qc_reasons[fid].append(q["reason"])
            return [fid]
        # An amount correction can leave the same flag in place; the original
        # verdict was cut, so apply nothing to the corrected amount.
    previous=[r for r in readcsv(SRC/"flags_v5.csv") if stable_id(r)==fid]
    if v=="cut" and len(previous)==1:
        old=previous[0]
        if same(dict(member_name=old["member"],trade_date=old["trade_date"],ticker=old["ticker"]),
                dict(date=old["event_date"],title=old["event_title"])):
            # Preserve a cut if the corrected trade is still the main trade.
            if current and same(dict(member_name=current[0]["member"],trade_date=current[0]["trade_date"],
                                     ticker=current[0]["ticker"]),
                                dict(date=current[0]["event_date"],title=current[0]["event_title"])):
                return [fid]
            qc_log.append(f"QC line {line}: cut for {fid} refers to a corrected or absent entry; corrected flags remain pending.")
            return []
    raise SystemExit(f"QC line {line}: reviewed flag {fid} no longer matches; no review transferred. No output written.")

def match_odin(q,line):
    if q.get("flag_id"):
        return match_reviewed_id(q,line)
    v=norm(q.get("verdict"))
    if v not in ("keep","cut","weak","","pending"):
        raise SystemExit(f"QC line {line}: unknown verdict {v!r}")
    v="pending" if v in ("","pending") else v
    found=[]
    for r in flags:
        for f in r["_fs"]:
            t=f["t"]
            if (norm(t["member_name"])==norm(q["member"]) and
                t["trade_date"]==q["trade_date"] and
                ticker(t.get("ticker"))==ticker(q["ticker"])):
                if r not in found:found.append(r)
                break
    exact=[r for r in found if any(
        ticker(f["t"].get("ticker"))==ticker(q["ticker"]) and event_matches(q["event"],f)
        for f in r["_fs"])]
    if not found:
        # Older reviews may refer to a date that has since been corrected.
        historical=[]
        for fn in ("flags.csv","flags_v4.csv"):
            if (SRC/fn).exists():
                for old in readcsv(SRC/fn):
                    if (norm(old["member"])==norm(q["member"]) and old["trade_date"]==q["trade_date"]
                        and ticker(old["ticker"])==ticker(q["ticker"])):
                        historical.append(old)
        if historical and v=="cut":
            qc_log.append(f"QC line {line}: obsolete cut for corrected or absent entry; not applied to another trade.")
            return []
        raise SystemExit(f"QC line {line}: no matching flag. No output written.")
    if exact:
        found=exact
    else:
        historical=False
        for fn in ("flags.csv","flags_v4.csv"):
            if (SRC/fn).exists():
                for old in readcsv(SRC/fn):
                    if (norm(old["member"])==norm(q["member"]) and old["trade_date"]==q["trade_date"]
                        and ticker(old["ticker"])==ticker(q["ticker"])
                        and event_matches(q["event"],{"e":{"date":old["event_date"],"title":old["event_title"]}})):
                        historical=True
        if historical and v=="cut":
            qc_log.append(f"QC line {line}: cut refers to an earlier event; removed the current flag for the same trade as a precaution.")
        else:
            raise SystemExit(f"QC line {line}: reviewed event differs from current event. No output written.")
    if len(found)>1:
        reason=q.get("reason","").lower()
        # Disambiguate purchases and sales only from the wording of the review.
        hit=re.search(r"\b(purchases?|sales?|bought|sold)\b",reason)
        if hit:
            d="buy" if hit.group(1).startswith(("purchase","bought")) else "sell"
            narrowed=[r for r in found if direction(r["type"])==d]
            if narrowed:found=narrowed
    if len(found)>1:
        # Applying one identical verdict is unnecessary; fail if still ambiguous.
        raise SystemExit(f"QC line {line}: matched {len(found)} flags. No output written.")
    r=found[0]
    if v=="cut" and ticker(r["ticker"])!=ticker(q["ticker"]):
        secondary_cuts.add((r["_id"],ticker(q["ticker"])))
        return []
    if q.get("reason"):
        qc_reasons.setdefault(r["_id"],[])
        if q["reason"] not in qc_reasons[r["_id"]]:
            qc_reasons[r["_id"]].append(q["reason"])
    return [r["_id"]]

qc = {}
qc_exists = QC.exists()
if qc_exists:
    rows = readcsv(QC)
    with open(QC, encoding="utf-8-sig", newline="") as fh:
        header = next(csv.reader(fh), [])
    headers = [colname(h) for h in header]
    if not any(h in headers for h in ["verdict", "decision", "qc_verdict", "odin_verdict", "qc", "odin_qc"]):
        raise SystemExit("QC error: no verdict column. No output written.")
    for line, raw in enumerate(rows, 2):
        q = {colname(k): (v or "") for k, v in raw.items() if k is not None}
        if not any(v.strip() for v in q.values()):
            continue
        if all(k in q for k in ("member","ticker","trade_date","event","verdict")):
            ids=match_odin(q,line)
            v=norm(q["verdict"]) or "pending"
        else:
            fid,v=match_qc(q,line)
            ids=[fid]
        for fid in ids:
            if fid in qc and qc[fid] != v:
                raise SystemExit(f"QC line {line}: conflicting verdicts for the same flag. No output written.")
            qc[fid]=v

def safe_url(u):
    p = urlparse(u or "")
    if p.scheme != "https" or not p.netloc:
        raise SystemExit(f"Invalid source URL: {u!r}")
    return u

def private_clean(s):
    s = str(s or "")
    patterns = [
        r"LINDA MAYS MCCAUL PARTNERS II LP\s*",
        r"MAYS FAMILY TRUST NO\.?\s*\d+\s+FOR LINDA MAYS MCCAUL\s*",
        r"LINDA(?: MAYS| M\.?)? MCCAUL(?: \d{4})?(?: GST)?(?: EXEMPT)?(?: DESCENDANT| DESC)?(?: TRUST)?\s*",
        r"MAYS FAMILY TRUST\s*(?:#|NO\.?)?\s*\d*\s*",
        r"ARJA Holdings \d{4} Trust FBO Khanna Children\s*",
    ]
    for p in patterns:
        s = re.sub(p, "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()

owners = {"SP":"Spouse", "Spouse":"Spouse", "JT":"Joint", "Joint":"Joint",
          "DC":"Dependent child", "Child":"Dependent child", "Self":"Member"}

def low_amount(a):
    m = re.search(r"\$([\d,]+)", a or "")
    lo = int(m.group(1).replace(",", "")) if m else 0
    if "Over" in (a or ""):
        lo = max(lo, 1000001)
    return lo

BAD = "/2025/8220754.pdf"
corrections = {c["index"] for c in load("raw/run_v5/verify/corrections.json")["changes"]}
special = {
 ("Josh Gottheimer","2026-03-25","MSFT"): "This was a purchase of call options (a right to buy shares at a set price), not a purchase of shares. The account name refers to portfolio management.",
 ("Josh Gottheimer","2026-05-19","MSFT"): "This was a sale of call options. The same day, the filing also lists purchases of Microsoft call options of the same sizes, which may mean one option position was replaced with another.",
 ("Nancy Pelosi","2026-01-16","AMZN"): "This purchase used call options bought on January 14, 2025, on the day those options expired.",
 ("Nancy Pelosi","2026-01-14","TEM"): "This was a purchase of 50 call options (contracts giving a right to buy shares), not shares.",
 ("Jefferson Shreve","2025-04-07","IDXX"): "The filing note says \"Portfolio Rebalance\", meaning the investments in an account were being readjusted.",
 ("Jefferson Shreve","2025-02-24","GE"): "The filing note says \"Portfolio Rebalance\", meaning the investments in an account were being readjusted.",
 ("Jefferson Shreve","2025-05-08","GE"): "The filing note says \"Portfolio Rebalance\". The filing also lists a GE sale on May 12, 2025, marked \"Account Closing\".",
 ("Nancy Pelosi","2024-12-31","AAPL"): "The government action was a proposed health-data security rule. It matched through a broad industry term and does not name Apple.",
 ("David McCormick","2025-01-16","RUM"): "The presidential order concerns artificial intelligence and does not name Rumble. The order was signed January 23, 2025, and published January 31, 2025.",
}

kinds = {
 "House committee hearing/meeting":"Committee meeting",
 "Senate committee hearing":"Committee meeting",
 "Senate committee full committee hearing":"Committee meeting",
 "Senate committee subcommittee hearing":"Committee meeting",
 "Federal Register rule":"Government rule",
 "Federal Register proposed rule":"Proposed government rule",
 "Presidential document":"Presidential document",
 "Federal contract award":"Federal contract",
 "FDA drug approval":"Drug approval",
}
actions = {"Purchase":"purchase", "Sale":"sale", "Sale (Partial)":"partial sale", "Sale (Full)":"full sale"}

# Corrected trades must be reviewed again before appearing inside another flag.
claude_corrected=set()
if (SRC/"qc-claude-corrections.csv").exists():
    before=load("backup-before-claude/trades_combined.json")
    claude_corrected={i for i,(a,b) in enumerate(zip(before,original)) if a!=b}

used = set()
trade_flag = {}
trade_detail = {}
flag_output = []

def is_scanned(t):
    return "paper scan" in t["source"].lower()

def match_trade(t):
    cs = [i for i in lookup[tkey(t)] if i not in used]
    if not cs:
        k = tkey(t)
        if t.get("type") == "Purchase" and any(mccaul_sales.matches(t, c) for c in mccaul_sales.ROWS):
            corrected_key = (k[0], k[1], k[2], "Sale", k[4], k[5])
            cs = [i for i in lookup[corrected_key] if i not in used and i in mccaul_sales_indices]
        elif FLAG_VERSION == "v6":
            legacy = {
              ('Tony Wied', '2025-12-17', 'ADBE', 'Sale (Partial)', '$100,001 - $250,000', 'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2025/8221297.pdf'):
              ('Tony Wied', '2025-12-17', 'ADBE', 'Sale (Partial)', '$50,001 - $100,000', 'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2025/8221297.pdf'),
              ('Michael T. McCaul', '2025-06-27', 'TPR', 'Purchase', '$100,001 - $250,000', 'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2025/8221173.pdf'):
              ('Michael T. McCaul', '2025-06-27', 'TPR', 'Sale', '$100,001 - $250,000', 'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2025/8221173.pdf'),
            }
            if k in legacy:
                cs = [i for i in lookup[legacy[k]] if i not in used and trades[i].get("asset") == t.get("asset")]
    if not cs:
        raise SystemExit("Could not connect a flagged trade to its filing record: " + str(tkey(t)))
    cs.sort(key=lambda i: (trades[i].get("asset") != t.get("asset"), trades[i].get("owner") != t.get("owner")))
    used.add(cs[0])
    return cs[0]

for r in flags:
    fs = r["_fs"]
    indices = [match_trade(f["t"]) for f in fs]
    def old_mccaul_direction(f, i):
        return i in mccaul_sales_indices and f["t"].get("type") != "Sale"

    retained=[(f,i) for n,(f,i) in enumerate(zip(fs,indices))
              if (n==0 or ((r["_id"],ticker(f["t"].get("ticker"))) not in secondary_cuts
                          and i not in claude_corrected))
              and not old_mccaul_direction(f,i)]
    first_is_old_mccaul=bool(fs) and old_mccaul_direction(fs[0],indices[0])
    removed_mccaul_sales=[i for f,i in zip(fs,indices) if old_mccaul_direction(f,i)]
    fs=[f for f,i in retained]
    indices=[i for f,i in retained]
    v = qc.get(r["_id"], "pending")
    if v in ("cut", "pending"):
        continue  # Launch rule (Donovan, 2026-12-29): show only reviewer-checked flags.
    if first_is_old_mccaul:
        raise SystemExit("A displayed flag still treats a corrected McCaul sale as a purchase; review required. No output written.")
    gap = int(r["days_event_minus_trade"])
    when = ("on the same day as" if gap == 0 else
            f"{abs(gap)} {'day' if abs(gap)==1 else 'days'} {'before' if gap > 0 else 'after'}")
    kind = kinds[r["event_kind"]]
    noun = {"Committee meeting":"committee meeting", "Government rule":"government rule",
            "Proposed government rule":"proposed government rule", "Presidential document":"presidential document",
            "Federal contract":"federal contract", "Drug approval":"drug approval"}[kind]
    question = f"Was this {r['ticker']} {actions.get(r['type'], 'trade')} related to the {noun} {('on the same day' if gap == 0 else f'{abs(gap)} ' + ('day' if abs(gap)==1 else 'days') + (' later' if gap > 0 else ' earlier'))}?"
    notes = []
    sk = (r["member"], r["trade_date"], r["ticker"])
    if sk == ("Josh Gottheimer","2026-05-19","MSFT") and r["type"] == "Purchase":
        notes.append("This was a purchase of call options. The same day, the filing also lists sales of Microsoft call options of the same sizes.")
    elif sk in special:
        notes.append(special[sk])
    elif "[OP]" in r["asset"] or re.search(r"\b(call|put) options?\b", r["asset"], re.I):
        notes.append("This trade involved options (contracts tied to a stock's price). The price comparison uses the stock itself, not the option.")
    for f in fs:
        n = f.get("note") or ""
        if n:
            if "inherit" in n.lower():
                text = "The filing describes inherited assets."
            elif "independent broker" in n.lower():
                text = "The filing says an independent broker made the purchase without the spouse's knowledge."
            else:
                text = "The filing contains a note about who controlled or previously owned the assets. See the original filing."
            if text not in notes: notes.append(text)
    if any(trades[i]["filing_url"].endswith(BAD) and i not in corrections for i in indices):
        notes.append("This filing has known copying errors. Check the original filing before relying on this entry.")
    if v == "weak":
        for reason in qc_reasons.get(r["_id"],[]):
            reason=reason.replace("FDA approval","FDA (Food and Drug Administration) approval").replace("prudential regulators","regulators that oversee financial institutions")
            reason=reason.replace("routine ","").replace("a Amazon","an Amazon").replace("Microsoft call option sales and purchases of matching sizes on the same day, alongside a Microsoft order","Microsoft call option sales and purchases of matching sizes on the same day, and an order")
            reason=reason.replace("passive ETFs","passive exchange-traded funds (funds that hold many investments)")
            notes.append("Review note: "+reason)
    for corrected_i in removed_mccaul_sales:
        ct = trades[corrected_i]
        if ct["ticker"] == "KHC" and ct["trade_date"] == "2025-05-19" and r["ticker"] == "MRK":
            text = "The same day, the spouse sold Kraft Heinz shares worth $100,001 to $250,000. That sale is listed with the reported trades, separately from this Merck purchase."
        else:
            text = "A trade previously grouped here was corrected to a sale after checking the original filing. It is listed with the reported trades."
        if text not in notes:
            notes.append(text)
    title = r["event_title"]
    if kind == "Federal contract":
        title = re.sub(r", \$[\d,]+(?:\.\d+)?:", ":", title, count=1)
    elif kind == "Drug approval":
        title = title.replace("FDA efficacy supplement approval:", "FDA approval of an additional use or change:")
    company = not r["why_event_matches"].startswith("industry")
    match = "The government record identifies this company or its stock symbol."
    if not company:
        m = re.search(r'keyword "(.*)"', r["why_event_matches"])
        match = "Matched through an industry term" + (f': "{m.group(1)}".' if m else ".")
        if r["event_kind"] == "Presidential document" and not m:
            match = "Matched through an industry term."
    others = []
    for i in indices[1:]:
        t = trades[i]
        others.append(dict(scanned=is_scanned(t),asset=private_clean(t["asset"]), ticker=t.get("ticker") or "",
                           amount=t["amount"], owner=owners.get(t["owner"], t["owner"]),
                           url=safe_url(t["filing_url"])))
    i = indices[0]
    t = trades[i]
    fi = len(flag_output)
    flag_output.append(dict(
        scanned=is_scanned(t), id=r["_id"], rank=int(r["rank"]), member=member_by_name[r["member"]],
        owner=owners.get(t["owner"], t["owner"]), ticker=t["ticker"] or "",
        asset=private_clean(t["asset"]), type=t["type"], date=t["trade_date"],
        filed=t["filing_date"], amount=t["amount"], url=safe_url(t["filing_url"]),
        kind=kind, agency=r["event_committee_or_agency"], event=title,
        eventDate=r["event_date"], eventUrl=safe_url(r["event_url"]), gap=gap,
        question=question, match=match, company=company,
        price=r["stock_move_vs_sp500_next_30d"],
        committee=r["member_on_event_committee"].startswith("yes"),
        review=v, notes=notes, checked=r["filing_check"].startswith("verified"),
        others=others))
    for j in indices:
        trade_flag[j] = fi

strings, string_ids = [], {}
def enc(s):
    s = str(s if s is not None else "")
    if s not in string_ids:
        string_ids[s] = len(strings)
        strings.append(s)
    return string_ids[s]

packed = []
# Review found an incorrect amount. Apply it to the displayed source record.
display_corrections = {}
for i,t in enumerate(trades):
    if (t["member_name"] == "Tony Wied" and t.get("ticker") == "ADBE"
        and t["trade_date"] == "2025-12-17"
        and t["filing_url"].endswith("/2025/8221297.pdf")
        and t["type"] == "Sale (Partial)" and t["amount"] == "$100,001 - $250,000"):
        t["amount"] = "$50,001 - $100,000"
        display_corrections[i] = "Amount corrected by the reviewer after checking the scanned filing: $50,001 to $100,000."

for i,t in enumerate(trades):
    if (t["member_name"]=="Michael T. McCaul" and t.get("ticker")=="TPR"
        and t["trade_date"]=="2025-06-27" and t["filing_url"].endswith("/2025/8221173.pdf")
        and t["type"]=="Purchase"):
        t["type"]="Sale"
        display_corrections[i]="Direction corrected by the reviewer after checking the scanned filing: this was a sale."

for i,t in enumerate(trades):
    url = safe_url(t["filing_url"])
    excluded = bool(t.get("exclude_from_scoring"))
    note = ""
    if excluded:
        note = "This entry may be an account heading. The original filing does not clearly show a trade, date, or amount."
    elif url.endswith(BAD):
        note = ("The date was corrected by reading the scanned filing. Other entries in this filing have known copying errors."
                if i in corrections else "This filing has known copying errors. Check the original filing.")
    elif i in corrections or any(original[i].get(k) != t.get(k) for k in ["type","trade_date","amount"]):
        note = "Corrected by reading the original scanned filing."
    if url.endswith("/2025/9115664.pdf") and not excluded:
        note = "Checked against the original scanned filing."
    if i in display_corrections:
        note=display_corrections[i]
    if i in claude_corrected:
        note="Corrected by a reviewer after checking the scanned filing."
    if i in mccaul_sales_indices:
        note="Direction corrected by the reviewer after checking the scanned filing: this was a sale."
    packed.append([
        member_ids[t.get("bioguide") or t["member_name"]],
        enc(owners.get(t["owner"],t["owner"])),
        enc(t.get("ticker")),
        enc(private_clean(t.get("asset"))),
        enc(None if not excluded else "Unclear entry") if excluded else enc(t.get("type")),
        enc(t.get("trade_date")),
        enc(t.get("filing_date")),
        enc("Not clear" if excluded else t.get("amount")),
        enc(url),
        trade_flag.get(i,-1),
        enc(note),
        0 if excluded else low_amount(t.get("amount")),
        1 if "kadoa" in t["source"] else 0,
        int(is_scanned(t))
    ])

counts = collections.Counter(f["review"] for f in flag_output)
summary = dict(trades=len(trades), members=len(members), flags=len(flag_output),
               flaggedTrades=len(trade_flag), initialFlags=len(flags),
               initialFlaggedTrades=len(individual), cut=sum(v=="cut" for v in qc.values()),
               keep=counts["keep"], weak=counts["weak"], pending=counts["pending"],
               arizonaMembers=sum(m["az"] for m in members),
               arizonaTrades=sum(members[row[0]]["az"] for row in packed),
               qcApplied=qc_exists)
data = dict(members=members, strings=strings, trades=packed, flags=flag_output, summary=summary)

if qc_exists:
    review = (f"Only flags a reviewer has checked are shown: {counts['keep']:,} stronger and {counts['weak']:,} weaker. "
              f"Flags still waiting for review are not shown yet.")
else:
    review = "Draft for review. All flags on this page are pending review."

def page(name, title, subtitle, path, desc):
    shell = (OUT/"shell.html").read_text()
    body = (OUT/name).read_text()
    values = {k:f"{v:,}" for k,v in summary.items() if isinstance(v,int) and not isinstance(v,bool)}
    values.update(review=review, screened=f"{stats['screened']:,}", size_ok=f"{stats['size_ok']:,}")
    az = [m for m in members if m["az"]]
    values["azNames"] = ", ".join(m["name"] for m in az)
    delegation=[]
    present={t.get("bioguide") for t in trades}
    for k,(n,role) in AZ_CURRENT.items():
        count=sum(t.get("bioguide")==k for t in trades)
        delegation.append(f"<tr><th scope=\"row\">{html.escape(n)}</th><td>{html.escape(role)}</td><td>{count:,}</td></tr>")
    values["delegation"]="".join(delegation)
    for k,v in values.items():
        body=body.replace("{{"+k+"}}",str(v))
    if re.search(r"\{\{\w+\}\}",body):
        raise SystemExit("Unresolved template value in "+name)
    fulltitle=html.escape(title+" | Desert Sunlight Project")
    shell=re.sub(r"<title>.*?</title>",lambda _:f"<title>{fulltitle}</title>",shell)
    shell=re.sub(r'(<meta (?:name="description"|property="og:description") content=")[^"]*',lambda m:m.group(1)+html.escape(desc,quote=True),shell)
    shell=re.sub(r'(<meta property="og:title" content=")[^"]*',lambda m:m.group(1)+fulltitle,shell)
    url="https://desertsunlightproject.org"+path
    shell=re.sub(r'(<link rel="canonical" href=")[^"]*',lambda m:m.group(1)+url,shell)
    shell=re.sub(r'(<meta property="og:url" content=")[^"]*',lambda m:m.group(1)+url,shell)
    shell=shell.replace('/record-checks/record-checks.css','/congressional-trades/trades.css')
    shell=re.sub(r'\s+aria-current="page"','',shell)
    if '/congressional-trades/' not in shell[shell.index('<nav'):shell.index('</nav>')]:
        shell=shell.replace('<li><a href="/errors-and-questions.html">','<li><a href="/congressional-trades/">Congressional Stock Trades</a></li><li><a href="/errors-and-questions.html">')
    if '/missing-kids/' not in shell[shell.index('<nav'):shell.index('</nav>')]:
        shell=shell.replace('<li><a href="/errors-and-questions.html">','<li><a href="/missing-kids/">Human Trafficking and Smuggling</a></li><li><a href="/errors-and-questions.html">')
    shell=shell.replace('href="/congressional-trades/">Congressional Stock Trades','href="/congressional-trades/" aria-current="page">Congressional Stock Trades')
    content=f'<div class="page-head"><div class="wrap"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div></div>\n<main id="main"><div class="wrap ct">\n{body}\n</div></main>\n\n'
    shell=shell.replace("<!--CONTENT-->",content)
    if name=="index.template.html":
        shell=shell.replace("</body>",'<script src="/congressional-trades/trades.js" defer></script>\n</body>')
    return shell

outputs = {
 "index.html":page("index.template.html","Buy Low, Legislate High",
   "Congressional stock trades: look up reported trades by members of Congress and see which ones happened near related government actions.",
   "/congressional-trades/","Searchable public disclosures of congressional trades, with links to the original filings."),
 "how-this-works.html":page("how-this-works.template.html","How Buy Low, Legislate High Works",
   "Where the records come from, how trades are flagged, and what these records cannot tell us.",
   "/congressional-trades/how-this-works.html","Plain-English explanation of the sources, flagging rules, and limits of the congressional stock trades tool."),
 "data.json":json.dumps(data,ensure_ascii=False,separators=(",",":"))
}
for name,content in outputs.items():
    if re.search(r"nytimes\.com|cnn\.com|msnbc\.com|foxnews\.com|snopes\.com|politifact\.com",content,re.I):
        raise SystemExit("Excluded source found in "+name)
DEST.mkdir(parents=True,exist_ok=True)
for name,content in outputs.items():
    (DEST/name).write_text(content,encoding="utf-8")

if DEST == OUT:
    with open(OUT/"qc-template.csv","w",encoding="utf-8",newline="") as fh:
        w=csv.writer(fh)
        w.writerow(["flag_id","rank","version","member","trade_date","ticker","type","filing_url","event_url","verdict"])
        for r in flags:
            w.writerow([r["_id"],r["rank"],FLAG_VERSION,r["member"],r["trade_date"],r["ticker"],r["type"],r["filing_url"],r["event_url"],""])
print(json.dumps(summary,indent=2))
for item in qc_log:
    print(item)
