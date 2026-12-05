#!/usr/bin/env python3
"""
9 AM morning check (Phase 1): reads the RFQ Register tabs (CSV exports) and prints
  1. the summary to post, grouped by owner buyer, and
  2. (--drafts-out) the follow-up drafts to prepare (never sent), as JSON.
  3. (--unsent-drafts) every RFQ and follow-up draft still sitting in automation@ Drafts, listed as
     "Still in Drafts – please send", grouped by owner. Match on the RFQ ID in the subject.
It never builds a final comparison and never changes a status by itself; it only proposes. It never sends.
Sending rule (5 Dec 2026): RFQ and clarification emails are drafts only. Follow-up 1 and 2 are sent automatically by the
10:30 follow-up sender (scripts/auto_followup.py) only when every condition holds; this 9 AM check runs before the
10:00-17:00 window, so it lists those as "will be sent automatically at 10:30 if still eligible" (LATER) and prepares
drafts, with the reasons, only for follow-ups that cannot go automatically (DRAFT).
'RFQ sent' and follow-up counts are set only when the message is SEEN IN SENT (auto_followup.py sent-sync), never
when a draft is created. Give --sent (Sent mail), --inbox (replies) and --control (Control tab) for the full check;
without --sent every due follow-up becomes a draft ("Sent mail was not checked").

Rules (working days = Mon-Sat minus GoI gazetted holidays, scripts/workdays.py); the decision is auto_followup.decide:
  RFQ sent (seen in Sent) + Response Due passed (not promised) -> follow-up 1 (LATER = automatic at 10:30, or DRAFT + why)
  Promised    + Promised Date passed, still no quote          -> follow-up N+1 (LATER = automatic at 10:30, or DRAFT + why)
              (a pure promise does not block; a quote, question or decline does; a second promise replaces the promised date)
  Follow-up 1 + (Last Follow-up + 1 working day) passed        -> follow-up 2 (LATER or DRAFT), the last one
  Follow-up 2 + (Last Follow-up + 1 working day) passed        -> propose Closed-No response (owner confirms)
  every line quoted or closed, not yet Final                   -> "ready for the final comparison" (owner asks for it)
  contact not verified (Contact Verified = N) and a follow-up is due -> call to confirm
  Unmatched Replies with Status 'Waiting for owner'            -> "ask <owner>"
  'auto-sent <date time> IST' notes in Remarks since the previous working day -> "Sent automatically" section

Skips days that are not working days: Sundays and every date in the Holidays tab (--holidays "Holidays.csv", the
Register's Holidays tab exported as CSV; the tab is the list the team edits). On such a day it prints one line and stops.
Mode (config/mode.json): in TESTING the drafts go to the test recipient only; the summary says so.

Usage: morning_summary.py --rfqs RFQs.csv --vendors "Vendor Lines.csv" --unmatched "Unmatched Replies.csv"
                          --today 2026-12-14 --holidays Holidays.csv [--owner "Ravi Kumar"]
                          [--drafts-out drafts.json] [--unsent-drafts unsent.json]
                          [--sent sent.json] [--inbox inbox.json] [--control Control.csv] [--now "YYYY-MM-DD HH:MM"]
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import register as R
import workdays as W
import auto_followup as AF


def d(s):
    s = (s or "").strip()[:10]
    if not s:
        return None
    for f in ("%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s if "%b" not in f else (s + "")[:11].strip(), f).date()
        except ValueError:
            pass
    return None


def fmt(x):
    return x.strftime("%d %b") if x else "-"


ID_RE = __import__("re").compile(r"RFQ-[A-Z]{2,6}-[A-Z]{3}-\d{8}(?:-(?:[2-9]|[1-9]\d))?(?![\d-])")


def parse_unsent(unsent):
    """Group drafts still in the mailbox Drafts folder by RFQ ID. A subject starting with
    [TEST] Re: / Re: is a follow-up draft; otherwise it is an original RFQ draft."""
    by = {}
    if not unsent or not isinstance(unsent, (list, tuple)):
        return by
    for dft in unsent:
        if isinstance(dft, str):
            dft = {"subject": dft}
        if not isinstance(dft, dict):
            continue
        subj = dft.get("subject") or ""
        ids = ID_RE.findall(subj)
        if not ids:
            continue
        rid = ids[0]
        bare = __import__("re").sub(r"(?i)^\[test\]\s*", "", subj).lstrip()
        is_fu = bare.lower().startswith("re:")
        by.setdefault(rid, {"rfq": [], "followup": []})[("followup" if is_fu else "rfq")].append(dft)
    return by


def attribute(dft, vs):
    """Which vendor line a draft in Drafts belongs to: '| for <short name>' in the subject (TESTING), the To address
    (LIVE), or the '[TEST - intended recipient: <vendor>' line. None when it cannot be told."""
    subj = (dft.get("subject") or "") if isinstance(dft, dict) else str(dft)
    text = " ".join(str(dft.get(k) or "") for k in ("snippet", "body")) if isinstance(dft, dict) else ""
    to = ((dft.get("to") or "") if isinstance(dft, dict) else "").lower()
    for v in vs:
        short = v["Vendor"].split(" (")[0]
        if subj.rstrip().endswith("| for " + short) or ("intended recipient: " + v["Vendor"]).lower() in text.lower():
            return v["Vendor"]
        if v["Email"] and v["Email"].lower() in to:
            return v["Vendor"]
    return None


def analyse(rfqs, vlines, unmatched, today, owner=None, unsent=None, sent=None, inbox=None, control=None,
            now=None, cfg=None):
    """control = Control tab rows (list of dicts) or None (= Auto follow-up OFF). now defaults to today 09:00 IST."""
    cfg = cfg or R.load_mode()
    ctrl = AF.control_state(control or [])
    now = now or dt.datetime.combine(today, dt.time(9, 0), AF.IST)
    sent_mail = sent
    by_owner, drafts = {}, []
    for r in rfqs:
        if r["Status"] not in ("Open", "Final"):
            continue
        if owner and r["Buyer (owner)"] != owner:
            continue
        o = by_owner.setdefault(r["Buyer (owner)"] or "(no owner)", {"lines": [], "calls": [], "drafts": 0, "unsent": [], "auto": 0})
        waiting = parse_unsent(unsent).get(r["RFQ ID"], {"rfq": [], "followup": []})
        vs = [v for v in vlines if v["RFQ ID"] == r["RFQ ID"]]
        short = lambda n: n.split(" (")[0]
        rfq_wait = {}      # vendor -> True for original RFQ drafts still unsent; None key = could not be attributed
        fu_wait, clar_wait, fu_unknown = [], [], 0
        for x in waiting["rfq"]:
            rfq_wait[attribute(x, vs)] = True
        for x in waiting["followup"]:
            who = attribute(x, vs)
            vl = next((v for v in vs if v["Vendor"] == who), None)
            if vl is None:
                fu_unknown += 1
            elif vl["Quote Status"] == "Quote received":
                clar_wait.append(short(who))          # a reply to a vendor who already quoted = clarification
            else:
                fu_wait.append(short(who))
        if waiting["rfq"] or waiting["followup"]:
            bits = []
            if waiting["rfq"]:
                names = [short(n) for n in rfq_wait if n]
                bits.append(f"{len(waiting['rfq'])} RFQ draft(s)" + (f" ({', '.join(names)})" if names else ""))
            if fu_wait or fu_unknown:
                bits.append(f"{len(fu_wait) + fu_unknown} follow-up draft(s)" + (f" ({', '.join(fu_wait)})" if fu_wait else ""))
            if clar_wait:
                bits.append(f"{len(clar_wait)} clarification draft(s) ({', '.join(clar_wait)})")
            o["unsent"].append(f"**{r['RFQ ID']}**: {', '.join(bits)} still in Drafts. Please send.")
        q = sum(v["Quote Status"] == "Quote received" for v in vs)
        c = sum(v["Quote Status"].startswith("Closed-") for v in vs)
        sent = sum(v["Quote Status"] != "Not sent" for v in vs)
        head = f"**{r['RFQ ID']}** ({r['Item / Spec']}, {r['City']}): {q} of {len(vs)} quoted, {c} closed"
        if r["Status"] == "Final":
            o["lines"].append(f"{head}. Final comparison built" + (f" on {fmt(d(r['Final On']))}" if d(r['Final On']) else "")
                             + ": waiting for your supplier choice / PO.")
            continue
        if sent == 0 and not any(AF.sent_evidence(r["RFQ ID"], v, sent_mail, cfg)["original"] for v in vs):
            o["lines"].append(f"{head}. " + ("RFQ drafts are in Drafts and not sent yet (see Still in Drafts)."
                                             if waiting["rfq"] else "RFQ drafts have not been created yet."))
            continue
        fu, later, held, due_today, close = [], [], [], [], []
        for v in vs:
            st = v["Quote Status"]
            rd, pd = d(v["Response Due"]), d(v["Promised Date"])
            if st == "RFQ sent" and rd == today:
                due_today.append(v["Vendor"])
            elif st == "Promised" and pd == today:
                due_today.append(v["Vendor"] + " (promised today)")
            x = AF.decide(r, v, now, sent_mail, inbox, unmatched, unsent, ctrl, cfg, "morning", vs)
            if x["action"] == "CLOSE_PROPOSE":
                close.append(v["Vendor"])
            elif x["action"] == "LATER":
                later.append((v, x))
            elif x["action"] == "DRAFT":
                fu.append((v, x))
            elif x["action"] == "HOLD":
                # an RFQ or follow-up draft still in Drafts is covered by "Still in Drafts"; list the other holds
                if not any("in Drafts" in w or "cannot be matched" in w for w in x["reasons"]):
                    held.append(f"{v['Vendor']} (follow-up {x['follow_up']}: {'; '.join(x['reasons'])})")
        line = head + "."
        unsent_v = [v["Vendor"] for v in vs if v["Quote Status"] == "Not sent" and (v["Email"] or v["Phone"])]
        if unsent_v:
            line += f" RFQ not sent yet to {len(unsent_v)}: {', '.join(unsent_v)}."
        if later:
            line += (f" **Will be sent automatically at 10:30 if still eligible ({len(later)}): "
                     + ", ".join(f"{v['Vendor']} (follow-up {x['follow_up']})" for v, x in later) + ".**")
            o["auto"] += len(later)
        if fu:
            line += (f" **Follow-up drafts ready ({len(fu)}), not sent automatically because: "
                     + "; ".join(f"{v['Vendor']} (follow-up {x['follow_up']}: {', '.join(x['reasons']) or 'see register'})"
                                 for v, x in fu) + ". Please review and send.**")
            o["drafts"] += len(fu)
            newdl = W.add_working_days(today, 1)
            for v, x in fu:
                drafts.append({"rfq_id": r["RFQ ID"], "owner": r["Buyer (owner)"], "vendor": v["Vendor"],
                               "to": v["Email"], "contact_person": v["Contact Person"], "follow_up": x["follow_up"],
                               "rfq_sent_on": v["RFQ Sent On"], "new_deadline": newdl.isoformat(),
                               "reply_to_message_id": x.get("reply_to_message_id"), "thread_id": x.get("thread_id"),
                               "reasons": x["reasons"],
                               "subject": f"Re: {r['RFQ ID']} | Request for Quotation: {r['Item / Spec']} | Prakash Industries"})
        for v, x in fu + later:
            if not v["Email"]:
                o["calls"].append(f"{v['Vendor']} ({r['RFQ ID']}): no email on file; call {v['Phone'] or '(no phone either: find a contact)'}")
            elif v["Contact Verified (Y/N)"] != "Y":
                o["calls"].append(f"{v['Vendor']} ({r['RFQ ID']}): contact not confirmed ({v['Contact Source'] or 'source blank'}); "
                                  + (f"call {v['Phone']} to confirm" if v['Phone']
                                     else "no phone found; check the address on their website"))
        if held:
            line += " Follow-up due but held: " + "; ".join(held) + "."
        if due_today:
            line += " Due today: " + ", ".join(due_today) + "."
        if close:
            line += (" No reply after 2 follow-ups: " + ", ".join(close)
                     + ". I suggest 'Closed-No response'; please confirm.")
        pending = [v for v in vs if v["Quote Status"] != "Quote received" and not v["Quote Status"].startswith("Closed-")]
        if not pending and vs:
            line += (f" **Everyone has answered. Ready for the final comparison: say 'build final for {r['RFQ ID']}'.**"
                     if q else " No quotes received; all vendors closed. Re-source or cancel?")
        o["lines"].append(line)
    unp = [u for u in unmatched if u["Status"] == "Waiting for owner"
           and (not owner or owner in u["Owner to Ask"])]
    return by_owner, unp, drafts


def render(by_owner, unp, drafts, today, cfg=None, auto_state=None, auto_sent=None):
    """auto_state: 'ON'/'OFF' from the Control tab (None = not read). auto_sent: [(stamp, rfq, vendor)] sent
    automatically since the last check (from the 'auto-sent' notes in Vendor Lines › Remarks)."""
    cfg = cfg or R.load_mode()
    where = (f"in {cfg['sender_from']} Drafts, addressed to {cfg['test_recipient']} only (TESTING mode: nothing goes to real vendors)"
             if cfg["mode"] == "TESTING" else f"in {cfg['sender_from']} Drafts, From {cfg['sender_from']}")
    n_unsent = sum(len(o.get("unsent") or []) for o in by_owner.values())
    n_auto = sum(o.get("auto", 0) for o in by_owner.values())
    out = [f"**Good morning. RFQ check for {today.strftime('%A %d %b %Y')}**"
           + (" [TESTING mode]" if cfg["mode"] == "TESTING" else ""),
           f"Live RFQs: {sum(len(o['lines']) for o in by_owner.values())}. Follow-up drafts to prepare: {len(drafts)}, "
           f"{where}. Drafts still unsent (please send): {n_unsent} RFQ(s). "
           f"Auto follow-up: {auto_state or 'not read (treated as OFF)'}"
           + (f"; {n_auto} follow-up(s) will go automatically at 10:30 if still eligible"
              + (f" (TESTING: to {cfg['test_recipient']} only)" if cfg["mode"] == "TESTING" else "") if n_auto else "")
           + ". RFQ and clarification emails are never sent by the assistant.", ""]
    out.append("### Sent automatically since the last check")
    if auto_sent:
        out += [f"- {s}: {rid}, {v}" for s, rid, v in auto_sent]
    else:
        out.append("- None.")
    out.append("")
    still = [(name, o["unsent"]) for name, o in sorted(by_owner.items()) if o.get("unsent")]
    if still:
        out.append("### Still in Drafts – please send")
        for name, items in still:
            out.append(f"**{name}**")
            out += [f"- {x}" for x in items]
        out.append("")
    for name in sorted(by_owner):
        o = by_owner[name]
        out.append(f"### {name}")
        out += [f"- {x}" for x in o["lines"]]
        out.append("- Calls to make: none." if not o["calls"] else "- Calls to make:")
        out += [f"  - {c}" for c in o["calls"]]
        out.append("")
    out.append("### Replies I could not place")
    if not unp:
        out.append("- None.")
    for u in unp:
        out.append(f"- {u['From']}, \"{u['Subject']}\", {u['Received']}. {u['What We Know']} "
                   f"Candidates: {u['Candidate RFQs']}. **Ask {u['Owner to Ask']}**: only the RFQ's owner can confirm.")
    out.append("")
    out.append("*The final comparison is never built by this check. Say \"build final for <RFQ ID>\" when ready.*")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rfqs", required=True); ap.add_argument("--vendors", required=True)
    ap.add_argument("--unmatched", required=True); ap.add_argument("--today", required=True)
    ap.add_argument("--owner"); ap.add_argument("--drafts-out"); ap.add_argument("--holidays")
    ap.add_argument("--sent", help="JSON list of Sent messages with the RFQ ID (search_emails in:sent + read_email bodies)")
    ap.add_argument("--inbox", help="JSON list of inbox messages that may be replies (see docs)")
    ap.add_argument("--control", help="the Control tab as CSV (Setting, Value, RFQ ID, Vendor, Set By, Set On, Note)")
    ap.add_argument("--now", help="YYYY-MM-DD HH:MM IST (default: --today 09:00)")
    ap.add_argument("--unsent-drafts", help="JSON list of drafts still in the mailbox (from list_drafts); subjects are matched on RFQ ID")
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.today)
    if a.holidays:
        for w in W.use_sheet(a.holidays):
            print("Note (Holidays tab differs from the built-in list): " + w, file=sys.stderr)
    if not W.is_working_day(today):
        why = W.holiday_name(today) or "Sunday"
        print(f"No morning check on {today.strftime('%A %d %b %Y')}: not a working day ({why}).")
        if a.drafts_out:
            json.dump([], open(a.drafts_out, "w"))
        return
    unsent = json.load(open(a.unsent_drafts, encoding="utf-8")) if a.unsent_drafts else []
    sent = json.load(open(a.sent, encoding="utf-8")) if a.sent else None
    inbox = json.load(open(a.inbox, encoding="utf-8")) if a.inbox else None
    control = AF.read_control(a.control) if a.control else None
    now = AF.now_ist(a.now) if a.now else None
    vls = R.records(a.vendors, "Vendor Lines")
    by_owner, unp, drafts = analyse(R.records(a.rfqs, "RFQs"), vls, R.records(a.unmatched, "Unmatched Replies"),
                                    today, a.owner, unsent, sent, inbox, control, now)
    # auto-sends since the previous working day's check
    prev = today - dt.timedelta(days=1)
    while not W.is_working_day(prev):
        prev -= dt.timedelta(days=1)
    auto_state = ("ON" if AF.control_state(control)["auto"] else "OFF") if control is not None else None
    print(render(by_owner, unp, drafts, today, auto_state=auto_state, auto_sent=AF.auto_sent_log(vls, prev)))
    if a.drafts_out:
        json.dump(drafts, open(a.drafts_out, "w"), indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
