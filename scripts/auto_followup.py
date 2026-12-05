#!/usr/bin/env python3
"""
Automatic follow-ups (rule of 5 Dec 2026, t13u). Decides, for every vendor line of every open RFQ, whether
follow-up 1 or 2 may be SENT automatically, must be left as a DRAFT (with the reasons), or nothing is to be done.

The first RFQ email (Stage 2) and clarification emails are ALWAYS drafts; this script never handles them.
Follow-up 1 and 2 are sent automatically only if ALL of these are true (otherwise DRAFT + reasons):
  1. The original RFQ to that vendor is in Gmail Sent (not still in Drafts). 'RFQ sent' is marked only when seen in Sent.
  2. No reply that contains a QUOTE, a QUESTION or a DECLINE from that vendor since the RFQ (matched replies,
     Unmatched Replies rows, inbox mail from the vendor's address or domain; exact address for gmail/yahoo/...).
     A pure "will send by <date>" PROMISE does not block: it only moves the due date to the promised date (rule of
     5 Dec 2026, t14u). When that promised date has passed with no quote, follow-up N+1 is SENT automatically
     (it counts toward the maximum of 2). A SECOND promise replaces the promised date (the register's Promised Date
     is updated when the reply is matched; a promise reply newer than the line's Last Updated that is not yet
     recorded holds the line: "match replies first"). Any reply that is not clearly a promise (unclear, empty,
     "ok") blocks: fail-safe. classify_reply() holds the wording rules.
     TESTING mode: the tester writes from their own addresses, so address/domain means nothing. A reply counts for a
     vendor when it is in the vendor's RFQ thread (Mail Thread ID / original Sent thread), or carries the RFQ ID plus
     the vendor tag ('| for <vendor>', '[TEST - intended recipient: <vendor>', 'Vendor: <name>'). Any Unmatched Replies
     row still 'Waiting for owner' that names this RFQ blocks every vendor of the RFQ (we cannot tell whose it is).
     Our own messages (sender_from, test_recipient) are never counted as replies.
  3. The due date (or promised date) has passed (strictly before today), today is a working day (not Sunday, not on the
     Holidays tab), and the time is 10:00-17:00 IST (both ends included).
  4. The vendor is not Closed (and has not quoted), the RFQ Status is Open, and no buyer said "don't chase"
     (Control tab row: Setting "Don't chase", Value Y, RFQ ID, Vendor blank = whole RFQ). The Control tab's
     'Auto follow-up' must be ON (blank, missing or anything else = OFF, fail-safe).
  5. Only the fixed follow-up template (make_drafts.followup_body), sent as a reply in the original RFQ thread
     (send_email replyToMessageId = the original Sent message, which sets threadId + In-Reply-To/References)
     to the same address the original went to.
  6. At most 2 follow-ups per vendor per RFQ, never 2 to the same vendor on one calendar day (IST).
  7. TESTING: sends go ONLY to the test recipient (automation@), with [TEST] subject and the intended-recipient line.

Actions returned by decide():
  SEND           all conditions true: send now (purpose=send)
  LATER          purpose=morning only: would be sent by the 10:30 follow-up sender if still eligible
  DRAFT          a follow-up is due but at least one condition fails: create a draft; the reasons go in the summary
  HOLD           due, but nothing is created: original RFQ still in Drafts, a follow-up draft already waiting,
                 follow-up N already in Sent (register to be updated), or the buyer said "don't chase"
  CLOSE_PROPOSE  2 follow-ups done and the last deadline passed: propose Closed-No response (owner confirms)
  NONE           nothing due (quoted, closed, not yet due, RFQ not open)

Commands
  plan       --rfqs RFQs.csv --vendors "Vendor Lines.csv" --unmatched "Unmatched Replies.csv" --control Control.csv
             --sent sent.json --inbox inbox.json --drafts drafts.json --holidays Holidays.csv
             [--now "YYYY-MM-DD HH:MM"] [--purpose send|morning] [--sender-name ""] --out plan.json
  preflight  --item item.json --sent fresh_sent.json [--now ...]   last check right before send_email (guard + idempotency)
  record     --item item.json --vendors "Vendor Lines.csv" --sent-id <id> [--now ...]   cells to write after a send
  sent-sync  --rfqs RFQs.csv --vendors "Vendor Lines.csv" --sent sent.json --holidays Holidays.csv   cells to write when
             an original RFQ or a follow-up is seen in Sent (the ONLY way 'RFQ sent' / follow-up counts are set)
  guard      --to <address>                                  exits 2 if a send to this address is not allowed in this mode
  (unit tests: python3 tests/test_auto_followup.py)

JSON inputs (from the Gmail connector, saved by the agent):
  sent.json   [{message_id, thread_id, to, subject, date, body|snippet}]  search_emails 'in:sent "RFQ-" newer_than:30d'
              plus read_email for the body
  inbox.json  [{message_id, thread_id, from, to, subject, date, body|snippet}] replies to check (see docs)
  drafts.json list_drafts output [{draft_id, subject, to, snippet}] (the unsent.json of the morning check)
Times: Gmail dates in UTC ('...Z' or RFC 2822 with offset) are converted to IST. Register dates are IST.
"""
import argparse
import csv
import datetime as dt
import email.utils
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import register as R
import workdays as W

IST = dt.timezone(dt.timedelta(hours=5, minutes=30), "IST")
WINDOW_START = dt.time(10, 0)
WINDOW_END = dt.time(17, 0)          # 17:00 itself is allowed; 17:01 is not
MAX_FOLLOWUPS = 2
FOLLOWUP_MARK = "this is a reminder about our rfq"      # first sentence of the fixed template (make_drafts.followup_body)
CLARIFY_MARK = "thank you for your quotation"
CONTROL_COLS = ["Setting", "Value", "RFQ ID", "Vendor", "Set By", "Set On", "Note"]
AUTO_SETTING = "Auto follow-up"
DONT_CHASE = "Don't chase"
ID_RE = re.compile(r"RFQ-[A-Z]{2,6}-[A-Z]{3}-\d{8}(?:-(?:[2-9]|[1-9]\d))?(?![\d-])")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
GENERIC = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com", "icloud.com",
           "live.com", "ymail.com", "protonmail.com"}
AUTO_SENT_RE = re.compile(r"auto-sent (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) IST")
TIME_REASON = "time"      # reason kind that purpose=morning ignores (the 10:30 sender decides it)


class FollowupError(Exception):
    pass


# ---------------------------------------------------------------- small helpers
def short(n):
    return (n or "").split(" (")[0]


def addrs(s):
    return [a.lower() for a in EMAIL_RE.findall(s or "")]


def domain(a):
    return a.split("@", 1)[1].lower() if "@" in (a or "") else ""


def parse_ts(s):
    """Gmail or register timestamp -> aware datetime in IST (None if empty/unreadable). Date-only -> 00:00 IST."""
    if isinstance(s, dt.datetime):
        return (s if s.tzinfo else s.replace(tzinfo=IST)).astimezone(IST)
    s = str(s or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}", s):                         # Gmail internalDate (ms)
        return dt.datetime.fromtimestamp(int(s) / (1000 if len(s) == 13 else 1), IST)
    try:
        x = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" IST", ""))
        return (x if x.tzinfo else x.replace(tzinfo=IST)).astimezone(IST)
    except ValueError:
        pass
    try:
        x = email.utils.parsedate_to_datetime(s)
        return (x if x.tzinfo else x.replace(tzinfo=IST)).astimezone(IST)
    except (TypeError, ValueError):
        return None


def d(s):
    x = parse_ts(s)
    return x.date() if x else None


def now_ist(s=None):
    if s:
        x = parse_ts(s)
        if not x:
            raise FollowupError(f"--now '{s}' is not a time (use YYYY-MM-DD HH:MM, IST).")
        return x
    return dt.datetime.now(IST)


def stamp(t):
    return t.astimezone(IST).strftime("%Y-%m-%d %H:%M") + " IST"


def text_of(m):
    return " ".join(str(m.get(k) or "") for k in ("subject", "snippet", "body", "attachment_text"))


def bare_subject(subj):
    s = re.sub(r"(?i)^\s*\[test\]\s*", "", subj or "").strip()
    return s


def is_reply_subject(subj):
    s = bare_subject(subj)
    while True:
        t = re.sub(r"(?i)^\s*\[test\]\s*", "", s)
        if t == s:
            break
        s = t
    return bool(re.match(r"(?i)^(re|fw|fwd)\s*:", s))


def our_addresses(cfg):
    return {a.lower() for a in (cfg.get("sender_from"), cfg.get("test_recipient"), cfg.get("future_alias"),
                                cfg.get("reply_to_text")) if a}


# ---------------------------------------------------------------- Control tab
def read_control(path):
    """Control tab CSV -> list of dicts. Missing file -> [] (which means Auto follow-up OFF)."""
    if not path or not os.path.exists(path):
        return []
    rows = list(csv.reader(open(path, encoding="utf-8-sig", newline="")))
    if not rows:
        return []
    hdr = [h.strip() for h in rows[0]]
    while hdr and not hdr[-1]:
        hdr.pop()
    if hdr != CONTROL_COLS:
        raise FollowupError("The Control tab's columns are not Setting, Value, RFQ ID, Vendor, Set By, Set On, Note "
                            "in that order, so auto follow-ups are treated as OFF until it is fixed.")
    out = []
    for r in rows[1:]:
        if any(c.strip() for c in r):
            r = (r + [""] * 7)[:7]
            out.append({c: v.strip() for c, v in zip(CONTROL_COLS, r)})
    return out


def control_state(rows):
    """{'auto': bool, 'auto_raw': text, 'dont_chase': {(rfq, vendor_short_lower or '')}}. Fail-safe: OFF unless 'ON'."""
    auto_rows = [r for r in rows if r["Setting"].strip().lower() == AUTO_SETTING.lower()]
    raw = auto_rows[-1]["Value"].strip() if auto_rows else ""
    dc = set()
    for r in rows:
        if r["Setting"].strip().lower().replace("’", "'") in ("don't chase", "dont chase") and r["Value"].strip().upper() in ("Y", "YES", "ON"):
            dc.add((r["RFQ ID"].strip(), short(r["Vendor"]).strip().lower()))
    return {"auto": raw.upper() == "ON", "auto_raw": raw or "(missing)", "dont_chase": dc}


def dont_chase(ctrl, rfq, vendor, rfq_flags=""):
    if re.search(r"(?i)don'?t[ -]?chase|dont[ -]?chase", (rfq_flags or "").replace("’", "'")):
        return "RFQ"
    if (rfq, "") in ctrl["dont_chase"]:
        return "RFQ"
    if (rfq, short(vendor).lower()) in ctrl["dont_chase"]:
        return "vendor"
    return None


# ---------------------------------------------------------------- attribution of a message to a vendor line
def tagged_for(m, vline, cfg):
    """True when the message names this vendor: '| for <short>' subject suffix, the intended-recipient line,
    a typed 'Vendor: <name>' line, or (LIVE) the vendor's own address in To."""
    subj = (m.get("subject") or "").rstrip()
    sh = short(vline["Vendor"])
    txt = text_of(m).lower()
    if sh and subj.endswith("| for " + sh):
        return True
    if ("intended recipient: " + vline["Vendor"]).lower() in txt or ("intended recipient: " + sh).lower() in txt:
        return True
    for typed in re.findall(r"(?im)^\s*vendor\s*:\s*(.+?)\s*$", " \n".join(str(m.get(k) or "") for k in ("body", "snippet"))):
        if len(typed) >= 3 and (typed.lower().startswith(sh.lower()) or sh.lower().startswith(typed.lower())):
            return True
    if cfg["mode"] == "LIVE" and vline.get("Email") and vline["Email"].lower() in addrs(m.get("to")):
        return True
    return False


def sent_evidence(rfq_id, vline, sent, cfg):
    """From Sent: the original RFQ message to this vendor, and its follow-ups (oldest first)."""
    orig, fus, clar = None, [], []
    if sent is None:
        return {"checked": False, "original": None, "followups": [], "clarifications": []}
    for m in sent:
        if rfq_id not in (m.get("subject") or "") and rfq_id not in text_of(m):
            continue
        same_thread = vline.get("Mail Thread ID") and m.get("thread_id") == vline["Mail Thread ID"]
        if not (tagged_for(m, vline, cfg) or same_thread):
            continue
        txt = text_of(m).lower()
        if not is_reply_subject(m.get("subject")):
            if orig is None or (parse_ts(m.get("date")) or dt.datetime.max.replace(tzinfo=IST)) < (parse_ts(orig.get("date")) or dt.datetime.max.replace(tzinfo=IST)):
                orig = m
        elif FOLLOWUP_MARK in txt:
            fus.append(m)
        elif CLARIFY_MARK in txt:
            clar.append(m)
    fus.sort(key=lambda m: parse_ts(m.get("date")) or dt.datetime.min.replace(tzinfo=IST))
    return {"checked": True, "original": orig, "followups": fus, "clarifications": clar}


# ---------------------------------------------------------------- what a reply says
DECLINE_RE = re.compile(r"(?i)\b(decline[ds]?|not interested|unable to (?:quote|supply|provide)|(?:can ?not|can't|cant|unable to) (?:provide|supply|quote)|"
                        r"not (?:able|in a position) to|we regret|regret to|sorry,? (?:we )?(?:can ?not|can't|are unable)|do(?:es)? not (?:deal|supply|stock|manufacture)|no stock)\b")
QUOTE_RE = re.compile(r"(?i)((?:₹|rs\.?|inr)\s*\d|\d[\d,\.]*\s*(?:/|per)\s*(?:mt|ton|tonne|tonnes|kg|bag|piece|pc)\b|"
                      r"\b(?:rate|price|quote|quotation|offer)s?\s*(?:is|are|of|:|-)\s*(?:rs\.?|₹|inr)?\s*\d|"
                      r"\b(?:quote|quotation|offer|proposal)\s+(?:is\s+)?(?:attached|enclosed|herewith|below)\b|"
                      r"\battached\s+(?:is\s+)?(?:our\s+|the\s+)?(?:quote|quotation|offer)\b|\bPFA\b)")
QUESTION_RE = re.compile(r"(\?|(?i:\b(?:please (?:confirm|clarify|share|let us know|specify|advise)|kindly (?:confirm|clarify|share|specify)|"
                         r"could you|can you|would you|clarif(?:y|ication)|need (?:to know|more details|details)|what is the|which (?:grade|brand|size)|"
                         r"how (?:much|many)|do you (?:need|want|require))\b))")
PROMISE_RE = re.compile(r"(?i)\b(will (?:send|share|revert|get back|give|submit|provide|respond|reply|forward)|shall (?:send|share|revert)|"
                        r"(?:send|share|revert|get back|respond)ing (?:you )?(?:the )?(?:quote|quotation|offer|rates?|prices?)|"
                        r"by (?:mon|tue|wed|thu|fri|sat)[a-z]*|by (?:tomorrow|today|eod|end of (?:the )?(?:day|week))|by \d{1,2}(?:st|nd|rd|th)?\b|"
                        r"within \d+ (?:day|days|hour|hours|working days)|shortly|in (?:a )?(?:day|couple of days)|working on (?:it|the quote|your request)|"
                        r"under process|acknowledg|received your (?:rfq|enquiry|request|mail)|thank you for your (?:rfq|enquiry|request))\b")


def reply_text(m):
    """The part of a reply the vendor wrote: no subject, no quoted original, no our [TEST - ...] line."""
    t = str(m.get("body") or m.get("snippet") or "") + " " + str(m.get("attachment_text") or "")
    t = re.sub(r"(?i)\[TEST - intended recipient:[^\]]*\]", " ", t)
    lines = []
    for ln in t.splitlines():
        if re.match(r"(?i)^\s*(on .{5,80} wrote:|-{3,}\s*original message|from:\s)", ln):
            break
        if ln.lstrip().startswith(">"):
            continue
        lines.append(ln)
    return "\n".join(lines).strip()


def classify_reply(m):
    """'decline' | 'quote' | 'question' | 'promise' | 'unclear'. A decline, quote or question blocks an automatic
    follow-up; a pure promise does not; 'unclear' (empty, 'ok', anything we cannot read as a promise) blocks (fail-safe).
    An attachment with no text counts as a quote."""
    t = reply_text(m)
    if DECLINE_RE.search(t):
        return "decline"
    if QUOTE_RE.search(t) or m.get("attachments") or m.get("attachment_names"):
        return "quote"
    if QUESTION_RE.search(t):
        return "question"
    if PROMISE_RE.search(t):
        return "promise"
    return "unclear"


BLOCKING = {"decline", "quote", "question", "unclear"}


def replies_since(rfq_id, vline, since, inbox, unmatched, cfg, thread_ids=()):
    """(blockers, unrecorded_promises): blockers = replies that stop an automatic follow-up (quote, question, decline,
    unclear); unrecorded_promises = promise replies newer than the vendor line's Last Updated (not yet in the register,
    so the due date may be wrong). `since` is an aware datetime."""
    out, pending = [], []
    st = vline.get("Quote Status") or ""
    lu = parse_ts(vline.get("Last Updated"))
    if vline.get("Quote Received On") and st != "Quote received":
        out.append(f"a reply was recorded on {vline['Quote Received On']}")
    ours = our_addresses(cfg)
    vmail = (vline.get("Email") or "").lower()
    vdom = domain(vmail)
    threads = {t for t in thread_ids if t}
    testing = cfg["mode"] == "TESTING"
    for m in inbox or []:
        frm = addrs(m.get("from"))
        if frm and frm[0] in ours:
            continue                                     # our own RFQ/follow-up copy in the inbox
        when = parse_ts(m.get("date"))
        if since and when and when < since:
            continue
        hit = None
        if m.get("thread_id") and m["thread_id"] in threads:
            hit = "in the RFQ thread"
        elif testing:
            if rfq_id in text_of(m) and tagged_for(m, vline, cfg):
                hit = "with the RFQ ID and this vendor's tag"
        else:
            if frm and vmail and frm[0] == vmail:
                hit = "from the vendor's address"
            elif frm and vdom and vdom not in GENERIC and domain(frm[0]) == vdom:
                hit = f"from the vendor's domain ({vdom})"
        if hit:
            kind = classify_reply(m)
            desc = (f"{kind} reply {hit}: {(m.get('from') or '').strip()} '{(m.get('subject') or '').strip()[:70]}'"
                    + (f" on {stamp(when)}" if when else ""))
            if kind in BLOCKING:
                out.append(desc)
            elif (lu and when and when > lu) or (not lu and st != "Promised"):
                pending.append(desc)
    for u in unmatched or []:
        when = parse_ts(u.get("Received"))
        if since and when and when < since:
            continue
        frm = addrs(u.get("From"))
        if testing:
            if u.get("Status") == "Waiting for owner" and rfq_id in (u.get("Candidate RFQs") or ""):
                out.append(f"unplaced reply waiting for the owner names this RFQ ({u.get('From')}, '{u.get('Subject')}')")
        else:
            if frm and ((vmail and frm[0] == vmail) or (vdom and vdom not in GENERIC and domain(frm[0]) == vdom)):
                kind = classify_reply({"body": f"{u.get('Subject') or ''}\n{u.get('What We Know') or ''}"})
                if kind in BLOCKING or u.get("Status") == "Waiting for owner":
                    out.append(f"unplaced {kind} reply from the vendor's {'address' if frm[0] == vmail else 'domain'} "
                               f"({u.get('From')}, '{u.get('Subject')}', status {u.get('Status')})")
    return out, pending


def drafts_waiting(rfq_id, vline, drafts, cfg, all_vlines=None):
    """(original RFQ draft still in Drafts?, follow-up draft waiting?, a draft for this RFQ that matches no vendor
    line of the RFQ?). An unattributable draft holds every vendor of the RFQ (we cannot tell whose it is)."""
    rfq_d = fu_d = unknown = False
    others = [x for x in (all_vlines or []) if x.get("RFQ ID") == rfq_id]
    for x in drafts or []:
        if isinstance(x, str):
            x = {"subject": x}
        subj = x.get("subject") or ""
        if rfq_id not in subj:
            continue
        mine = tagged_for(x, vline, cfg) or (vline.get("Email") and vline["Email"].lower() in addrs(x.get("to"))
                                             and cfg["mode"] == "LIVE")
        if not mine:
            if others and not any(tagged_for(x, o, cfg) or (o.get("Email") and o["Email"].lower() in addrs(x.get("to"))
                                                            and cfg["mode"] == "LIVE") for o in others):
                unknown = True
            elif not others and not re.search(r"\| for \S", subj) and "intended recipient:" not in text_of(x).lower():
                unknown = True
            continue
        if is_reply_subject(subj):
            if CLARIFY_MARK not in text_of(x).lower():
                fu_d = True
        else:
            rfq_d = True
    return rfq_d, fu_d, unknown


# ---------------------------------------------------------------- due logic
def due(vline, today, sent_original=None):
    """(next follow-up number or None, due date, kind). Due when the date is strictly before today."""
    st = vline.get("Quote Status") or ""
    n = int(vline.get("Follow-up Count") or 0)
    rd, pd, lf = d(vline.get("Response Due")), d(vline.get("Promised Date")), d(vline.get("Last Follow-up"))
    if st == "Not sent" and sent_original is not None:
        st = "RFQ sent"                                  # seen in Sent, register not yet synced
    if st == "RFQ sent" and rd:
        return (1 if rd < today else None), rd, "response due"
    if st == "Promised" and pd:
        return ((n + 1) if pd < today else None), pd, "promised date"
    if st in ("Follow-up 1", "Follow-up 2"):
        dd = W.add_working_days(lf, 1) if lf else rd
        if dd:
            return ((n + 1) if dd < today else None), dd, "follow-up deadline"
    return None, rd or pd, ""


# ---------------------------------------------------------------- the decision
def decide(rfq, vline, now, sent=None, inbox=None, unmatched=None, drafts=None, control=None, cfg=None,
           purpose="send", all_vlines=None):
    """Pure decision for one vendor line. Returns {action, follow_up, reasons[], due, ...}."""
    cfg = cfg or R.load_mode()
    control = control if isinstance(control, dict) else control_state(control or [])
    now = now_ist(now) if not isinstance(now, dt.datetime) else now.astimezone(IST)
    today = now.date()
    rid, vendor = rfq["RFQ ID"], vline["Vendor"]
    res = {"rfq_id": rid, "vendor": vendor, "owner": rfq.get("Buyer (owner)", ""), "action": "NONE",
           "follow_up": None, "reasons": [], "due": None, "to": None, "reply_to_message_id": None, "thread_id": None}
    st = vline.get("Quote Status") or ""
    if rfq.get("Status") != "Open":
        res["reasons"].append(f"RFQ is {rfq.get('Status') or 'blank'}, not Open")
        return res
    if st == "Quote received":
        res["reasons"].append("vendor has quoted")
        return res
    if st.startswith("Closed"):
        res["reasons"].append(f"vendor is {st}")
        return res
    ev = sent_evidence(rid, vline, sent, cfg)
    n, dd, kind = due(vline, today, ev["original"])
    res["due"] = dd.isoformat() if dd else None
    # follow-ups already in Sent beyond the register count (register not yet synced) -> use Sent as the truth
    n_sent = len(ev["followups"])
    n_reg = int(vline.get("Follow-up Count") or 0)
    if n is None and st == "Not sent" and ev["original"] is None:
        rfq_d, _, _ = drafts_waiting(rid, vline, drafts, cfg)
        res["reasons"].append("original RFQ still in Drafts (send it first)" if rfq_d else "RFQ not sent yet")
        return res
    if n is None:
        res["reasons"].append(f"not due yet ({kind or 'no due date'} {dd.isoformat() if dd else '-'})")
        return res
    if n_sent > n_reg:
        res["action"] = "HOLD"
        res["follow_up"] = n_sent + 1
        res["reasons"].append(f"follow-up {n_sent} is already in Sent but the register shows {n_reg}: run sent-sync first")
        return res
    res["follow_up"] = n
    if n > MAX_FOLLOWUPS:
        res["action"] = "CLOSE_PROPOSE"
        res["reasons"].append(f"{MAX_FOLLOWUPS} follow-ups done and the last deadline ({dd}) has passed: propose Closed-No response")
        return res
    hard_hold, reasons = [], []
    # condition 4: don't chase / control
    dc = dont_chase(control, rid, vendor, rfq.get("Flags"))
    if dc:
        hard_hold.append(f"buyer said don't chase ({'whole RFQ' if dc == 'RFQ' else 'this vendor'})")
    # condition 1: original in Sent, not in Drafts
    rfq_d, fu_d, unknown = drafts_waiting(rid, vline, drafts, cfg, all_vlines)
    if rfq_d and ev["original"] is None:
        hard_hold.append("original RFQ still in Drafts (send it first)")
    elif not ev["checked"]:
        reasons.append(("sent", "Sent mail was not checked, so the original RFQ is not confirmed as sent"))
    elif ev["original"] is None:
        reasons.append(("sent", "original RFQ to this vendor not found in Sent"))
    if fu_d:
        hard_hold.append("a follow-up draft for this vendor is already in Drafts (a person will send it)")
    if unknown:
        hard_hold.append("a draft for this RFQ in Drafts cannot be matched to a vendor")
    # condition 2: no reply of any kind since the RFQ
    since = parse_ts(ev["original"].get("date")) if ev["original"] else parse_ts(vline.get("RFQ Sent On"))
    threads = [vline.get("Mail Thread ID")] + ([ev["original"].get("thread_id")] if ev["original"] else [])
    blockers, pending = replies_since(rid, vline, since, inbox, unmatched, cfg, threads)
    for r in blockers:
        reasons.append(("reply", r))
    for r in pending:
        hard_hold.append(f"a new promise is not recorded in the register yet ({r}): match replies first, a second promise moves the due date")
    if inbox is None:
        reasons.append(("reply", "the inbox was not checked for replies"))
    # condition 3: working day and window
    if today.weekday() == 6:
        reasons.append((TIME_REASON, "today is Sunday"))
    else:
        hol = W.holiday_name(today)
        if hol:
            reasons.append((TIME_REASON, f"today is a holiday ({hol})"))
    t = now.time().replace(second=0, microsecond=0)
    if not (WINDOW_START <= t <= WINDOW_END):
        reasons.append((TIME_REASON, f"outside sending hours 10:00-17:00 IST (now {now:%H:%M})"))
    # condition 4b: control switch
    if not control["auto"]:
        reasons.append(("control", f"Auto follow-up is {control['auto_raw'] if control['auto_raw'] != '(missing)' else 'not set (treated as OFF)'} in the Control tab"))
    # condition 5: same address, fixed template
    to_orig = addrs(ev["original"].get("to")) if ev["original"] else []
    if cfg["mode"] == "TESTING":
        to = cfg["test_recipient"]
        if ev["original"] and to_orig and to_orig != [to.lower()]:
            reasons.append(("address", f"the original RFQ went to {', '.join(to_orig)}, not only the test recipient"))
    else:
        to = (vline.get("Email") or "").strip()
        if not to:
            reasons.append(("address", "no email on file"))
        elif ev["original"] and to.lower() not in to_orig:
            reasons.append(("address", f"the original RFQ went to {', '.join(to_orig) or '(unknown)'}, not {to}"))
        elif ev["original"] and len(to_orig) > 1:
            reasons.append(("address", "the original RFQ went to more than one address"))
    # condition 6: max 2, never two on one day
    if n_sent >= n:
        hard_hold.append(f"follow-up {n} is already in Sent (no double send)")
    sent_today = [m for m in ev["followups"] if (parse_ts(m.get("date")) or now).date() == today]
    if sent_today or d(vline.get("Last Follow-up")) == today:
        reasons.append(("day", "a follow-up already went to this vendor today (never 2 in one day)"))
    res.update({"to": to, "reply_to_message_id": ev["original"].get("message_id") if ev["original"] else None,
                "thread_id": ev["original"].get("thread_id") if ev["original"] else (vline.get("Mail Thread ID") or None),
                "original_sent_at": stamp(since) if since else None})
    if hard_hold:
        res["action"] = "HOLD"
        res["reasons"] = hard_hold + [r for _, r in reasons]
        return res
    if purpose == "morning":
        rest = [r for k, r in reasons if k != TIME_REASON]
        res["reasons"] = rest
        res["action"] = "DRAFT" if rest else "LATER"
        return res
    res["reasons"] = [r for _, r in reasons]
    res["action"] = "DRAFT" if reasons else "SEND"
    return res


# ---------------------------------------------------------------- payloads and guards
def guard_to(to, cfg=None):
    """Hard guard: in TESTING a send may go ONLY to the test recipient. Raises otherwise."""
    cfg = cfg or R.load_mode()
    got = addrs(to if isinstance(to, str) else ",".join(to or []))
    if not got:
        raise FollowupError("No recipient: nothing sent.")
    if cfg["mode"] == "TESTING" and got != [cfg["test_recipient"].lower()]:
        raise FollowupError(f"TESTING mode: an automatic send may go only to {cfg['test_recipient']}. "
                            f"Refused: {', '.join(got)}. Nothing sent.")
    if cfg["mode"] not in ("TESTING", "LIVE"):
        raise FollowupError("Unknown mode: nothing sent.")
    return True


def build_message(item, rfq, vline, now, cfg=None, sender_name=""):
    """The fixed follow-up template, wrapped by the mode rules (make_drafts._wrap + check)."""
    import make_drafts as MD
    cfg = cfg or R.load_mode()
    now = now.astimezone(IST)
    k = item["follow_up"]
    nd = W.add_working_days(now.date(), 1)
    v = {"contact_person": vline.get("Contact Person", "")}
    subj = f"Re: {rfq['RFQ ID']} | Request for Quotation: {rfq['Item / Spec']} | Prakash Industries"
    sent_on = vline.get("RFQ Sent On") or (item.get("original_sent_at") or "")[:10]
    body = MD.followup_body(cfg, rfq, v, k, sent_on, nd, sender_name or rfq.get("Buyer (owner)", ""))
    msg = MD._wrap(cfg, vendor=vline["Vendor"], email=vline.get("Email"), subject=subj, body=body)
    if msg is None:
        raise FollowupError(f"{vline['Vendor']}: no email on file, so no follow-up can be built.")
    if cfg["mode"] == "LIVE":
        msg["to"] = item.get("to") or msg["to"]
    msg.update({"rfq_id": rfq["RFQ ID"], "follow_up": k, "deadline": nd.isoformat(),
                "replyToMessageId": item.get("reply_to_message_id"), "thread_id": item.get("thread_id"),
                "includeQuote": False})
    MD.check(msg, cfg)
    guard_to(msg["to"], cfg)
    return msg


def preflight(item, fresh_sent, now=None, cfg=None):
    """Right before send_email: refuse unless SEND, guard ok, threaded, and follow-up N is not already in Sent."""
    cfg = cfg or R.load_mode()
    now = now_ist(now) if not isinstance(now, dt.datetime) else now
    if item.get("action") != "SEND":
        raise FollowupError(f"{item.get('vendor')}: the plan says {item.get('action')}, not SEND. Nothing sent.")
    msg = item.get("message") or {}
    guard_to(msg.get("to"), cfg)
    if msg.get("to") != item.get("to"):
        raise FollowupError("The message To differs from the planned To. Nothing sent.")
    if not msg.get("replyToMessageId"):
        raise FollowupError("No original RFQ message to reply to (the follow-up must go in the RFQ thread). Nothing sent.")
    if cfg["mode"] == "TESTING" and (not msg["subject"].startswith("[TEST]") or not msg["body"].startswith("[TEST - intended recipient:")):
        raise FollowupError("TESTING mode: [TEST] subject and the intended-recipient line are required. Nothing sent.")
    if FOLLOWUP_MARK not in msg.get("body", "").lower():
        raise FollowupError("The body is not the fixed follow-up template. Nothing sent.")
    if not (WINDOW_START <= now.time().replace(second=0, microsecond=0) <= WINDOW_END) or not W.is_working_day(now.date()):
        raise FollowupError(f"Outside sending hours or not a working day ({stamp(now)}). Nothing sent.")
    if fresh_sent is None:
        raise FollowupError("Sent mail was not re-checked just before sending. Nothing sent.")
    vline = item["vline"]
    ev = sent_evidence(item["rfq_id"], vline, fresh_sent, cfg)
    if len(ev["followups"]) >= item["follow_up"]:
        raise FollowupError(f"Follow-up {item['follow_up']} to {item['vendor']} is already in Sent. Not sent again.")
    if any((parse_ts(m.get("date")) or now).date() == now.date() for m in ev["followups"]):
        raise FollowupError(f"A follow-up already went to {item['vendor']} today. Not sent again.")
    if ev["original"] is None or ev["original"].get("message_id") != msg["replyToMessageId"]:
        raise FollowupError("The original RFQ in Sent does not match the planned thread. Nothing sent.")
    return {"to": msg["to"], "from": msg["from"], "subject": msg["subject"], "body": msg["body"],
            "replyToMessageId": msg["replyToMessageId"], "includeQuote": False}


def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def vl_row_number(vendors_csv, rfq_id, vendor):
    rows = R.read_csv(vendors_csv)
    R.check_header("Vendor Lines", rows[0])
    for n, r in enumerate(rows[1:], start=2):
        if r and r[0].strip() == rfq_id and len(r) > 2 and r[2].strip() == vendor:
            return n, dict(zip(R.VL_COLS, (r + [""] * len(R.VL_COLS))[:len(R.VL_COLS)]))
    raise FollowupError(f"{vendor} / {rfq_id} is not in Vendor Lines.")


def cells_for(row_no, updates):
    return [{"cell": f"{col_letter(R.VL_COLS.index(c))}{row_no}", "column": c, "value": R.clean(v)} for c, v in updates.items()]


def record(item, vendors_csv, sent_message_id, now=None):
    """Cells to write in Vendor Lines after a successful automatic send."""
    now = now_ist(now) if not isinstance(now, dt.datetime) else now
    n, cur = vl_row_number(vendors_csv, item["rfq_id"], item["vendor"])
    k = item["follow_up"]
    nd = W.add_working_days(now.date(), 1).isoformat()
    note = f"auto-sent {stamp(now)} (follow-up {k}, message {sent_message_id})"
    rem = (cur["Remarks"] + " | " if cur["Remarks"] else "") + note
    up = {"Quote Status": f"Follow-up {k}", "Follow-up Count": str(k), "Last Follow-up": now.date().isoformat(),
          "Response Due": nd, "Next Action": "Await quotation", "Next Action Date": nd, "Remarks": rem,
          "Last Updated": now.strftime("%Y-%m-%d %H:%M"), "Updated By": "Grok Bot"}
    return {"rfq_id": item["rfq_id"], "vendor": item["vendor"], "row": n, "cells": cells_for(n, up), "log": note}


def sent_sync(rfqs, vendors_csv, sent, now=None, cfg=None):
    """Register cells to write for what is now visible in Sent: original RFQ -> 'RFQ sent' (+ RFQ Sent On, thread,
    a later Response Due if it went out on/after the written deadline); follow-ups sent by a person -> count/status."""
    cfg = cfg or R.load_mode()
    now = now_ist(now) if not isinstance(now, dt.datetime) else now
    rows = R.read_csv(vendors_csv)
    R.check_header("Vendor Lines", rows[0])
    out, rfq_stage = [], {}
    hdrs = {r["RFQ ID"]: r for r in rfqs}
    for n, raw in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in raw):
            continue
        v = dict(zip(R.VL_COLS, [c.strip() for c in (raw + [""] * len(R.VL_COLS))[:len(R.VL_COLS)]]))
        hdr = hdrs.get(v["RFQ ID"])
        if not hdr or hdr["Status"] not in ("Open", "Final"):
            continue
        ev = sent_evidence(v["RFQ ID"], v, sent, cfg)
        up, notes = {}, []
        o = ev["original"]
        if o and v["Quote Status"] == "Not sent":
            when = parse_ts(o.get("date")) or now
            up.update({"Quote Status": "RFQ sent", "RFQ Sent On": when.date().isoformat(),
                       "Mail Thread ID": o.get("thread_id") or v["Mail Thread ID"], "Next Action": "Await quotation"})
            rd = d(v["Response Due"])
            if not rd or when.date() >= rd:
                nd = W.add_working_days(when.date(), 2)
                up["Response Due"] = nd.isoformat()
                notes.append(f"RFQ seen in Sent {stamp(when)}, on/after the written deadline {rd or '(blank)'}: "
                             f"Response Due moved to {nd.isoformat()}")
            up["Next Action Date"] = up.get("Response Due", v["Response Due"])
            if hdr["Stage"] == "Preliminary":
                rfq_stage[v["RFQ ID"]] = "RFQ sent"
        reg_n = int(v["Follow-up Count"] or 0)
        if len(ev["followups"]) > reg_n and v["Quote Status"] not in ("Quote received",) and not v["Quote Status"].startswith("Closed"):
            k = min(len(ev["followups"]), MAX_FOLLOWUPS)
            last = parse_ts(ev["followups"][k - 1].get("date")) or now
            nd = W.add_working_days(last.date(), 1).isoformat()
            up.update({"Follow-up Count": str(k), "Last Follow-up": last.date().isoformat(), "Response Due": nd,
                       "Next Action": "Await quotation", "Next Action Date": nd})
            if v["Quote Status"] != "Promised":
                up["Quote Status"] = f"Follow-up {k}"
            notes.append(f"follow-up {k} seen in Sent {stamp(last)}")
        if up:
            if notes:
                up["Remarks"] = (v["Remarks"] + " | " if v["Remarks"] else "") + "; ".join(notes)
            up["Last Updated"] = now.strftime("%Y-%m-%d %H:%M")
            up["Updated By"] = "Grok Bot"
            out.append({"rfq_id": v["RFQ ID"], "vendor": v["Vendor"], "row": n, "cells": cells_for(n, up)})
    return {"vendor_lines": out, "rfqs_stage": [{"rfq_id": k, "Stage": s} for k, s in rfq_stage.items()]}


# ---------------------------------------------------------------- plan
def plan(rfqs, vlines, now, sent=None, inbox=None, unmatched=None, drafts=None, control_rows=None, cfg=None,
         purpose="send", sender_name="", owner=None):
    cfg = cfg or R.load_mode()
    now = now_ist(now) if not isinstance(now, dt.datetime) else now
    ctrl = control_state(control_rows or [])
    gate = "OPEN"
    why = []
    if not W.is_working_day(now.date()):
        gate, why = "CLOSED", [f"{now:%A %d %b %Y} is not a working day ({W.holiday_name(now.date()) or 'Sunday'})"]
    elif purpose == "send" and not (WINDOW_START <= now.time().replace(second=0, microsecond=0) <= WINDOW_END):
        gate, why = "CLOSED", [f"outside sending hours 10:00-17:00 IST (now {now:%H:%M})"]
    items = []
    for r in rfqs:
        if owner and r["Buyer (owner)"] != owner:
            continue
        for v in sorted((x for x in vlines if x["RFQ ID"] == r["RFQ ID"]), key=lambda x: int(x["#"] or 99)):
            it = decide(r, v, now, sent, inbox, unmatched, drafts, ctrl, cfg, purpose, vlines)
            if it["action"] == "NONE":
                continue
            it["vline"] = v
            if it["action"] in ("SEND", "DRAFT", "LATER"):
                try:
                    it["message"] = build_message(it, r, v, now, cfg, sender_name)
                except (FollowupError, R.RegisterError) as e:
                    it["action"] = "DRAFT" if it["action"] != "DRAFT" else it["action"]
                    it["reasons"].append(str(e))
                    it["message"] = None
            items.append(it)
    return {"now": stamp(now), "mode": cfg["mode"], "purpose": purpose, "gate": gate, "gate_reasons": why,
            "auto_follow_up": "ON" if ctrl["auto"] else "OFF", "items": items,
            "counts": {a: sum(i["action"] == a for i in items) for a in ("SEND", "LATER", "DRAFT", "HOLD", "CLOSE_PROPOSE")}}


def auto_sent_log(vlines, since_date):
    """[(stamp, rfq, vendor)] for every 'auto-sent <YYYY-MM-DD HH:MM> IST' in Remarks on/after since_date."""
    out = []
    for v in vlines:
        for s in AUTO_SENT_RE.findall(v.get("Remarks") or ""):
            if dt.date.fromisoformat(s[:10]) >= since_date:
                out.append((s + " IST", v["RFQ ID"], v["Vendor"]))
    return sorted(out)


def load_json(p):
    if not p:
        return None
    return json.load(open(p, encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    for k in ("rfqs", "vendors", "unmatched", "out"):
        p.add_argument("--" + k, required=True)
    for k in ("control", "sent", "inbox", "drafts", "holidays", "now", "sender-name", "owner"):
        p.add_argument("--" + k)
    p.add_argument("--purpose", choices=["send", "morning"], default="send")
    p = sub.add_parser("preflight"); p.add_argument("--item", required=True); p.add_argument("--sent", required=True); p.add_argument("--now")
    p.add_argument("--holidays")
    p = sub.add_parser("record"); p.add_argument("--item", required=True); p.add_argument("--vendors", required=True)
    p.add_argument("--sent-id", required=True); p.add_argument("--now"); p.add_argument("--holidays")
    p = sub.add_parser("sent-sync"); p.add_argument("--rfqs", required=True); p.add_argument("--vendors", required=True)
    p.add_argument("--sent", required=True); p.add_argument("--holidays"); p.add_argument("--now"); p.add_argument("--out")
    p = sub.add_parser("guard"); p.add_argument("--to", required=True)
    a = ap.parse_args()
    try:
        if getattr(a, "holidays", None):
            for w in W.use_sheet(a.holidays):
                print("Note (Holidays tab differs from the built-in list): " + w, file=sys.stderr)
        if a.cmd == "plan":
            res = plan(R.records(a.rfqs, "RFQs"), R.records(a.vendors, "Vendor Lines"), now_ist(a.now),
                       load_json(a.sent), load_json(a.inbox), R.records(a.unmatched, "Unmatched Replies"),
                       load_json(a.drafts), read_control(a.control), None, a.purpose, a.sender_name or "", a.owner)
            json.dump(res, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            print(f"{res['now']} mode {res['mode']} purpose {res['purpose']} gate {res['gate']} "
                  f"auto follow-up {res['auto_follow_up']}: " + ", ".join(f"{k} {v}" for k, v in res["counts"].items()))
            for g in res["gate_reasons"]:
                print("Gate closed: " + g)
            for i in res["items"]:
                print(f"- {i['action']}: {i['rfq_id']} {short(i['vendor'])} follow-up {i['follow_up']}"
                      + (f" ({'; '.join(i['reasons'])})" if i["reasons"] else ""))
        elif a.cmd == "preflight":
            payload = preflight(load_json(a.item), load_json(a.sent), now_ist(a.now))
            print(json.dumps(payload, ensure_ascii=False, indent=1))
        elif a.cmd == "record":
            print(json.dumps(record(load_json(a.item), a.vendors, a.sent_id, now_ist(a.now)), ensure_ascii=False, indent=1))
        elif a.cmd == "sent-sync":
            res = sent_sync(R.records(a.rfqs, "RFQs"), a.vendors, load_json(a.sent), now_ist(a.now))
            if a.out:
                json.dump(res, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif a.cmd == "guard":
            guard_to(a.to)
            print(f"OK: a send to {a.to} is allowed in mode {R.load_mode()['mode']}.")
    except (FollowupError, R.RegisterError, W.HolidayTableMissing, ValueError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
