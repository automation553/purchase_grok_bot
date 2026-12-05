#!/usr/bin/env python3
"""Creates assets/vendor_master_template.xlsx: the Vendor Master layout (19 columns),
navy header, Y/N and Contact Source dropdowns, frozen header row, date formats."""
import os
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "assets", "vendor_master_template.xlsx")
COLS = [("Vendor ID", 12), ("Vendor Name", 28), ("Brand", 16), ("Item Category", 18), ("Region / State", 18),
        ("Contact Person", 20), ("Designation", 18), ("Email", 30), ("Phone", 18), ("Contact Source", 15),
        ("Verified (Y/N)", 10), ("Verified On", 13), ("Last RFQ ID", 24), ("Last Quote Date", 13),
        ("Last Quoted Price (ex-GST/UOM)", 16), ("Last Payment Terms", 22), ("Last Lead Time", 15),
        ("Notes", 40), ("Updated By", 16)]
ROWS = 1000
thin = Side(style="thin", color="808080")
B = Border(left=thin, right=thin, top=thin, bottom=thin)

wb = Workbook()
ws = wb.active
ws.title = "Vendor Master"
ws.sheet_view.showGridLines = False
for i, (h, w) in enumerate(COLS, start=1):
    c = ws.cell(row=1, column=i, value=h)
    c.font = Font(name="Calibri", bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", start_color="1F4E78", end_color="1F4E78")
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c.border = B
    ws.column_dimensions[get_column_letter(i)].width = w
ws.row_dimensions[1].height = 34
for r in range(2, 202):        # light borders on the first 200 rows so it looks like a table
    for i in range(1, len(COLS) + 1):
        c = ws.cell(row=r, column=i)
        c.border = B
        c.alignment = Alignment(vertical="top", wrap_text=True)
        c.font = Font(name="Calibri", bold=(i == 2))
for col in ("L", "N"):
    for r in range(2, ROWS + 2):
        ws[f"{col}{r}"].number_format = "DD-MMM-YYYY"
for r in range(2, ROWS + 2):
    ws[f"O{r}"].number_format = "#,##0.00"
yn = DataValidation(type="list", formula1='"Y,N"', allow_blank=True, showErrorMessage=True,
                    error="Use Y only when the contact is confirmed (vendor replied from it, or the team checked it).")
src = DataValidation(type="list", formula1='"Website,Apollo,Lusha,LinkedIn,Directory,Vendor Master"',
                     allow_blank=True, showErrorMessage=True, error="Pick a source from the list.")
ws.add_data_validation(yn)
ws.add_data_validation(src)
yn.add(f"K2:K{ROWS + 1}")
src.add(f"J2:J{ROWS + 1}")
ws.freeze_panes = "C2"
ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}1"
ws.page_setup.orientation = "landscape"
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0

rd = wb.create_sheet("Read Me")
for i, line in enumerate([
    "Vendor Master - rules (Prakash Industries purchase team)",
    "1. One row per vendor + region/state. No duplicates: update the existing row instead of adding a new one.",
    "2. Verified = Y only when the contact is confirmed: the vendor replied from that address, or the purchase team marked it.",
    "   Contacts found by web search, Apollo or directories stay N until confirmed.",
    "3. Updated By: 'Grok Bot' for rows written by the assistant; a person's name when someone on the team edits a row.",
    "   Rows with a person's name are never overwritten by the assistant. It adds a note in Notes instead.",
    "4. Last Quoted Price is ex-GST, per the item's unit (UOM). Write the unit in Notes if it is not obvious.",
    "5. Vendor ID format: VM-0001, VM-0002, ... (never reused).",
], start=1):
    rd.cell(row=i, column=1, value=line).font = Font(name="Calibri", bold=(i == 1), size=14 if i == 1 else 11)
rd.column_dimensions["A"].width = 120
wb.active = 0
wb.save(OUT)
print("OK:", OUT)
