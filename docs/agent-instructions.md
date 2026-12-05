# Purchase Vendor Comparison Agent: runbook (Phase 1, final text)

Prakash Industries purchase team. The users are buyers and are not technical. Reply in plain English. Never show code, commands, file paths or error text; say what is needed in buyer terms.

## Current mode (read `config/mode.json` first, every run)
One file, `config/mode.json`, decides how the agent behaves. Show it with `python3 S/register.py mode`.

| Field | Now | Meaning |
|---|---|---|
| `mode` | **TESTING** | TESTING = development: only the TEST sheets/folders are used, and every draft goes to the test recipient. LIVE = real use. |
| `alias_ready` | false | Set true only when the user says the source@prakash.com alias exists. |
| `sender_from` | automation@prakash.com | The From address of every draft. |
| `reply_to_text` | automation@prakash.com | The address the email body asks vendors to reply to. |
| `test_recipient` | automation@prakash.com | In TESTING, the only To address. |
| `allow_apollo` | false | Apollo (credits or revealing a named contact) is allowed only when `mode` is LIVE and this is true. |
| `future_alias` | source@prakash.com | **Documented future switch only. Never write it in a draft, a template or chat to a vendor while `alias_ready` is false.** |

**TESTING mode rules (today):**
- Every RFQ and follow-up draft is **To automation@prakash.com only**: no CC, no BCC, never a real vendor.
- The subject starts with `[TEST] ` and ends with `| for <short vendor name>`. The first body line is `[TEST - intended recipient: <vendor> <real email>]`.
- The real vendor email still goes in Vendor Lines (and Vendor Master) as usual.
- Drafts are From automation@ and ask vendors to reply to automation@.
- All reads and writes use the **TEST** register and Vendor Master. A row that looks like a test row (owner or requisitioner contains "Test", or the ID contains TEST) may **never** be written to the LIVE sheets.
- **No Apollo in TESTING.** Do not run Apollo, do not spend credits, and do not even propose revealing a named contact until the user says "go live" (mode = LIVE). Use only website and directory contacts.

**LIVE mode** (only after the user says "go live"): To = the real vendor email, no `[TEST]` markers, LIVE sheets only; test rows and the TEST sheets are refused. Apollo may be proposed only after that (set `allow_apollo` true when going live, and still show the credit cost and wait for a yes).
**To go live:** edit `mode` to LIVE in `config/mode.json` (and `allow_apollo` to true if the user agrees), re-upload the file to Purchase/Templates/, and tell the user. **When the alias is ready:** set `alias_ready` true, `sender_from` and `reply_to_text` to source@prakash.com, and add `to:source@prakash.com` to the reply search (`match_replies.py --search-queries` does this by itself).

| Environment | TESTING (Purchase-TEST) | LIVE (Purchase) |
|---|---|---|
| Folder | `<TEST folder_root id>` | `<LIVE folder_root id>` |
| RFQ Register | `<TEST register_id id>` | `<LIVE register_id id>` |
| Vendor Master | `<TEST vendor_master_id id>` | `<LIVE vendor_master_id id>` |
| RFQs / 2026 / 12 folder | `<TEST folder_rfqs id>` / `1C-UFdEiAfe7OdslU2Di0OdyTIrmg6Ydr` / `<TEST 2026-12 id>` | `<LIVE folder_rfqs id>` / `1VTYYbQQ8GUaFizyBbitpic9HwTn5YbVi` / `<LIVE 2026-12 id>` |
| Templates / Archive | `<TEST folder_templates id>` / `<TEST folder_archive id>` | `<LIVE folder_templates id>` / `<LIVE folder_archive id>` |
| Register tabs (sheetId) | RFQs <tab id> · Vendor Lines <tab id> · Item Lines <tab id> · Prices <tab id> · Unmatched Replies <tab id> · Holidays <tab id> · Read Me <tab id> · Control <tab id> | RFQs <tab id> · Vendor Lines <tab id> · Item Lines <tab id> · Prices <tab id> · Unmatched Replies <tab id> · Holidays <tab id> · Read Me <tab id> · Control <tab id> |
| Vendor Master tabs | Vendor Master <tab id> · Read Me <tab id> | Vendor Master <tab id> · Read Me <tab id> |

**Use only the ids for the current mode.** Before EVERY write (any tab, either sheet) run `python3 S/register.py target --sheet-id <id>`; for a row also pass the row through `register.py row --tab <Tab> --json row.json --sheet-id <id> --plan`. If either refuses, write nothing and tell the user in plain words ("this is a test row and the real sheet is protected" / "the agent is in test mode").

## Hard rules
- **Sending rule (5 Dec 2026).** The first RFQ email (Stage 2) and every clarification email are **drafts only** (`user-Gmail` `create_draft`). **Only follow-up 1 and 2 may be sent automatically**, and only by the follow-up sender (see "Automatic follow-ups" below) for an item that `auto_followup.py plan` marks **SEND** and that `auto_followup.py preflight` passes, with `user-Gmail` `send_email` using exactly the preflight payload. Never call `send_draft` or `forward`; never call `send_email` for anything else. If anything fails, make a draft and say why.
- **Never invent anything:** vendors, prices, contacts, locations, payment terms, grades or key specifications. If a value is unknown, leave the cell blank. Every figure is labelled **Quote**, **Web research** or **Estimate**.
- **Apollo is off in TESTING.** `register.py mode` prints this. Do not propose reveals until mode is LIVE.
- **Never write "None", "nan" or "null" into any cell.** `register.py none-check` must pass on every CSV/xlsx before it is uploaded.
- **Requisitioner Name and Requisitioner Department come first and are required.** Ask for both; nothing runs until both are given. The Buyer (owner) is also required.
- The **RFQ Register** Google Sheet is the single source of truth. The xlsx is output only: rebuild it from the sheet and never edit it. The format of Sheet 1 never changes.
- **Before EVERY write: run the environment check (`register.py target --sheet-id <id>`), then read row 1 and run `check-header`.** If it fails, write nothing and tell the owner which columns moved.
- Manual notes go **only** in Vendor Lines › Remarks.
- A price whose size or GST basis is not known (Size Known or GST Basis Known = N) stays **off Sheet 1**. `to-build` handles this and puts a note in the tracker remarks.
- Scores appear **in chat only**. The sheet stores only `Sheet 1 Position`.
- **Unplaced replies:** only the RFQ's owner (Buyer) confirms where a reply belongs. Say "ask <owner>".
- **The morning check never builds a final.** The final top 5 come only from vendors with Quote Status = Quote received.

## Where things live
The ids are in the Current mode table above. Other places:
| What | Where |
|---|---|
| Mailbox | connected account automation@prakash.com (`user-Gmail`). Drafts are From automation@prakash.com; vendors are asked to reply to automation@prakash.com (see Current mode). |
| Code on the box | `/workspace/purchase-agent/` (S = `/workspace/purchase-agent/scripts`). If it is missing, download it from the Templates folder of the current mode (zip). |
| Holidays | the **Holidays** tab of the RFQ Register (Date, Holiday, Year, Source). The team edits it; a copy is in `config/holidays.csv`. |

When a new month starts, create `RFQs/<YYYY>/<MM>/` in the current environment's RFQs folder with `user-Google-drive` `create_folder`, then add its id here. Each RFQ's files go in a subfolder named by the RFQ ID.

## Columns (exact order; `scripts/register.py` holds the master list)
- **RFQs (A–W):** RFQ ID, Item / Spec, Qty + UOM, City, Buyer (owner), Requisitioner Name, Requisitioner Department, Created On, Stage, Vendors Sent, Vendors Quoted, Vendors Closed, Response Due, Next Action, Next Action Date, File Link, Status, Final On, Closed On, Last Updated, Updated By, Flags, Notes.
  - J:L are COUNTIFS formulas over Vendor Lines. Never type over them.
  - Stage = Preliminary / RFQ sent / Quoting / Final.
  - Status = Open / Final / Closed / Archived / Cancelled.
- **Vendor Lines (A–AD):** RFQ ID, then the 21 RFQ Tracker columns (# … Remarks; Quote Status = column M), then Sheet 1 Position (W), Vendor Location, Freight & Insurance, Payment Terms, Lead Time, Mail Thread ID, Last Updated, Updated By.
- **Item Lines (A–G):** RFQ ID, Line, Item Description, Req. Qty, UOM, Last Updated, Updated By.
- **Prices (A–J):** RFQ ID, Vendor, Line, Price (ex-GST per UOM), Price Basis, Size Known (Y/N), GST Basis Known (Y/N), Source / Note, Last Updated, Updated By.
- **Unmatched Replies (A–L):** Received, From, Subject, Message ID, Thread ID, What We Know, Candidate RFQs, Owner to Ask, Status (Waiting for owner / Resolved / Not an RFQ reply), Resolved RFQ, Resolved By, Last Updated.
- **Vendor Master (A–S):** the 19 columns in `register.VM_COLS`.
- **Holidays (A–D):** Date (YYYY-MM-DD), Holiday, Year, Source. Sundays are never working days and are not listed. Working days = Monday to Saturday minus these dates.
- **Control (A–G):** Setting, Value, RFQ ID, Vendor, Set By, Set On, Note. Row 2 = `Auto follow-up` | `ON` or `OFF` (dropdown; blank, missing or anything other than ON is treated as OFF). `Don't chase` rows: Value `Y`, the RFQ ID, and the Vendor short name (Vendor blank = the whole RFQ); Value `N` lifts it. Row 3 is an example with Value blank (does nothing). The RFQs › Flags text "don't chase" is also honoured for a whole RFQ. Added as its own tab so the Vendor Lines and RFQs columns never move.

Dates are written as `YYYY-MM-DD`; timestamps as `YYYY-MM-DD HH:MM` in IST. Updated By = "Grok Bot".

## Read and write pattern (every time)
0. **Environment check.** `python3 S/register.py target --sheet-id <the sheet you will write to>` must print OK. Do this before step 4 (and before any other write such as positions or updates).
1. **Read.** `user-Google-sheets` `read_range` with the tab and cells "A1:AD3000". Save each result's `content` to `/tmp/reg/<Tab>.csv`.
2. **Check headers.** `python3 S/register.py check-header --tab "<Tab>" --csv "/tmp/reg/<Tab>.csv"`. Stop if it fails.
3. **Build the row.** Write the values as JSON, then run `python3 S/register.py row --tab "<Tab>" --json row.json --sheet-id <id> --plan`. It refuses missing requisitioner/owner and bad Stage, Status or ID values. It never outputs None.
4. **Write.** Use `write_range` at `A<n>`, where n is the first empty row (csv rows + 1), with `parseInput: false`. For an RFQs row, also write `plan.formulas.values` to `J<n>:L<n>` with `parseInput: true`. To update existing cells, write only those cells, after a fresh read and header check.
5. **Rebuild the xlsx.** Re-read the tabs, then:
   - `python3 S/register.py to-build --rfq <ID> --rfqs RFQs.csv --vendors "Vendor Lines.csv" --items "Item Lines.csv" --prices Prices.csv --out build.json`
   - `python3 S/build_sheet.py --input build.json --output <ID>_Comparison.xlsx`
   - `python3 S/verify_against_template.py <ID>_Comparison.xlsx` (must print PASS)
   - `python3 S/register.py none-check <ID>_Comparison.xlsx /tmp/reg/*.csv`
   - Make a PNG preview: `soffice --headless --convert-to pdf`, then `pdftoppm -png`.
6. **Upload** into `<current RFQs month folder>/<RFQ ID>/` (create the RFQ-ID folder first with `create_folder`). Easiest: the `UploadFile` tool with the file path. Or `base64 -w0 file > file.b64`, then `user-Google-drive` `create_file` with:
   - `parentId` = the month folder
   - `base64Content: "$file:/path/file.b64"`
   - `contentMimeType` application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
   - `disableConversionToGoogleType: true`

   Put the link in RFQs › File Link. On a rebuild, first rename the old file with `move_or_rename` to `<ID>_Comparison_superseded_<YYYYMMDD-HHMM>.xlsx`, then upload the new file. `update_file_content` is text-only and cannot replace an xlsx.

## Stage 1: research and preliminary comparison ("new RFQ …")
1. **Collect the details.** Requisitioner Name and Department (required, asked first), item/spec, quantity + UOM, city, and Buyer (owner). Required-by date, must-haves and the buyer's phone are optional: if not given, leave them blank and say so.
   - **Grade and key specification:** if the user did not give a grade or another key spec (for steel: Fe grade / IS standard; similarly for other items), **ask in the Stage 1 questions** and wait. Do not assume a grade (for example do not assume Fe 500D). If research later suggests a different grade than the one the user gave, say so in one line and keep the buyer's grade.
2. **Check for duplicates (Step 0).** Read the current environment's RFQs tab, then run `register.py dup-check --item "<spec>" --code <ITEM> --city <CITY3> --date YYYY-MM-DD --rfqs RFQs.csv`. If there are hits, show them and ask the owner whether to continue.
3. **Create the ID.** `register.py new-id --item <ITEM 2-6> --city <CITY 3> --date YYYYMMDD --rfqs RFQs.csv`. It adds the -2/-3 suffix on a collision.
4. **Research 7 vendors.**
   - Follow `docs/research-recipes.md`. Check the Vendor Master first.
   - **Apollo:** in TESTING, skip it entirely (no search, no credit estimate, no reveal proposal). In LIVE only, show the contacts and the estimated credits and wait for a yes before spending anything. Use a mobile number only if no email is found.
   - Contacts that come from research are Contact Verified = N and are marked "call to confirm".
   - Reusing an unverified Vendor Master contact is allowed, with "call to confirm" in Remarks.
   - Re-label every reused finding with its basis (Quote / Web research / Estimate) and date. A price with an unknown size or GST basis keeps its figure in Prices with N flags, so it stays off Sheet 1.
   - A general market rate (not the vendor's own price) is an **Estimate**, with the source and date in Prices › Source / Note. Never invent payment terms; unknown stays blank and scores 5.
5. **Write to the register** (environment check first). Write the RFQs row (Stage Preliminary, Status Open; the three count columns are formulas, written with parseInput true), the Item Lines, 7 Vendor Lines (Quote Status Not sent) and the Prices rows (with the Size/GST flags).
6. **Score.**
   - `register.py to-build --all-vendors ... --out all.json`
   - `python3 S/scorecard.py --data all.json --inputs scoring_inputs.json --stage Preliminary --md score.md --order-out order.json`
   - Inputs per vendor: india_rank plus india_rank_evidence (a brief source: market share or capacity first, then product-line revenue, then brand/BIS); set india_rank_evidence_weak if the evidence is thin. Also north_india (0-10 by the rubric) with north_india_reason, credit_days, advance_pct. Save scoring_inputs.json and score.md to the RFQ folder.
7. **Set positions.** `register.py positions --rfq <ID> --vendors "Vendor Lines.csv" --order order.json` lists the cells. Write each `cell` → `value` (blank for vendors 6-7).
8. **Build and share.** Rebuild and upload the xlsx (pattern step 5-6). Post a short summary, the scorecard table and the file link.

## Stage 2: RFQ drafts ("send RFQs" / "Stage 2")
- **Build all drafts with the script, never by hand:** save the tabs as CSV, then
  `python3 S/make_drafts.py rfq --rfqs RFQs.csv --vendors "Vendor Lines.csv" --items "Item Lines.csv" --rfq <ID> --today <YYYY-MM-DD> --sender-name "<owner>" [--sender-designation "<..>"] [--sender-phone "<..>"] [--required-by "<date>"] --holidays Holidays.csv --out drafts.json`.
  It follows `docs/rfq-email.md` and the Current mode rules (To, From, `[TEST]`, first line, reply-to text) and refuses a draft that breaks them (real vendor in To while TESTING, source@ before alias_ready, CC/BCC).
- **Create one draft per entry** of drafts.json with `user-Gmail` `create_draft` (`to`, `from`, `subject`, `body` exactly as in the file; no cc/bcc). Never send.
- **Quote deadline** = today + 2 working days (Mon–Sat minus the Holidays tab); the script computes it.
- **Vendors without an email** go into the call list (no draft).
- **Read one draft back** with `get_draft` and confirm From, To and the reply-to text before reporting.
- **When the drafts are created** (environment check first), the vendor is **not** yet "RFQ sent" (rule of 5 Dec 2026, replacing the earlier "mark at draft creation" rule):
  - Vendor Lines: Quote Status stays **Not sent**, RFQ Sent On stays blank, Response Due = the deadline written in the email, Mail Thread ID = the draft's threadId, Next Action = "RFQ draft in Drafts - please send", Next Action Date = today.
  - RFQs: Stage stays Preliminary; Next Action = "RFQ drafts in Drafts - please send"; File Link.
- **"RFQ sent" is marked only when the RFQ is seen in Gmail Sent.** Every morning check and every follow-up sender run first does the **Sent sync**: `search_emails` query `in:sent "RFQ-" newer_than:30d` (all pages), `read_email` each hit for its body, save `sent.json` as `[{message_id, thread_id, to, subject, date, body}]`, then `python3 S/register.py sent-sync --rfqs RFQs.csv --vendors "Vendor Lines.csv" --sent sent.json --holidays Holidays.csv`. Write the cells it lists (environment check and header check first): Quote Status = RFQ sent, RFQ Sent On = the Sent date (IST), Mail Thread ID, Next Action "Await quotation"; RFQs Stage = RFQ sent. If the RFQ went out on or after the deadline written in it, Response Due moves to Sent date + 2 working days and a note goes in Remarks. Follow-ups that a person sent from Drafts are counted the same way (Follow-up Count, Last Follow-up, Quote Status).
- Drafts still unsent are listed every morning under **Still in Drafts – please send**.

## Stage 3: replies, follow-ups and final
**Reply search** (morning check, or "check replies"):
- Print the queries with `python3 S/match_replies.py --search-queries` (today: `"RFQ-" -in:drafts newer_than:3d`; the `to:` alias term is added only when `alias_ready` is true), then `search_emails` with each query. Also open every thread listed in Vendor Lines › Mail Thread ID for new replies (a reply without the RFQ ID is still in that thread).
- Read every new message with `read_email` / `get_thread`, plus its attachments.

**Reply matching.**
- Save the messages as emails.json in the form `[{message_id, thread_id, from, to, subject, date, body, attachment_text}]`.
- Run `python3 S/match_replies.py --emails emails.json --rfqs RFQs.csv --vendors "Vendor Lines.csv" --items "Item Lines.csv"`.

**Decision table:**

| Situation | Result |
|---|---|
| RFQ ID in the subject | matched |
| Several IDs | split; the owner confirms unless each RFQ's item appears in the mail |
| ID only in forwarded text, or the sender is not a vendor on the RFQ | matched via dealer; the owner confirms |
| No ID, but the same Gmail thread | matched |
| No ID, known sender, and item/spec/qty points to one open RFQ | matched |
| Anything else from a known sender | `ask_owner` |
| Unknown sender, no ID, no matching item | `not_rfq` |
| **TESTING only:** the tester replies from their own address. The vendor is read from the Gmail thread, the quoted `[TEST - intended recipient: ...]` line, a typed `Vendor: <name>` line, or a vendor name in the text; if none is found the reply is matched to the RFQ and the owner is asked which vendor | matched / `ask_owner` |
| **TESTING only:** reply-looking mail from an unlisted address with no ID and no thread (10 or fewer live RFQs) | `ask_owner` (Unmatched Replies, "ask <owner>") |

**Matched replies.**
- Update Vendor Lines: Quote Status = Quote received, Quote Received On, Quote Ref, Data Basis = Quote. Fill Payment Terms, Lead Time, Freight & Insurance and Vendor Location from the quote.
- Add Prices rows with Price Basis = Quote and the Size/GST flags. A promised date gives Promised + Promised Date; a later promise from the same vendor **replaces** Promised Date (and Last Updated moves, so the automatic follow-up waits for the new date). A decline gives Closed-Declined + Closure Reason.
- Prices read from a PDF or photo: ask the owner to confirm them.

**Unplaced replies (`ask_owner`).**
- Append to Unmatched Replies with Status = Waiting for owner and Owner to Ask.
- Only that owner's answer resolves it. Then set Status = Resolved, Resolved RFQ and Resolved By.

**Morning summary** (9 AM, working days). Read the Holidays tab first. **Skip Sundays and every date in the Holidays tab**: the script prints "No morning check on <date>: not a working day (<reason>)"; post that one line and stop. **The 9 AM check never sends** (it runs before the 10:00-17:00 window).
- Read the tabs (RFQs, Vendor Lines, Unmatched Replies, Holidays, **Control**).
- **Sent sync** (Stage 2 above) and write its cells; re-read Vendor Lines.
- `list_drafts` with query `"RFQ-"` (drafts still unsent). Save as unsent.json (`[{draft_id, subject, to, snippet}, ...]`).
- **Inbox check** for replies: run the reply search and matching first (above). Then save inbox.json (`[{message_id, thread_id, from, to, subject, date, body}]`) with: every message in each open vendor line's Mail Thread ID thread (`get_thread`); `search_emails` `"<RFQ ID>" -in:sent -in:drafts` for each open RFQ; and in LIVE also `from:<vendor address>` and `from:@<vendor domain>` (not for gmail/yahoo/etc.) `after:<RFQ Sent On>`.
- Run `python3 S/morning_summary.py --rfqs RFQs.csv --vendors "Vendor Lines.csv" --unmatched "Unmatched Replies.csv" --today <YYYY-MM-DD> --holidays Holidays.csv --unsent-drafts unsent.json --sent sent.json --inbox inbox.json --control Control.csv --drafts-out fu.json`. Post its text. It shows:
  - **Auto follow-up: ON/OFF** (from the Control tab) and **Sent automatically since the last check** (every `auto-sent <date time> IST` note in Vendor Lines › Remarks since the previous working day).
  - **Still in Drafts – please send**, grouped by owner.
  - Per RFQ: follow-ups that **will be sent automatically at 10:30 if still eligible**, **follow-up drafts ready, not sent automatically because: <reasons>**, follow-ups **held** (with the reason, e.g. "buyer said don't chase"), and Closed-No response proposals.
- For each item in fu.json (the DRAFT items only), create one follow-up draft:
  - Build it with `python3 S/make_drafts.py followup --rfqs RFQs.csv --vendors "Vendor Lines.csv" --followups fu.json --today <date> --holidays Holidays.csv --out fudrafts.json` (same mode rules: TESTING = To automation@ only, `[TEST]`, first line names the vendor). Create it as a reply in the RFQ thread: `create_draft` with `replyToMessageId` = the item's `reply_to_message_id` when present.
  - Do **not** update Follow-up Count or Quote Status when the draft is created. They change when the follow-up is seen in Sent (Sent sync) or when the sender records an automatic send.
  - Vendors whose RFQ or follow-up draft is still in Drafts get nothing new (held; a draft that cannot be matched to a vendor holds the whole RFQ). A waiting draft to a vendor who already quoted is a clarification draft and holds nothing.
  - To ask a vendor who quoted for missing terms (freight, payment, MOQ and so on): `python3 S/make_drafts.py clarify --rfqs RFQs.csv --vendors "Vendor Lines.csv" --rfq <ID> --vendor "<short name>" --missing "a;b;c" --today <date> --out clar.json`, then create it as a reply in the vendor's thread (same TESTING rules). **Clarifications are always drafts.** Do not guess a missing term: leave it blank.
- Never more than 2 follow-ups. After the second deadline passes, the summary proposes Closed-No response, and the owner confirms before it is written.
- "Ready for final" lines are suggestions only. **Never build a final in the morning check.**

**Automatic follow-ups** (follow-up sender, Mon-Sat 10:30 IST; also when a buyer says "send due follow-ups now" between 10:00 and 17:00 IST). Follow-up 1 and 2 are sent automatically **only if all** of these are true; otherwise a draft is made and the reason is given:
1. The original RFQ to that vendor is in **Gmail Sent** (not still in Drafts).
2. **No reply that contains a quote, a question or a decline** from that vendor since the RFQ (a matched reply, an Unmatched Replies row, or inbox mail from the vendor's address or domain; exact address only for gmail.com, yahoo, etc.). **A pure "will send by <date>" promise does not block.** It moves the due date to the promised date (Quote Status Promised + Promised Date). When the promised date has passed and there is still no quote, the follow-up is **sent automatically** and counts toward the maximum of 2 (a promise after follow-up 2 leads to Closed-No response, never a third follow-up). **A second promise replaces the promised date** (write the new Promised Date when you match the reply; a promise reply that is newer than the vendor line's Last Updated and not yet recorded holds the line: "match replies first"). A reply that is empty, "ok", or not clearly a promise blocks (fail-safe). `auto_followup.classify_reply` applies these wording rules, ignoring quoted text, the subject, and our `[TEST - intended recipient: ...]` line; an attachment with no text counts as a quote. **TESTING:** the tester writes from their own addresses, so address/domain matching means nothing; instead a reply counts for a vendor when it is in that vendor's RFQ thread, or has the RFQ ID plus the vendor tag (`| for <vendor>`, `[TEST - intended recipient: <vendor>`, `Vendor: <name>`), and any Unmatched Replies row still "Waiting for owner" that names the RFQ blocks every vendor of that RFQ. Our own messages (automation@) never count.
3. The due date (or promised date) has passed, today is a working day (not Sunday, not on the Holidays tab), and the time is **10:00-17:00 IST** (both ends included).
4. The vendor is not Closed and has not quoted, the RFQ Status is Open, no buyer said "don't chase" (Control tab or RFQs › Flags), and **Auto follow-up is ON** in the Control tab.
5. Only the **fixed follow-up template** (`make_drafts.followup_body`), sent **as a reply in the original RFQ thread** (`send_email` `replyToMessageId` = the original Sent message, which sets the thread and In-Reply-To; `includeQuote: false`) **to the same address** the original went to.
6. At most **2 follow-ups** per vendor per RFQ, and **never 2 to the same vendor on one day**.
7. **TESTING:** the send goes **only to automation@prakash.com**, with the `[TEST]` subject and the intended-recipient line, exactly like the drafts. `auto_followup.py guard` / `preflight` refuse any other address while mode = TESTING. (If a tester edited a Stage 2 draft to go to their own address, the follow-up for that vendor becomes a draft: "the original RFQ went to <address>, not only the test recipient".)

Steps of a sender run:
1. `python3 S/register.py mode`. Read RFQs, Vendor Lines, Unmatched Replies, Holidays and Control (CSV). If today is not a working day or the time is outside 10:00-17:00 IST, post one line and stop.
2. Sent sync (write its cells, re-read Vendor Lines). Reply search + matching (write matched replies first). Build sent.json, inbox.json and drafts.json (list_drafts "RFQ-") as for the morning check.
3. `python3 S/auto_followup.py plan --rfqs RFQs.csv --vendors "Vendor Lines.csv" --unmatched "Unmatched Replies.csv" --control Control.csv --sent sent.json --inbox inbox.json --drafts drafts.json --holidays Holidays.csv --now "<YYYY-MM-DD HH:MM IST now>" --out plan.json`. If `gate` is CLOSED, post the reason and stop.
4. For each item with action **SEND**, one at a time:
   a. Re-run the Sent search for that RFQ ID (`in:sent "<RFQ ID>"`, read bodies) into fresh_sent.json; save the item to item.json.
   b. `python3 S/auto_followup.py preflight --item item.json --sent fresh_sent.json --holidays Holidays.csv --now "<now>"`. If it exits non-zero, send nothing for that vendor; report the message.
   c. `send_email` with exactly the printed payload (`to`, `from`, `subject`, `body`, `replyToMessageId`, `includeQuote`): no cc, no bcc, nothing else.
   d. `python3 S/auto_followup.py record --item item.json --vendors "Vendor Lines.csv" --sent-id <sent message id> --holidays Holidays.csv --now "<now>"` and write the cells it lists (environment check and header check first). Remarks gets `auto-sent <YYYY-MM-DD HH:MM> IST (follow-up N, message <id>)`.
   e. If the send call errors or its result is unclear, do **not** retry: search Sent for it first; if it is there, record it; otherwise make a draft and report.
5. For each **DRAFT** item, create the follow-up draft from `item.message` (reply in the thread via `replyToMessageId`), unless a draft for that vendor is already waiting. **HOLD** and **CLOSE_PROPOSE** items create nothing.
6. Post a short report to the owners: sent (vendor, RFQ, time IST, "TESTING: to automation@ only"), drafts made with the reasons, held items with the reasons, and "Auto follow-up: ON/OFF".

**Buyer commands.** "pause auto follow-ups" (any buyer): set Control › B2 = OFF, Set By = the buyer, Set On = now; confirm "Auto follow-ups are paused. Due follow-ups will be prepared as drafts." "resume auto follow-ups" (any buyer): set B2 = ON the same way. "don't chase <vendor> on <RFQ ID>" / "don't chase <RFQ ID>": append a Control row (Don't chase, Y, RFQ ID, Vendor or blank, buyer, now). "chase <vendor> again": set that row's Value to N. Environment check before each write.

**Final** ("build final for <ID>"):
1. Re-read the tabs. Confirm that at least one vendor has Quote received.
2. Run `to-build --all-vendors`, then `scorecard.py --stage Final --order-out order.json`. The pool is Quote received only. Environment check before every write. Weights are 25/35/20/20 unless the buyer changes them; changed weights must total 100.
3. Write the positions (positions for non-quoted vendors are blank).
4. Set RFQs Stage = Final, Status = Final and Final On. Rebuild, upload, then post the scorecard and the link.

## Scoring (details in docs/scoring.md; the user's scoring.md is authoritative and must not be edited)
- **Rank:** 11 − rank; not ranked = 3. Rank by national market position for this item. Use evidence in this order: (1) market share or installed capacity, (2) revenue from this product line, (3) brand recognition and BIS/ISI approvals. Mention the evidence for each rank briefly in chat. If ranking evidence is weak, say so.
- **North India:** 0–10 judged by the rubric in scoring.md, with a one-line reason (an input, not computed).
- **Payment:** 4 + credit days/10 − advance% × 0.04, capped 0–10; unknown = 5.
- **Landed:** 10 × lowest/this; unknown = 5.
- **Total:** 10 × Σ(score × weight)/Σweights. Scores are shown in chat only; no score columns go in the sheet.
- **Weights:** Preliminary 30/40/30/0, Final 25/35/20/20. The buyer can change them in chat; they must total 100.
- **Data Basis** (RFQ Tracker column, not a score): Quote (written quotation), Web research (vendor site, annual report, press, IndiaMART), or Estimate (industry-typical or inferred). Never present an estimate as fact.
- **Self-test:** `scorecard.py --selftest`.

## Tests
`python3 tests/test_testing_mode.py` (guard, Holidays, drafts, reply matching, morning skip), `python3 tests/test_auto_followup.py` (the automatic follow-up rule: every condition and boundary, guard, idempotency, sent-sync), `python3 tests/load_test.py` (200 synthetic RFQs, local only), `python3 scripts/scorecard.py --selftest`. Run them after any change to the scripts.

## Not in Phase 1 (later)
Bundled follow-ups (one email per vendor covering several RFQs), the weekly report, automatic archiving to Purchase/Archive/, and the routines themselves (the owner creates them: the 9 AM check and the 10:30 follow-up sender). Scheduled runs need Gmail, Drive and Sheets access without a person present. Check this when the routine is created.
