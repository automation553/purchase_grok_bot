#!/usr/bin/env python3
"""Compare a built workbook's Sheet 1 with the company template.
Every cell's style must match (after allowing for inserted item rows); every template value
must be unchanged except the data cells the builder is allowed to fill."""
import sys
from openpyxl import load_workbook
sys.path.insert(0, __import__("os").path.dirname(__file__))
import build_sheet as B

def style_sig(c):
    return (c.font.b, c.font.i, c.font.sz, c.font.name, str(c.font.color.rgb if c.font.color else None),
            c.fill.fill_type, str(c.fill.fgColor.rgb), c.border.left.style, c.border.right.style,
            c.border.top.style, c.border.bottom.style, str(c.border.left.color.rgb if c.border.left.color else None),
            c.alignment.horizontal, c.alignment.vertical, c.alignment.wrap_text, c.number_format)

def main(path):
    t = load_workbook(B.TEMPLATE)[B.SHEET1]
    wb = load_workbook(path)
    o = wb[B.SHEET1]
    probs = []
    if wb.sheetnames != [B.SHEET1, B.SHEET2]:
        probs.append(f"sheets {wb.sheetnames}")
    total = next(r for r in range(8, o.max_row + 1) if o.cell(row=r, column=1).value == "Total Amount")
    k = total - B.TOTAL_ROW
    fillable = {B.REQ_NAME_CELL, B.REQ_DEPT_CELL}
    def omap(r):  # template row -> output row
        return r if r < B.TOTAL_ROW else r + k
    for r in range(1, t.max_row + 1):
        for c in range(1, B.LAST_COL + 1):
            tc, oc = t.cell(row=r, column=c), o.cell(row=omap(r), column=c)
            if style_sig(tc) != style_sig(oc):
                probs.append(f"style differs at template {tc.coordinate} -> {oc.coordinate}")
            if tc.value is not None and tc.value != oc.value:
                probs.append(f"template text changed at {tc.coordinate}: {tc.value!r} -> {oc.value!r}")
        if t.row_dimensions[r].height != o.row_dimensions[omap(r)].height:
            probs.append(f"row height differs row {r}")
    # inserted item rows must copy the style and height of the last template item row (row 9)
    for r in range(B.TOTAL_ROW, B.TOTAL_ROW + k):
        for c in range(1, B.LAST_COL + 1):
            if style_sig(t.cell(row=9, column=c)) != style_sig(o.cell(row=r, column=c)):
                probs.append(f"inserted row {r} style differs from template item row at column {c}")
        if t.row_dimensions[9].height != o.row_dimensions[r].height:
            probs.append(f"inserted row {r} height differs")
    # the Approve / Reject row must be inside the print area
    pa = str(o.print_area)
    import re as _re
    last = int(_re.search(r"\$(\d+)$", pa).group(1))
    ar = next(r for r in range(total, o.max_row + 1) if o.cell(row=r, column=1).value == "Approve / Reject")
    if ar > last:
        probs.append(f"Approve / Reject (row {ar}) is outside the print area {pa}")
    # data cells outside allowed area must be empty
    allowed_rows = set(range(B.ITEM_FIRST, total + 1)) | {omap(x) for x in B.FOOTER.values()}
    for row in o.iter_rows(min_row=1, max_row=o.max_row, max_col=B.LAST_COL):
        for oc in row:
            r = oc.row
            tr = r if r < B.TOTAL_ROW else (r - k if r >= total else None)
            tv = t.cell(row=tr, column=oc.column).value if tr else None
            if oc.value is not None and tv is None and oc.coordinate not in fillable and r not in allowed_rows:
                probs.append(f"unexpected value at {oc.coordinate}: {oc.value!r}")
    tm = sorted((m.min_row if m.min_row < B.TOTAL_ROW else m.min_row + k, m.min_col, m.max_row if m.min_row < B.TOTAL_ROW else m.max_row + k, m.max_col) for m in t.merged_cells.ranges)
    om = sorted((m.min_row, m.min_col, m.max_row, m.max_col) for m in o.merged_cells.ranges)
    if tm != om: probs.append(f"merges differ: {set(tm) ^ set(om)}")
    for name, a, b in [("freeze", t.freeze_panes, o.freeze_panes), ("orientation", t.page_setup.orientation, o.page_setup.orientation),
                       ("paper", t.page_setup.paperSize, o.page_setup.paperSize),
                       ("fitToPage", t.sheet_properties.pageSetUpPr.fitToPage, o.sheet_properties.pageSetUpPr.fitToPage),
                       ("gridlines", t.sheet_view.showGridLines, o.sheet_view.showGridLines),
                       ("margins", vars(t.page_margins), vars(o.page_margins)),
                       ("colwidths", {x: v.width for x, v in t.column_dimensions.items()}, {x: v.width for x, v in o.column_dimensions.items()})]:
        if a != b: probs.append(f"{name}: {a} -> {b}")
    print(f"{path}: inserted rows={k}, print area={o.print_area}, filter={o.auto_filter.ref}")
    print("  PASS: identical to template outside the data cells" if not probs else "  FAIL:\n   " + "\n   ".join(probs))
    return not probs

if __name__ == "__main__":
    ok = all(main(p) for p in sys.argv[1:])
    sys.exit(0 if ok else 1)
