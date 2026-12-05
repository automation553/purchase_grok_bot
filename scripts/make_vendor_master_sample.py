#!/usr/bin/env python3
"""Fills a copy of the Vendor Master template with ~8 FICTIONAL sample rows -> samples/VendorMaster_sample.xlsx"""
import datetime as dt, os
from openpyxl import load_workbook
HERE = os.path.dirname(os.path.abspath(__file__))
wb = load_workbook(os.path.join(HERE, "..", "assets", "vendor_master_template.xlsx"))
ws = wb["Vendor Master"]
d = lambda s: dt.date.fromisoformat(s)
R = "RFQ-TMT-KSP-20261205"
rows = [
 # ID, name, brand, category, region, person, designation, email, phone, source, verified, verified_on, last_rfq, last_quote_date, price, pay, lead, notes, updated_by
 ["VM-0001","Sample Steel Co A","SampleBrand A","TMT bar Fe 500D","Uttarakhand",None,None,"sales@sample-steel-a.example","+91 00000 00001","Website","Y",d("2026-12-08"),R,d("2026-12-08"),53800,"30 days credit","7 days from PO","Replied from this address. Depot Rudrapur. Price is for 12 mm, per MT.","Grok Bot"],
 ["VM-0002","Sample Steel Co B","SampleBrand B","TMT bar Fe 500D","Punjab",None,None,"sales@sample-steel-b.example","+91 00000 00002","Directory","Y",d("2026-12-10"),R,d("2026-12-10"),52600,"50% advance, balance before dispatch","4 days from PO","Replied from this address after one follow-up. Price per MT, 12 mm.","Grok Bot"],
 ["VM-0003","Sample Steel Co C","SampleBrand C","TMT bar Fe 500D","Uttarakhand","Sample Person C","Sales Manager","sales@sample-steel-c.example","+91 00000 00003","Apollo","Y",d("2026-12-07"),R,d("2026-12-07"),53650,"45 days credit","3 days from PO","Plant at Kashipur. Freight included to Kashipur. Per MT, 12 mm.","Grok Bot"],
 ["VM-0004","Sample Steel Co D","SampleBrand D","TMT bar Fe 500D","Uttar Pradesh",None,None,"sales@sample-steel-d.example","+91 00000 00004","Website","Y",d("2026-12-11"),R,d("2026-12-11"),53300,"21 days credit","6 days from PO","Needed 2 follow-ups. Depot Ghaziabad.","Grok Bot"],
 ["VM-0005","Sample Steel Co E","SampleBrand E","TMT bar Fe 500D","Uttar Pradesh","Sample Person E","Area Sales Head","sales@sample-steel-e.example","+91 00000 11115","Vendor Master","Y",d("2026-12-08"),R,d("2026-12-08"),54500,"30 days credit","5 days from PO",
  "Phone corrected by Anil Sharma on 04-Dec-2026. [Grok Bot note 05-Dec-2026: Apollo shows a second address, sales.north@sample-steel-e.example. NOT applied because this row was edited by a person. Please confirm and update the row if it is right.]","Anil Sharma"],
 ["VM-0006","Sample Steel Co F","SampleBrand F","TMT bar Fe 500D","Uttarakhand",None,None,"sales@sample-steel-f.example","+91 00000 00006","Directory","Y",d("2026-12-09"),R,None,None,None,None,"Replied from this address: declined (no 12 mm stock till January). Ask again for other sizes.","Grok Bot"],
 ["VM-0007","Sample Steel Co G","SampleBrand G","TMT bar Fe 500D","West Bengal",None,None,"sales@sample-steel-g.example",None,"Website","N",None,R,None,None,None,None,"No reply after 2 follow-ups. No phone found. Contact is from the website only, not confirmed.","Grok Bot"],
 ["VM-0008","Sample Cement Ltd H","SampleBrand H","OPC 53 cement","Uttarakhand","Sample Person H","Regional Manager","enquiry@sample-cement-h.example","+91 00000 00008","LinkedIn","N",None,"RFQ-CEM-DDN-20261203",None,None,None,None,"Contact found on LinkedIn, not confirmed. RFQ sent 03-Dec-2026, no reply yet.","Grok Bot"],
]
for i, row in enumerate(rows, start=2):
    for j, v in enumerate(row, start=1):
        ws.cell(row=i, column=j, value=v)
wb.properties.title = "Vendor Master - SAMPLE (fictional vendors)"
rd = wb["Read Me"]
rd["A10"] = "SAMPLE FILE: all vendors, contacts and prices are fictional, for checking the layout only."
rd["A10"].font = rd["A10"].font.copy(bold=True, color="C00000")
out = os.path.join(HERE, "..", "samples", "VendorMaster_sample.xlsx")
wb.save(out)
print("OK:", out)
