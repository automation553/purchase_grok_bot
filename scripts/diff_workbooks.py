#!/usr/bin/env python3
"""Independent before/after comparison of two workbooks: every cell value, every cell style,
merges, validations, conditional formats, freeze, print setup, widths/heights.
Usage: diff_workbooks.py before.xlsx after.xlsx [--keep CELL ...]   (--keep: 'Sheet!A1' cells that must be unchanged)"""
import sys
from openpyxl import load_workbook

def sig(c):
    return (c.font.b, c.font.i, c.font.sz, c.font.name, str(c.font.color.rgb if c.font.color else None), c.fill.fill_type,
            str(c.fill.fgColor.rgb), c.border.left.style, c.border.right.style, c.border.top.style, c.border.bottom.style,
            c.alignment.horizontal, c.alignment.vertical, c.alignment.wrap_text, c.number_format)

def props(ws):
    return {"merges": sorted(str(m) for m in ws.merged_cells.ranges), "freeze": ws.freeze_panes,
            "print_area": str(ws.print_area), "orient": ws.page_setup.orientation, "paper": ws.page_setup.paperSize,
            "fit": ws.sheet_properties.pageSetUpPr.fitToPage if ws.sheet_properties.pageSetUpPr else None,
            "widths": {k: v.width for k, v in ws.column_dimensions.items()},
            "heights": {k: v.height for k, v in ws.row_dimensions.items() if v.height},
            "dv": sorted((str(d.sqref), d.formula1) for d in ws.data_validations.dataValidation),
            "cf": sorted((str(r.sqref), tuple(x.formula[0] for x in r.rules)) for r in ws.conditional_formatting),
            "filter": ws.auto_filter.ref}

def main(a, b, keep):
    A, B = load_workbook(a), load_workbook(b)
    assert A.sheetnames == B.sheetnames, (A.sheetnames, B.sheetnames)
    changed, style_diffs, prop_diffs = [], [], []
    for n in A.sheetnames:
        x, y = A[n], B[n]
        for r in range(1, max(x.max_row, y.max_row) + 1):
            for c in range(1, max(x.max_column, y.max_column) + 1):
                p, q = x.cell(row=r, column=c), y.cell(row=r, column=c)
                if p.value != q.value:
                    changed.append((n, p.coordinate, p.value, q.value))
                if sig(p) != sig(q):
                    style_diffs.append((n, p.coordinate))
        pa, pb = props(x), props(y)
        prop_diffs += [(n, k) for k in pa if pa[k] != pb[k]]
    print(f"Cells with a different value: {len(changed)}")
    print(f"Cells with a different style: {len(style_diffs)} {style_diffs[:5]}")
    print(f"Sheet settings that differ (merges, freeze, print, widths, heights, dropdowns, colour rules, filter): {prop_diffs or 'none'}")
    for k in keep:
        sh, cell = k.split("!")
        ok = A[sh][cell].value == B[sh][cell].value
        print(f"Kept cell {k}: {'UNCHANGED' if ok else 'CHANGED!'} -> {B[sh][cell].value!r}")
    return changed, style_diffs, prop_diffs

if __name__ == "__main__":
    args = sys.argv[1:]
    keep = args[args.index("--keep") + 1:] if "--keep" in args else []
    files = args[:args.index("--keep")] if "--keep" in args else args
    main(files[0], files[1], keep)
