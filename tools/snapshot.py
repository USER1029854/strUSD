#!/usr/bin/env python3
"""Capture the full live-state snapshot for the strUSD graph, anchored to a block."""
import json
import ec

V = "0x280839980a7eD0D7717F64125fE241012E5F5815"
VI = "0x521e98ba48e58d34293d9628e76c1b6e366906ff"
SILO = "0xf7c0d8853e69dcd37ee7599c6280d2632f3360b4"
T = "0xd0580192E98eA6CEB9c7b6191Ed2E27560911697"
TI = "0xb1d133fe29255eb4ac9b05d647d49cd7f05ff631"
MINT = "0xe16b821b9f6b0a6f06a2c4a61d5d1f71cfa53f1e"
DIST = "0xa0c49ffa4b7941830235cde974d9b2a8420cd375"
TL = "0x7af35ab3e5373da511c5f1331f44335a36da1a55"
SAFE = "0x0c6bbfd2d5666d44bf28580edeec0263692c8316"
POOL = "0x25a637C80AD90177d0B3fF28aa2D3F74F7165ccb"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
CUST = "0x63392eab47926f6ee3e6aca285b367a952001cc7"
SLOT_IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"

blk = ec._get({"module": "proxy", "action": "eth_blockNumber"}, cache=False).get("result")
snap = {"block": blk, "block_dec": int(blk, 16) if blk else None}
print("anchor block:", snap["block_dec"], blk)


def u(to, sig, args=""):
    return ec.dec_uint(ec.call(to, ec.sel(sig) + args, cache=False))


def a(to, sig, args=""):
    r = ec.call(to, ec.sel(sig) + args, cache=False)
    return ec.dec_addr(r) if r and r != "0x" and len(r) >= 66 else None


def bal(tok, who):
    return u(tok, "balanceOf(address)", ec.enc_addr(who))


snap["vault"] = {
    "proxy": V, "impl_live": ec.dec_addr(ec.storage(V, SLOT_IMPL, cache=False)),
    "impl_expected": VI,
    "asset": a(V, "asset()"), "silo": a(V, "silo()"),
    "owner_defaultAdmin": a(V, "owner()"),
    "pendingDefaultAdmin_raw": ec.call(V, ec.sel("pendingDefaultAdmin()"), cache=False),
    "defaultAdminDelay": u(V, "defaultAdminDelay()"),
    "totalSupply": str(u(V, "totalSupply()")), "totalAssets": str(u(V, "totalAssets()")),
    "cooldownDuration": u(V, "cooldownDuration()"),
    "vestingAmount": str(u(V, "vestingAmount()")),
    "lastDistributionTimestamp": u(V, "lastDistributionTimestamp()"),
    "unvested": str(u(V, "getUnvestedAmount()")),
    "convertToAssets_1e18": str(u(V, "convertToAssets(uint256)", ec.enc_uint(10 ** 18))),
    "custom_slot3": ec.storage(V, hex(0x3C4D5E6F7A8B9C0D1E2F3A4B5C6D7E8F9A0B1C2D3E4F5A6B7C8D9E0F1A2B3C00 + 3), cache=False),
    "asset_balance_of_vault": str(bal(T, V)),
}
snap["silo"] = {"address": SILO, "stakingVault": a(SILO, "stakingVault()"),
                "trUSD": a(SILO, "trUSD()"), "trUSD_balance": str(bal(T, SILO))}
snap["trUSD"] = {
    "proxy": T, "impl_live": ec.dec_addr(ec.storage(T, SLOT_IMPL, cache=False)),
    "impl_expected": TI, "minter": a(T, "minter()"),
    "owner_defaultAdmin": a(T, "owner()"), "defaultAdminDelay": u(T, "defaultAdminDelay()"),
    "totalSupply": str(u(T, "totalSupply()")),
    "slot0_raw": ec.storage(T, "0x0", cache=False),
}
snap["minting"] = {
    "address": MINT, "trUSD": a(MINT, "TRUSD_ADDRESS()"),
    "owner_defaultAdmin": a(MINT, "owner()"), "paused": u(MINT, "paused()"),
    "globalMaxMintPerBlock": str(u(MINT, "globalMaxMintPerBlock()")),
    "globalMaxRedeemPerBlock": str(u(MINT, "globalMaxRedeemPerBlock()")),
    "stablesDeltaLimit": u(MINT, "stablesDeltaLimit()"),
    "custodians": [CUST],
    "USDC_balance": str(bal(USDC, MINT)), "USDT_balance": str(bal(USDT, MINT)),
}
snap["custodian_eoa"] = {"address": CUST, "USDC": str(bal(USDC, CUST)),
                         "USDT": str(bal(USDT, CUST)), "codesize": 0}
snap["distributor"] = {
    "address": DIST, "owner": a(DIST, "owner()"), "pendingOwner": a(DIST, "pendingOwner()"),
    "operator": a(DIST, "operator()"), "stakingVault": a(DIST, "STAKING_VAULT()"),
    "trUSD_balance": str(bal(T, DIST)),
    "allowance_to_vault": str(u(T, "allowance(address,address)", ec.enc_addr(DIST) + ec.enc_addr(V))),
}
snap["timelock"] = {"address": TL, "minDelay": u(TL, "getMinDelay()")}
snap["safe"] = {"address": SAFE, "threshold": u(SAFE, "getThreshold()"),
                "nonce": u(SAFE, "nonce()"),
                "singleton": ec.dec_addr(ec.storage(SAFE, "0x0", cache=False)),
                "guard": ec.storage(SAFE, "0x" + ec.keccak256(b"guard_manager.guard.address").hex(), cache=False),
                "fallbackHandler": ec.storage(SAFE, "0x" + ec.keccak256(b"fallback_manager.handler.address").hex(), cache=False)}
r = ec.call(SAFE, ec.sel("getOwners()"), cache=False)
if r and len(r) > 130:
    b = r[2:]; n = int(b[64:128], 16)
    snap["safe"]["owners"] = ["0x" + b[128 + i * 64 + 24:128 + (i + 1) * 64] for i in range(n)]
snap["pool"] = {
    "address": POOL, "name": "strUSD/trUSD", "A": u(POOL, "A()"), "fee": u(POOL, "fee()"),
    "totalSupply_LP": str(u(POOL, "totalSupply()")),
    "virtual_price": str(u(POOL, "get_virtual_price()")),
    "coin0": a(POOL, "coins(uint256)", ec.enc_uint(0)),
    "coin1": a(POOL, "coins(uint256)", ec.enc_uint(1)),
    "claimed_bal0": str(u(POOL, "balances(uint256)", ec.enc_uint(0))),
    "claimed_bal1": str(u(POOL, "balances(uint256)", ec.enc_uint(1))),
    "actual_bal0": str(bal(V, POOL)), "actual_bal1": str(bal(T, POOL)),
    "admin_bal0": str(u(POOL, "admin_balances(uint256)", ec.enc_uint(0))),
    "admin_bal1": str(u(POOL, "admin_balances(uint256)", ec.enc_uint(1))),
    "factory": "0x6a8cbed756804b16e05e741edabd5cb544ae21bf",
    "factory_admin": "0x40907540d8a6c65c637785e8f8b742ae6b0b9968",
}
with open("snapshot.json", "w") as f:
    json.dump(snap, f, indent=2)
print(json.dumps(snap, indent=2)[:4000])
print("\nwrote snapshot.json")
