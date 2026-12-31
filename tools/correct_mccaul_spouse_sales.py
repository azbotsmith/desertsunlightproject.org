"""Correct 22 trades by Michael T. McCaul's spouse, checked against the original House filings.
House PTR 2025/8221173 (21 trades on 2025-06-27) and 2025/8221120 (KHC on 2025-05-19).
Safe to rerun."""
import json
from pathlib import Path

ROWS = json.loads(Path(__file__).with_suffix('.json').read_text())

def matches(t, r):
    return (t.get("member_name") == r["member"] and t.get("owner") in ("SP", "Spouse")
            and (t.get("ticker") or "") == r["ticker"] and t.get("asset") == r["asset"]
            and t.get("trade_date") == r["trade_date"] and t.get("amount") == r["amount"]
            and t.get("filing_url") == r["filing_url"])

def apply(trades):
    corrected = set()
    for r in ROWS:
        found = [i for i, t in enumerate(trades) if matches(t, r)]
        if len(found) > 1:
            raise SystemExit("Ambiguous McCaul correction: " + str(r))
        for i in found:
            if trades[i].get("type") not in ("Purchase", "Sale"):
                raise SystemExit("Unexpected direction for McCaul correction: " + str(trades[i]))
            trades[i]["type"] = "Sale"
            corrected.add(i)
    return corrected
