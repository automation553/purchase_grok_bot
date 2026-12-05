#!/usr/bin/env python3
"""
Purchase Quotation Comparative - LOCKED Excel builder, Prakash Industries.   FORMAT_VERSION 3.0

Sheet 1 "Purchase Comparison" = the company template (assets/company_template.xlsx), filled
cell by cell. Nothing in the template is renamed, moved, merged, recoloured or added. The only
structural change allowed: when there are more than 2 items, extra item rows are inserted above
"Total Amount" in the same style as the last template item row, and everything below (merges,
row heights, print area, filter range) moves down with it.

Sheet 2 "RFQ Tracker" is created by this script in the template colours (navy 1F4E78, light blue
D9EAF7). The workbook always has exactly these 2 sheets.

The agent supplies the data as JSON. The script checks every field first and refuses bad data
with a plain-English list of every problem. Nothing is written unless all checks pass.

Usage:
    python3 build_sheet.py --input data.json --output out.xlsx   # build / rebuild
    python3 build_sheet.py --read existing.xlsx > data.json      # read a workbook back to JSON
    python3 build_sheet.py --example > example.json              # sample input (Stage 1)
    python3 build_sheet.py --check data.json                     # only run the data checks

The workbook is OUTPUT ONLY: the RFQ Register Google Sheet is the source of truth. To change anything,
change the sheet and rebuild (register.py to-build -> build_sheet.py --input/--output).
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import sys

from openpyxl import load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

FORMAT_VERSION = "3.0"
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "company_template.xlsx")

# ---------------------------------------------------------------- template geometry
# Measured from assets/company_template.xlsx with openpyxl (see docs/template-geometry.md).
SHEET1 = "Purchase Comparison"
SHEET2 = "RFQ Tracker"
REQ_NAME_CELL, REQ_DEPT_CELL = "B3", "B4"      # labels in A3 / A4
HDR_GROUP_ROW, HDR_SUB_ROW = 6, 7              # row 6 "Vendor Name-1..5", row 7 sub-headers
ITEM_FIRST = 8                                 # I1 at A8, I2 at A9
TEMPLATE_ITEM_ROWS = 2
TOTAL_ROW = 10                                 # "Total Amount" (A10:D10 merged, grey D9D9D9)
FOOTER = {                                     # key -> template row (label merged A:D)
    "location": 12,                            # Vendor Location
    "freight_insurance": 13,                   # Freight & Insurance
    "payment_terms": 14,                       # Payment Terms
    "lead_time": 15,                           # Lead Time
}
APPROVE_ROW = 17                               # "Approve / Reject" (A17:D17 merged)
LAST_COL = 19                                  # column S
VENDOR_COL0 = 5                                # E = vendor 1 "Vendor Name"; blocks of 3 columns
MAX_VENDORS = 5
MAX_ITEMS = 50
EXPECTED_LABELS = {                            # template fingerprint, checked before every build
    "A1": "Purchase Quotation Comparative", "A3": "Requisitioner Name",
    "A4": "Requisitioner Department", "A6": "Requisition Details", "E6": "Vendor Name-1",
    "Q6": "Vendor Name-5", "A7": "Line number", "B7": "Item description", "C7": "Req. Qty",
    "D7": "UOM", "E7": "Vendor Name", "F7": "Price", "G7": "Amount", "A8": "I1", "A9": "I2",
    "A10": "Total Amount", "A12": "Vendor Location", "A13": "Freight & Insurance",
    "A14": "Payment Terms", "A15": "Lead Time", "A17": "Approve / Reject",
}


def vcols(i):
    """(name_col, price_col, amount_col) for vendor index i (0-based)."""
    c = VENDOR_COL0 + 3 * i
    return c, c + 1, c + 2


# ---------------------------------------------------------------- allowed values
STAGES = ("Preliminary", "Final")
QUOTE_STATUSES = ("Not sent", "RFQ sent", "Promised", "Follow-up 1", "Follow-up 2",
                  "Quote received", "Closed-Declined", "Closed-No response")
DATA_BASIS = ("Quote", "Web research", "Estimate")
CONTACT_SOURCES = ("Website", "Apollo", "Lusha", "LinkedIn", "Directory", "Vendor Master")
YN = ("Y", "N")
RFQ_RE = re.compile(r"^RFQ-[A-Z]{2,6}-[A-Z]{3}-\d{8}(?:-(?:[2-9]|[1-9]\d))?$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-()/,]{6,40}$")
PLACEHOLDERS = {"n/a", "na", "tbd", "tba", "unknown", "not known", "-", "--", "?", "nil", "none",
                "null", "nan", "nat", "xxx", "to be confirmed"}
BAD_CELL_TEXT = {"none", "nan", "null", "nat"}
ESTIMATE_TAG = re.compile(r"\((estimate|typical, estimate|web research)\)", re.I)

TRACKER_COLS = [  # (json key, header, width, kind)
    ("#", "#", 5, "int"),
    ("vendor", "Vendor", 26, "text"),
    ("contact_person", "Contact Person", 18, "text"),
    ("designation", "Designation", 16, "text"),
    ("email", "Email", 28, "email"),
    ("phone", "Phone", 16, "phone"),
    ("contact_source", "Contact Source", 14, "source"),
    ("contact_verified", "Contact Verified (Y/N)", 12, "yn"),
    ("rfq_sent_on", "RFQ Sent On", 12, "date"),
    ("response_due", "Response Due", 12, "date"),
    ("promised_date", "Promised Date", 12, "date"),
    ("quote_status", "Quote Status", 17, "status"),
    ("follow_up_count", "Follow-up Count", 10, "count"),
    ("last_follow_up", "Last Follow-up", 12, "date"),
    ("next_action", "Next Action", 24, "text"),
    ("next_action_date", "Next Action Date", 12, "date"),
    ("quote_received_on", "Quote Received On", 12, "date"),
    ("quote_ref", "Quote Ref", 16, "text"),
    ("data_basis", "Data Basis", 13, "basis"),
    ("closure_reason", "Closure Reason", 30, "text"),
    ("remarks", "Remarks", 55, "text"),
]
TRK_KEYS = [k for k, *_ in TRACKER_COLS]
TRK_TITLE_ROW, TRK_INFO_ROW, TRK_HDR_ROW, TRK_FIRST, TRK_N = 1, 2, 4, 5, 7
TRK_LAST = TRK_FIRST + TRK_N - 1
COL = {k: i + 1 for i, k in enumerate(TRK_KEYS)}

TOP_KEYS = {"stage", "rfq_id", "requisitioner", "items", "comparison", "tracker", "note"}
ITEM_KEYS = {"description", "qty", "uom"}
CMP_KEYS = {"vendor", "prices", "location", "freight_insurance", "payment_terms", "lead_time"}

NAVY, LIGHT, WHITE, GREY = "1F4E78", "D9EAF7", "FFFFFF", "D9D9D9"
GREEN = "C6EFCE"
thin = Side(style="thin", color="808080")       # same border colour as the template
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
DATE_FMT = "DD-MMM-YYYY"


class DataError(Exception):
    pass


# ---------------------------------------------------------------- validation helpers
def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _txt(v, where, errs):
    if _blank(v):
        return None
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        errs.append(f"{where} should be text.")
        return None
    s = str(v).strip()
    if s.lower() in PLACEHOLDERS:
        errs.append(f"{where} says '{s}'. If it is not known, leave it blank.")
        return None
    return s


def _num(v, where, errs, integer=False):
    if _blank(v):
        return None
    if isinstance(v, bool):
        errs.append(f"{where} should be a number.")
        return None
    if isinstance(v, str):
        s = v.replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
        try:
            v = float(s)
        except ValueError:
            errs.append(f"{where} should be a number, but it says '{v}'.")
            return None
    if not isinstance(v, (int, float)):
        errs.append(f"{where} should be a number.")
        return None
    if v < 0:
        errs.append(f"{where} cannot be negative ({v}).")
        return None
    if integer and not float(v).is_integer():
        errs.append(f"{where} should be a whole number ({v}).")
        return None
    return int(v) if float(v).is_integer() else float(v)


def _date(v, where, errs):
    if _blank(v):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    for cand, fmt in ((s[:10], "%Y-%m-%d"), (s, "%d-%m-%Y"), (s, "%d/%m/%Y"), (s, "%d-%b-%Y"), (s, "%d %b %Y")):
        try:
            d = dt.datetime.strptime(cand, fmt).date()
        except ValueError:
            continue
        if 2020 <= d.year <= 2100:
            return d
    errs.append(f"{where} is not a valid date: '{s}'. Use the format 2026-12-05.")
    return None


def _choice(v, allowed, where, errs, required=False):
    if _blank(v):
        if required:
            errs.append(f"{where} is missing. Choose one of: {', '.join(allowed)}.")
        return None
    s = str(v).strip()
    if s not in allowed:
        errs.append(f"{where} is '{s}', which is not allowed. Choose one of: {', '.join(allowed)}.")
        return None
    return s


def _unknown_keys(obj, allowed, where, errs):
    extra = sorted(set(obj) - set(allowed))
    if extra:
        errs.append(f"{where} has fields this format does not know: {', '.join(extra)}.")


# ---------------------------------------------------------------- validation
def validate(d):
    """Return clean data or raise DataError listing every problem found."""
    errs = []
    if not isinstance(d, dict):
        raise DataError("- The data is not in the expected shape (it must be one record).")
    _unknown_keys(d, TOP_KEYS, "The data", errs)

    stage = _choice(d.get("stage"), STAGES, "Stage", errs, required=True)
    rfq_id = str(d.get("rfq_id") or "").strip()
    if not RFQ_RE.match(rfq_id):
        errs.append(f"RFQ ID '{rfq_id}' is not in the right format. It must look like "
                    f"RFQ-TMT-KSP-20261205 or RFQ-TMT-KSP-20261205-2 (item code 2-6 capital letters, city code 3 letters, date YYYYMMDD, optional -2, -3 when the same item, city and day already exist).")
    else:
        try:
            dt.datetime.strptime(rfq_id.split("-")[3], "%Y%m%d")
        except ValueError:
            errs.append(f"RFQ ID '{rfq_id}' ends in a date that does not exist.")

    req = d.get("requisitioner") or {}
    if not isinstance(req, dict):
        errs.append("Requisitioner should have a name and a department.")
        req = {}
    _unknown_keys(req, {"name", "department"}, "Requisitioner", errs)
    req = {"name": _txt(req.get("name"), "Requisitioner name", errs),
           "department": _txt(req.get("department"), "Requisitioner department", errs)}
    if not (req["name"] and req["department"]):
        errs.append("The requisitioner's name and department are required at every stage. Please ask the buyer.")

    # items
    raw_items = d.get("items")
    if not isinstance(raw_items, list):
        raw_items = []
    if not 1 <= len(raw_items) <= MAX_ITEMS:
        errs.append(f"There must be between 1 and {MAX_ITEMS} items; found {len(raw_items)}.")
    items = []
    for k, it in enumerate(raw_items[:MAX_ITEMS], start=1):
        where = f"Item I{k}"
        if not isinstance(it, dict):
            errs.append(f"{where} is not in the expected shape.")
            items.append({"description": None, "qty": None, "uom": None})
            continue
        _unknown_keys(it, ITEM_KEYS, where, errs)
        desc = _txt(it.get("description"), f"{where} description", errs)
        if not desc:
            errs.append(f"{where} needs a description.")
        qty = _num(it.get("qty"), f"{where} quantity", errs)
        items.append({"description": desc, "qty": qty, "uom": _txt(it.get("uom"), f"{where} unit", errs)})

    # tracker (exactly 7)
    raw_t = d.get("tracker")
    if not isinstance(raw_t, list):
        raw_t = []
    if len(raw_t) != TRK_N:
        errs.append(f"The RFQ Tracker must list exactly {TRK_N} vendors; found {len(raw_t)}.")
    tracker = []
    for i, t in enumerate(raw_t[:TRK_N], start=1):
        if not isinstance(t, dict):
            errs.append(f"Tracker row {i} is not in the expected shape.")
            continue
        _unknown_keys(t, set(TRK_KEYS) - {"#"}, f"Tracker row {i}", errs)
        name = _txt(t.get("vendor"), f"Tracker row {i} vendor", errs)
        where = f"Tracker row {i} ({name or 'no name'})"
        if not name:
            errs.append(f"Tracker row {i} needs a vendor name.")
        row = {"#": i}
        for key, header, _w, kind in TRACKER_COLS[1:]:
            v, lbl = t.get(key), f"{where}: {header}"
            if kind == "text":
                row[key] = _txt(v, lbl, errs)
            elif kind == "email":
                s = _txt(v, lbl, errs)
                if s and not EMAIL_RE.match(s):
                    errs.append(f"{lbl} '{s}' does not look like an email address.")
                row[key] = s
            elif kind == "phone":
                s = _txt(v, lbl, errs)
                if s and not PHONE_RE.match(s):
                    errs.append(f"{lbl} '{s}' does not look like a phone number.")
                row[key] = s
            elif kind == "source":
                row[key] = _choice(v, CONTACT_SOURCES, lbl, errs)
            elif kind == "yn":
                row[key] = _choice(v, YN, lbl, errs)
            elif kind == "date":
                row[key] = _date(v, lbl, errs)
            elif kind == "status":
                row[key] = _choice(v, QUOTE_STATUSES, lbl, errs, required=True)
            elif kind == "count":
                row[key] = _num(v, lbl, errs, integer=True)
            elif kind == "basis":
                row[key] = _choice(v, DATA_BASIS, lbl, errs)
        row["vendor"] = name
        # consistency rules
        st = row["quote_status"]
        if (row["email"] or row["phone"]) and _blank(t.get("contact_source")):
            errs.append(f"{where}: say where the contact came from (Contact Source).")
        if row["contact_verified"] == "Y" and not (row["email"] or row["phone"]):
            errs.append(f"{where}: marked verified but has no email or phone.")
        if st and st != "Not sent" and _blank(t.get("rfq_sent_on")):
            errs.append(f"{where}: status is '{st}' but 'RFQ Sent On' is blank.")
        if st == "Not sent" and row["rfq_sent_on"]:
            errs.append(f"{where}: 'RFQ Sent On' is filled but the status is still 'Not sent'.")
        if st == "Promised" and not row["promised_date"]:
            errs.append(f"{where}: status is 'Promised' but 'Promised Date' is blank.")
        need = {"Follow-up 1": 1, "Follow-up 2": 2}.get(st)
        if need and (row["follow_up_count"] or 0) < need:
            errs.append(f"{where}: status is '{st}' so 'Follow-up Count' must be at least {need}.")
        if (row["follow_up_count"] or 0) > 0 and not row["last_follow_up"]:
            errs.append(f"{where}: follow-ups are counted but 'Last Follow-up' date is blank.")
        if st == "Quote received":
            if not row["quote_received_on"]:
                errs.append(f"{where}: quote received, so 'Quote Received On' is needed.")
            if row["data_basis"] != "Quote":
                errs.append(f"{where}: quote received, so Data Basis must be 'Quote'.")
        elif st and row["data_basis"] == "Quote":
            errs.append(f"{where}: Data Basis is 'Quote' but no quote has been received.")
        if st and st.startswith("Closed-") and row["next_action"]:
            errs.append(f"{where}: the RFQ is closed, so 'Next Action' should be blank.")
        if row["closure_reason"] and not (st or "").startswith("Closed-"):
            errs.append(f"{where}: has a closure reason but the status is not Closed.")
        for a, b in (("rfq_sent_on", "response_due"), ("rfq_sent_on", "quote_received_on"),
                     ("rfq_sent_on", "last_follow_up")):
            if row[a] and row[b] and row[b] < row[a]:
                errs.append(f"{where}: '{dict((k, h) for k, h, *_ in TRACKER_COLS)[b]}' is before 'RFQ Sent On'.")
        tracker.append(row)
    names = [r["vendor"] for r in tracker if r["vendor"]]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        errs.append(f"These vendors appear twice in the tracker: {', '.join(dup)}.")
    by_name = {r["vendor"]: r for r in tracker if r["vendor"]}

    # comparison (Sheet 1, up to 5 of the 7)
    raw_c = d.get("comparison")
    if not isinstance(raw_c, list):
        raw_c = []
    if not 1 <= len(raw_c) <= MAX_VENDORS:
        errs.append(f"The comparison sheet takes 1 to {MAX_VENDORS} vendors; found {len(raw_c)}.")
    comparison = []
    for i, v in enumerate(raw_c[:MAX_VENDORS], start=1):
        if not isinstance(v, dict):
            errs.append(f"Comparison vendor {i} is not in the expected shape.")
            continue
        _unknown_keys(v, CMP_KEYS, f"Comparison vendor {i}", errs)
        name = _txt(v.get("vendor"), f"Comparison vendor {i} name", errs)
        where = f"Comparison vendor {i} ({name or 'no name'})"
        if not name:
            errs.append(f"Comparison vendor {i} needs a name.")
        elif tracker and name not in by_name:
            errs.append(f"{where} is not one of the 7 vendors in the RFQ Tracker.")
        prices = v.get("prices")
        if not isinstance(prices, list) or len(prices) != len(raw_items):
            errs.append(f"{where}: give one price per item ({len(raw_items)}); leave a price blank if unknown.")
            prices = list(prices) if isinstance(prices, list) else []
        pr = [_num(p, f"{where}: price for item I{j + 1}", errs) for j, p in enumerate(prices)]
        row = {"vendor": name, "prices": pr}
        for key in ("location", "freight_insurance", "payment_terms", "lead_time"):
            row[key] = _txt(v.get(key), f"{where}: {key.replace('_', ' ')}", errs)
        t = by_name.get(name)
        if t and t["data_basis"] == "Quote":
            tagged = [k for k in ("location", "freight_insurance", "payment_terms", "lead_time")
                      if row[k] and ESTIMATE_TAG.search(row[k])]
            if tagged:
                errs.append(f"{where}: the quote has been received, so remove the '(estimate)' tag from "
                            f"{', '.join(k.replace('_', ' ') for k in tagged)}.")
        if stage == "Final" and t and t["quote_status"] and t["quote_status"] != "Quote received":
            errs.append(f"{where}: the final comparison only includes vendors whose quote was received.")
        comparison.append(row)
    cn = [c["vendor"] for c in comparison if c["vendor"]]
    dup = sorted({n for n in cn if cn.count(n) > 1})
    if dup:
        errs.append(f"These vendors appear twice on the comparison sheet: {', '.join(dup)}.")

    note = _txt(d.get("note"), "Note", errs)
    if errs:
        raise DataError("\n".join(f"- {e}" for e in errs))
    return {"stage": stage, "rfq_id": rfq_id, "requisitioner": req, "items": items,
            "comparison": comparison, "tracker": tracker, "note": note}


# ---------------------------------------------------------------- template checks
def check_template(wb):
    if wb.sheetnames != [SHEET1]:
        raise DataError(f"- The company template must have exactly one sheet named '{SHEET1}'.")
    ws = wb[SHEET1]
    bad = [c for c, txt in EXPECTED_LABELS.items() if (ws[c].value or "").strip() != txt]
    if bad:
        raise DataError("- The company template has changed (cells " + ", ".join(bad) +
                        "). Update the builder before using the new template.")


# ---------------------------------------------------------------- row insertion (Sheet 1)
def insert_item_rows(ws, k):
    """Insert k rows above Total Amount, copying the last template item row's style and height.
    Everything from the Total row down moves k rows, merges, heights, print area and filter included."""
    if k <= 0:
        return
    start = TOTAL_ROW
    max_row = ws.max_row
    moved = [m for m in list(ws.merged_cells.ranges) if m.min_row >= start]
    for m in moved:
        ws.unmerge_cells(str(m))
    for r in range(max_row, start - 1, -1):
        for c in range(1, LAST_COL + 1):
            src, dst = ws.cell(row=r, column=c), ws.cell(row=r + k, column=c)
            dst.value = src.value
            dst._style = copy.copy(src._style)
        ws.row_dimensions[r + k].height = ws.row_dimensions[r].height
    style_row = ITEM_FIRST + TEMPLATE_ITEM_ROWS - 1
    for r in range(start, start + k):
        for c in range(1, LAST_COL + 1):
            cell = ws.cell(row=r, column=c)
            cell.value = None
            cell._style = copy.copy(ws.cell(row=style_row, column=c)._style)
        ws.row_dimensions[r].height = ws.row_dimensions[style_row].height
    for m in moved:
        ws.merge_cells(start_row=m.min_row + k, start_column=m.min_col,
                       end_row=m.max_row + k, end_column=m.max_col)
    pa = ws.print_area
    if pa:
        mm = re.search(r"\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)", str(pa))
        if mm:
            ws.print_area = f"{mm.group(1)}{mm.group(2)}:{mm.group(3)}{int(mm.group(4)) + k}"
    if ws.auto_filter and ws.auto_filter.ref:
        mm = re.match(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", ws.auto_filter.ref)
        if mm:
            ws.auto_filter.ref = f"{mm.group(1)}{mm.group(2)}:{mm.group(3)}{int(mm.group(4)) + k}"


# ---------------------------------------------------------------- Sheet 1
def fill_sheet1(ws, data):
    items, vendors = data["items"], data["comparison"]
    n = len(items)
    extra = max(0, n - TEMPLATE_ITEM_ROWS)
    insert_item_rows(ws, extra)
    total_row = TOTAL_ROW + extra
    last_item = ITEM_FIRST + max(n, TEMPLATE_ITEM_ROWS) - 1

    ws[REQ_NAME_CELL] = data["requisitioner"]["name"]
    ws[REQ_DEPT_CELL] = data["requisitioner"]["department"]

    for k in range(max(n, TEMPLATE_ITEM_ROWS)):
        r = ITEM_FIRST + k
        it = items[k] if k < n else None
        ws.cell(row=r, column=1, value=f"I{k + 1}")         # keep the template's line numbers
        ws.cell(row=r, column=2, value=it["description"] if it else None)
        ws.cell(row=r, column=3, value=it["qty"] if it else None)
        ws.cell(row=r, column=4, value=it["uom"] if it else None)
        for i in range(MAX_VENDORS):
            nc, pc, ac = vcols(i)
            v = vendors[i] if i < len(vendors) else None
            if it and v:
                p = get_column_letter(pc)
                ws.cell(row=r, column=nc, value=v["vendor"])
                ws.cell(row=r, column=pc, value=v["prices"][k])
                ws.cell(row=r, column=ac,
                        value=f'=IF(AND(ISNUMBER($C{r}),ISNUMBER({p}{r})),$C{r}*{p}{r},"")')
            else:
                for c in (nc, pc, ac):
                    ws.cell(row=r, column=c, value=None)

    for i in range(MAX_VENDORS):
        nc, _pc, ac = vcols(i)
        v = vendors[i] if i < len(vendors) else None
        a = get_column_letter(ac)
        rng = f"{a}{ITEM_FIRST}:{a}{last_item}"   # blank (not a part-sum) if any item price is missing
        ws.cell(row=total_row, column=ac,
                value=f'=IF(COUNT({rng})<COUNTA($B${ITEM_FIRST}:$B${last_item}),"",SUM({rng}))' if v else None)
        for key, base_row in FOOTER.items():
            ws.cell(row=base_row + extra, column=nc, value=v[key] if v else None)


# ---------------------------------------------------------------- Sheet 2
def _row_height(t):
    """Enough height for the longest wrapped cell in a tracker row (about 15 points per line)."""
    lines = 1
    for key, _h, width, _kind in TRACKER_COLS:
        v = t.get(key)
        if v is None:
            continue
        text = v.strftime("%d-%b-%Y") if isinstance(v, dt.date) else str(v)
        per_line = max(1, int(width * 1.15))
        n = sum(max(1, -(-len(part) // per_line)) for part in text.split("\n"))
        lines = max(lines, n)
    return max(32, 15 * lines + 6)


def build_tracker(wb, data):
    ws = wb.create_sheet(SHEET2)
    ws.sheet_view.showGridLines = False
    ncol = len(TRACKER_COLS)
    last = get_column_letter(ncol)
    hdr_font = Font(name="Calibri", bold=True, color=WHITE)
    navy = PatternFill("solid", start_color=NAVY, end_color=NAVY)
    light = PatternFill("solid", start_color=LIGHT, end_color=LIGHT)
    centre = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.merge_cells(f"A{TRK_TITLE_ROW}:{last}{TRK_TITLE_ROW}")
    ws.cell(row=TRK_TITLE_ROW, column=1, value="RFQ Tracker").font = Font(name="Calibri", bold=True, size=16)
    ws.cell(row=TRK_TITLE_ROW, column=1).alignment = Alignment(horizontal="center")
    ws.row_dimensions[TRK_TITLE_ROW].height = 26

    info = [("B", "RFQ ID", "C", data["rfq_id"]), ("E", "Stage", "F", data["stage"]),
            ("G", "Format version", "H", FORMAT_VERSION)]
    for lc, label, vc, val in info:
        c = ws[f"{lc}{TRK_INFO_ROW}"]
        c.value, c.font, c.fill, c.border, c.alignment = label, Font(name="Calibri", bold=True), light, BORDER, centre
        c = ws[f"{vc}{TRK_INFO_ROW}"]
        c.value, c.font, c.border = val, Font(name="Calibri", bold=True, color=NAVY), BORDER
        c.alignment = Alignment(horizontal="left", vertical="center")
    ws.merge_cells(f"C{TRK_INFO_ROW}:D{TRK_INFO_ROW}")   # RFQ ID is long; merging is fine on sheet 2
    ws.row_dimensions[TRK_INFO_ROW].height = 22

    for col, (_k, h, w, _kind) in enumerate(TRACKER_COLS, start=1):
        cell = ws.cell(row=TRK_HDR_ROW, column=col, value=h)
        cell.font, cell.fill, cell.alignment, cell.border = hdr_font, navy, centre, BORDER
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[TRK_HDR_ROW].height = 46

    centred = {"#", "contact_source", "contact_verified", "rfq_sent_on", "response_due", "promised_date",
               "quote_status", "follow_up_count", "last_follow_up", "next_action_date",
               "quote_received_on", "data_basis"}
    for i, t in enumerate(data["tracker"]):
        r = TRK_FIRST + i
        for col, (key, _h, _w, kind) in enumerate(TRACKER_COLS, start=1):
            cell = ws.cell(row=r, column=col, value=t.get(key))
            cell.border = BORDER
            cell.font = Font(name="Calibri", bold=(key == "vendor"))
            cell.alignment = Alignment(vertical="center", wrap_text=True,
                                       horizontal="center" if key in centred else "left")
            if kind == "date":
                cell.number_format = DATE_FMT
        ws.row_dimensions[r].height = _row_height(t)

    def dv(values, colkey):
        v = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True,
                           showErrorMessage=True, errorTitle="Not allowed",
                           error="Please pick a value from the list.")
        ws.add_data_validation(v)
        L = get_column_letter(COL[colkey])
        v.add(f"{L}{TRK_FIRST}:{L}{TRK_LAST}")
    dv(QUOTE_STATUSES, "quote_status")
    dv(CONTACT_SOURCES, "contact_source")
    dv(YN, "contact_verified")
    dv(DATA_BASIS, "data_basis")

    S = get_column_letter(COL["quote_status"])
    rows = f"A{TRK_FIRST}:{last}{TRK_LAST}"
    ws.conditional_formatting.add(rows, FormulaRule(
        formula=[f'${S}{TRK_FIRST}="Quote received"'], stopIfTrue=True,
        fill=PatternFill("solid", start_color=GREEN, end_color=GREEN, bgColor=GREEN)))
    ws.conditional_formatting.add(rows, FormulaRule(
        formula=[f'LEFT(${S}{TRK_FIRST},7)="Closed-"'], stopIfTrue=True,
        fill=PatternFill("solid", start_color=GREY, end_color=GREY, bgColor=GREY),
        font=Font(color="595959")))

    r = TRK_LAST + 2
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    c = ws.cell(row=r, column=1,
                value=f'="Quotes received: "&COUNTIF({S}{TRK_FIRST}:{S}{TRK_LAST},"Quote received")&" of {TRK_N}"')
    c.font, c.fill, c.border = Font(name="Calibri", bold=True), PatternFill("solid", start_color=GREY,
                                                                         end_color=GREY), BORDER
    ws.cell(row=r + 1, column=1, value=(
        "Data Basis: Quote = from the vendor's written quotation. Web research / Estimate = indicative "
        "only, not confirmed by the vendor.")).font = Font(name="Calibri", italic=True, size=9, color="666666")
    if data.get("note"):
        ws.cell(row=r + 2, column=1, value=data["note"]).font = Font(name="Calibri", bold=True, color="C00000")

    ws.freeze_panes = f"C{TRK_FIRST}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_area = f"A1:{last}{r + 2}"


# ---------------------------------------------------------------- build
def build(raw, out):
    data = validate(raw)
    wb = load_workbook(TEMPLATE)
    check_template(wb)
    fill_sheet1(wb[SHEET1], data)
    build_tracker(wb, data)
    wb.active = 0
    for s in wb.worksheets:
        s.sheet_view.tabSelected = s.title == SHEET1
    wb.properties.title = f"Purchase Quotation Comparative {data['rfq_id']} ({data['stage']})"
    wb.properties.subject = f"format v{FORMAT_VERSION}"
    wb.properties.creator = "Prakash Industries Purchase"
    if len(wb.sheetnames) != 2:
        raise DataError("- Internal check failed: the workbook must have exactly 2 sheets.")
    bad = [f"{w.title}!{c.coordinate}" for w in wb.worksheets for row in w.iter_rows() for c in row
           if isinstance(c.value, str) and c.value.strip().lower() in BAD_CELL_TEXT]
    if bad:
        raise DataError("- These cells would say None/nan instead of being blank: " + ", ".join(bad))
    wb.save(out)


# ---------------------------------------------------------------- read back
def _iso(v):
    return v.date().isoformat() if isinstance(v, dt.datetime) else v.isoformat() if isinstance(v, dt.date) else v


def read(path):
    wb = load_workbook(path)
    if wb.sheetnames != [SHEET1, SHEET2]:
        raise DataError(f"- This is not a comparison workbook: it needs the sheets '{SHEET1}' and '{SHEET2}'.")
    ws, tr = wb[SHEET1], wb[SHEET2]
    total_row = next(r for r in range(ITEM_FIRST, ws.max_row + 1)
                     if str(ws.cell(row=r, column=1).value or "").strip().lower() == "total amount")
    extra = total_row - TOTAL_ROW
    item_rows = [r for r in range(ITEM_FIRST, total_row) if ws.cell(row=r, column=2).value not in (None, "")]
    items = [{"description": ws.cell(row=r, column=2).value, "qty": ws.cell(row=r, column=3).value,
              "uom": ws.cell(row=r, column=4).value} for r in item_rows]
    comparison = []
    for i in range(MAX_VENDORS):
        nc, pc, _ = vcols(i)
        name = next((ws.cell(row=r, column=nc).value for r in item_rows if ws.cell(row=r, column=nc).value), None)
        if not name:
            continue
        comparison.append({"vendor": name, "prices": [ws.cell(row=r, column=pc).value for r in item_rows],
                           **{k: ws.cell(row=b + extra, column=nc).value for k, b in FOOTER.items()}})
    tracker = []
    for r in range(TRK_FIRST, TRK_LAST + 1):
        row = {k: _iso(tr.cell(row=r, column=COL[k]).value) for k in TRK_KEYS if k != "#"}
        tracker.append(row)
    note = tr.cell(row=TRK_LAST + 4, column=1).value
    out = {"stage": tr[f"F{TRK_INFO_ROW}"].value, "rfq_id": tr[f"C{TRK_INFO_ROW}"].value,
           "requisitioner": {"name": ws[REQ_NAME_CELL].value, "department": ws[REQ_DEPT_CELL].value},
           "items": items, "comparison": comparison, "tracker": tracker}
    if note:
        out["note"] = note
    return out



# ---------------------------------------------------------------- example
EXAMPLE_PATH = os.path.join(HERE, "..", "samples", "stage1_sample.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input")
    ap.add_argument("--output")
    ap.add_argument("--read", metavar="XLSX")
    ap.add_argument("--check", metavar="JSON")
    ap.add_argument("--example", action="store_true")
    a = ap.parse_args()
    try:
        if a.example:
            with open(EXAMPLE_PATH, encoding="utf-8") as f:
                print(f.read())
        elif a.read:
            print(json.dumps(read(a.read), indent=2, ensure_ascii=False, default=str))
        elif a.check:
            with open(a.check, encoding="utf-8") as f:
                validate(json.load(f))
            print("Data check passed.")
        elif a.input and a.output:
            with open(a.input, encoding="utf-8") as f:
                build(json.load(f), a.output)
            print(f"OK: {a.output} (format v{FORMAT_VERSION})")
        else:
            ap.error("use --input/--output, --read, --check, or --example")
    except DataError as e:
        print("The data has problems, so no file was made. Please fix these and try again:\n" + str(e),
              file=sys.stderr)
        sys.exit(2)
    except json.JSONDecodeError:
        print("The data file could not be read. It is not valid JSON.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
