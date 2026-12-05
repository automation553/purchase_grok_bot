#!/usr/bin/env python3
"""
SOP scorecard - follows docs/scoring.md (the user's scoring rules). Scores are shown in chat only;
no score columns go into the sheet. Every run uses this script; never hand-judged totals.

Per factor (each 0-10):
  India rank      = 11 - rank (rank 1 = 10); not ranked = 3
  North India     = 0-10 judged by the rubric in docs/scoring.md; an INPUT with a one-line reason (required)
  Payment terms   = 4 + credit_days/10 - advance_pct x 0.04, capped 0-10; unknown = 5
  Landed price    = 10 x lowest landed / this vendor's landed; unknown = 5
                    landed = ex-GST total of all items + freight (freight per unit x total qty; included = 0)
Total (out of 100) = 10 x sum(score x weight) / sum(weights)
Weights (rank / north / payment / landed): Preliminary 30/40/30/0, Final 25/35/20/20.
They can be changed with --weights "25,35,20,20" but must total 100.

Usage:
  scorecard.py --data data.json --inputs scoring_inputs.json --stage Final [--weights 25,35,20,20] [--md out.md] [--order-out order.json]
  scorecard.py --selftest
data.json is the build JSON (register.py to-build); inputs per vendor:
  {"vendors": {"<name>": {"india_rank": 3 | null, "india_rank_evidence": "brief source",
                          "india_rank_evidence_weak": false, "north_india": 8, "north_india_reason": "...",
                          "credit_days": 45 | null, "advance_pct": 0 | null, "freight_per_unit": 850 | null}}}
--order-out writes {"Sheet 1 Position": {"<vendor>": 1, ...}} for the top 5, to copy into Vendor Lines.
"""
import argparse
import json
import sys

DEFAULT_WEIGHTS = {"Preliminary": (30, 40, 30, 0), "Final": (25, 35, 20, 20)}


class ScoreError(Exception):
    pass


def rank_score(rank):
    if rank in (None, ""):
        return 3.0
    return float(max(0, min(10, 11 - int(rank))))


def payment_score(credit_days, advance_pct):
    if credit_days in (None, "") and advance_pct in (None, ""):
        return 5.0
    c = float(credit_days or 0)
    a = float(advance_pct or 0)
    return round(max(0.0, min(10.0, 4 + c / 10 - a * 0.04)), 2)


def landed_scores(landed):
    known = [v for v in landed.values() if v]
    low = min(known) if known else None
    return {k: (round(10 * low / v, 2) if v and low else 5.0) for k, v in landed.items()}


def parse_weights(s, stage):
    if not s:
        return DEFAULT_WEIGHTS[stage]
    w = tuple(float(x) for x in s.split(","))
    if len(w) != 4 or abs(sum(w) - 100) > 1e-9 or any(x < 0 for x in w):
        raise ScoreError("Weights must be 4 numbers (rank, North India, payment, landed) that add up to 100.")
    return w


def score(data, inputs, stage, weights):
    trk = {t["vendor"]: t for t in data["tracker"]}
    items = data["items"]
    total_qty = sum(i["qty"] or 0 for i in items)
    if stage == "Final":
        pool = [n for n, t in trk.items() if t.get("quote_status") == "Quote received"]
        prices = {c["vendor"]: c["prices"] for c in data["comparison"]}
    else:
        pool = list(trk)
        prices = {c["vendor"]: c["prices"] for c in data["comparison"]}
    rows, problems = [], []
    landed = {}
    for n in pool:
        inp = inputs.get("vendors", {}).get(n)
        if inp is None:
            problems.append(f"{n}: no scoring inputs")
            continue
        if inp.get("north_india") in (None, ""):
            problems.append(f"{n}: North India score missing (judge it by the rubric, 0-10, with a reason)")
        elif not str(inp.get("north_india_reason") or "").strip():
            problems.append(f"{n}: North India score needs a one-line reason")
        elif not 0 <= float(inp["north_india"]) <= 10:
            problems.append(f"{n}: North India score must be 0-10")
        lp = None
        pr = prices.get(n)
        if stage == "Final" and pr and all(p is not None for p in pr) and inp.get("freight_per_unit") not in (None, ""):
            ex = sum((i["qty"] or 0) * p for i, p in zip(items, pr))
            lp = ex + float(inp["freight_per_unit"]) * total_qty
        landed[n] = lp
        rows.append({"vendor": n, "rank": inp.get("india_rank"), "rank_s": rank_score(inp.get("india_rank")),
                     "rank_evidence": (inp.get("india_rank_evidence") or "").strip(),
                     "rank_evidence_weak": bool(inp.get("india_rank_evidence_weak")),
                     "north_s": float(inp.get("north_india") or 0), "north_reason": inp.get("north_india_reason") or "",
                     "pay_s": payment_score(inp.get("credit_days"), inp.get("advance_pct")),
                     "credit": inp.get("credit_days"), "adv": inp.get("advance_pct"), "landed": lp})
    if problems:
        raise ScoreError("Cannot score yet:\n- " + "\n- ".join(problems))
    ls = landed_scores(landed) if stage == "Final" else {}
    wr, wn, wp, wl = weights
    for r in rows:
        r["landed_s"] = ls.get(r["vendor"], 5.0) if stage == "Final" else None
        num = r["rank_s"] * wr + r["north_s"] * wn + r["pay_s"] * wp + (r["landed_s"] or 0) * wl
        r["total"] = round(10 * num / (wr + wn + wp + wl), 1)
    rows.sort(key=lambda r: (-r["total"], r["landed"] or float("inf"), -r["north_s"]))
    for i, r in enumerate(rows, 1):
        r["place"] = i
    return rows


def markdown(rows, stage, weights, rfq):
    wr, wn, wp, wl = weights
    f = lambda x: "unknown" if x is None else f"{x:,.0f}"
    out = [f"**SOP scorecard {rfq} ({stage})** - weights rank {wr:g} / North India {wn:g} / payment {wp:g} / landed {wl:g}. "
           f"Each factor 0-10; total out of 100.", "",
           "| Place | Vendor | Rank score | North India (reason) | Payment score | Landed price (Rs) | Landed score | **Total /100** |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["rank"] not in (None, ""):
            ev = r.get("rank_evidence") or ""
            weak = "; weak evidence" if r.get("rank_evidence_weak") else ""
            rk = f"{r['rank_s']:g} (rank {r['rank']}" + (f"; {ev}" if ev else "") + weak + ")"
        else:
            rk = "3 (not ranked)"
        pay = f"{r['pay_s']:g} ({'unknown' if r['credit'] is None and r['adv'] is None else str(r['credit'] or 0) + ' d credit, ' + str(r['adv'] or 0) + '% adv'})"
        out.append(f"| {r['place']} | {r['vendor']} | {rk} | {r['north_s']:g} ({r['north_reason']}) | {pay} | "
                   f"{f(r['landed']) if stage == 'Final' else '-'} | {r['landed_s'] if stage == 'Final' else '-'} | **{r['total']:.1f}** |")
    return "\n".join(out) + "\n"


def selftest():
    cases = [((45, 0), 8.5), ((30, 0), 7.0), ((0, 0), 4.0), ((0, 100), 0.0), ((None, None), 5.0), ((90, 0), 10.0)]
    ok = True
    for (c, a), exp in cases:
        got = payment_score(c, a)
        print(f"payment credit={c} advance={a}: {got} (expected {exp}) {'OK' if got == exp else 'FAIL'}")
        ok &= got == exp
    for rk, exp in ((1, 10), (5, 6), (None, 3)):
        got = rank_score(rk)
        print(f"rank {rk}: {got} (expected {exp}) {'OK' if got == exp else 'FAIL'}")
        ok &= got == exp
    ls = landed_scores({"a": 100.0, "b": 125.0, "c": None})
    print(f"landed 100/125/unknown: {ls} {'OK' if ls == {'a': 10.0, 'b': 8.0, 'c': 5.0} else 'FAIL'}")
    ok &= ls == {"a": 10.0, "b": 8.0, "c": 5.0}
    try:
        parse_weights("30,40,20,20", "Final"); ok = False; print("weights not totalling 100: accepted FAIL")
    except ScoreError:
        print("weights not totalling 100: refused OK")
    # total formula: all 10s -> 100
    t = 10 * (10 * 25 + 10 * 35 + 10 * 20 + 10 * 20) / 100
    print(f"all-10 total = {t} {'OK' if t == 100 else 'FAIL'}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data"); ap.add_argument("--inputs"); ap.add_argument("--stage", choices=list(DEFAULT_WEIGHTS))
    ap.add_argument("--weights"); ap.add_argument("--md"); ap.add_argument("--order-out")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    try:
        w = parse_weights(a.weights, a.stage)
        data = json.load(open(a.data, encoding="utf-8"))
        rows = score(data, json.load(open(a.inputs, encoding="utf-8")), a.stage, w)
    except ScoreError as e:
        print(str(e), file=sys.stderr); sys.exit(2)
    md = markdown(rows, a.stage, w, data["rfq_id"])
    print(md)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(md)
    if a.order_out:
        json.dump({"Sheet 1 Position": {r["vendor"]: r["place"] for r in rows[:5]}}, open(a.order_out, "w"), indent=2)


if __name__ == "__main__":
    main()
