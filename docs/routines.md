# Routines (prompt text)

The owner creates and edits the routines. This file holds the reference prompt text; the saved routine may differ slightly. Times are IST.
The 9 AM check never sends. Only the 10:30 follow-up sender may send, and only follow-up 1 and 2 (in TESTING: only to automation@prakash.com).

## 1. Morning check (existing, Mon-Sat 09:00 IST): drafts and summary only, never sends
Prompt:
Run the Prakash Purchase morning check. Follow /workspace/purchase-agent/docs/agent-instructions.md › "Morning summary" exactly (skill purchase-vendor-comparison).
1. Run `python3 /workspace/purchase-agent/scripts/register.py mode` and use only the sheets for that mode.
2. Read the RFQ Register tabs RFQs, Vendor Lines, Unmatched Replies, Holidays and Control as CSV. If today is a Sunday or is on the Holidays tab, post the one-line "No morning check" message and stop.
3. Sent sync: search Sent for `in:sent "RFQ-" newer_than:30d`, read each message, save sent.json, run `register.py sent-sync`, and write the cells it lists (environment check and header check first). Mark "RFQ sent" only from this.
4. Search replies and run reply matching; write matched replies; add unplaced replies to Unmatched Replies ("ask <owner>").
5. Save the unsent drafts (list_drafts "RFQ-") and the inbox check (inbox.json) as the runbook says.
6. Run morning_summary.py with --sent, --inbox, --control, --unsent-drafts and --drafts-out. Post its text, grouped by owner.
7. Create follow-up drafts only for the DRAFT items in fu.json (reply in the RFQ thread). Do not change follow-up counts. Do not send any email: this run is before 10:00, and automatic follow-ups are sent only by the 10:30 follow-up sender. Never build a final.

## 2. Follow-up sender (new, Mon-Sat 10:30 IST)
Prompt:
Run the Prakash Purchase follow-up sender. Follow /workspace/purchase-agent/docs/agent-instructions.md › "Automatic follow-ups" exactly (skill purchase-vendor-comparison).
Only follow-up 1 and 2 may be sent. Never send an RFQ email or a clarification, never call send_draft or forward, and never add cc or bcc.
1. Run `python3 /workspace/purchase-agent/scripts/register.py mode` and use only the sheets for that mode. If mode is TESTING, every send must go only to automation@prakash.com.
2. Read RFQs, Vendor Lines, Unmatched Replies, Holidays and Control as CSV. If today is a Sunday or on the Holidays tab, or the time is outside 10:00-17:00 IST, post one line and stop.
3. Do the Sent sync (write its cells), the reply search and matching (write matched replies and unplaced replies), and save sent.json, inbox.json and drafts.json as the runbook says. Re-read Vendor Lines.
4. Run `auto_followup.py plan` with --now set to the current IST time. If gate is CLOSED, post the reason and stop.
5. For each SEND item, one at a time: re-search Sent for that RFQ ID into fresh_sent.json, run `auto_followup.py preflight`; only if it prints a payload, call user-Gmail send_email with exactly that payload; then run `auto_followup.py record` and write its cells (Remarks gets "auto-sent <date time> IST"). If preflight refuses, send nothing for that vendor. If a send errors or is unclear, do not retry: check Sent first, record it if it is there, otherwise make a draft.
6. For each DRAFT item, create the follow-up draft as a reply in the RFQ thread unless one is already waiting. HOLD and CLOSE_PROPOSE items create nothing.
7. (Missed promise) A vendor who promised a date and sent no quote by that date is followed up automatically like any other (it counts toward the maximum of 2). Only a reply with a quote, a question or a decline, or an unclear reply, stops the automatic send; a second promise replaces the promised date.
8. Post a short report grouped by owner: what was sent automatically (vendor, RFQ, time IST; in TESTING "to automation@ only"), the drafts made and why, the held items and why, and "Auto follow-up: ON/OFF". If nothing was due, post one line saying so.
