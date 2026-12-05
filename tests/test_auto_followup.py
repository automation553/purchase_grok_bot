"""Unit tests for the automatic follow-up rule (5 Dec 2026). Nothing is sent: these are pure functions on
synthetic data. Run: python3 tests/test_auto_followup.py"""
import copy, csv, datetime as dt, json, os, sys, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); S = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, S)
import register as R, workdays as W, auto_followup as AF, morning_summary as MS
fails = 0
def check(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name); fails += 0 if cond else 1
def raises(fn, exc=(AF.FollowupError, R.RegisterError)):
    try: fn(); return False
    except exc: return True

W.SHEET = None; W.use_sheet(os.path.join(S, "..", "config", "holidays.csv"))
CFG = R.load_mode(); assert CFG["mode"] == "TESTING"
LIVE = dict(CFG, mode="LIVE")
RID = "RFQ-TMT-KSP-20261205"
RFQ = {c: "" for c in R.RFQ_COLS}
RFQ.update({"RFQ ID": RID, "Item / Spec": "TMT bar 10 mm, Fe 500D, IS 1786", "Qty + UOM": "30 MT", "City": "Kashipur",
            "Buyer (owner)": "Himanshu Mishra", "Requisitioner Name": "Test User", "Requisitioner Department": "Purchase",
            "Stage": "RFQ sent", "Status": "Open"})
V = {c: "" for c in R.VL_COLS}
V.update({"RFQ ID": RID, "#": "4", "Vendor": "Jindal Steel (Jindal Panther)", "Email": "sales@jindalpanther.com",
          "Contact Verified (Y/N)": "N", "RFQ Sent On": "2026-12-05", "Response Due": "2026-12-08",
          "Quote Status": "RFQ sent", "Follow-up Count": "0", "Mail Thread ID": "T4"})
ORIG_T = {"message_id": "M4", "thread_id": "T4", "to": "automation@prakash.com", "date": "2026-12-05T10:00:00Z",
          "subject": f"[TEST] {RID} | Request for Quotation: TMT bar 10 mm, Fe 500D, IS 1786 | Prakash Industries | for Jindal Steel",
          "body": "[TEST - intended recipient: Jindal Steel (Jindal Panther) <sales@jindalpanther.com>]\n\nDear Sales Team,"}
ORIG_L = dict(ORIG_T, to="sales@jindalpanther.com", subject=f"{RID} | Request for Quotation: TMT bar 10 mm | Prakash Industries",
              body="Dear Sales Team,\n\nPrakash Industries invites your quotation")
ON = [{"Setting": "Auto follow-up", "Value": "ON", "RFQ ID": "", "Vendor": "", "Set By": "", "Set On": "", "Note": ""}]
OFF = [dict(ON[0], Value="OFF")]
WED = "2026-12-09 "        # Wednesday, a working day; Response Due 8 Dec has passed

def run(now=WED + "10:30", rfq=None, v=None, sent="default", inbox=(), unmatched=(), drafts=(), control=ON, cfg=CFG, purpose="send"):
    sent = [ORIG_T if cfg["mode"] == "TESTING" else ORIG_L] if sent == "default" else sent
    return AF.decide(rfq or RFQ, v or V, AF.now_ist(now), sent, list(inbox) if inbox is not None else None,
                     list(unmatched), list(drafts), control, cfg, purpose, [v or V])
def fu_sent(n, date, cfg=CFG):
    o = ORIG_T if cfg["mode"] == "TESTING" else ORIG_L
    body = ("[TEST - intended recipient: Jindal Steel (Jindal Panther) <sales@jindalpanther.com>]\n\n" if cfg["mode"] == "TESTING" else "") + \
        f"Dear Sales Team,\n\nThis is a reminder about our RFQ {RID} for 30 MT ..."
    return {"message_id": f"F{n}", "thread_id": "T4", "to": o["to"], "date": date, "subject": "Re: " + o["subject"], "body": body}

# ---- happy path
r = run(); check("all conditions true -> SEND follow-up 1", r["action"] == "SEND" and r["follow_up"] == 1 and r["reasons"] == [])
check("SEND goes to the test recipient in TESTING, as a reply to the original Sent message",
      r["to"] == "automation@prakash.com" and r["reply_to_message_id"] == "M4" and r["thread_id"] == "T4")
# ---- condition 3: time window and working day
for t, want in (("09:59", "DRAFT"), ("10:00", "SEND"), ("17:00", "SEND"), ("17:01", "DRAFT")):
    r = run(now=WED + t); check(f"{t} IST -> {want}", r["action"] == want and (want == "SEND" or any("sending hours" in x for x in r["reasons"])))
r = run(now="2026-12-25 11:00"); check("holiday (Christmas, Holidays tab) -> DRAFT", r["action"] == "DRAFT" and any("holiday" in x for x in r["reasons"]))
r = run(now="2026-12-13 11:00"); check("Sunday -> DRAFT", r["action"] == "DRAFT" and any("Sunday" in x for x in r["reasons"]))
r = run(now="2026-12-08 11:00"); check("due date is today (not passed) -> nothing", r["action"] == "NONE")
r = run(now="2026-12-09 09:00", purpose="morning"); check("9 AM morning check: eligible -> LATER (sent at 10:30), window ignored", r["action"] == "LATER")
# ---- condition 1: Sent vs Drafts
r = run(sent=[], drafts=[{"subject": ORIG_T["subject"], "to": "automation@prakash.com"}])
check("RFQ still in Drafts (register says RFQ sent) -> HOLD, no follow-up", r["action"] == "HOLD" and any("still in Drafts" in x for x in r["reasons"]))
r = run(sent=[], v=dict(V, **{"Quote Status": "Not sent", "RFQ Sent On": ""}), drafts=[{"subject": ORIG_T["subject"]}])
check("Not sent + RFQ draft in Drafts -> nothing (listed as Still in Drafts)", r["action"] == "NONE" and "Drafts" in r["reasons"][0])
r = run(sent=[]); check("original not in Sent and not in Drafts -> DRAFT", r["action"] == "DRAFT" and any("not found in Sent" in x for x in r["reasons"]))
r = run(sent=None); check("Sent not checked -> DRAFT", r["action"] == "DRAFT" and any("not checked" in x for x in r["reasons"]))
r = run(v=dict(V, **{"Quote Status": "Not sent", "RFQ Sent On": ""}))
check("register still Not sent but RFQ seen in Sent -> treated as sent (SEND)", r["action"] == "SEND")
# ---- condition 2: replies of any kind
tester = {"message_id": "X1", "from": "Himanshu <tester.two@gmail.com>", "to": "automation@prakash.com", "date": "2026-12-07T06:00:00Z"}
r = run(inbox=[dict(tester, thread_id="T4", subject="Re: whatever", body="ok")])
check("TESTING: unclear tester reply ('ok') in the vendor's RFQ thread -> DRAFT (fail-safe)", r["action"] == "DRAFT" and any("RFQ thread" in x for x in r["reasons"]))
r = run(inbox=[dict(tester, thread_id="Z", subject=f"Re: [TEST] {RID} | Request for Quotation | for Jindal Steel", body="Our rate is Rs 54,000 per MT ex-GST")])
check("TESTING: quote reply with the RFQ ID + vendor tag -> DRAFT", r["action"] == "DRAFT" and any("quote reply" in x for x in r["reasons"]))
r = run(inbox=[dict(tester, thread_id="Z", subject=f"Re: {RID}", body="Vendor: SAIL\nquote attached")])
check("TESTING: reply tagged for another vendor does not block this one", r["action"] == "SEND")
r = run(inbox=[dict(tester, **{"from": "automation@prakash.com", "thread_id": "T4", "subject": ORIG_T["subject"]})])
check("our own RFQ copy in the inbox thread is not a reply", r["action"] == "SEND")
r = run(inbox=[dict(tester, thread_id="T4", date="2026-12-04T06:00:00Z", subject="old", body="")])
check("a message older than the RFQ is not a reply", r["action"] == "SEND")
um = {c: "" for c in R.UNMATCHED_COLS}
r = run(unmatched=[dict(um, Received="2026-12-07 12:00", From="tester@gmail.com", Subject="TMT rate", **{"Candidate RFQs": RID, "Status": "Waiting for owner"})])
check("TESTING: unplaced reply waiting for owner naming the RFQ -> DRAFT", r["action"] == "DRAFT" and any("unplaced" in x for x in r["reasons"]))
r = run(cfg=LIVE, unmatched=[dict(um, Received="2026-12-07 12:00", From="Sales <sales2@jindalpanther.com>", Subject="rates", Status="Not an RFQ reply")])
check("LIVE: unmatched reply from the vendor's DOMAIN (any status) -> DRAFT", r["action"] == "DRAFT" and any("domain" in x for x in r["reasons"]))
r = run(cfg=LIVE, inbox=[{"message_id": "Y", "thread_id": "Q", "from": "x@jindalpanther.com", "subject": "Hello", "date": "2026-12-07T06:00:00Z"}])
check("LIVE: inbox mail from the vendor's domain -> DRAFT", r["action"] == "DRAFT")
r = run(cfg=LIVE, inbox=[{"message_id": "Y", "thread_id": "Q", "from": "someone@othersteel.com", "subject": "Hello", "date": "2026-12-07T06:00:00Z"}])
check("LIVE: unrelated sender -> SEND (to the vendor address)", r["action"] == "SEND" and r["to"] == "sales@jindalpanther.com")
vg = dict(V, Email="jindaldealer@gmail.com")
og = dict(ORIG_L, to="jindaldealer@gmail.com")
r = run(cfg=LIVE, v=vg, sent=[og], inbox=[{"message_id": "Y", "thread_id": "Q", "from": "other@gmail.com", "subject": "x", "date": "2026-12-07T06:00:00Z"}])
check("LIVE: gmail.com vendor -> only the exact address counts, not the whole domain", r["action"] == "SEND")
# ---- promises (t14u): a pure promise does not block; when the promised date has passed with no quote -> SEND
VP = dict(V, **{"Quote Status": "Promised", "Promised Date": "2026-12-08", "Last Updated": "2026-12-05 20:05"})
PROMISE_MAIL = dict(tester, thread_id="T4", date="2026-12-05T14:20:00Z", subject="Re: " + ORIG_T["subject"], body="we will send quotes by monday\n\n> Please include the following in your quotation: 1. Unit price?")
r = run(v=VP, inbox=[PROMISE_MAIL])
check("promise date passed, no quote -> SEND follow-up 1 (counts toward the max of 2)", r["action"] == "SEND" and r["follow_up"] == 1 and r["due"] == "2026-12-08")
r = run(v=dict(VP, **{"Promised Date": "2026-12-09"}), inbox=[PROMISE_MAIL])
check("promise date not yet passed (today) -> NONE (not due)", r["action"] == "NONE" and "not due" in r["reasons"][0])
r = run(v=dict(VP, **{"Promised Date": "2026-12-11"}), inbox=[PROMISE_MAIL])
check("promise date in the future -> NONE", r["action"] == "NONE")
r = run(v=VP, inbox=[PROMISE_MAIL], now="2026-12-09 09:00", purpose="morning"); check("promise passed: morning check -> LATER (sent at 10:30)", r["action"] == "LATER")
r = run(v=VP, inbox=[PROMISE_MAIL], now=WED + "09:59"); check("promise passed but 09:59 -> DRAFT with the hours reason", r["action"] == "DRAFT")
r = run(v=VP, inbox=[PROMISE_MAIL], now=WED + "17:00"); check("promise passed, 17:00 inclusive -> SEND", r["action"] == "SEND")
r = run(v=VP, inbox=[PROMISE_MAIL], now="2026-12-13 11:00"); check("promise passed, Sunday -> DRAFT", r["action"] == "DRAFT")
r = run(v=VP, inbox=[PROMISE_MAIL, dict(PROMISE_MAIL, message_id="X2", body="Quote attached, please find our offer. Rate Rs 54200 per MT", date="2026-12-08T05:00:00Z")])
check("a quote reply after the promise blocks the automatic send -> DRAFT", r["action"] == "DRAFT" and any("quote reply" in x for x in r["reasons"]))
r = run(v=VP, inbox=[PROMISE_MAIL, dict(PROMISE_MAIL, message_id="X3", body="Which grade do you need, Fe 500 or Fe 500D?", date="2026-12-08T05:00:00Z")])
check("a question reply after the promise blocks -> DRAFT", r["action"] == "DRAFT" and any("question reply" in x for x in r["reasons"]))
r = run(v=VP, inbox=[PROMISE_MAIL, dict(PROMISE_MAIL, message_id="X4", body="Sorry, we are unable to supply this item.", date="2026-12-08T05:00:00Z")])
check("a decline reply after the promise blocks -> DRAFT", r["action"] == "DRAFT" and any("decline reply" in x for x in r["reasons"]))
r = run(v=VP, inbox=[PROMISE_MAIL, dict(PROMISE_MAIL, message_id="X5", body="", attachments=["quote.pdf"], date="2026-12-08T05:00:00Z")])
check("an attachment with no text counts as a quote -> DRAFT", r["action"] == "DRAFT")
# second promise: the register's Promised Date is moved to the new date, so the old date no longer makes it due
P2 = dict(PROMISE_MAIL, message_id="X6", body="Sorry for the delay, we will revert by Friday 11 Dec.", date="2026-12-08T09:00:00Z")
VP2 = dict(VP, **{"Promised Date": "2026-12-11", "Last Updated": "2026-12-08 15:00"})
r = run(v=VP2, inbox=[PROMISE_MAIL, P2]); check("second promise recorded (Promised Date 11 Dec) -> NONE on 9 Dec: due date reset", r["action"] == "NONE")
r = run(v=VP2, inbox=[PROMISE_MAIL, P2], now="2026-12-12 10:30"); check("...and SEND once the NEW promised date has passed (12 Dec)", r["action"] == "SEND" and r["due"] == "2026-12-11")
r = run(v=VP, inbox=[PROMISE_MAIL, P2]); check("second promise NOT yet recorded in the register -> HOLD (match replies first), never SEND on the old date", r["action"] == "HOLD" and any("not recorded" in x for x in r["reasons"]))
VF = dict(VP, **{"Follow-up Count": "1", "Last Follow-up": "2026-12-07"})
r = run(v=VF, inbox=[PROMISE_MAIL], sent=[ORIG_T, fu_sent(1, "2026-12-07T05:00:00Z")]); check("promise after follow-up 1, date passed -> SEND follow-up 2 (the last)", r["action"] == "SEND" and r["follow_up"] == 2)
r = run(v=dict(VP, **{"Follow-up Count": "2"}), inbox=[PROMISE_MAIL], sent=[ORIG_T, fu_sent(1, "2026-12-05T08:00:00Z"), fu_sent(2, "2026-12-07T05:00:00Z")])
check("promise after follow-up 2, date passed -> CLOSE_PROPOSE (no third)", r["action"] == "CLOSE_PROPOSE")
r = run(v=dict(VP, **{"Last Follow-up": "2026-12-09", "Follow-up Count": "1"}), inbox=[PROMISE_MAIL], sent=[ORIG_T, fu_sent(1, "2026-12-09T04:45:00Z")])
check("promise passed but a follow-up went today -> not SEND", r["action"] != "SEND")
r = run(v=VP, inbox=[PROMISE_MAIL], control=OFF); check("promise passed + Control OFF -> DRAFT", r["action"] == "DRAFT")
r = run(v=VP, inbox=[PROMISE_MAIL], control=ON + [{"Setting": "Don't chase", "Value": "Y", "RFQ ID": RID, "Vendor": "", "Set By": "x", "Set On": "", "Note": ""}]); check("promise passed + don't chase -> HOLD", r["action"] == "HOLD")
r = run(v=VP, inbox=[]); check("Promised with no mail visible (register has the promise) -> SEND", r["action"] == "SEND")
r = run(v=dict(V, **{"Quote Status": "Promised", "Promised Date": ""}))
check("Promised with a blank Promised Date -> NONE (no due date)", r["action"] == "NONE")
for body, kind in (("we will send quotes by monday", "promise"), ("Will revert shortly.", "promise"), ("Thank you for your RFQ. We will share the rates by 10 Dec", "promise"),
                   ("Rate Rs 54,200/MT ex-GST, freight included", "quote"), ("Please find our quotation attached", "quote"),
                   ("What size and grade do you need?", "question"), ("Please confirm the delivery location", "question"),
                   ("Sorry we can not provide item mentioned", "decline"), ("We are not interested in this enquiry", "decline"),
                   ("ok", "unclear"), ("", "unclear"), ("Noted\n\n> Please include unit price?", "unclear")):
    check(f"classify '{body[:40]}' -> {kind}", AF.classify_reply({"body": body}) == kind)
check("quoted original (with '?') is ignored when classifying", AF.classify_reply({"body": "we will send quotes by monday\n\nOn Sat, 5 Dec 2026 at 2:00 PM Automation wrote:\n> Is there anything?"}) == "promise")
check("our [TEST - intended recipient: ...] line is ignored", AF.classify_reply({"body": "[TEST - intended recipient: Tata <a@b.com>]\n\nwill send by Monday"}) == "promise")
r = run(inbox=None); check("inbox not checked -> DRAFT", r["action"] == "DRAFT" and any("inbox was not checked" in x for x in r["reasons"]))
# ---- condition 4: closed, open, don't chase, control
check("vendor Closed -> nothing", run(v=dict(V, **{"Quote Status": "Closed-Declined"}))["action"] == "NONE")
check("vendor quoted -> nothing", run(v=dict(V, **{"Quote Status": "Quote received"}))["action"] == "NONE")
check("RFQ not Open (Final) -> nothing", run(rfq=dict(RFQ, Status="Final"))["action"] == "NONE")
check("RFQ Cancelled -> nothing", run(rfq=dict(RFQ, Status="Cancelled"))["action"] == "NONE")
dcv = ON + [{"Setting": "Don't chase", "Value": "Y", "RFQ ID": RID, "Vendor": "Jindal Steel", "Set By": "Himanshu Mishra", "Set On": "", "Note": ""}]
r = run(control=dcv); check("don't chase this vendor -> HOLD", r["action"] == "HOLD" and any("don't chase" in x for x in r["reasons"]))
dcr = ON + [{"Setting": "Don't chase", "Value": "Y", "RFQ ID": RID, "Vendor": "", "Set By": "Ravi", "Set On": "", "Note": ""}]
check("don't chase whole RFQ -> HOLD", run(control=dcr)["action"] == "HOLD")
check("don't chase lifted (Value N) -> SEND", run(control=ON + [dict(dcr[1], Value="N")])["action"] == "SEND")
check("don't chase another vendor -> SEND", run(control=ON + [dict(dcv[1], Vendor="SAIL")])["action"] == "SEND")
r = run(control=OFF); check("Control OFF -> DRAFT with reason", r["action"] == "DRAFT" and any("OFF" in x for x in r["reasons"]))
r = run(control=[]); check("Control row missing -> treated as OFF -> DRAFT", r["action"] == "DRAFT")
r = run(control=[dict(ON[0], Value="on please")]); check("Control value not exactly ON -> OFF", r["action"] == "DRAFT")
r = run(control=OFF, purpose="morning"); check("morning + Control OFF -> DRAFT (not LATER)", r["action"] == "DRAFT")
# ---- condition 5: address and template
r = run(cfg=LIVE, sent=[dict(ORIG_L, to="old@jindalpanther.com")])
check("LIVE: original went to a different address -> DRAFT", r["action"] == "DRAFT" and any("original RFQ went to" in x for x in r["reasons"]))
r = run(sent=[dict(ORIG_T, to="sales@jindalpanther.com")])
check("TESTING: original went to a real vendor (not the test recipient) -> DRAFT", r["action"] == "DRAFT")
it = run(); msg = AF.build_message(it, RFQ, V, AF.now_ist(WED + "10:30"), CFG, "Himanshu Mishra")
check("message = fixed template, [TEST] subject, intended-recipient line, To automation@, threaded reply",
      msg["to"] == "automation@prakash.com" and msg["subject"].startswith("[TEST] Re: " + RID) and msg["subject"].endswith("| for Jindal Steel")
      and msg["body"].startswith("[TEST - intended recipient: Jindal Steel (Jindal Panther) <sales@jindalpanther.com>]")
      and AF.FOLLOWUP_MARK in msg["body"].lower() and msg["replyToMessageId"] == "M4" and msg["includeQuote"] is False
      and "source@" not in (msg["subject"] + msg["body"]).lower() and msg["deadline"] == "2026-12-10")
# ---- condition 6: max 2, never two in one day
v1 = dict(V, **{"Quote Status": "Follow-up 1", "Follow-up Count": "1", "Last Follow-up": "2026-12-07", "Response Due": "2026-12-08"})
r = run(v=v1, sent=[ORIG_T, fu_sent(1, "2026-12-07T05:00:00Z")]); check("follow-up 2 due (FU1 on 7 Dec) -> SEND follow-up 2", r["action"] == "SEND" and r["follow_up"] == 2)
r = run(v=v1, sent=[ORIG_T, fu_sent(1, "2026-12-09T04:45:00Z")])
check("second follow-up on the same day (FU1 already sent today) -> not SEND", r["action"] != "SEND" and any("today" in x for x in r["reasons"]))
r = run(v=dict(v1, **{"Last Follow-up": "2026-12-09"}), sent=[ORIG_T, fu_sent(1, "2026-12-09T04:45:00Z")])
check("register Last Follow-up = today -> nothing due", r["action"] == "NONE")
v2 = dict(V, **{"Quote Status": "Follow-up 2", "Follow-up Count": "2", "Last Follow-up": "2026-12-07"})
r = run(v=v2, sent=[ORIG_T, fu_sent(1, "2026-12-05T08:00:00Z"), fu_sent(2, "2026-12-07T05:00:00Z")])
check("third follow-up -> CLOSE_PROPOSE (never sent)", r["action"] == "CLOSE_PROPOSE" and r["follow_up"] == 3)
r = run(sent=[ORIG_T, fu_sent(1, "2026-12-09T05:00:00Z")])
check("follow-up 1 already in Sent but register says 0 -> HOLD (sync first, no double send)", r["action"] == "HOLD")
r = run(drafts=[{"subject": "[TEST] Re: " + RID + " | Request for Quotation | for Jindal Steel", "snippet": "This is a reminder about our RFQ"}])
check("a follow-up draft already waiting in Drafts -> HOLD", r["action"] == "HOLD")
r = run(drafts=[{"subject": "[TEST] " + RID + " | Request for Quotation | for Somebody Else"}])
check("a draft for this RFQ that matches no vendor line -> HOLD", r["action"] == "HOLD")
# ---- guard + preflight (idempotency) + record
check("guard: TESTING refuses a real vendor address", raises(lambda: AF.guard_to("sales@jindalpanther.com", CFG)))
check("guard: TESTING refuses automation@ plus a cc'd vendor", raises(lambda: AF.guard_to("automation@prakash.com, sales@jindalpanther.com", CFG)))
check("guard: TESTING allows automation@ only", AF.guard_to("automation@prakash.com", CFG))
check("guard: LIVE allows a vendor", AF.guard_to("sales@jindalpanther.com", LIVE))
check("guard: empty recipient refused", raises(lambda: AF.guard_to("", CFG)))
item = dict(run(), vline=V, message=msg)
p = AF.preflight(item, [ORIG_T], AF.now_ist(WED + "10:31"), CFG)
check("preflight OK -> exact payload to automation@ in the RFQ thread",
      p["to"] == "automation@prakash.com" and p["replyToMessageId"] == "M4" and p["includeQuote"] is False and set(p) == {"to", "from", "subject", "body", "replyToMessageId", "includeQuote"})
check("preflight: follow-up 1 already in Sent (retry) -> refused", raises(lambda: AF.preflight(item, [ORIG_T, fu_sent(1, "2026-12-09T05:00:00Z")], AF.now_ist(WED + "10:32"), CFG)))
check("preflight: Sent not re-checked -> refused", raises(lambda: AF.preflight(item, None, AF.now_ist(WED + "10:32"), CFG)))
check("preflight: To changed to a real vendor -> refused", raises(lambda: AF.preflight(dict(item, message=dict(msg, to="sales@jindalpanther.com")), [ORIG_T], AF.now_ist(WED + "10:32"), CFG)))
check("preflight: plan said DRAFT -> refused", raises(lambda: AF.preflight(dict(item, action="DRAFT"), [ORIG_T], AF.now_ist(WED + "10:32"), CFG)))
check("preflight: 17:01 -> refused", raises(lambda: AF.preflight(item, [ORIG_T], AF.now_ist(WED + "17:01"), CFG)))
check("preflight: body not the fixed template -> refused", raises(lambda: AF.preflight(dict(item, message=dict(msg, body=msg["body"].replace("This is a reminder", "Hello"))), [ORIG_T], AF.now_ist(WED + "10:32"), CFG)))
check("preflight: no thread to reply to -> refused", raises(lambda: AF.preflight(dict(item, message=dict(msg, replyToMessageId=None)), [ORIG_T], AF.now_ist(WED + "10:32"), CFG)))
tmp = tempfile.mkdtemp()
vl_csv = os.path.join(tmp, "vl.csv")
csv.writer(open(vl_csv, "w", newline="", encoding="utf-8")).writerows([R.VL_COLS, [V[c] for c in R.VL_COLS]])
rec = AF.record(item, vl_csv, "S123", AF.now_ist(WED + "10:31"))
cells = {c["column"]: (c["cell"], c["value"]) for c in rec["cells"]}
check("record: Remarks gets 'auto-sent 2026-12-09 10:31 IST', status/count/deadline updated, row 2",
      "auto-sent 2026-12-09 10:31 IST" in cells["Remarks"][1] and cells["Quote Status"][1] == "Follow-up 1"
      and cells["Follow-up Count"][1] == "1" and cells["Last Follow-up"][1] == "2026-12-09" and cells["Response Due"][1] == "2026-12-10"
      and cells["Remarks"][0] == "V2" and cells["Quote Status"][0] == "M2")
check("auto_sent_log finds the note", AF.auto_sent_log([dict(V, Remarks=cells["Remarks"][1])], dt.date(2026, 12, 9)) == [("2026-12-09 10:31 IST", RID, V["Vendor"])])
# ---- sent-sync: RFQ sent only when seen in Sent
vn = dict(V, **{"Quote Status": "Not sent", "RFQ Sent On": "", "Mail Thread ID": "T4"})
csv.writer(open(vl_csv, "w", newline="", encoding="utf-8")).writerows([R.VL_COLS, [vn[c] for c in R.VL_COLS]])
ss = AF.sent_sync([RFQ], vl_csv, [], AF.now_ist(WED + "09:00"), CFG)
check("sent-sync: draft not in Sent -> no change (stays Not sent)", ss["vendor_lines"] == [])
ss = AF.sent_sync([RFQ], vl_csv, [ORIG_T], AF.now_ist(WED + "09:00"), CFG)
c2 = {c["column"]: c["value"] for c in ss["vendor_lines"][0]["cells"]}
check("sent-sync: seen in Sent -> RFQ sent, RFQ Sent On = Sent date (IST)", c2["Quote Status"] == "RFQ sent" and c2["RFQ Sent On"] == "2026-12-05" and "Response Due" not in c2)
late = dict(ORIG_T, date="2026-12-08T06:00:00Z")
c3 = {c["column"]: c["value"] for c in AF.sent_sync([RFQ], vl_csv, [late], AF.now_ist(WED + "09:00"), CFG)["vendor_lines"][0]["cells"]}
check("sent-sync: sent on/after the written deadline -> Response Due = sent + 2 working days, noted", c3["Response Due"] == "2026-12-10" and "moved" in c3["Remarks"])
rp = dict(RFQ, Stage="Preliminary")
check("sent-sync: RFQs Stage Preliminary -> RFQ sent", AF.sent_sync([rp], vl_csv, [ORIG_T], AF.now_ist(WED + "09:00"), CFG)["rfqs_stage"] == [{"rfq_id": RID, "Stage": "RFQ sent"}])
csv.writer(open(vl_csv, "w", newline="", encoding="utf-8")).writerows([R.VL_COLS, [V[c] for c in R.VL_COLS]])
c4 = {c["column"]: c["value"] for c in AF.sent_sync([RFQ], vl_csv, [ORIG_T, fu_sent(1, "2026-12-09T05:00:00Z")], AF.now_ist(WED + "12:00"), CFG)["vendor_lines"][0]["cells"]}
check("sent-sync: a follow-up a person sent -> count 1, Follow-up 1", c4["Follow-up Count"] == "1" and c4["Quote Status"] == "Follow-up 1" and c4["Last Follow-up"] == "2026-12-09")
# ---- plan (gate) and morning summary integration
p1 = AF.plan([RFQ], [V], AF.now_ist(WED + "09:59"), [ORIG_T], [], [], [], ON, CFG, "send")
check("plan at 09:59 (send): gate CLOSED", p1["gate"] == "CLOSED")
p2 = AF.plan([RFQ], [V], AF.now_ist(WED + "10:30"), [ORIG_T], [], [], [], ON, CFG, "send")
check("plan at 10:30: gate OPEN, 1 SEND with a guarded TESTING message", p2["gate"] == "OPEN" and p2["counts"]["SEND"] == 1 and p2["items"][0]["message"]["to"] == "automation@prakash.com")
check("plan on Sunday: gate CLOSED", AF.plan([RFQ], [V], AF.now_ist("2026-12-13 11:00"), [ORIG_T], [], [], [], ON, CFG)["gate"] == "CLOSED")
check("plan JSON-serialisable", bool(json.dumps(p2)))
bo, unp, drafts = MS.analyse([RFQ], [V], [], dt.date(2026, 12, 9), unsent=[], sent=[ORIG_T], inbox=[], control=ON)
txt = MS.render(bo, unp, drafts, dt.date(2026, 12, 9), auto_state="ON", auto_sent=[])
check("morning: eligible follow-up listed as automatic at 10:30, no draft made", drafts == [] and "Will be sent automatically at 10:30" in txt and "Auto follow-up: ON" in txt)
bo, unp, drafts = MS.analyse([RFQ], [V], [], dt.date(2026, 12, 9), unsent=[], sent=[ORIG_T], inbox=[], control=OFF)
txt = MS.render(bo, unp, drafts, dt.date(2026, 12, 9), auto_state="OFF")
check("morning: Control OFF -> draft prepared and the reason is in the summary", len(drafts) == 1 and "Auto follow-up is OFF" in txt and drafts[0]["reasons"])
bo, unp, drafts = MS.analyse([RFQ], [V], [], dt.date(2026, 12, 9), unsent=[], sent=[ORIG_T], inbox=[], control=dcv)
txt = MS.render(bo, unp, drafts, dt.date(2026, 12, 9), auto_state="ON")
check("morning: don't chase -> no draft, listed as held with the reason", drafts == [] and "held" in txt and "don't chase" in txt)
txt = MS.render(bo, unp, [], dt.date(2026, 12, 9), auto_state="ON", auto_sent=[("2026-12-08 10:31 IST", RID, "Jindal Steel (Jindal Panther)")])
check("morning: automatic sends listed", "Sent automatically since the last check" in txt and "2026-12-08 10:31 IST" in txt)
bo, unp, drafts = MS.analyse([RFQ], [VP], [], dt.date(2026, 12, 9), unsent=[], sent=[ORIG_T], inbox=[PROMISE_MAIL], control=ON)
txt = MS.render(bo, unp, drafts, dt.date(2026, 12, 9), auto_state="ON")
check("morning: promised date passed -> 'will be sent automatically at 10:30', no draft", drafts == [] and "Will be sent automatically at 10:30" in txt)
# control csv reader
cpath = os.path.join(tmp, "c.csv")
csv.writer(open(cpath, "w", newline="", encoding="utf-8")).writerows([AF.CONTROL_COLS, ["Auto follow-up", "ON", "", "", "Grok Bot", "2026-12-05 21:30", "x"]])
check("Control CSV ON is read as ON", AF.control_state(AF.read_control(cpath))["auto"] is True)
check("Control CSV missing -> OFF", AF.control_state(AF.read_control(os.path.join(tmp, "nope.csv")))["auto"] is False)
csv.writer(open(cpath, "w", newline="", encoding="utf-8")).writerows([["Value", "Setting"], ["ON", "Auto follow-up"]])
check("Control tab with wrong columns -> refused", raises(lambda: AF.read_control(cpath)))
check("Control tab is a known register tab", R.TABS["Control"] == AF.CONTROL_COLS)
shutil.rmtree(tmp)
print("FAILURES:", fails); sys.exit(1 if fails else 0)
