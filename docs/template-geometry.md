# Company template geometry (measured with openpyxl, 5 Dec 2026)

File: `assets/company_template.xlsx` (copy of the user's attachment, unchanged). One sheet: "Purchase Comparison".

| Row / cells | Content | Style |
|---|---|---|
| 1, A1:S1 merged | "Purchase Quotation Comparative" | bold 16, centred, height 26 |
| 3: A3 / B3 | "Requisitioner Name" / value cell (blank) | plain, no border |
| 4: A4 / B4 | "Requisitioner Department" / value cell (blank) | plain, no border |
| 6 | A6:D6 "Requisition Details"; E6:G6 "Vendor Name-1", H6:J6 -2, K6:M6 -3, N6:P6 -4, Q6:S6 -5 (all merged) | navy 1F4E78, white bold, height 24 |
| 7 | Line number, Item description, Req. Qty, UOM, then Vendor Name / Price / Amount x5 | light blue D9EAF7, bold, height 34 |
| 8, 9 | item rows, A8 "I1", A9 "I2" | thin borders 808080, wrap, v-centre; heights 48 and 58 |
| 10, A10:D10 merged | "Total Amount" | grey D9D9D9 bold (A10:D10 and E10:S10) |
| 11 | blank spacer row | thin borders A..S |
| 12-15, A:D merged each | Vendor Location, Freight & Insurance, Payment Terms, Lead Time | label bold; E..S thin borders, wrap |
| 16 | blank spacer row | thin borders A..S |
| 17, A17:D17 merged | "Approve / Reject" | plain |
| 19, A19:S19 merged | empty | italic font (note row) |

- Vendor blocks: vendor n (1..5) uses columns E+3(n-1) .. G+3(n-1): Vendor Name, Price, Amount.
- Column widths: A 26.09, B 30, C 10, D 8, E/H/K/N/Q 16, F-G/I-J/L-M/O-P/R-S 12.
- Freeze pane E8. Gridlines hidden.
- Print: landscape, paper A3 (code 8), fit to page (1 x 1), margins L/R 0.75, T/B 1.0, header/footer 0.5.
  Print area A1:S17. AutoFilter range A7:S9 (hidden filter, no criteria).
- No data validations, no conditional formatting, no sheet protection. All number formats "General".

The builder checks the key labels above before every build and refuses to run if the template has changed.
When item rows are inserted (more than 2 items), rows 10+ move down; merges, heights, print area and
filter range move with them; new rows copy row 9's style and height.
