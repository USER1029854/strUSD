#!/usr/bin/env python3
"""Enumerate live role holders on a contract by replaying RoleGranted/RoleRevoked."""
import json, sys
import ec

T_GRANTED = ec.topic("RoleGranted(bytes32,address,address)")
T_REVOKED = ec.topic("RoleRevoked(bytes32,address,address)")

NAMED = {}
for n in ["REWARDER_ROLE", "BLACKLIST_MANAGER_ROLE", "FULL_RESTRICTED_STAKER_ROLE",
          "TIMELOCK_ADMIN_ROLE", "MINTER_ROLE", "BURNER_ROLE", "PAUSER_ROLE",
          "UPGRADER_ROLE", "ADMIN_ROLE", "OPERATOR_ROLE", "GATEKEEPER_ROLE",
          "MINTER_CONTRACT", "REDEEMER_ROLE", "MANAGER_ROLE", "BLACKLISTED_ROLE",
          "WHITELISTED_ROLE", "SOFT_RESTRICTED_STAKER_ROLE", "TIMELOCK_ROLE",
          "CONFIGURATOR_ROLE", "TREASURY_ROLE", "DEFAULT_ADMIN_ROLE"]:
    NAMED[ec.topic(n)] = n
NAMED["0x" + "00" * 32] = "DEFAULT_ADMIN_ROLE"


def role_name(h):
    return NAMED.get(h.lower(), h)


def enumerate_roles(addr, fromblock=0, label=""):
    grants = ec.logs(addr, topic0=T_GRANTED, fromblock=fromblock, offset=1000)
    revokes = ec.logs(addr, topic0=T_REVOKED, fromblock=fromblock, offset=1000)
    events = []
    for lg in grants:
        events.append(("grant", lg))
    for lg in revokes:
        events.append(("revoke", lg))
    events.sort(key=lambda e: (int(e[1]["blockNumber"], 16), int(e[1].get("logIndex", "0x0") or "0x0", 16)))
    state = {}
    history = []
    for kind, lg in events:
        tp = lg["topics"]
        role = tp[1]
        acct = ec.dec_addr(tp[2])
        sender = ec.dec_addr(tp[3]) if len(tp) > 3 else None
        blk = int(lg["blockNumber"], 16)
        history.append({"kind": kind, "role": role_name(role), "role_hash": role,
                        "account": acct, "sender": sender, "block": blk,
                        "tx": lg.get("transactionHash")})
        key = (role, acct)
        if kind == "grant":
            state[key] = {"role": role_name(role), "role_hash": role, "account": acct,
                          "granted_block": blk, "granted_by": sender, "tx": lg.get("transactionHash")}
        else:
            state.pop(key, None)
    print(f"\n{'='*78}\n{label or addr}  ({addr})")
    print(f"  events: {len(grants)} grants, {len(revokes)} revokes")
    print(f"\n  --- CURRENT ROLE HOLDERS ({len(state)}) ---")
    by_role = {}
    for v in state.values():
        by_role.setdefault(v["role"], []).append(v)
    for r in sorted(by_role):
        print(f"   {r}:")
        for v in by_role[r]:
            print(f"      {v['account']}   (granted blk {v['granted_block']} by {v['granted_by']})")
    if len(grants) >= 1000 or len(revokes) >= 1000:
        print("  !! WARNING: hit 1000-log page cap; may be truncated")
    return {"current": list(state.values()), "history": history,
            "truncated": len(grants) >= 1000 or len(revokes) >= 1000}


if __name__ == "__main__":
    res = {}
    for a in sys.argv[1:]:
        res[a] = enumerate_roles(a)
    with open("roles_out.json", "w") as f:
        json.dump(res, f, indent=2)
    print("\nwrote roles_out.json")
