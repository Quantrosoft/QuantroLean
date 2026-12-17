#!/usr/bin/env python3
# MIT License - Copyright (c) 2025 Quantrosoft Pte. Ltd.
#
# Differential-test comparison for the MQL compiler: match the trade list our MQL backtest host produced (the EA
# compiled by QuantroLean and run on bars, MqlCompiler.RunTest --backtest) against MetaTrader 5's own trade list for
# the SAME expert on the SAME bars, and report the differences. A match trade for trade (entry/exit time, price and
# profit within tolerance) is the goal - the MQL equivalent of the Pine-vs-TradingView check.
#
# Both files are read by their header, so several layouts work without a flag:
#   - our host:      open_time,type,volume,open_price,close_time,close_price,profit
#   - NsHost _trades: seq,entryUtc,exitUtc,exitTickUtc,side,contracts,entryPx,exitPx,profit,cumProfit,...
#   - a generic one:  entry_time,side,volume,entry_price,exit_time,exit_price,profit (any of the known aliases)
# Times: "yyyy.MM.dd HH:mm[:ss[.fff]]" or unix seconds. Side: anything containing "sell"/"short" is SELL, else BUY.
#
# Usage: python -I mql_diff.py --mine <our_trades.csv> --ref <mt5_trades.csv> [--point 0.00001]
#        [--price-tol-pts 1] [--profit-tol 0.01] [--time-tol-s 60]
# Exit code 0 = every trade matched within tolerance and no trade left over on either side.

import argparse
import csv
import sys
from datetime import datetime, timezone

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

# column-name aliases, lowercased
ENTRY_TIME = ("entryutc", "open_time", "entry_time", "time_in", "opentime")
EXIT_TIME = ("exitutc", "close_time", "exit_time", "time_out", "closetime")
SIDE = ("side", "type", "direction")
VOLUME = ("contracts", "volume", "lots", "size")
ENTRY_PX = ("entrypx", "open_price", "entry_price", "price_in", "openprice")
EXIT_PX = ("exitpx", "close_price", "exit_price", "price_out", "closeprice")
PROFIT = ("profit", "pnl", "profitloss")


def parse_time(s):
    s = s.strip()
    if not s:
        return None
    # unix seconds?
    if s.isdigit():
        return int(s)
    # strip milliseconds
    if "." in s and " " in s:
        head, _, tail = s.rpartition(".")
        if tail.isdigit() and ":" in head:
            s = head
    s = s.replace(".", "-", 2)  # only the date part uses dots (yyyy.MM.dd)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return int((datetime.strptime(s, fmt).replace(tzinfo=timezone.utc) - EPOCH).total_seconds())
        except ValueError:
            continue
    raise ValueError(f"cannot parse time {s!r}")


def col(header, aliases):
    low = [h.strip().lower() for h in header]
    for a in aliases:
        if a in low:
            return low.index(a)
    return -1


# MT5 tester "Deals" ledger aliases (one row per fill: an IN deal opens, an OUT deal closes a position)
DEAL_TIME = ("time", "time_utc", "tickutc", "datetime")
DEAL_DIR = ("direction", "entry")           # in / out / inout
DEAL_POS = ("position", "position_id", "positionid", "order", "deal")
DEAL_PRICE = ("price", "dealpx")


def load(path):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    rows = [r for r in rows if r and not (len(r) == 1 and r[0].strip() == "")]
    if len(rows) < 1:
        return []
    header = rows[0]
    ci = {k: col(header, al) for k, al in
          (("et", ENTRY_TIME), ("xt", EXIT_TIME), ("sd", SIDE), ("vol", VOLUME), ("ep", ENTRY_PX), ("xp", EXIT_PX), ("pf", PROFIT))}
    # A deals ledger (MT5 tester report): no round-trip entry column, but a time + a direction (in/out) + a price.
    if (ci["et"] < 0 or ci["xt"] < 0) and col(header, DEAL_DIR) >= 0 and col(header, DEAL_PRICE) >= 0 and col(header, DEAL_TIME) >= 0:
        return load_deals(path, header, rows)
    if ci["et"] < 0 or ci["ep"] < 0:
        raise SystemExit(f"{path}: no entry-time/entry-price column found in header {header}")
    out = []
    for r in rows[1:]:
        if len(r) <= max(v for v in ci.values() if v >= 0):
            continue
        try:
            side_raw = r[ci["sd"]].strip().lower() if ci["sd"] >= 0 else "buy"
            side = "SELL" if ("sell" in side_raw or "short" in side_raw or side_raw == "1") else "BUY"
            out.append({
                "entry_t": parse_time(r[ci["et"]]),
                "exit_t": parse_time(r[ci["xt"]]) if ci["xt"] >= 0 and r[ci["xt"]].strip() else None,
                "side": side,
                "vol": float(r[ci["vol"]]) if ci["vol"] >= 0 and r[ci["vol"]].strip() else 0.0,
                "entry_px": float(r[ci["ep"]]),
                "exit_px": float(r[ci["xp"]]) if ci["xp"] >= 0 and r[ci["xp"]].strip() else 0.0,
                "profit": float(r[ci["pf"]]) if ci["pf"] >= 0 and r[ci["pf"]].strip() else 0.0,
            })
        except ValueError as e:
            print(f"{path}: skipping row {r}: {e}", file=sys.stderr)
    out.sort(key=lambda t: (t["entry_t"], t["side"]))
    return out


def load_deals(path, header, rows):
    # Pair an MT5 deals ledger into round trips: an IN deal opens a position, an OUT deal closes it (matched by the
    # position id, or FIFO when there is none). The round trip's side is the IN deal's type; its profit is the OUT
    # deal's profit (MT5 books the result on the closing deal).
    ti, di, pri = col(header, DEAL_TIME), col(header, DEAL_DIR), col(header, DEAL_PRICE)
    posi, voli, pfi, sdi = col(header, DEAL_POS), col(header, VOLUME), col(header, PROFIT), col(header, SIDE)
    need = max(x for x in (ti, di, pri) if x >= 0)
    deals = []
    for r in rows[1:]:
        if len(r) <= need:
            continue
        d = r[di].strip().lower()
        if "in" not in d and "out" not in d:
            continue
        try:
            t = parse_time(r[ti])
        except ValueError:
            continue
        side_raw = r[sdi].strip().lower() if sdi >= 0 else ""
        deals.append({
            "t": t,
            "dir": "out" if ("out" in d and "in" not in d.replace("inout", "")) else ("inout" if "inout" in d or "in/out" in d else "in"),
            "pos": r[posi].strip() if posi >= 0 else "",
            "vol": float(r[voli]) if voli >= 0 and r[voli].strip() else 0.0,
            "px": float(r[pri]),
            "profit": float(r[pfi]) if pfi >= 0 and r[pfi].strip() else 0.0,
            "side": "SELL" if ("sell" in side_raw or "short" in side_raw) else "BUY",
        })
    deals.sort(key=lambda d: d["t"])
    out, open_fifo, open_by_pos = [], [], {}
    for d in deals:
        is_in = d["dir"] == "in"
        if is_in:
            if d["pos"]:
                open_by_pos[d["pos"]] = d
            else:
                open_fifo.append(d)
            continue
        e = open_by_pos.pop(d["pos"], None) if d["pos"] else (open_fifo.pop(0) if open_fifo else None)
        if e is None:
            continue
        out.append({
            "entry_t": e["t"], "exit_t": d["t"], "side": e["side"], "vol": e["vol"],
            "entry_px": e["px"], "exit_px": d["px"], "profit": d["profit"],
        })
    out.sort(key=lambda t: (t["entry_t"], t["side"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mine", required=True, help="our host's trade CSV")
    ap.add_argument("--ref", required=True, help="MetaTrader 5's trade CSV for the same EA and bars")
    ap.add_argument("--point", type=float, default=0.00001, help="one point in price (for the point tolerance)")
    ap.add_argument("--price-tol-pts", type=float, default=1.0, help="allowed entry/exit price diff in points")
    ap.add_argument("--profit-tol", type=float, default=0.01, help="allowed profit diff in account currency")
    ap.add_argument("--time-tol-s", type=int, default=60, help="allowed entry-time diff in seconds when pairing")
    args = ap.parse_args()

    mine = load(args.mine)
    ref = load(args.ref)
    print(f"mine: {len(mine)} trades   ref: {len(ref)} trades")

    # greedy nearest-entry pairing within the time tolerance and the same side
    used = [False] * len(mine)
    matched, price_bad, profit_bad = 0, 0, 0
    max_entry_pts = max_exit_pts = max_profit = 0.0
    unmatched_ref = []
    for rt in ref:
        best, bestd = -1, args.time_tol_s + 1
        for i, mt in enumerate(mine):
            if used[i] or mt["side"] != rt["side"]:
                continue
            d = abs(mt["entry_t"] - rt["entry_t"])
            if d < bestd:
                best, bestd = i, d
        if best < 0:
            unmatched_ref.append(rt)
            continue
        used[best] = True
        matched += 1
        mt = mine[best]
        ep = abs(mt["entry_px"] - rt["entry_px"]) / args.point
        xp = abs(mt["exit_px"] - rt["exit_px"]) / args.point if rt["exit_t"] else 0.0
        pf = abs(mt["profit"] - rt["profit"])
        max_entry_pts = max(max_entry_pts, ep)
        max_exit_pts = max(max_exit_pts, xp)
        max_profit = max(max_profit, pf)
        if ep > args.price_tol_pts or xp > args.price_tol_pts:
            price_bad += 1
        if pf > args.profit_tol:
            profit_bad += 1
    unmatched_mine = [mine[i] for i in range(len(mine)) if not used[i]]

    print(f"matched: {matched}   unmatched ref: {len(unmatched_ref)}   unmatched mine: {len(unmatched_mine)}")
    print(f"max entry diff: {max_entry_pts:.2f} pts   max exit diff: {max_exit_pts:.2f} pts   max profit diff: {max_profit:.2f}")
    print(f"price mismatches: {price_bad}   profit mismatches: {profit_bad}")
    ok = (not unmatched_ref and not unmatched_mine and price_bad == 0 and profit_bad == 0)
    if not ok:
        for rt in unmatched_ref[:5]:
            print(f"  ref not matched: {fmt(rt)}", file=sys.stderr)
        for mt in unmatched_mine[:5]:
            print(f"  mine not matched: {fmt(mt)}", file=sys.stderr)
    print("VERDICT: IDENTICAL within tolerance" if ok else "VERDICT: DIFFERENCES")
    return 0 if ok else 1


def fmt(t):
    et = datetime.fromtimestamp(t["entry_t"], timezone.utc).strftime("%Y.%m.%d %H:%M")
    return f"{et} {t['side']} vol={t['vol']} in={t['entry_px']} out={t['exit_px']} profit={t['profit']:.2f}"


if __name__ == "__main__":
    sys.exit(main())
