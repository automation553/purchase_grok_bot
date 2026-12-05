#!/usr/bin/env python3
"""
Reply matching (Phase 1). Decides which RFQ (and vendor line) each new email belongs to. Never guesses:
anything not certain becomes an 'ask owner' item, and ONLY the RFQ's owner (Buyer) may confirm it.

Input  --emails emails.json : [{"message_id","thread_id","from","to","subject","date","body","attachment_text"}]
       --rfqs RFQs.csv --vendors "Vendor Lines.csv" --items "Item Lines.csv"   (read_range exports)
Output JSON list, one decision per email:
  {"message_id", "decision": "matched" | "split" | "ask_owner" | "not_rfq",
   "rfq_ids": [...], "vendor": name|null, "via_dealer": bool, "reason": "...", "owner_to_ask": [...],
   "needs_owner_confirmation": bool}
Decision table (docs/agent-instructions.md):
  1 RFQ ID in subject                  -> matched (vendor by sender address; unknown sender -> via dealer, owner confirms)
  2 Several RFQ IDs (subject/body)     -> split per RFQ; owner confirms unless each RFQ's own size/spec appears in the mail
  3 ID only inside forwarded text      -> matched to that RFQ, via dealer if sender unknown, owner confirms
  4 No ID: same Gmail thread as our RFQ/follow-up (Mail Thread ID) -> matched
  5 No ID: known sender address/domain AND item/spec/qty in body or attachment points to exactly one open RFQ -> matched
  6 Anything else with a known sender  -> ask_owner (each candidate RFQ's owner), never guessed
  7 Unknown sender, no ID              -> not_rfq unless it mentions an open RFQ's item and city (then ask_owner)
TESTING mode (config/mode.json): the tester replies from their own address, not the vendor's. So:
  - a thread or RFQ-ID match is accepted; the vendor is read from the thread, or from the quoted line
    "[TEST - intended recipient: <vendor> <email>]", or from "Vendor: <name>" typed by the tester, or a vendor name in the text;
  - if the vendor cannot be told, the reply is matched to the RFQ but the owner is asked which vendor;
  - a reply-looking mail from an unknown address with no ID and no thread goes to Unmatched ("ask <owner>"), never dropped
    (this fallback is only on while there are 10 or fewer live RFQs, i.e. at test scale; LIVE mode never uses it).
Gmail search to use (print with --search-queries): RFQ ID text, plus to:<alias> ONLY when alias_ready is true.
This script reads replies only. 'RFQ sent' and follow-up counts are set when the message is SEEN IN SENT
(auto_followup.py sent-sync), not when a draft is created (rule of 5 Dec 2026).
"""
import argparse
import json
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import register as R

ID_RE = re.compile(r"RFQ-[A-Z]{2,6}-[A-Z]{3}-\d{8}(?:-(?:[2-9]|[1-9]\d))?(?![\d-])")
INTENDED_RE = re.compile(r"intended recipient:\s*(.+?)\s*<?([\w.+-]+@[\w-]+(?:\.[\w-]+)+)>?\s*\]", re.I)
VENDOR_LINE_RE = re.compile(r"^\s*vendor\s*:\s*(.+?)\s*$", re.I | re.M)
GENERIC = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com", "icloud.com"}


def addr(s):
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", s or "")
    return m.group(0).lower() if m else ""


def item_evidence(text, rfq_id, items, rfq_row):
    """True if the mail mentions this RFQ's item: size/grade numbers AND at least one item word."""
    t = R.tokens(text)
    for it in [i for i in items if i["RFQ ID"] == rfq_id] or [{"Item Description": rfq_row["Item / Spec"]}]:
        want = R.tokens(it["Item Description"])
        nums = {x for x in want if re.fullmatch(r"\d+(\.\d+)?", x) and x not in {"1786", "2008", "500"}}
        words = {x for x in want if not re.fullmatch(r"\d+(\.\d+)?", x)}
        if (not nums or nums & t) and (words & t):
            return True
    return False


def search_queries(cfg=None):
    cfg = cfg or R.load_mode()
    q = ['"RFQ-" -in:drafts newer_than:3d']
    if cfg.get("alias_ready"):
        q.append(f"to:{cfg['future_alias']} -in:drafts newer_than:3d")
    return q


def _aliases(name):
    """Names a tester may type for a vendor: full name, short name (before the bracket), brand (inside the bracket)."""
    out = {name.lower()}
    short = name.split(" (")[0].strip().lower()
    out.add(short)
    m = re.search(r"\(([^)]+)\)", name)
    if m:
        out.add(m.group(1).strip().lower())
        out.add(m.group(1).strip().lower().split()[-1])      # e.g. 'tiscon', 'neosteel', 'panther'
    first = short.split()[0]
    if first not in ("steel", "kashi"):
        out.add(first)                                            # e.g. 'kamdhenu', 'sail', 'tata', 'jsw', 'jindal', 'amba'
    if short.startswith("kashi vishwanath"):
        out.update({"kvs", "kvs premier"})
    return {a for a in out if len(a) >= 3}


def test_vendor(text, vs, body=None):
    """TESTING only: which vendor line is the tester playing? (intended-recipient line, 'Vendor:' line, or a vendor name)."""
    m = INTENDED_RE.search(text)
    if m:
        em = m.group(2).lower()
        hit = [v for v in vs if v["Email"].lower() == em]
        if hit:
            return hit[0]["Vendor"]
    m = VENDOR_LINE_RE.search(body if body is not None else text)
    low = text.lower()
    names = [v["Vendor"] for v in vs if v["Vendor"]]
    if m:
        want = m.group(1).lower().strip()
        hit = [n for n in names if want in _aliases(n) or want == n.lower() or want in n.lower()]
        if len(hit) == 1:
            return hit[0]
    hit = [n for n in names if any(re.search(r"\b" + re.escape(a) + r"\b", low) for a in _aliases(n))]
    return hit[0] if len(hit) == 1 else None


def decide(mail, rfqs, vlines, items, cfg=None):
    cfg = cfg or R.load_mode()
    testing = cfg["mode"] == "TESTING"
    by_id = {r["RFQ ID"]: r for r in rfqs}
    live = {k for k, r in by_id.items() if r["Status"] in ("Open", "Final")}
    sender = addr(mail.get("from"))
    dom = sender.split("@")[-1] if sender else ""
    text = " ".join([mail.get("subject") or "", mail.get("body") or "", mail.get("attachment_text") or ""])
    subj_ids = [i for i in dict.fromkeys(ID_RE.findall(mail.get("subject") or "")) if i in by_id]
    body_ids = [i for i in dict.fromkeys(ID_RE.findall(text)) if i in by_id]
    res = {"message_id": mail.get("message_id"), "rfq_ids": [], "vendor": None, "via_dealer": False,
           "owner_to_ask": [], "needs_owner_confirmation": False}

    def vendor_in(rid):
        vs = [v for v in vlines if v["RFQ ID"] == rid]
        exact = [v for v in vs if v["Email"].lower() == sender and sender]
        if exact:
            return exact[0]["Vendor"]
        if dom and dom not in GENERIC:
            dm = [v for v in vs if v["Email"].lower().split("@")[-1] == dom]
            if len(dm) == 1:
                return dm[0]["Vendor"]
        return None

    def owners(ids):
        return sorted({by_id[i]["Buyer (owner)"] for i in ids})

    ids = subj_ids or body_ids
    if ids:
        if len(ids) > 1:
            exact = all(item_evidence(text, i, items, by_id[i]) for i in ids)
            res.update(decision="split", rfq_ids=ids, vendor=next((vendor_in(i) for i in ids if vendor_in(i)), None),
                       needs_owner_confirmation=not exact, owner_to_ask=[] if exact else owners(ids),
                       reason="one reply mentions several RFQ IDs" + ("; each RFQ's item appears in the mail" if exact
                                                                     else "; line-to-RFQ mapping not exact"))
            return res
        rid = ids[0]
        v = vendor_in(rid)
        how = "RFQ ID in subject" if subj_ids else "RFQ ID in forwarded text"
        if v is None:   # sender is not the vendor's address: try the Gmail thread, then (TESTING) the tester's markers
            th = mail.get("thread_id")
            tv = [x for x in vlines if x["RFQ ID"] == rid and th and x["Mail Thread ID"] == th]
            if tv:
                v, how = tv[0]["Vendor"], how + " + same Gmail thread as that vendor's draft"
            elif testing:
                tvn = test_vendor(text, [x for x in vlines if x["RFQ ID"] == rid], mail.get("body") or "")
                if tvn:
                    v, how = tvn, how + "; vendor read from the quoted/typed vendor line (TESTING: tester replies from own address)"
        res.update(decision="matched", rfq_ids=[rid], vendor=v)
        if v is None:
            res.update(via_dealer=True, needs_owner_confirmation=True, owner_to_ask=owners([rid]),
                       reason="RFQ ID found" + (" in subject" if subj_ids else " in forwarded text")
                              + "; sender is not a vendor on this RFQ (dealer/forward?)")
        else:
            res["reason"] = how
        return res
    # no ID: thread
    th = mail.get("thread_id")
    if th:
        tv = [v for v in vlines if v["Mail Thread ID"] and v["Mail Thread ID"] == th and v["RFQ ID"] in live]
        if len(tv) == 1:
            res.update(decision="matched", rfq_ids=[tv[0]["RFQ ID"]], vendor=tv[0]["Vendor"],
                       reason="same Gmail thread as our RFQ / follow-up")
            return res
    # no ID: sender + item evidence
    cands = []
    for v in vlines:
        if v["RFQ ID"] not in live:
            continue
        e = v["Email"].lower()
        if e and (e == sender or (dom and dom not in GENERIC and e.split("@")[-1] == dom)):
            cands.append(v)
    if cands:
        rids = list(dict.fromkeys(v["RFQ ID"] for v in cands))
        ev = [r for r in rids if item_evidence(text, r, items, by_id[r])]
        open_waiting = [r for r in ev if any(v["RFQ ID"] == r and v["Quote Status"] not in ("Quote received",)
                                             and not v["Quote Status"].startswith("Closed-") for v in cands)] or ev
        if len(open_waiting) == 1:
            r = open_waiting[0]
            res.update(decision="matched", rfq_ids=[r], vendor=next(v["Vendor"] for v in cands if v["RFQ ID"] == r),
                       reason="known sender + item/spec in the mail points to one open RFQ")
            return res
        pick = open_waiting or rids
        res.update(decision="ask_owner", rfq_ids=pick, vendor=cands[0]["Vendor"], needs_owner_confirmation=True,
                   owner_to_ask=owners(pick),
                   reason=f"no RFQ ID; known sender is in {len(rids)} live RFQ(s); "
                          + ("item matches several" if len(open_waiting) > 1 else "no item/spec in the mail to tell them apart"))
        return res
    # unknown sender, no ID
    hits = [r for r in live if item_evidence(text, r, items, by_id[r])
            and by_id[r]["City"].lower() in text.lower()]
    if hits:
        res.update(decision="ask_owner", rfq_ids=hits, needs_owner_confirmation=True, owner_to_ask=owners(hits),
                   reason="unknown sender, no RFQ ID, but the mail mentions an open RFQ's item and city")
    elif testing and 0 < len(live) <= 10 and re.search(r"\bre:|quot|rate|price|offer", text, re.I):
        c = sorted(live)
        res.update(decision="ask_owner", rfq_ids=c, needs_owner_confirmation=True, owner_to_ask=owners(c),
                   reason="TESTING: looks like a reply from an address that is not a listed vendor, with no RFQ ID and no thread; owner to say which RFQ and vendor")
    else:
        res.update(decision="not_rfq", reason="unknown sender, no RFQ ID, no matching item")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("emails", "rfqs", "vendors", "items"):
        ap.add_argument("--" + k, required=False)
    ap.add_argument("--search-queries", action="store_true", help="print the Gmail searches for the current mode and stop")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.search_queries:
        print("\n".join(search_queries()))
        return
    if not all((a.emails, a.rfqs, a.vendors, a.items)):
        ap.error("--emails --rfqs --vendors --items are required")
    rfqs = R.records(a.rfqs, "RFQs"); vl = R.records(a.vendors, "Vendor Lines"); it = R.records(a.items, "Item Lines")
    out = [decide(m, rfqs, vl, it) for m in json.load(open(a.emails, encoding="utf-8"))]
    s = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(s)
    print(s)


if __name__ == "__main__":
    main()
