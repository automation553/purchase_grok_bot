#!/usr/bin/env python3
"""
RFQ Register logic (Phase 1). The live Google Sheet "RFQ Register" is the single source of truth.
The agent reads tabs with the Sheets connector (read_range -> CSV saved on the box), runs these
commands, and writes rows back with the connector. The per-RFQ .xlsx is output only, rebuilt with
build_sheet.py from the JSON made by `to-build`.

Commands
  check-header --tab RFQs --csv header.csv        verify a tab's header row (run before EVERY write)
  new-id --item TMT --city KSP --date 20261205 --rfqs rfqs.csv   next free RFQ ID (adds -2, -3 on a collision)
  dup-check --item "TMT bar 12 mm" --code TMT --city KSP --date 2026-12-05 --rfqs rfqs.csv
  row --tab RFQs --json row.json                   one row in sheet column order (blank, never 'None')
  to-build --rfq ID --rfqs rfqs.csv --vendors vl.csv --items items.csv --prices prices.csv --out data.json
  none-check FILE...                               fail if any cell is 'None'/'nan'/'null' (xlsx or csv)
  sent-sync --rfqs RFQs.csv --vendors vl.csv --sent sent.json [--holidays Holidays.csv] [--now "YYYY-MM-DD HH:MM"]
                                                   cells to write for RFQs / follow-ups now SEEN IN Gmail Sent

'RFQ sent' rule (5 Dec 2026, replaces the earlier "mark at draft creation" rule): when the Stage 2 drafts are created,
Quote Status stays 'Not sent' (RFQ Sent On blank; Response Due = the deadline written in the email; Mail Thread ID =
the draft's thread). Quote Status becomes 'RFQ sent' (with RFQ Sent On = the Sent date, IST) ONLY when the message is
seen in Sent: `sent-sync` (logic in auto_followup.sent_sync). Follow-up counts are also taken from Sent.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# ---------------------------------------------------------------- tab schemas (exact order)
RFQ_COLS = ["RFQ ID", "Item / Spec", "Qty + UOM", "City", "Buyer (owner)", "Requisitioner Name",
            "Requisitioner Department", "Created On", "Stage", "Vendors Sent", "Vendors Quoted",
            "Vendors Closed", "Response Due", "Next Action", "Next Action Date", "File Link", "Status",
            "Final On", "Closed On", "Last Updated", "Updated By", "Flags", "Notes"]
TRACKER_COLS = ["#", "Vendor", "Contact Person", "Designation", "Email", "Phone", "Contact Source",
                "Contact Verified (Y/N)", "RFQ Sent On", "Response Due", "Promised Date", "Quote Status",
                "Follow-up Count", "Last Follow-up", "Next Action", "Next Action Date", "Quote Received On",
                "Quote Ref", "Data Basis", "Closure Reason", "Remarks"]
VL_COLS = ["RFQ ID"] + TRACKER_COLS + ["Sheet 1 Position", "Vendor Location", "Freight & Insurance",
                                       "Payment Terms", "Lead Time", "Mail Thread ID", "Last Updated", "Updated By"]
ITEM_COLS = ["RFQ ID", "Line", "Item Description", "Req. Qty", "UOM", "Last Updated", "Updated By"]
PRICE_COLS = ["RFQ ID", "Vendor", "Line", "Price (ex-GST per UOM)", "Price Basis", "Size Known (Y/N)",
              "GST Basis Known (Y/N)", "Source / Note", "Last Updated", "Updated By"]
UNMATCHED_COLS = ["Received", "From", "Subject", "Message ID", "Thread ID", "What We Know", "Candidate RFQs",
                  "Owner to Ask", "Status", "Resolved RFQ", "Resolved By", "Last Updated"]
VM_COLS = ["Vendor ID", "Vendor Name", "Brand", "Item Category", "Region / State", "Contact Person", "Designation",
           "Email", "Phone", "Contact Source", "Verified (Y/N)", "Verified On", "Last RFQ ID", "Last Quote Date",
           "Last Quoted Price (ex-GST/UOM)", "Last Payment Terms", "Last Lead Time", "Notes", "Updated By"]
HOLIDAY_COLS = ["Date", "Holiday", "Year", "Source"]
# Control tab (5 Dec 2026): row "Auto follow-up" | ON/OFF (anything but ON = OFF), and "Don't chase" | Y rows
# (RFQ ID; Vendor blank = whole RFQ). Kept in a separate tab so the Vendor Lines/RFQs column order never changes.
CONTROL_COLS = ["Setting", "Value", "RFQ ID", "Vendor", "Set By", "Set On", "Note"]
TABS = {"RFQs": RFQ_COLS, "Vendor Lines": VL_COLS, "Item Lines": ITEM_COLS, "Prices": PRICE_COLS,
        "Unmatched Replies": UNMATCHED_COLS, "Vendor Master": VM_COLS, "Holidays": HOLIDAY_COLS,
        "Control": CONTROL_COLS}

STAGES = ("Preliminary", "RFQ sent", "Quoting", "Final")
STATUSES = ("Open", "Final", "Closed", "Archived", "Cancelled")
UNMATCHED_STATUSES = ("Waiting for owner", "Resolved", "Not an RFQ reply")
# formulas for the three count columns: row-independent, so every row carries the same text
COUNT_FORMULAS = {
    "Vendors Sent": "=COUNTIFS('Vendor Lines'!$A:$A,INDIRECT(\"A\"&ROW()),'Vendor Lines'!$M:$M,\"<>Not sent\")",
    "Vendors Quoted": "=COUNTIFS('Vendor Lines'!$A:$A,INDIRECT(\"A\"&ROW()),'Vendor Lines'!$M:$M,\"Quote received\")",
    "Vendors Closed": "=COUNTIFS('Vendor Lines'!$A:$A,INDIRECT(\"A\"&ROW()),'Vendor Lines'!$M:$M,\"Closed-*\")",
}
BAD_TEXT = {"none", "nan", "null", "nat"}
RFQ_RE = re.compile(r"^RFQ-([A-Z]{2,6})-([A-Z]{3})-(\d{8})(?:-([2-9]|[1-9]\d))?$")


class RegisterError(Exception):
    pass



# ---------------------------------------------------------------- mode config and TEST/LIVE guard
MODE_PATH = os.path.join(HERE, "..", "config", "mode.json")


def load_mode():
    with open(MODE_PATH, encoding="utf-8") as f:
        m = json.load(f)
    if m.get("mode") not in ("TESTING", "LIVE"):
        raise RegisterError("config/mode.json: mode must be TESTING or LIVE.")
    return m


def env_of(sheet_id, cfg=None):
    cfg = cfg or load_mode()
    for name, e in cfg["environments"].items():
        if sheet_id in (e["register_id"], e["vendor_master_id"]):
            return name
    raise RegisterError(f"Sheet {sheet_id} is not a known Register or Vendor Master. Nothing was written.")


def looks_like_test(values):
    """True if an RFQ/vendor row carries test markers: owner or requisitioner containing 'test', or an ID with TEST."""
    for k in ("Buyer (owner)", "Requisitioner Name", "Requisitioner Department", "Updated By"):
        if "test" in str(values.get(k) or "").lower():
            return True
    return "TEST" in str(values.get("RFQ ID") or "").upper().split("-")[1:2] or "-TEST-" in str(values.get("RFQ ID") or "").upper()


def apollo_allowed(cfg=None):
    """True only in LIVE mode when allow_apollo is true. In TESTING, never use Apollo or propose reveals."""
    cfg = cfg or load_mode()
    return cfg.get("mode") == "LIVE" and bool(cfg.get("allow_apollo"))


def check_target(sheet_id, values=None):
    """Refuse a write that is in the wrong environment for the current mode. Returns the environment name."""
    cfg = load_mode()
    env = env_of(sheet_id, cfg)
    if cfg["mode"] == "TESTING" and env == "LIVE":
        raise RegisterError("Mode is TESTING, so nothing may be written to the LIVE sheets (the real data stays clean). "
                            "Use the TEST sheets." + (" This row also looks like a test row." if values and looks_like_test(values) else ""))
    if cfg["mode"] == "LIVE" and env == "TESTING":
        raise RegisterError("Mode is LIVE, so nothing may be written to the TEST sheets. Use the LIVE sheets.")
    if cfg["mode"] == "LIVE" and env == "LIVE" and values and looks_like_test(values):
        raise RegisterError("This row looks like a test row (owner/requisitioner contains 'Test', or the ID has TEST). "
                            "Test rows are not allowed in the LIVE sheets.")
    return env


# ---------------------------------------------------------------- csv helpers
def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows


def records(path, tab):
    rows = read_csv(path)
    if not rows:
        return []
    check_header(tab, rows[0])
    cols = TABS[tab]
    out = []
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue
        r = (r + [""] * len(cols))[:len(cols)]
        out.append({c: v.strip() for c, v in zip(cols, r)})
    return out


def check_header(tab, header):
    exp = TABS[tab]
    got = [h.strip() for h in header]
    while got and not got[-1]:
        got.pop()
    if got != exp:
        diffs = []
        for i in range(max(len(exp), len(got))):
            e = exp[i] if i < len(exp) else "(nothing)"
            g = got[i] if i < len(got) else "(nothing)"
            if e != g:
                diffs.append(f"column {i + 1}: expected '{e}', found '{g}'")
        raise RegisterError(f"The '{tab}' tab's columns are not in the expected order, so nothing was written.\n- "
                            + "\n- ".join(diffs[:10]) + ("\n- ..." if len(diffs) > 10 else ""))
    return True


def clean(v):
    """Value as it may be written to a cell: never 'None'/'nan'."""
    if v is None:
        return ""
    if isinstance(v, float) and v != v:
        return ""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10] if isinstance(v, dt.date) and not isinstance(v, dt.datetime) else v.strftime("%Y-%m-%d %H:%M")
    s = str(v)
    if s.strip().lower() in BAD_TEXT:
        return ""
    return s


def make_row(tab, values):
    cols = TABS[tab]
    unknown = sorted(set(values) - set(cols))
    if unknown:
        raise RegisterError(f"Unknown column(s) for '{tab}': {', '.join(unknown)}")
    row = [clean(values.get(c)) for c in cols]
    if tab == "RFQs":
        for c, f in COUNT_FORMULAS.items():
            row[cols.index(c)] = f
        bad = []
        if values.get("Status") and values["Status"] not in STATUSES:
            bad.append(f"Status '{values['Status']}' (allowed: {', '.join(STATUSES)})")
        if values.get("Stage") and values["Stage"] not in STAGES:
            bad.append(f"Stage '{values['Stage']}' (allowed: {', '.join(STAGES)})")
        if not RFQ_RE.match(values.get("RFQ ID", "")):
            bad.append(f"RFQ ID '{values.get('RFQ ID')}'")
        for c in ("Requisitioner Name", "Requisitioner Department", "Buyer (owner)"):
            if not clean(values.get(c)).strip():
                bad.append(f"'{c}' is required")
        if bad:
            raise RegisterError("Row refused: " + "; ".join(bad))
    return row


# ---------------------------------------------------------------- IDs and duplicates
def new_id(item, city, date, existing_ids):
    base = f"RFQ-{item}-{city}-{date}"
    if not RFQ_RE.match(base):
        raise RegisterError(f"'{base}' is not a valid RFQ ID (item code 2-6 capital letters, city 3, date YYYYMMDD).")
    taken = set(existing_ids)
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    if n > 99:
        raise RegisterError("More than 99 RFQs for the same item, city and day.")
    return f"{base}-{n}"


STOP = {"the", "and", "for", "of", "to", "with", "bar", "rfq", "mm", "is", "grade", "x"}


def tokens(s):
    s = s.lower().replace("fe500d", "fe 500d")
    toks = set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", s))
    return {t for t in toks if t not in STOP}


def dup_check(item_text, code, city, date, rfqs, days=14):
    d0 = dt.date.fromisoformat(date)
    want = tokens(item_text)
    hits = []
    for r in rfqs:
        if r["Status"] not in ("Open", "Final"):
            continue
        m = RFQ_RE.match(r["RFQ ID"])
        if not m or m.group(2) != city:
            continue
        try:
            created = dt.date.fromisoformat(r["Created On"][:10])
        except ValueError:
            continue
        if not 0 <= (d0 - created).days <= days:
            continue
        have = tokens(r["Item / Spec"])
        overlap = len(want & have) / max(1, len(want | have))
        sizes_w = {t for t in want if re.fullmatch(r"\d+(\.\d+)?", t)}
        sizes_h = {t for t in have if re.fullmatch(r"\d+(\.\d+)?", t)}
        size_clash = bool(sizes_w and sizes_h and not (sizes_w & sizes_h))
        if (m.group(1) == code and not size_clash) or overlap >= 0.5:
            hits.append({"RFQ ID": r["RFQ ID"], "Item / Spec": r["Item / Spec"], "Buyer (owner)": r["Buyer (owner)"],
                         "Created On": r["Created On"], "Stage": r["Stage"], "Qty + UOM": r["Qty + UOM"],
                         "similarity": round(overlap, 2), "same item code": m.group(1) == code})
    return hits


# ---------------------------------------------------------------- sheet -> build JSON
def _num(s):
    s = clean(s).replace(",", "").replace("₹", "").strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        raise RegisterError(f"'{s}' is not a number")
    return int(v) if v.is_integer() else v


def to_build(rfq_id, rfqs, vlines, items, prices, all_vendors=False):
    hdr = next((r for r in rfqs if r["RFQ ID"] == rfq_id), None)
    if not hdr:
        raise RegisterError(f"{rfq_id} is not in the RFQs tab.")
    stage = "Final" if hdr["Stage"] == "Final" else "Preliminary"
    its = sorted((i for i in items if i["RFQ ID"] == rfq_id), key=lambda i: int(i["Line"] or 0))
    if not its:
        raise RegisterError(f"{rfq_id} has no item lines in the Item Lines tab.")
    vls = [v for v in vlines if v["RFQ ID"] == rfq_id]
    vls.sort(key=lambda v: int(v["#"] or 99))
    tracker = []
    remarks_extra = {}
    for v in vls:
        t = {}
        for c, key in zip(TRACKER_COLS[1:], ["vendor", "contact_person", "designation", "email", "phone",
                                             "contact_source", "contact_verified", "rfq_sent_on", "response_due",
                                             "promised_date", "quote_status", "follow_up_count", "last_follow_up",
                                             "next_action", "next_action_date", "quote_received_on", "quote_ref",
                                             "data_basis", "closure_reason", "remarks"]):
            t[key] = clean(v[c]) or None
        tracker.append(t)
    comp = []
    if all_vendors:      # for scorecard.py only (every vendor with its prices); never built into a workbook
        on_sheet = list(vls)
    else:
        on_sheet = sorted((v for v in vls if clean(v["Sheet 1 Position"])), key=lambda v: int(v["Sheet 1 Position"]))
    for v in on_sheet:
        pr = []
        for it in its:
            p = next((p for p in prices if p["RFQ ID"] == rfq_id and p["Vendor"] == v["Vendor"]
                      and p["Line"] == it["Line"]), None)
            if p and clean(p["Price (ex-GST per UOM)"]):
                if p["Size Known (Y/N)"] == "Y" and p["GST Basis Known (Y/N)"] == "Y":
                    pr.append(_num(p["Price (ex-GST per UOM)"]))
                else:
                    pr.append(None)
                    why = [w for w, k in (("size", "Size Known (Y/N)"), ("GST basis", "GST Basis Known (Y/N)"))
                           if p[k] != "Y"]
                    remarks_extra.setdefault(v["Vendor"], []).append(
                        f"Price {p['Price (ex-GST per UOM)']} for I{it['Line']} kept off Sheet 1: "
                        f"{' and '.join(why)} not known ({p['Price Basis'] or 'basis blank'}"
                        f"{'; ' + p['Source / Note'] if p['Source / Note'] else ''}).")
            else:
                pr.append(None)
        comp.append({"vendor": v["Vendor"], "prices": pr, "location": clean(v["Vendor Location"]) or None,
                     "freight_insurance": clean(v["Freight & Insurance"]) or None,
                     "payment_terms": clean(v["Payment Terms"]) or None, "lead_time": clean(v["Lead Time"]) or None})
    # price notes also for vendors not on Sheet 1
    for p in prices:
        if p["RFQ ID"] == rfq_id and clean(p["Price (ex-GST per UOM)"]) and not (
                p["Size Known (Y/N)"] == "Y" and p["GST Basis Known (Y/N)"] == "Y") and \
                p["Vendor"] not in {v["Vendor"] for v in on_sheet}:
            remarks_extra.setdefault(p["Vendor"], []).append(
                f"Price {p['Price (ex-GST per UOM)']} for I{p['Line']}: size or GST basis not known.")
    for t in tracker:
        if t["vendor"] in remarks_extra:
            t["remarks"] = " ".join(x for x in [t["remarks"]] + remarks_extra[t["vendor"]] if x)
    return {"stage": stage, "rfq_id": rfq_id,
            "requisitioner": {"name": clean(hdr["Requisitioner Name"]) or None,
                              "department": clean(hdr["Requisitioner Department"]) or None},
            "items": [{"description": i["Item Description"], "qty": _num(i["Req. Qty"]), "uom": clean(i["UOM"]) or None}
                      for i in its],
            "comparison": comp, "tracker": tracker}


# ---------------------------------------------------------------- None check
def none_check(paths):
    bad = []
    for p in paths:
        if p.lower().endswith(".xlsx"):
            from openpyxl import load_workbook
            wb = load_workbook(p)
            for ws in wb.worksheets:
                for row in ws.iter_rows():
                    for c in row:
                        if isinstance(c.value, str) and c.value.strip().lower() in BAD_TEXT:
                            bad.append(f"{os.path.basename(p)} / {ws.title}!{c.coordinate}: '{c.value}'")
        else:
            for i, r in enumerate(read_csv(p), 1):
                for j, v in enumerate(r, 1):
                    if v.strip().lower() in BAD_TEXT:
                        bad.append(f"{os.path.basename(p)} row {i} col {j}: '{v}'")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("check-header"); a.add_argument("--tab", required=True, choices=list(TABS)); a.add_argument("--csv", required=True)
    a = sub.add_parser("new-id"); a.add_argument("--item", required=True); a.add_argument("--city", required=True)
    a.add_argument("--date", required=True); a.add_argument("--rfqs", required=True)
    a = sub.add_parser("dup-check"); a.add_argument("--item", required=True); a.add_argument("--code", required=True)
    a.add_argument("--city", required=True); a.add_argument("--date", required=True); a.add_argument("--rfqs", required=True)
    a.add_argument("--days", type=int, default=14)
    a = sub.add_parser("row"); a.add_argument("--tab", required=True, choices=list(TABS)); a.add_argument("--json", required=True)
    a.add_argument("--sheet-id", required=True, help="the spreadsheet you are about to write to; refused if wrong for the current mode")
    a = sub.add_parser("target"); a.add_argument("--sheet-id", required=True)
    a = sub.add_parser("mode")
    a.add_argument("--plan", action="store_true",
                   help="print a write plan: 'values' (formula cells blank, write with parseInput=false) and "
                        "'formulas' (write with parseInput=true at first_col)")
    a = sub.add_parser("to-build")
    for k in ("rfq", "rfqs", "vendors", "items", "prices", "out"):
        a.add_argument("--" + k, required=True)
    a.add_argument("--all-vendors", action="store_true", help="include all 7 vendors (scoring input, not for building)")
    a = sub.add_parser("positions", help="cells to write in Vendor Lines column W (Sheet 1 Position) from scorecard --order-out")
    a.add_argument("--rfq", required=True); a.add_argument("--vendors", required=True); a.add_argument("--order", required=True)
    a = sub.add_parser("none-check"); a.add_argument("files", nargs="+")
    a = sub.add_parser("sent-sync"); a.add_argument("--rfqs", required=True); a.add_argument("--vendors", required=True)
    a.add_argument("--sent", required=True); a.add_argument("--holidays"); a.add_argument("--now")
    x = ap.parse_args()
    try:
        if x.cmd == "check-header":
            rows = read_csv(x.csv)
            check_header(x.tab, rows[0] if rows else [])
            print(f"Header OK: '{x.tab}' has the expected {len(TABS[x.tab])} columns.")
        elif x.cmd == "new-id":
            ids = [r["RFQ ID"] for r in records(x.rfqs, "RFQs")]
            print(new_id(x.item, x.city, x.date, ids))
        elif x.cmd == "dup-check":
            print(json.dumps(dup_check(x.item, x.code, x.city, x.date, records(x.rfqs, "RFQs"), x.days), indent=2))
        elif x.cmd == "mode":
            m = load_mode()
            print(json.dumps({k: m[k] for k in ("mode", "alias_ready", "allow_apollo", "sender_from", "reply_to_text", "test_recipient")}, indent=1))
            if m["mode"] != "LIVE" or not m.get("allow_apollo"):
                print("Apollo is off: do not use it and do not propose contact reveals. Use only website and directory contacts.")
            print("Environment in use:", m["mode"], json.dumps(m["environments"]["TESTING" if m["mode"] == "TESTING" else "LIVE"]["register_id"]))
        elif x.cmd == "target":
            print("OK: " + check_target(x.sheet_id) + " environment; allowed in mode " + load_mode()["mode"])
        elif x.cmd == "row":
            vals = json.load(open(x.json, encoding="utf-8"))
            check_target(x.sheet_id, vals)
            row = make_row(x.tab, vals)
            if x.plan:
                fidx = [i for i, v in enumerate(row) if str(v).startswith("=")]
                plan = {"tab": x.tab, "values": [("" if i in fidx else v) for i, v in enumerate(row)]}
                if fidx:
                    from openpyxl.utils import get_column_letter
                    plan["formulas"] = {"first_col": get_column_letter(fidx[0] + 1),
                                        "last_col": get_column_letter(fidx[-1] + 1),
                                        "values": [row[i] for i in range(fidx[0], fidx[-1] + 1)]}
                print(json.dumps(plan, ensure_ascii=False))
            else:
                out = io.StringIO()
                csv.writer(out).writerow(row)
                print(out.getvalue().strip())
        elif x.cmd == "to-build":
            data = to_build(x.rfq, records(x.rfqs, "RFQs"), records(x.vendors, "Vendor Lines"),
                            records(x.items, "Item Lines"), records(x.prices, "Prices"), x.all_vendors)
            json.dump(data, open(x.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
            print(f"OK: {x.out}")
        elif x.cmd == "positions":
            rows = read_csv(x.vendors)
            check_header("Vendor Lines", rows[0])
            pos = json.load(open(x.order))["Sheet 1 Position"]
            col = "W"
            assert VL_COLS.index("Sheet 1 Position") == 22
            cells = []
            for n, r in enumerate(rows[1:], start=2):
                if r and r[0].strip() == x.rfq:
                    cells.append({"cell": f"{col}{n}", "vendor": r[2], "value": pos.get(r[2], "")})
            missing = set(pos) - {c["vendor"] for c in cells}
            if missing:
                raise RegisterError("Not found in Vendor Lines for this RFQ: " + ", ".join(sorted(missing)))
            print(json.dumps(cells, ensure_ascii=False, indent=1))
        elif x.cmd == "sent-sync":
            import auto_followup as AF
            import workdays as W
            if x.holidays:
                W.use_sheet(x.holidays)
            res = AF.sent_sync(records(x.rfqs, "RFQs"), x.vendors, json.load(open(x.sent, encoding="utf-8")), AF.now_ist(x.now))
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif x.cmd == "none-check":
            bad = none_check(x.files)
            if bad:
                print("Found cells that say None/nan (they must be blank):\n- " + "\n- ".join(bad[:50]), file=sys.stderr)
                sys.exit(2)
            print("None-check OK: no cell says None/nan/null.")
    except RegisterError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
