#!/usr/bin/env python3
"""
Working-day calculator for the Purchase Vendor Comparison Agent (Prakash Industries).

Working days = Monday to Saturday. Non-working days = every Sunday + Government of India
gazetted (compulsory) holidays for Central Government offices.

SOURCE (official, Department of Personnel & Training, Ministry of Personnel, PG & Pensions):
  2026: DoPT O.M. F.No. 12/2/2023-JCA dated 03 July 2025,
        "Holidays to be observed in Central Government Offices during the year 2026",
        Annexure-I (17 holidays, Delhi/New Delhi administrative offices).
        https://doptcirculars.nic.in  (order list, 03/07/2025)
        copy: https://dmd.esic.gov.in/attachments/circularfile/DOPR_Office_Memorandum_English_1764568540.pdf
  2027: DoPT O.M. F.No. 12/2/2023-JCA dated 16 July 2026,
        "Holidays to be observed in Central Government Offices during the year 2027",
        Annexure-I (17 holidays, Delhi/New Delhi administrative offices).
        https://dopt.gov.in/central_documents/holidays-to-be-observed-in-central-government-offices-during-the-year-2027-regarding
        copy: https://dtf.in/wp-content/files/DoPT_O.M._dated_16.07.2026__Holidays_to_be_observed_in_Central_Government_Offices_during_the_year_2027_-_reg...PDF

NOTES
  * The Annexure-I list is the Delhi/New Delhi list. 14 of the 17 are compulsory everywhere in India;
    the other 3 (Holi, Ram Navami, Janmashtami in the Delhi list) are picked per state by the
    Central Govt Employees Welfare Coordination Committee, so an Uttarakhand office may differ on
    those 3. We use the Delhi list as published.
  * Id-ul-Fitr, Id-ul-Zuha, Muharram and Id-e-Milad can shift by a day with moon sighting; DoPT
    announces any change separately. Update the table if that happens.
  * Holidays that fall on a Sunday are listed for completeness; they change nothing.
  * For a year not in the table the script refuses to guess and raises an error.

Usage:
    python3 workdays.py 2026-12-05 2        # -> date 2 working days after 5 Dec 2026
    python3 workdays.py --check 2026-12-25  # -> is it a working day?
"""
import argparse
import datetime as dt
import sys

HOLIDAYS = {
    2026: {  # DoPT O.M. 03-07-2025, Annexure-I
        dt.date(2026, 1, 26): "Republic Day",
        dt.date(2026, 3, 4): "Holi",
        dt.date(2026, 3, 21): "Id-ul-Fitr",
        dt.date(2026, 3, 26): "Ram Navami",
        dt.date(2026, 3, 31): "Mahavir Jayanti",
        dt.date(2026, 4, 3): "Good Friday",
        dt.date(2026, 5, 1): "Buddha Purnima",
        dt.date(2026, 5, 27): "Id-ul-Zuha (Bakrid)",
        dt.date(2026, 6, 26): "Muharram",
        dt.date(2026, 8, 15): "Independence Day",
        dt.date(2026, 8, 26): "Milad-un-Nabi / Id-e-Milad",
        dt.date(2026, 9, 4): "Janmashtami (Vaishnav)",
        dt.date(2026, 10, 2): "Mahatma Gandhi's Birthday",
        dt.date(2026, 10, 20): "Dussehra",
        dt.date(2026, 11, 8): "Diwali (Deepavali)",   # Sunday
        dt.date(2026, 11, 24): "Guru Nanak's Birthday",
        dt.date(2026, 12, 25): "Christmas Day",
    },
    2027: {  # DoPT O.M. 16-07-2026, Annexure-I
        dt.date(2027, 1, 26): "Republic Day",
        dt.date(2027, 3, 10): "Id-ul-Fitr",
        dt.date(2027, 3, 23): "Holi",
        dt.date(2027, 3, 26): "Good Friday",
        dt.date(2027, 4, 15): "Ram Navami",
        dt.date(2027, 4, 19): "Mahavir Jayanti",
        dt.date(2027, 5, 17): "Id-ul-Zuha (Bakrid)",
        dt.date(2027, 5, 20): "Buddha Purnima",
        dt.date(2027, 6, 16): "Muharram",
        dt.date(2027, 8, 15): "Independence Day / Id-e-Milad",  # Sunday, both on the same day
        dt.date(2027, 8, 25): "Janmashtami (Vaishnav)",
        dt.date(2027, 10, 2): "Mahatma Gandhi's Birthday",
        dt.date(2027, 10, 9): "Dussehra (Vijaya Dashmi)",
        dt.date(2027, 10, 29): "Diwali (Deepavali)",
        dt.date(2027, 11, 14): "Guru Nanak's Birthday",       # Sunday
        dt.date(2027, 12, 25): "Christmas Day",
    },
}


class HolidayTableMissing(Exception):
    pass


# The Holidays tab of the RFQ Register is the list the user edits. When a CSV export of it is loaded
# (use_sheet), it replaces the built-in list for the years it covers; differences are reported as warnings.
SHEET = None   # {date: name} or None


def use_sheet(csv_path):
    """Load the Holidays tab (CSV export: Date,Holiday,Year,Source). Returns a list of plain-English warnings."""
    import csv
    global SHEET
    rows = list(csv.reader(open(csv_path, encoding="utf-8-sig", newline="")))
    if not rows or [h.strip() for h in rows[0][:4]] != ["Date", "Holiday", "Year", "Source"]:
        raise ValueError("The Holidays tab does not have the columns Date, Holiday, Year, Source in that order.")
    found, bad = {}, []
    for n, r in enumerate(rows[1:], start=2):
        if not r or not r[0].strip():
            continue
        try:
            found[dt.date.fromisoformat(r[0].strip()[:10])] = (r[1] if len(r) > 1 else "").strip() or "Holiday"
        except ValueError:
            bad.append(f"row {n}: '{r[0]}' is not a date (use YYYY-MM-DD)")
    if not found:
        raise ValueError("The Holidays tab has no dates.")
    warn = list(bad)
    years = {d.year for d in found}
    builtin = {d for y in years if y in HOLIDAYS for d in HOLIDAYS[y]}
    for d in sorted(builtin - set(found)):
        warn.append(f"{d:%d %b %Y} ({HOLIDAYS[d.year][d]}) is in the built-in Government of India list but not in the Holidays tab")
    for d in sorted(set(found) - builtin):
        if d.year in HOLIDAYS:
            warn.append(f"{d:%d %b %Y} ({found[d]}) is in the Holidays tab but not in the built-in list (added by the team?)")
    SHEET = found
    SHEET_YEARS.clear(); SHEET_YEARS.update(years)
    return warn


SHEET_YEARS = set()


def _parse(d):
    if isinstance(d, dt.datetime):
        return d.date()
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d).strip()[:10])


def holiday_name(d):
    d = _parse(d)
    if SHEET is not None and d.year in SHEET_YEARS:
        return SHEET.get(d)
    if d.year not in HOLIDAYS:
        raise HolidayTableMissing(
            f"The holiday list for {d.year} is not loaded yet. Please add the Government of India "
            f"gazetted holiday list for {d.year} before working out dates in that year.")
    return HOLIDAYS[d.year].get(d)


def is_working_day(d):
    d = _parse(d)
    return d.weekday() != 6 and holiday_name(d) is None   # weekday 6 = Sunday


def add_working_days(start, n):
    """Date that is n working days after start (start itself is not counted)."""
    d = _parse(start)
    if n < 0:
        raise ValueError("n must be 0 or more")
    while n > 0:
        d += dt.timedelta(days=1)
        if is_working_day(d):
            n -= 1
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("start", nargs="?")
    ap.add_argument("n", nargs="?", type=int)
    ap.add_argument("--check")
    ap.add_argument("--holidays", help="CSV export of the Register's Holidays tab (the sheet is the list the team edits)")
    a = ap.parse_args()
    try:
        if a.holidays:
            for w in use_sheet(a.holidays):
                print("Note: " + w, file=sys.stderr)
        if a.check:
            d = _parse(a.check)
            print(f"{d:%a %d %b %Y}: " + ("working day" if is_working_day(d) else
                  f"holiday ({holiday_name(d) or 'Sunday'})"))
        elif a.start and a.n is not None:
            print(add_working_days(a.start, a.n).isoformat())
        else:
            ap.error("give START N, or --check DATE")
    except HolidayTableMissing as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
