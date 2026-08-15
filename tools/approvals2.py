#!/usr/bin/env python3
"""Approval sweep: replay events to find candidate large approvals, live-verify only those.

Note: OZ 5.x _spendAllowance does NOT emit Approval on decrement, so event replay gives
the last *explicitly set* value. We therefore live-verify every candidate before reporting.
"""
import json
from collections import defaultdict
import ec

MAXU = 2 ** 256 - 1
BIG = 10 ** 21  # 1000 tokens


def _li(l):
    v = l.get("logIndex") or "0x0"
    return int(v, 16) if v not in ("0x", "", None) else 0


def _bn(l):
    return int(l["blockNumber"], 16)


def page_logs(addr, topic0, start=0):
    out, frm, guard = [], start, 0
    while guard < 80:
        guard += 1
        batch = ec.logs(addr, topic0=topic0, fromblock=frm, offset=1000)
        if not batch:
            break
        out.extend(batch)
        if len(batch) < 1000:
            break
        last = max(_bn(l) for l in batch)
        frm = last + 1 if last == frm else last
    seen, ded = set(), []
    for l in out:
        k = (l.get("transactionHash"), l.get("logIndex"))
        if k in seen:
            continue
        seen.add(k)
        ded.append(l)
    return ded


def run(tok, nm):
    print("=" * 74)
    print(f"{nm}  {tok}")
    lg = page_logs(tok, ec.topic("Approval(address,address,uint256)"))
    print(f"  Approval events: {len(lg)}")
    last = {}
    for l in sorted(lg, key=lambda x: (_bn(x), _li(x))):
        o = ec.dec_addr(l["topics"][1]); s = ec.dec_addr(l["topics"][2])
        try:
            v = int(l["data"], 16) if l["data"] not in ("0x", "") else 0
        except Exception:
            v = 0
        last[(o, s)] = v
    print(f"  unique (owner,spender) pairs: {len(last)}")
    cands = {k: v for k, v in last.items() if v >= BIG}
    print(f"  candidates with last-set >= 1000 tokens: {len(cands)}")
    # aggregate spender popularity too
    spenders = defaultdict(int)
    for (o, s), v in last.items():
        spenders[s] += 1
    print(f"  distinct spenders ever approved: {len(spenders)}")
    rows = []
    for (o, s), v in sorted(cands.items(), key=lambda x: -x[1]):
        live = ec.dec_uint(ec.call(tok, ec.sel("allowance(address,address)") + ec.enc_addr(o) + ec.enc_addr(s))) or 0
        if live == 0:
            continue
        c = ec.code(s)
        kind = "EOA" if (not c or c == "0x") else "contract"
        m = ec.source(s) if kind == "contract" else {}
        cn = m.get("ContractName", "") if kind == "contract" else ""
        tag = "UNLIMITED" if live >= MAXU - 10 ** 30 else f"{live/1e18:,.2f}"
        rows.append({"owner": o, "spender": s, "spender_kind": kind,
                     "spender_name": cn, "allowance_live": str(live), "human": tag})
    rows.sort(key=lambda r: -int(r["allowance_live"]))
    print(f"  LIVE non-zero large allowances: {len(rows)}")
    for r in rows[:40]:
        print(f"    {r['owner']} -> {r['spender']} [{r['spender_kind']} {r['spender_name']}] {r['human']}")
    # summary by spender
    agg = defaultdict(lambda: [0, 0])
    for r in rows:
        agg[(r["spender"], r["spender_kind"], r["spender_name"])][0] += 1
    print("  -- by spender --")
    for (s, k, cn), (cnt, _) in sorted(agg.items(), key=lambda x: -x[1][0]):
        print(f"    {s} [{k} {cn}] approved by {cnt} owner(s)")
    return rows, {f"{s}": {"kind": k, "name": cn, "owners": cnt}
                  for (s, k, cn), (cnt, _) in agg.items()}


if __name__ == "__main__":
    out = {}
    for tok, nm in [("0xd0580192E98eA6CEB9c7b6191Ed2E27560911697", "trUSD"),
                    ("0x280839980a7eD0D7717F64125fE241012E5F5815", "strUSD")]:
        rows, agg = run(tok, nm)
        out[nm] = {"large_live_approvals": rows, "by_spender": agg}
    with open("approvals_out.json", "w") as f:
        json.dump(out, f, indent=2)
    print("\nwrote approvals_out.json")
