# Purchase Vendor Comparison Agent (Prakash Industries)

Helper code, runbook and tests for the purchase team's RFQ assistant (Phase 1, built 5 Dec 2026). The assistant researches vendors,
builds the comparison sheet, prepares RFQ emails as **drafts**, tracks replies, chases late vendors with **follow-ups**, and builds the final
top-5 comparison. The live RFQ Register (a Google Sheet) is the single source of truth; the per-RFQ `.xlsx` is output only.

> **Safety rules.** Only follow-up 1 and 2 can ever be sent automatically; the first RFQ email and clarification emails are always drafts.
> In TESTING mode every draft and every automatic send goes **only to automation@prakash.com**. Nothing is invented: unknown means blank.

## Layout
| Path | What it is |
|---|---|
| `docs/agent-instructions.md` | The runbook the assistant follows (the skill text). Start here. |
| `docs/user-guide.md` | Buyer guide (plain English). |
| `docs/routines.md` | Prompt text of the two routines: 9 AM morning check, 10:30 follow-up sender. |
| `docs/rfq-email.md`, `research-recipes.md`, `scoring.md`, `template-geometry.md`, `scale-design.md` | Email wording, research method, the user's scoring rules (do not edit), Sheet 1 geometry, scale notes. |
| `scripts/register.py` | Register tab schemas, header check, RFQ IDs (-N suffix), duplicate check, TEST/LIVE guard, row writer, `sent-sync`. |
| `scripts/auto_followup.py` | The automatic follow-up rule: `plan`, `preflight`, `record`, `sent-sync`, `guard`. |
| `scripts/morning_summary.py` | 9 AM summary (never sends). `scripts/make_drafts.py` builds RFQ / clarification / follow-up drafts. |
| `scripts/match_replies.py`, `workdays.py`, `scorecard.py`, `build_sheet.py`, `verify_against_template.py` | Reply matching, working days (Mon-Sat minus Holidays tab), scoring, sheet builder, template check. |
| `config/mode.json` | The single TESTING / LIVE switch. **Ids are placeholders in this public copy**, see Setup. `config/holidays.csv` = the Holidays tab. |
| `tests/` | Unit and load tests; `tests/fixtures/readback` is a small anonymised data set. |

## Setup
1. Python 3.10+ with `openpyxl`. Clone this repo to `/workspace/purchase-agent` (the paths used in the runbook).
2. Download from the Drive `Purchase/Templates` folder: `company_template.xlsx` and `vendor_master_template.xlsx` into `assets/` (binary files, not in this repo; `company_template.xlsx` is the source of truth for Sheet 1 and must not be edited).
3. Put the real Drive folder / spreadsheet ids into `config/mode.json` (copy the private `mode.json` from `Purchase/Templates`). Never commit them.
4. The assistant reads and writes through the Gmail, Google Drive and Google Sheets connectors. This repo holds no credentials.

## TEST vs LIVE
`config/mode.json` decides everything (`python3 scripts/register.py mode`).

| | TESTING (now) | LIVE (after the owner says "go live") |
|---|---|---|
| Sheets / folders | Purchase-TEST only; the LIVE sheets are refused | Purchase only; test rows and TEST sheets are refused |
| Draft To | automation@prakash.com only, subject `[TEST] ... \| for <vendor>`, first line names the real vendor | the vendor's email |
| Automatic follow-up send | only to automation@prakash.com (hard guard in code) | to the vendor's address, in the RFQ thread |
| Apollo | off | allowed only with `allow_apollo` true, credit cost shown first |
| From / reply-to | automation@prakash.com until the owner says the source@ alias is ready | the alias once `alias_ready` is true |

## Sending rule (5 Dec 2026)
Stage 2 RFQ emails and clarification emails: **drafts only** (a person sends them). "RFQ sent" is recorded only when the email is seen in Gmail Sent.
Follow-up 1 and 2 are sent automatically **only if all** are true; otherwise a draft is made and the reason is shown in the morning summary:
1. the original RFQ is in Sent (not in Drafts);
2. no reply with a quote, a question or a decline (a plain "will send by <date>" promise only moves the due date; if it passes with no quote the follow-up goes automatically; a second promise replaces the date);
3. the due or promised date has passed, today is a working day, and the time is 10:00-17:00 IST (both ends included);
4. vendor not Closed, RFQ Open, nobody said "don't chase", and **Auto follow-up = ON** in the register's Control tab;
5. fixed template only, as a reply in the original thread, to the same address;
6. at most 2 follow-ups per vendor per RFQ, never 2 on the same day;
7. TESTING: only to automation@prakash.com.
Buyers say "pause auto follow-ups" / "resume auto follow-ups" / "don't chase <vendor> on <RFQ ID>". Each automatic send is logged in the morning summary and in Remarks as `auto-sent <YYYY-MM-DD HH:MM> IST`.

## Routines (owner-created)
- **Morning check, Mon-Sat 09:00 IST:** Sent sync, reply matching, summary, drafts only. Never sends. Skips Sundays and Holidays-tab dates.
- **Follow-up sender, Mon-Sat 10:30 IST:** runs `auto_followup.py plan`, then `preflight` + `send_email` for each SEND item, then `record`. Full prompts in `docs/routines.md`.

## Tests (run 5 Dec 2026, 22:30 IST)
| Suite | Command | Result |
|---|---|---|
| Testing mode / guard / drafts / matching / morning summary | `python3 tests/test_testing_mode.py` | 53 checks, 0 failures |
| Automatic follow-up rule (every condition and boundary, promises, guard, idempotency, sent-sync) | `python3 tests/test_auto_followup.py` | 116 checks, 0 failures |
| Load test, 200 synthetic RFQs, 1400 vendor lines (needs the two template files in `assets/`) | `python3 tests/load_test.py` | 200 built, 25 template-verified, 0 failures |
| Scoring rules self-test | `python3 scripts/scorecard.py --selftest` | all OK |

No email was sent during any test; the tests use synthetic data and pure functions.

## Not in this repo
Real register exports, mail contents (tester replies, vendor PDFs), the end-to-end test artefacts, sample workbooks, backups, caches, and the two binary template workbooks (they live in Drive).
