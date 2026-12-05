#!/usr/bin/env python3
"""
Builds the RFQ, clarification and follow-up drafts as JSON for the Gmail create_draft tool. This script never sends.
RFQ and clarification emails are ALWAYS drafts. followup_body() is the FIXED follow-up template that
auto_followup.py also uses for the automatic follow-up sends (do not change its first sentence: it is how sent
follow-ups are recognised in Sent).
Mode comes from config/mode.json:
  TESTING -> To = test_recipient ONLY (no cc/bcc), subject starts with [TEST], first body line names the real
             intended vendor and email. The real vendor email stays in the register.
  LIVE    -> To = the vendor's email.
Always: from = sender_from, and the body asks the vendor to reply to reply_to_text. The future alias
(source@) is never written unless alias_ready is true (then sender_from / reply_to_text hold it).

Usage:
  make_drafts.py rfq --rfqs RFQs.csv --vendors "Vendor Lines.csv" --items "Item Lines.csv" --rfq <ID> --today YYYY-MM-DD
                 [--sender-name "Himanshu Mishra"] [--sender-designation ""] [--sender-phone ""] [--required-by ""]
                 [--only "Vendor A,Vendor B"] --out drafts.json
  make_drafts.py clarify --rfqs RFQs.csv --vendors "Vendor Lines.csv" --rfq <ID> --vendor "SAIL" --missing "freight to Kashipur;payment terms" --today YYYY-MM-DD --out clar.json
                 (asks a vendor who quoted for the details the quote left out; same TESTING rules; create it as a reply in the vendor's thread)
  make_drafts.py followup --rfqs ... --vendors ... --followups fu.json --today YYYY-MM-DD --out drafts.json   (fu.json from morning_summary --drafts-out)
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import register as R
import workdays as W

TABLE_HEAD = "Item | Specification | Quantity | Delivery Location | Required By"


def _wrap(cfg, vendor, email, subject, body):
    testing = cfg["mode"] == "TESTING"
    if testing:
        subject = "[TEST] " + subject + " | for " + vendor.split(" (")[0]   # tells the 7 test drafts apart in one inbox
        body = f"[TEST - intended recipient: {vendor} <{email or 'no email on file'}>]\n\n" + body
        to = cfg["test_recipient"]
    else:
        if not email:
            return None
        to = email
    d = {"to": to, "from": cfg["sender_from"], "subject": subject, "body": body, "vendor": vendor, "intended_email": email or ""}
    check(d, cfg)
    return d


def check(d, cfg):
    """Hard checks on every draft; raise instead of producing a wrong one."""
    text = (d["subject"] + "\n" + d["body"]).lower()
    if not cfg.get("alias_ready") and cfg["future_alias"].lower() in text + d["from"].lower():
        raise R.RegisterError("A draft mentions the future alias before alias_ready is true.")
    if cfg["mode"] == "TESTING":
        if d["to"] != cfg["test_recipient"] or d.get("cc") or d.get("bcc"):
            raise R.RegisterError("TESTING mode: a draft must go only to the test recipient (no cc/bcc).")
        if not d["subject"].startswith("[TEST]"):
            raise R.RegisterError("TESTING mode: subject must start with [TEST].")
        if not d["body"].startswith("[TEST - intended recipient:"):
            raise R.RegisterError("TESTING mode: first body line must name the intended vendor.")
    if d["from"] != cfg["sender_from"]:
        raise R.RegisterError("From must be the configured sender.")
    if cfg["reply_to_text"] not in d["body"]:
        raise R.RegisterError("The body must ask the vendor to reply to the configured address.")


def rfq_body(cfg, hdr, items, v, deadline, sender, required_by):
    city = hdr["City"]
    name = (v["Contact Person"] or "").strip() or "Sales Team"
    sig = [sender["name"]]
    if sender["designation"]:
        sig.append(sender["designation"] + ", Purchase Department")
    else:
        sig.append("Purchase Department")
    sig.append("Prakash Industries")
    sig.append(" | ".join(x for x in (sender["phone"], cfg["reply_to_text"]) if x))
    rows = []
    for i in items:
        item, _, specpart = i["Item Description"].partition(",")
        rows.append(f"{item.strip()} | {specpart.strip() or item.strip()} | {i['Req. Qty']} {i['UOM']} | {city} | {required_by}")
    return f"""Dear {name},

Prakash Industries invites your quotation for the following requirement:

{TABLE_HEAD}
""" + "\n".join(rows) + f"""

Please include the following in your quotation:

1. Unit price (ex-GST) and applicable GST %
2. Freight up to {city}: included, or charged separately per unit
3. Minimum order quantity (MOQ)
4. Lead time from PO to delivery
5. Payment terms: advance % (if any) and credit days
6. Price validity period
7. Warranty or guarantee, and certifications (BIS, ISO, etc.)
8. Dispatch location (plant or depot) for North India supply

If supply to {city} is handled by your authorised distributor, please forward this RFQ to them and copy us in your reply.

Please send your quotation by {deadline:%d %b %Y}, replying to {cfg['reply_to_text']} with the subject line unchanged (keep {hdr['RFQ ID']}).

Regards,
""" + "\n".join(sig) + "\n"


def followup_body(cfg, hdr, v, k, sent_on, new_deadline, sender_name):
    name = (v.get("contact_person") or "").strip() or "Sales Team"
    try:
        sent_on = __import__("datetime").date.fromisoformat(str(sent_on)[:10]).strftime("%d %b %Y")
    except ValueError:
        pass
    last = ("\nThis is our last reminder for this RFQ. If we do not hear from you by "
            f"{new_deadline:%d %b %Y}, we will close it at our end.\n") if k == 2 else ""
    return f"""Dear {name},

This is a reminder about our RFQ {hdr['RFQ ID']} for {hdr['Qty + UOM']} of {hdr['Item / Spec']}, sent on {sent_on}. We have not yet received your quotation.

Please share it by {new_deadline:%d %b %Y} (one working day from today), replying to {cfg['reply_to_text']} with the subject unchanged, so that we can include you in our evaluation.
{last}
Regards,
{sender_name}
Purchase Department, Prakash Industries
{cfg['reply_to_text']}
"""


def clarify_body(cfg, hdr, v, missing, quote_ref, sender_name):
    name = (v.get("contact_person") or "").strip() or "Sales Team"
    pts = "\n".join(f"{i}. {m}" for i, m in enumerate(missing, 1))
    ref = f" no. {quote_ref}" if quote_ref else ""
    return f"""Dear {name},

Thank you for your quotation{ref} for {hdr['Qty + UOM']} of {hdr['Item / Spec']}, RFQ {hdr['RFQ ID']}.

To include it in our evaluation, please confirm the following, which the quotation does not state:

{pts}

Please reply to {cfg['reply_to_text']} with the subject unchanged.

Regards,
{sender_name}
Purchase Department, Prakash Industries
{cfg['reply_to_text']}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["rfq", "followup", "clarify"])
    for k in ("rfqs", "vendors", "today", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--items"); ap.add_argument("--rfq"); ap.add_argument("--followups")
    ap.add_argument("--sender-name", default=""); ap.add_argument("--sender-designation", default="")
    ap.add_argument("--sender-phone", default=""); ap.add_argument("--required-by", default="")
    ap.add_argument("--only"); ap.add_argument("--holidays")
    ap.add_argument("--vendor"); ap.add_argument("--missing")
    a = ap.parse_args()
    try:
        cfg = R.load_mode()
        if a.holidays:
            for w in W.use_sheet(a.holidays):
                print("Note: " + w, file=sys.stderr)
        import datetime as dt
        today = dt.date.fromisoformat(a.today)
        rfqs = R.records(a.rfqs, "RFQs"); vls = R.records(a.vendors, "Vendor Lines")
        out = []
        if a.kind == "rfq":
            hdr = next((r for r in rfqs if r["RFQ ID"] == a.rfq), None)
            if not hdr:
                raise R.RegisterError(f"{a.rfq} is not in the RFQs tab.")
            items = sorted((i for i in R.records(a.items, "Item Lines") if i["RFQ ID"] == a.rfq), key=lambda i: int(i["Line"]))
            deadline = W.add_working_days(today, 2)
            sender = {"name": a.sender_name or hdr["Buyer (owner)"], "designation": a.sender_designation, "phone": a.sender_phone}
            only = {x.strip() for x in a.only.split(",")} if a.only else None
            for v in sorted((x for x in vls if x["RFQ ID"] == a.rfq), key=lambda x: int(x["#"])):
                if only and v["Vendor"] not in only:
                    continue
                subj = f"{a.rfq} | Request for Quotation: {hdr['Item / Spec']} | Prakash Industries"
                d = _wrap(cfg, v["Vendor"], v["Email"], subj, rfq_body(cfg, hdr, items, v, deadline, sender, a.required_by))
                if d is None:
                    print(f"No email for {v['Vendor']}: no draft (call list).", file=sys.stderr)
                    continue
                d.update({"rfq_id": a.rfq, "deadline": deadline.isoformat()})
                out.append(d)
        elif a.kind == "clarify":
            hdr = next((r for r in rfqs if r["RFQ ID"] == a.rfq), None)
            v = next((x for x in vls if x["RFQ ID"] == a.rfq and x["Vendor"].split(" (")[0] == a.vendor), None)
            if not hdr or not v or not a.missing:
                raise R.RegisterError("clarify needs --rfq, --vendor (short name as in the register) and --missing.")
            if v["Quote Status"] != "Quote received":
                raise R.RegisterError("Clarification is only for a vendor who has quoted.")
            subj = f"Re: {a.rfq} | Request for Quotation: {hdr['Item / Spec']} | Prakash Industries"
            d = _wrap(cfg, v["Vendor"], v["Email"], subj, clarify_body(cfg, hdr, v, [m.strip() for m in a.missing.split(";") if m.strip()],
                                                                       v["Quote Ref"], a.sender_name or hdr["Buyer (owner)"]))
            if d:
                d.update({"rfq_id": a.rfq, "clarify": True})
                out.append(d)
        else:
            for f in json.load(open(a.followups, encoding="utf-8")):
                hdr = next(r for r in rfqs if r["RFQ ID"] == f["rfq_id"])
                nd = dt.date.fromisoformat(f["new_deadline"])
                subj = f["subject"]
                d = _wrap(cfg, f["vendor"], f["to"], subj, followup_body(cfg, hdr, f, f["follow_up"], f["rfq_sent_on"], nd,
                                                                         a.sender_name or hdr["Buyer (owner)"]))
                if d:
                    d.update({"rfq_id": f["rfq_id"], "follow_up": f["follow_up"], "deadline": nd.isoformat(),
                              "replyToMessageId": f.get("reply_to_message_id"), "reasons": f.get("reasons", [])})
                    out.append(d)
        json.dump(out, open(a.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print(f"OK: {len(out)} draft(s) in {a.out} (mode {cfg['mode']}; To = {out[0]['to'] if out else '-'})")
    except R.RegisterError as e:
        print(str(e), file=sys.stderr); sys.exit(2)


if __name__ == "__main__":
    main()
