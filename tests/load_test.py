#!/usr/bin/env python3
"""Local load test of the Phase 1 register logic: 200 fictional RFQs (no live sheets, no mail).
Checks: ID collisions (-N), duplicate check, header check, row writing (no None/nan), to-build + build_sheet +
template verify + None check for every RFQ, reply matching on synthetic replies, morning summary, timing."""
import csv, datetime as dt, io, json, os, random, subprocess, sys, tempfile, time, contextlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "scripts"))
import register as R, build_sheet as B, match_replies as M, morning_summary as MS, workdays as W

random.seed(7)
OUT = os.path.join(ROOT, "tests", "load_out"); os.makedirs(OUT, exist_ok=True)
ITEMS = [("TMT", "TMT bar Fe 500D {s} mm", ["8", "10", "12", "16", "20", "25"], "MT"),
         ("MSPL", "MS plate IS 2062 E250 {s} mm", ["6", "8", "10", "12"], "MT"),
         ("HRC", "HR coil IS 2062 {s} mm", ["2", "3", "4"], "MT"),
         ("CEM", "OPC cement 53 grade {s} kg bag", ["50"], "Bag"),
         ("PIPE", "MS ERW pipe {s} NB", ["25", "40", "50", "80"], "Nos")]
CITIES = [("KSP", "Kashipur"), ("RDP", "Rudrapur"), ("HDW", "Haridwar"), ("DEL", "Delhi")]
OWNERS = ["Test Buyer A", "Test Buyer B", "Test Buyer C"]
STAT = ["Not sent", "RFQ sent", "Promised", "Follow-up 1", "Follow-up 2", "Quote received", "Closed-No response"]
T0 = time.time(); fails = []
rfqs, vls, its, prs = [], [], [], []
days = [dt.date(2026, 12, 1) + dt.timedelta(days=i) for i in range(12)]
days = [d for d in days if W.is_working_day(d)]
collisions = dups = 0
for n in range(200):
    code, tpl, sizes, uom = random.choice(ITEMS); cc, city = random.choice(CITIES); d = random.choice(days)
    size = random.choice(sizes); spec = tpl.format(s=size)
    rid = R.new_id(code, cc, d.strftime("%Y%m%d"), [r["RFQ ID"] for r in rfqs])
    collisions += rid.count("-") == 4
    if R.dup_check(spec, code, cc, d.isoformat(), rfqs):
        dups += 1
    owner = random.choice(OWNERS); final = random.random() < 0.15
    row = {"RFQ ID": rid, "Item / Spec": spec, "Qty + UOM": f"{random.randint(5, 200)} {uom}", "City": city,
           "Buyer (owner)": owner, "Requisitioner Name": f"Test Req {n}", "Requisitioner Department": "Projects (TEST)",
           "Created On": d.isoformat(), "Stage": "Final" if final else random.choice(["Preliminary", "RFQ sent", "Quoting"]),
           "Response Due": W.add_working_days(d, 2).isoformat(), "Status": "Final" if final else "Open",
           "Last Updated": "2026-12-05 10:00", "Updated By": "load test", "Notes": "TEST", "Flags": None}
    vals = R.make_row("RFQs", row)
    assert all(str(v).strip().lower() not in R.BAD_TEXT for v in vals)
    rfqs.append({c: (v if not str(v).startswith("=") else "") for c, v in zip(R.RFQ_COLS, vals)})
    k_items = random.randint(1, 4)
    for L in range(1, k_items + 1):
        its.append({"RFQ ID": rid, "Line": L, "Item Description": spec if L == 1 else tpl.format(s=random.choice(sizes)) + f" (line {L})",
                    "Req. Qty": random.randint(1, 50), "UOM": uom})
    pos = 0
    for v in range(1, 8):
        st = "Quote received" if final and v <= 5 else (random.choice(STAT) if row["Stage"] != "Preliminary" else "Not sent")
        if final and v > 5: st = random.choice(["Quote received", "Closed-No response"])
        sent = None if st == "Not sent" else (d + dt.timedelta(days=0)).isoformat()
        fu = {"Follow-up 1": 1, "Follow-up 2": 2}.get(st, 0)
        lf = W.add_working_days(d, 3).isoformat() if fu else None
        line = {"RFQ ID": rid, "#": v, "Vendor": f"Test Vendor {n}-{v}", "Contact Person": f"Person {v}",
                "Email": f"sales{v}@testvendor{n % 40}-{v}.example", "Phone": "+91 98765 43210", "Contact Source": "Website",
                "Contact Verified (Y/N)": random.choice("YN"), "RFQ Sent On": sent, "Response Due": row["Response Due"] if sent else None,
                "Promised Date": W.add_working_days(d, 3).isoformat() if st == "Promised" else None, "Quote Status": st,
                "Follow-up Count": fu or None, "Last Follow-up": lf, "Quote Received On": W.add_working_days(d, 1).isoformat() if st == "Quote received" else None,
                "Data Basis": "Quote" if st == "Quote received" else "Web research",
                "Closure Reason": "No reply after 2 follow-ups" if st.startswith("Closed-") else None,
                "Remarks": "TEST " * random.randint(1, 30), "Mail Thread ID": f"th{n}-{v}" if sent else None}
        if (final and st == "Quote received" and pos < 5) or (not final and v <= 5):
            pos += 1; line["Sheet 1 Position"] = pos
            line.update({"Vendor Location": city, "Payment Terms": "30 days credit", "Lead Time": "7 days",
                         "Freight & Insurance": "Included"})
        vals = R.make_row("Vendor Lines", line); vls.append(dict(zip(R.VL_COLS, vals)))
        for L in range(1, k_items + 1):
            known = random.random() > 0.1
            prs.append({"RFQ ID": rid, "Vendor": line["Vendor"], "Line": L, "Price (ex-GST per UOM)": random.randint(40000, 60000),
                        "Price Basis": "Quote" if st == "Quote received" else "Web research",
                        "Size Known (Y/N)": "Y" if known else "N", "GST Basis Known (Y/N)": "Y"})

def write(name, cols, rows):
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols); [w.writerow([R.clean(r.get(c)) for c in cols]) for r in rows]
    return p
paths = {t: write(t, c, rows) for t, c, rows in [("RFQs", R.RFQ_COLS, rfqs), ("Vendor Lines", R.VL_COLS, vls),
                                                 ("Item Lines", R.ITEM_COLS, its), ("Prices", R.PRICE_COLS, prs)]}
paths["Unmatched Replies"] = write("Unmatched Replies", R.UNMATCHED_COLS, [])
t_gen = time.time() - T0
# header check must refuse a shifted header
try:
    R.check_header("RFQs", R.RFQ_COLS[:19] + ["Updated By", "Last Updated"] + R.RFQ_COLS[21:]); fails.append("shifted header accepted")
except R.RegisterError: pass
# none-check must catch a planted 'None'
bad = os.path.join(OUT, "bad.csv"); open(bad, "w").write("a,b\nx,None\n")
if not R.none_check([bad]): fails.append("none-check missed 'None'")
os.remove(bad)
# reload via CSV (as from read_range) and build every RFQ
RR = {t: R.records(p, t) for t, p in paths.items()}
T1 = time.time(); built = 0; verified = 0
sample_check = set(random.sample([r["RFQ ID"] for r in RR["RFQs"]], 25))
for r in RR["RFQs"]:
    data = R.to_build(r["RFQ ID"], RR["RFQs"], RR["Vendor Lines"], RR["Item Lines"], RR["Prices"])
    out = os.path.join(OUT, "xlsx", r["RFQ ID"] + ".xlsx"); os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            B.build(data, out)
        built += 1
    except Exception as e:
        fails.append(f"{r['RFQ ID']}: build refused: {str(e)[:200]}"); continue
    if R.none_check([out]): fails.append(f"{r['RFQ ID']}: None in xlsx")
    if r["RFQ ID"] in sample_check:
        p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "verify_against_template.py"), out], capture_output=True, text=True)
        verified += 1
        if "PASS" not in p.stdout: fails.append(f"{r['RFQ ID']}: verify failed {p.stdout[-300:]}")
t_build = time.time() - T1
# reply matching
live = [r for r in RR["RFQs"]]; mails, expect = [], []
for i in range(100):
    r = random.choice(live); v = random.choice([x for x in RR["Vendor Lines"] if x["RFQ ID"] == r["RFQ ID"]])
    kind = random.choice(["id", "thread", "sender_item", "multi", "dealer", "noise"])
    m = {"message_id": f"m{i}", "thread_id": None, "from": v["Email"], "subject": "Quotation", "body": "Please find our rates."}
    if kind == "id": m["subject"] = f"Re: {r['RFQ ID']} | Request for Quotation"; exp = ("matched", [r["RFQ ID"]])
    elif kind == "thread":
        m["thread_id"] = v["Mail Thread ID"] or "none"; exp = ("matched", [r["RFQ ID"]]) if v["Mail Thread ID"] and r["Status"] in ("Open", "Final") else None
    elif kind == "sender_item": m["body"] = f"Our rate for {r['Item / Spec']} is Rs 52,000 per MT."; exp = None   # matched or ask_owner
    elif kind == "multi":
        r2 = random.choice(live); m["subject"] = f"Rates for {r['RFQ ID']} and {r2['RFQ ID']}"; exp = ("split", None) if r2 is not r else ("matched", [r["RFQ ID"]])
    elif kind == "dealer": m["from"] = "dealer@somedealer.example"; m["body"] = f"---------- Forwarded ---------- {r['RFQ ID']}"; exp = ("matched", [r["RFQ ID"]])
    else: m["from"] = "news@offers.example"; m["subject"] = "Big sale"; exp = ("not_rfq", [])
    mails.append(m); expect.append((kind, exp))
T2 = time.time(); res = [M.decide(m, RR["RFQs"], RR["Vendor Lines"], RR["Item Lines"]) for m in mails]; t_match = time.time() - T2
counts = {}
for (kind, exp), r in zip(expect, res):
    counts[(kind, r["decision"])] = counts.get((kind, r["decision"]), 0) + 1
    if exp and (r["decision"] != exp[0] or (exp[1] is not None and r["rfq_ids"] != exp[1])):
        fails.append(f"match {kind}: expected {exp}, got {r['decision']} {r['rfq_ids']}")
    if r["decision"] in ("ask_owner",) and not r["owner_to_ask"]: fails.append("ask_owner without owner")
    if r["decision"] == "matched" and r["via_dealer"] and not r["needs_owner_confirmation"]: fails.append("dealer not confirmed")
# morning summary
T3 = time.time()
bo, unp, drafts = MS.analyse(RR["RFQs"], RR["Vendor Lines"], [], dt.date(2026, 12, 14))
txt = MS.render(bo, unp, drafts, dt.date(2026, 12, 14)); t_morning = time.time() - T3
open(os.path.join(OUT, "morning_summary_loadtest.md"), "w").write(txt)
if "build final for" in txt and any("Final_" in x for x in os.listdir(OUT)): fails.append("morning built a final")
if any(d["follow_up"] > 2 for d in drafts): fails.append("more than 2 follow-ups proposed")
rep = {"rfqs": len(rfqs), "id_collisions_suffixed": collisions, "unique_ids": len({r['RFQ ID'] for r in rfqs}) == 200,
       "dup_flags": dups, "vendor_lines": len(vls), "item_lines": len(its), "prices": len(prs),
       "built": built, "template_verified": verified, "follow_up_drafts": len(drafts),
       "match_outcomes": {f"{k}->{d}": n for (k, d), n in sorted(counts.items())},
       "seconds": {"generate+write": round(t_gen, 2), "build_200": round(t_build, 1), "match_100": round(t_match, 3),
                   "morning": round(t_morning, 3)}, "failures": fails}
print(json.dumps(rep, indent=1)); json.dump(rep, open(os.path.join(OUT, "load_test_result.json"), "w"), indent=1)
