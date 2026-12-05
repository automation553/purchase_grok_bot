# RFQ Email Template (fixed)

Write one email per vendor. Keep this structure **exactly**. Only fill the `{…}` fields. Build the drafts with
`scripts/make_drafts.py`, which fills the template, applies the mode rules below and refuses a draft that breaks them.

RFQ and clarification emails are **drafts only** in the automation@prakash.com mailbox; the assistant never sends them. Follow-up 1 and 2 use the fixed follow-up template and may be sent automatically as a reply in the RFQ thread when every condition in agent-instructions.md › Automatic follow-ups holds (in TESTING only to automation@prakash.com); otherwise they are drafts.

## Mode rules (config/mode.json)
- `{SENDER_FROM}` and `{REPLY_TO}` come from the config. Today both are **automation@prakash.com** (`alias_ready` is false).
  The future alias is not written in any draft or template until the user says it is ready.
- **TESTING mode:** every draft is addressed **To `test_recipient` (automation@prakash.com) only**, with no CC or BCC.
  The subject starts with **`[TEST] `** and ends with `| for <short vendor name>` (so the 7 test drafts can be told apart in one inbox), and the first body line is
  `[TEST - intended recipient: {VENDOR} <{VENDOR_EMAIL}>]` so the tester knows which vendor the draft stands for.
  The real vendor email is kept in the register (Vendor Lines) as usual.
- **LIVE mode:** To = the vendor's email. No `[TEST]` line.
- The RFQ ID **must** appear in the subject. Stage 3 finds replies by searching the automation@ mailbox for the RFQ ID
  and by the Gmail thread of each draft.

---

**Subject:** {RFQ_ID} | Request for Quotation: {ITEM} | {BUYER_COMPANY}

Dear {CONTACT_NAME or "Sales Team"},

{BUYER_COMPANY} invites your quotation for the following requirement:

Item | Specification | Quantity | Delivery Location | Required By
{ITEM} | {SPEC} | {QUANTITY} | {DELIVERY_ADDRESS_OR_CITY} | {REQUIRED_BY (blank if the buyer did not give one)}

Please include the following in your quotation:

1. Unit price (ex-GST) and applicable GST %
2. Freight up to {DELIVERY_CITY}: included, or charged separately per unit
3. Minimum order quantity (MOQ)
4. Lead time from PO to delivery
5. **Payment terms:** advance % (if any) and credit days
6. Price validity period
7. Warranty or guarantee, and certifications (BIS, ISO, etc.)
8. Dispatch location (plant or depot) for North India supply

{ONLY IF THE VENDOR SELLS THROUGH DEALERS: "If supply to {DELIVERY_CITY} is handled by your authorised distributor, please forward this RFQ to them and copy us in your reply."}

Please send your quotation by **{QUOTE_DEADLINE}**, replying to **{REPLY_TO}** with the subject line unchanged (keep **{RFQ_ID}**).

Regards,
{SENDER_NAME}
{SENDER_DESIGNATION}, Purchase Department   (just "Purchase Department" if the designation is not known)
{BUYER_COMPANY}
{SENDER_PHONE} | {REPLY_TO}   (just {REPLY_TO} if the phone is not known)

---

## Follow-up template (for vendors that have not replied)

**Subject:** Re: {RFQ_ID} | Request for Quotation: {ITEM} | {BUYER_COMPANY}   (TESTING: prefixed with `[TEST] `)

Dear {CONTACT_NAME or "Sales Team"},

This is a reminder about our RFQ {RFQ_ID} for {QUANTITY} of {ITEM}, sent on {RFQ_SENT_DATE}. We have not yet received your quotation.

Please share it by **{NEW_DEADLINE}** (one working day from today), replying to {REPLY_TO} with the subject unchanged, so that we can include you in our evaluation.

{FOLLOW-UP 2 ONLY: "This is our last reminder for this RFQ. If we do not hear from you by {NEW_DEADLINE}, we will close it at our end."}

Regards,
{SENDER_NAME}
Purchase Department, Prakash Industries
{REPLY_TO}

## Rules

- Never invent a contact name. Use "Sales Team" if none is known.
- Prefer the vendor's official sales or enquiry email from its website. If only a web form exists, say so and give the form link instead of an email address; there is no draft for such a vendor (it goes on the call list).
- The quote deadline is **2 working days** from the day the RFQ is drafted, unless the buyer gives one. Working days are Monday to Saturday, minus the dates in the register's Holidays tab (`scripts/workdays.py --holidays Holidays.csv`).
- A follow-up gives **1 working day**. At most **2 follow-ups** per vendor; after the second deadline passes the morning check proposes "Closed-No response" and the owner confirms.
- Required By, must-haves and the sender's phone are left blank when not given. Never invent them.
- Do not mention competitors, target prices, or other vendors' quotes.
- Never use purchase@ (dropped).
