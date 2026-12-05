"""Tests for TESTING/LIVE guard, Holidays sheet, make_drafts rules, match_replies for a tester's own address,
and the morning summary on a Sunday/holiday. Run: python3 tests/test_testing_mode.py"""
import csv, io, json, os, sys, tempfile, shutil, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); S = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, S)
import register as R, workdays as W, make_drafts as MD, match_replies as MR, morning_summary as MS
ok = 0
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += 0 if cond else 1
def raises(fn):
    try: fn(); return False
    except R.RegisterError: return True
cfg = R.load_mode(); E = cfg["environments"]
TR, TV, LR, LV = E["TESTING"]["register_id"], E["TESTING"]["vendor_master_id"], E["LIVE"]["register_id"], E["LIVE"]["vendor_master_id"]
# --- guard, TESTING mode (real config)
check("TESTING: TEST register allowed", R.check_target(TR) == "TESTING")
check("TESTING: LIVE register refused", raises(lambda: R.check_target(LR)))
check("TESTING: LIVE vendor master refused", raises(lambda: R.check_target(LV)))
check("unknown sheet refused", raises(lambda: R.check_target("nope")))
# --- guard, LIVE mode via temporary config
real = R.MODE_PATH; tmp = tempfile.mkdtemp()
live = dict(cfg, mode="LIVE"); p = os.path.join(tmp, "mode.json"); json.dump(live, open(p, "w")); R.MODE_PATH = p
check("LIVE: TEST register refused", raises(lambda: R.check_target(TR)))
check("LIVE: TEST vendor master refused", raises(lambda: R.check_target(TV)))
check("LIVE: LIVE register allowed for a real row", R.check_target(LR, {"Buyer (owner)": "Ravi Kumar", "Requisitioner Name": "Anil", "RFQ ID": "RFQ-TMT-KSP-20261205"}) == "LIVE")
check("LIVE: test row (requisitioner 'Test User') refused", raises(lambda: R.check_target(LR, {"Requisitioner Name": "Test User"})))
check("LIVE: test row (owner contains Test) refused", raises(lambda: R.check_target(LR, {"Buyer (owner)": "Test Buyer"})))
check("LIVE: ID with TEST refused", raises(lambda: R.check_target(LR, {"RFQ ID": "RFQ-TEST-KSP-20261205"})))
R.MODE_PATH = real
# --- workdays with Holidays tab
W.SHEET = None
w = W.use_sheet(os.path.join(S, "..", "config", "holidays.csv"))
check("holidays csv loads with no warnings", w == [])
check("2 working days from Sat 5 Dec 2026 = Tue 8 Dec", W.add_working_days("2026-12-05", 2).isoformat() == "2026-12-08")
rows = list(csv.reader(open(os.path.join(S, "..", "config", "holidays.csv"), encoding="utf-8")))
rows.append(["2026-12-08", "Local test holiday", "2026", "Test"]); path = os.path.join(tmp, "h.csv")
csv.writer(open(path, "w", newline="", encoding="utf-8")).writerows(rows)
w = W.use_sheet(path)
check("sheet differs from built-in -> warning", len(w) > 0)
check("a date added in the Holidays tab is skipped", W.add_working_days("2026-12-05", 2).isoformat() == "2026-12-09")
check("Sunday is never a working day", not W.is_working_day(dt.date(2026, 12, 6)))
W.SHEET = None; W.use_sheet(os.path.join(S, "..", "config", "holidays.csv"))
# --- make_drafts on the real E2E data
out = os.path.join(tmp, "d.json"); e = os.path.join(HERE, "fixtures", "readback")
rc = os.system(f'python3 {S}/make_drafts.py rfq --rfqs {e}/RFQs.csv --vendors "{e}/Vendor Lines.csv" --items "{e}/Item Lines.csv" --rfq RFQ-TMT-KSP-20261205 --today 2026-12-05 --sender-name "Himanshu Mishra" --holidays {S}/../config/holidays.csv --out {out} >/dev/null')
d = json.load(open(out))
check("7 drafts", len(d) == 7)
check("TESTING: all To automation@ only, no cc/bcc", all(x["to"] == "automation@prakash.com" and not x.get("cc") and not x.get("bcc") for x in d))
check("TESTING: From automation@", all(x["from"] == "automation@prakash.com" for x in d))
check("[TEST] subject + RFQ ID", all(x["subject"].startswith("[TEST] RFQ-TMT-KSP-20261205") for x in d))
check("first line names vendor and real email", all(x["body"].startswith("[TEST - intended recipient: " + x["vendor"]) and x["intended_email"] in x["body"].split("\n")[0] for x in d))
check("no source@ anywhere", all("source@" not in (x["subject"] + x["body"] + x["from"] + x["to"]).lower() for x in d))
check("body asks reply to automation@", all("replying to automation@prakash.com" in x["body"] for x in d))
check("no blank phone artefact", all("|  " not in x["body"].split("Regards,")[1] for x in d))
check("deadline +2 working days", all(x["deadline"] == "2026-12-08" for x in d))
bad = dict(d[0], to="info@kamdhenulimited.com")
check("check() refuses real vendor To in TESTING", raises(lambda: MD.check(bad, cfg)))
bad2 = dict(d[0], body=d[0]["body"] + "\nsource@prakash.com")
check("check() refuses source@ before alias_ready", raises(lambda: MD.check(bad2, cfg)))
# --- search queries
q = MR.search_queries(cfg)
check("search query has RFQ text and no to:source@ while alias_ready false", any("RFQ-" in x for x in q) and not any("source@" in x for x in q))
q2 = MR.search_queries(dict(cfg, alias_ready=True))
check("to:source@ added only when alias_ready", any("to:source@prakash.com" in x for x in q2))
# --- match_replies decisions (see decide signature)
rfqs = R.records(e + "/RFQs.csv", "RFQs"); vls = R.records(e + "/Vendor Lines.csv", "Vendor Lines"); its = R.records(e + "/Item Lines.csv", "Item Lines")
TH = {"Kamdhenu": "1a2467669fa6ad38", "Tata": "1a24676742b5bc03", "SAIL": "1a2467681676b79f", "Jindal": "1a246768f7fbf60b",
      "Kashi": "1a246769a424962b", "JSW": "1a24676a94954ec8", "Amba": "1a24676b5b947778"}
for v in vls:
    v["Mail Thread ID"] = next(t for k, t in TH.items() if v["Vendor"].startswith(k))
RID = "RFQ-TMT-KSP-20261205"; ME = "tester@gmail.com"
def mail(**k): return dict({"message_id": "m", "thread_id": "", "from": ME, "to": "automation@prakash.com", "subject": "", "body": "", "attachment_text": ""}, **k)
def dec(m): return MR.decide(m, rfqs, vls, its, cfg)
r = dec(mail(thread_id=TH["SAIL"], subject="Re: [TEST] " + RID + " | Request for Quotation | for SAIL", body="Quote attached"))
check("tester reply in SAIL's draft thread -> SAIL", r["decision"] == "matched" and r["vendor"].startswith("SAIL") and not r["needs_owner_confirmation"])
r = dec(mail(subject="Re: " + RID + " | quote", body="Vendor: Tata Steel\nRate 56000 per MT"))
check("RFQ ID + typed 'Vendor: Tata Steel' -> Tata", r["decision"] == "matched" and r["vendor"].startswith("Tata"))
r = dec(mail(subject="Re: " + RID, body="Will send by Wednesday\n\n> [TEST - intended recipient: JSW Steel (JSW Neosteel) <jswsteel.connect@jsw.in>]"))
check("RFQ ID + quoted intended-recipient line -> JSW", r["decision"] == "matched" and r["vendor"].startswith("JSW"))
r = dec(mail(subject="Re: " + RID, body="We decline to quote."))
check("RFQ ID but vendor unknown -> matched to RFQ, owner asked which vendor", r["decision"] == "matched" and r["vendor"] is None and r["needs_owner_confirmation"] and r["owner_to_ask"] == ["Himanshu Mishra"])
r = dec(mail(subject="TMT quotation", body="Hi, our rate for TMT bar 10 mm 30 MT Kashipur is 56000 per tonne. Quotation attached."))
check("tester reply with NO RFQ ID and no thread -> ask owner (Unmatched), not dropped", r["decision"] == "ask_owner" and RID in r["rfq_ids"] and r["owner_to_ask"] == ["Himanshu Mishra"])
r = dec(mail(subject="Lunch tomorrow?", body="Are you free at 1pm?"))
check("unrelated mail -> not_rfq", r["decision"] == "not_rfq")
r = dec(mail(**{"from": "sales@jindalpanther.com", "subject": "Re: " + RID, "body": "Quote attached"}))
check("real vendor address + ID -> Jindal", r["decision"] == "matched" and r["vendor"].startswith("Jindal"))
for typed, want in (("SAIL", "SAIL"), ("kamdhenu", "Kamdhenu"), ("jsw", "JSW"), ("Amba Shakti", "Amba"), ("KVS", "Kashi"), ("Jindal", "Jindal")):
    r = dec(mail(subject="Re: " + RID, body=f"Vendor: {typed}\nthanks"))
    check(f"typed 'Vendor: {typed}' -> {want}", r["vendor"] is not None and r["vendor"].startswith(want))
r = dec(mail(subject="Re: [TEST] " + RID + " | Request for Quotation: TMT | for Kashi Vishwanath Steels", body="will send by Wednesday"))
check("reply keeping the draft subject names the vendor", r["vendor"] is not None and r["vendor"].startswith("Kashi"))
# --- morning summary skips Sundays and holidays
for day, label in (("2026-12-06", "Sunday"), ("2026-12-25", "Christmas (Holidays tab)")):
    o = os.popen(f'python3 {S}/morning_summary.py --rfqs {e}/RFQs.csv --vendors "{e}/Vendor Lines.csv" --unmatched {e}/RFQs.csv --today {day} --holidays {S}/../config/holidays.csv').read()
    check(f"morning summary skips {label}", o.startswith("No morning check on") and "not a working day" in o)
# --- Apollo only in LIVE with allow_apollo
check("apollo off in TESTING", R.apollo_allowed() is False)
check("apollo off in LIVE if flag false", R.apollo_allowed(dict(cfg, mode="LIVE", allow_apollo=False)) is False)
check("apollo on only in LIVE with flag", R.apollo_allowed(dict(cfg, mode="LIVE", allow_apollo=True)) is True)
check("apollo still off in TESTING even if flag true", R.apollo_allowed(dict(cfg, mode="TESTING", allow_apollo=True)) is False)
# --- morning summary: Still in Drafts, and no follow-ups while RFQ drafts sit unsent
import csv as _csv
vl_path = os.path.join(tmp, "vl_sent.csv"); rfq_path = os.path.join(tmp, "rfqs_sent.csv"); um_path = os.path.join(tmp, "um.csv")
rows = list(_csv.reader(open(e + "/Vendor Lines.csv", encoding="utf-8")))
h = rows[0]
for r in rows[1:]:
    r[h.index("Quote Status")] = "RFQ sent"
    r[h.index("RFQ Sent On")] = "2026-12-05"
    r[h.index("Response Due")] = "2026-12-08"
    r[h.index("Follow-up Count")] = "0"
_csv.writer(open(vl_path, "w", newline="", encoding="utf-8")).writerows(rows)
rows = list(_csv.reader(open(e + "/RFQs.csv", encoding="utf-8")))
h = rows[0]; rows[1][h.index("Stage")] = "RFQ sent"
_csv.writer(open(rfq_path, "w", newline="", encoding="utf-8")).writerows(rows)
_csv.writer(open(um_path, "w", newline="", encoding="utf-8")).writerow(R.UNMATCHED_COLS)
unsent = [{"draft_id": f"d{i}", "subject": f"[TEST] {RID} | Request for Quotation: TMT bar 10 mm | Prakash Industries | for V{i}", "to": "automation@prakash.com"} for i in range(7)]
json.dump(unsent, open(os.path.join(tmp, "unsent.json"), "w"))
cmd = (f'python3 {S}/morning_summary.py --rfqs {rfq_path} --vendors "{vl_path}" --unmatched {um_path} '
       f'--today 2026-12-09 --holidays {S}/../config/holidays.csv --unsent-drafts {tmp}/unsent.json --drafts-out {tmp}/fu.json')
o = os.popen(cmd).read()
check("Still in Drafts section names the owner and 7 RFQ drafts",
      "Still in Drafts – please send" in o and "Himanshu Mishra" in o and "7 RFQ draft" in o)
check("no follow-up drafts prepared while original RFQ drafts are still unsent", json.load(open(tmp + "/fu.json")) == [])
# same register state, no unsent drafts -> follow-ups should be prepared (due 8 Dec, today 9 Dec)
o2 = os.popen(f'python3 {S}/morning_summary.py --rfqs {rfq_path} --vendors "{vl_path}" --unmatched {um_path} --today 2026-12-09 --holidays {S}/../config/holidays.csv --drafts-out {tmp}/fu2.json').read()
fu2 = json.load(open(tmp + "/fu2.json"))
check("follow-ups prepared when due and no drafts sit unsent", len(fu2) == 7 and "Still in Drafts" not in o2)
# a follow-up already in Drafts is listed, not prepared again
json.dump([{"draft_id": "f1", "subject": f"[TEST] Re: {RID} | Request for Quotation: TMT | Prakash Industries | for SAIL"}], open(tmp + "/unsent_fu.json", "w"))
o3 = os.popen(f'python3 {S}/morning_summary.py --rfqs {rfq_path} --vendors "{vl_path}" --unmatched {um_path} --today 2026-12-09 --holidays {S}/../config/holidays.csv --unsent-drafts {tmp}/unsent_fu.json --drafts-out {tmp}/fu3.json').read()
check("existing follow-up draft is listed as still in Drafts", "follow-up draft" in o3 and "Still in Drafts" in o3)
fu3 = json.load(open(tmp + "/fu3.json"))
check("no new follow-up prepared for the vendor whose follow-up is already in Drafts (the others still get theirs)",
      not any(x["vendor"].startswith("SAIL") for x in fu3) and len(fu3) == 6)
shutil.rmtree(tmp)
print("FAILURES:", ok); sys.exit(1 if ok else 0)
