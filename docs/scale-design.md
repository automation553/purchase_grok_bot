# Scale design (as built in Phase 1, 5 Dec 2026)

Designed for about 5 new RFQs a day over 3 months, which is 300-400 RFQs with 60-100 open at once. There are several buyers on one shared account. The mailbox is automation@prakash.com, which is the From and Reply-to address on every vendor email while the alias is not ready (config/mode.json). purchase@ has been dropped.

**Single source of truth.** The RFQ Register Google Sheet (Purchase/RFQ Register) holds everything.
- RFQs: one row per RFQ.
- Vendor Lines: one row per RFQ × vendor, with the same columns as the RFQ Tracker.
- Item Lines and Prices: Sheet 1 needs the items and per-item prices, together with their size/GST flags.
- Unmatched Replies: replies waiting for an owner.

Each RFQ's xlsx is **output only**, rebuilt from the sheet with `register.py to-build`, `build_sheet.py` and `verify_against_template.py`. Because nobody edits the xlsx, there are no lock, sync or conflict rules, and no "value I saw" check.

**Safety on writes.** The header order is checked before every write; on a mismatch the write is refused and the differences are reported. Values are cleaned so that no cell ever holds None, nan or null, and there is a none-check on the CSVs and the xlsx. The count columns are formulas, so they stay live.

**IDs and duplicates.** Each RFQ gets an ID of the form RFQ-<ITEM 2-6>-<CITY 3>-<YYYYMMDD>, plus -2, -3 on a collision. The duplicate check flags any Open or Final RFQ in the same city within 14 days that has the same item code (unless the sizes differ) or a similar spec (token overlap of 0.5 or more).

**Reply matching.** `match_replies.py` applies a fixed decision table: an ID in the subject, then a forwarded ID, then the Gmail thread, then sender plus item. Anything uncertain goes to the RFQ owner: only the owner confirms an unplaced reply.

**Morning check.** At 9 AM on working days, `morning_summary.py` groups RFQs by owner. It lists what is due today, what is overdue, which follow-up drafts are needed (at most 2, with 1 working day each), which calls to make, the unplaced replies ("ask <owner>"), and which RFQs are ready for final. It never sends and never builds a final.

**Load test.** `tests/load_test.py` runs locally on 200 fictional RFQs. All 200 workbooks were built, with 0 failures, in about 15 s. Matching 100 synthetic replies took about 0.25 s, and the morning summary took about 0.02 s.

**Later (not in Phase 1):** bundled follow-ups (one email per vendor across RFQs), a weekly report, automatic archiving to Purchase/Archive/, and the routines themselves. Whether scheduled runs can reach Gmail, Drive and Sheets unattended has to be checked when the routines are created.

**Honest limits.**
- The shared account has no per-buyer login.
- Prices read from PDF or image quotes need the owner's confirmation.
- The holiday list covers only 2026-2027.
- On very busy days the mailbox search runs in batches; if it stops early, the summary says how far it got.
