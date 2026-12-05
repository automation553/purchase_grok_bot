# Research Recipes: Contacts and Prices (required steps)

Contacts and prices are **required research steps**, not optional extras. Do them for **every vendor** after the vendor list is fixed and **before** building the sheet.

The rules for both:
- Work through the search order below.
- Make **up to 3 attempts per vendor**, each with *different* search terms, before giving up.
- Record where each figure came from.

---

## A. Contacts

**Target per vendor:** at least **1 email and 1 phone number** for sales or enquiries.

### Search order (stop when the target is met; keep extras as backups)

1. **The vendor's official website.** Look for the "Contact Us", "Reach Us", "Enquiry" or "Sales" page, then check the footer and header.
   - Searches: `"<brand>" contact us email`, `site:<vendor-domain> contact`, `site:<vendor-domain> sales enquiry`
2. **A regional or branch office near the delivery city or state.**
   - Searches: `"<brand>" office <state>`, `"<brand>" branch <nearest big city>`, `"<brand>" regional sales office <state>`
   - Examples: "SAIL Dehradun office", "JSW Steel Rudrapur branch"
3. **Dealer or distributor locator** for the delivery city or state. Many big brands sell only through dealers.
   - Searches: `"<brand>" dealer locator`, `"<brand>" authorised dealer <city>`, `"<brand>" distributor <state>`
   - If the locator is an interactive form you can't read, give the user its link.
4. **Toll-free or customer-care number** from the official site.
5. **Last resort:** IndiaMART, TradeIndia, Justdial or other directory listings. These are **unverified**.

### Rules
- **Office contacts come first.** Use general sales or enquiry emails (sales@, enquiry@, info@, a regional office address) before an individual employee's email. Add a named person only as a backup, with their role, and only if the vendor's own site lists them publicly.
- **Label each contact's source** in the RFQ Tracker `remarks`: `Contact: official website` or `Contact: directory (call to verify)`.
- **Dealer-led brands:** note in `remarks`: "Sells via dealers. RFQ to HO asks them to forward to the nearest authorised distributor for <city>." The RFQ email template already includes that line.
- If the target still isn't met after 3 attempts, leave the field `null` and say exactly what's missing in the contact check. Give the dealer-locator or contact-page link if there is one.

---

## B. Prices

**Target per vendor:** one indicative **unit price, ex-GST, in the item's UOM**.

### Search order

1. **The vendor's own price list**, or its authorised dealers' published prices.
   - Searches: `"<brand>" <item> price list <year>`, `"<brand>" <item> rate per <unit>`
2. **Current market rate for the item in the delivery region.** For commodities (steel, cement, aluminium, copper), use daily price sites and regional market reports.
   - Searches: `<item> price today <state or city>`, `<item> rate <city> <month year>`
3. **IndiaMART and TradeIndia listings** near the delivery city or state.
   - Searches: `site:indiamart.com "<brand>" <item> <city or state>`, `site:indiamart.com <item> <city> price`
4. **B2B aggregators** (BuildKart, Moglix, IndustryBuying and similar).

### Location priority
Use the delivery city first, then the same state, then the nearest big market (e.g. Delhi NCR).

If the price is from another location, add it to `remarks`, e.g. `Price: Delhi rate, 3 Dec 2026, freight to Kashipur extra`.

### Normalise every price before it goes in the sheet
1. **Unit:** convert to the item's UOM. For example ₹58.50/kg with UOM "Ton" becomes **58500**. Check the conversion: 1 Ton = 1000 kg, 1 quintal = 100 kg.
2. **Tax:** make it **ex-GST**. If a price includes GST, divide by (1 + GST%) and note it.
3. **Freight:** keep freight **out of** the Price cell. Put freight information in the Freight & Insurance row.
4. **Ranges:** if you only find a range (e.g. ₹65,000–67,000/ton), use the **midpoint** and note the range in `remarks`.

### What to put in the sheet

| Situation | Price cell | Tag in sheet / Data Basis |
|---|---|---|
| The vendor's own or its dealer's price found | That price | `Web research` |
| Only a general market rate for the item | The market rate | Location text tagged "(estimate)"; Data Basis `Estimate` |
| Nothing found after 3 attempts | `null` (blank) | Explain in the price check what was tried |

Record the **price source, location and date seen** in that vendor's `remarks`, for example:
`Price: IndiaMART dealer listing, Rudrapur, seen 3 Dec 2026`.

### Freshness
- Prefer prices from the **last 2 weeks**.
- Flag anything older than 2 weeks, or with no date, as **stale** in the price check.
- Commodity prices move weekly, so remind the user that only **quoted** prices count for the decision.

---

## C. The check tables (show both in chat before handing over the sheet)

**Contact check**

| Vendor | Email | Phone | Source | Verified? |
|---|---|---|---|---|

**Price check**

| Vendor | Price (ex-GST / UOM) | Source | Location | Date seen | Basis |
|---|---|---|---|---|---|

- **Verified?** means *Official* when the contact is from the vendor's own website, or *Unverified (call first)* when it's from a directory.
- **Basis** is one of Web research, Estimate, or Quote.
- If any cell is still empty, add one line under the table saying what's missing and what the user can do, for example: "Use the dealer locator: <link>".
