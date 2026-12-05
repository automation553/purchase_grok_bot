# Purchase assistant: quick guide for buyers (Phase 1)

> **Testing phase.** While the assistant is being tested it runs in **TESTING mode**: it uses the separate **Purchase-TEST** folder and the **TEST** sheets, and every email draft is addressed only to automation@prakash.com (never to a real vendor). RFQ and clarification emails are never sent by the assistant; only follow-ups 1 and 2 can go automatically (in testing, only to automation@prakash.com). The real Purchase folder and sheets stay clean until you say **"go live"**.
> - Purchase-TEST folder: https://drive.google.com/drive/folders/<TEST folder_root id>
> - TEST - RFQ Register: https://docs.google.com/spreadsheets/d/<TEST register_id id>/edit
> - TEST - Vendor Master: https://docs.google.com/spreadsheets/d/<TEST vendor_master_id id>/edit
> - The Register has a **Holidays** tab. Edit it to add or remove national holidays; the 9 AM check and the deadlines follow it. Sundays are always off.
> - During testing I use only website and directory contacts. I will not use (or ask to use) a paid contact database until you say **go live**.

**Where things are**
- Drive folder **Purchase**: https://drive.google.com/drive/folders/<LIVE folder_root id>
- **RFQ Register** (every RFQ and every vendor line): https://docs.google.com/spreadsheets/d/<LIVE register_id id>/edit
- **Vendor Master** (known vendors and contacts): https://docs.google.com/spreadsheets/d/<LIVE vendor_master_id id>/edit
- Each RFQ's Excel comparison goes in Purchase › RFQs › year › month. It is rebuilt from the Register, so don't edit the Excel file. Make changes in the Register, or ask me.

**1. Start an RFQ.** Message me with:
- **Requisitioner name** and **requisitioner department**. Both are required, and nothing starts without them.
- The item and specification, quantity and unit, and the delivery city. Please include the **grade or key specification** (for TMT, the Fe grade such as Fe 500D). If you leave it out I will ask; I will not assume one.
- Your name. You become the RFQ's **owner**.

Example: *"New RFQ. Requisitioner: Amit Sharma, Projects. TMT bar Fe 500D 10 mm, 30 MT, Kashipur. Owner: Ravi."*

Here is what I do next:
- I check whether a similar open RFQ already exists and ask you if it does.
- I give the RFQ an ID such as `RFQ-TMT-KSP-20261205`. A second RFQ for the same item, city and day becomes `...-2`.
- I research 7 vendors and build the preliminary comparison: the top 5 on Sheet 1 and all 7 in the tracker.
- I show you the scorecard. Every figure is marked as Quote, Web research or Estimate. If I couldn't find something, the cell is left blank.

**2. RFQ emails (say "send RFQs" or "Stage 2").** I create one **draft** per vendor. **I never send RFQ emails.** I mark a vendor as **RFQ sent** in the Register only when I see the email in **Sent** mail, so please send the drafts yourself. The drafts stay in the automation@prakash.com mailbox under Drafts until you send them. The RFQ ID is in the subject. Vendors are asked to reply to **automation@prakash.com** within 2 working days. Working days are Monday to Saturday, minus the dates in the Holidays tab.

**In TESTING mode** each draft is addressed to automation@prakash.com only. The subject starts with **[TEST]** and ends with the vendor's short name, and the first line of the email says which real vendor and email it stands for. The real vendor's email is in the Register (Vendor Lines). Open the draft and send it as it is (to automation@prakash.com); to play that vendor, reply with the subject unchanged. (If you change the To address to your own, automatic follow-ups for that vendor are not sent: they come as drafts, because in testing a follow-up may go only to automation@prakash.com.)

**From-line check:** the **From** line of every draft should say **automation@prakash.com**. If it says anything else, tell me and don't send it.

**3. Check status any time.** Ask *"status of RFQ-TMT-KSP-20261205"* or *"my open RFQs"*. You can also open the Register's **RFQs** tab, which shows how many vendors were sent, quoted and closed. The **Vendor Lines** tab has one row per vendor. Your own notes go **only** in its **Remarks** column.

**Playing a vendor in the test:** reply in that vendor's own email thread (best), or send a new email whose subject has the RFQ ID and whose first line says `Vendor: [vendor name]`. A reply with neither is placed in **Unmatched Replies** and I ask the RFQ's owner.

**4. The 9 AM check (working days).** It is skipped on Sundays and on every date in the Holidays tab (I say so in one line). Otherwise I read the mailbox and the Register. Then I post a summary grouped by owner:
- New quotes found. I record them; you confirm anything that came from a PDF or a photo.
- Vendors due today and vendors overdue.
- **Still in Drafts – please send:** any RFQ or follow-up draft still sitting unsent in Drafts, grouped by owner. Please send them.
- **Automatic follow-ups.** Follow-up 1 and 2 are sent automatically at 10:30 on working days, only when the RFQ is in Sent mail, the vendor has not sent a quote, a question or a decline (a simple "we will send by Monday" does not stop it: if that date passes with no quote, the follow-up goes automatically), the deadline has passed, nobody said "don't chase", and Auto follow-up is ON in the Register's **Control** tab. Each one is listed in the summary and noted in Remarks as "auto-sent [date and time] IST". Say "pause auto follow-ups" to stop them (they become drafts) and "resume auto follow-ups" to start again. Say **"don't chase [vendor] on [RFQ ID]"** to stop chasing one vendor.
- **Follow-up drafts** I have prepared because a follow-up could not go automatically (the reason is given), for you to check and send. Each vendor gets at most 2 follow-ups, with 1 working day each. After the second, I suggest closing that vendor as "No response", and you confirm.
- Calls to make, for example when a contact is not yet confirmed.
- Replies I could not place: "ask [owner name]". Only the RFQ's owner can tell me which RFQ a reply belongs to.
- RFQs where every vendor has answered: "ready for final". The 9 AM check never builds the final.

**5. Final comparison.** Say *"build final for RFQ-…"*. The final top 5 come only from vendors who sent a quote. Prices whose size or GST basis isn't known stay off Sheet 1 and are shown only in the tracker remarks.

**Good to know.** Don't insert, delete or move columns in the Register; I check the column order before every write and stop if it has changed. Never type "None" in a cell; leave it blank.
