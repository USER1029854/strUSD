#!/usr/bin/env python3
"""Diff every vendored @openzeppelin file in each fetched contract against the real 5.4.0 release."""
import os, sys, json, hashlib, difflib

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")
OZC = os.path.join(ROOT, "ozcheck", "pkg", "c")
OZCU = os.path.join(ROOT, "ozcheck", "pkg", "cu")

CONTRACTS = {
    "0x521e98ba48e58d34293d9628e76c1b6e366906ff": "StakedTrUSD (vault impl)",
    "0xb1d133fe29255eb4ac9b05d647d49cd7f05ff631": "TrUSD (token impl)",
    "0xe16b821b9f6b0a6f06a2c4a61d5d1f71cfa53f1e": "ToriMinting",
    "0xa0c49ffa4b7941830235cde974d9b2a8420cd375": "StakingRewardsDistributor",
    "0x7af35ab3e5373da511c5f1331f44335a36da1a55": "ToriTimelock",
    "0xf7c0d8853e69dcd37ee7599c6280d2632f3360b4": "TrUsdSilo",
    "0x280839980a7ed0d7717f64125fe241012e5f5815": "ERC1967Proxy (vault)",
    "0xd0580192e98ea6ceb9c7b6191ed2e27560911697": "ERC1967Proxy (trUSD)",
}


def norm(s):
    # compare ignoring trailing whitespace + line-ending differences only
    return [ln.rstrip() for ln in s.replace("\r\n", "\n").split("\n")]


def upstream_path(rel):
    if rel.startswith("@openzeppelin/contracts-upgradeable/"):
        return os.path.join(OZCU, rel[len("@openzeppelin/contracts-upgradeable/"):])
    if rel.startswith("@openzeppelin/contracts/"):
        return os.path.join(OZC, rel[len("@openzeppelin/contracts/"):])
    return None


results = {"identical": [], "MODIFIED": [], "not_found_upstream": [], "project_files": []}

for addr, label in CONTRACTS.items():
    d = os.path.join(SRC, addr)
    if not os.path.isdir(d):
        continue
    meta = json.load(open(os.path.join(d, "_meta.json")))
    for fi in meta.get("files", []):
        rel = fi["path"]
        safe = rel.replace("@", "_").lstrip("/")
        # our unpacker replaced non [A-Za-z0-9_./-] with _
        import re
        safe = re.sub(r"[^A-Za-z0-9_./-]", "_", rel).lstrip("/")
        local = os.path.join(d, safe)
        if not os.path.exists(local):
            continue
        up = upstream_path(rel)
        if up is None:
            results["project_files"].append((addr, label, rel))
            continue
        if not os.path.exists(up):
            results["not_found_upstream"].append((addr, label, rel))
            continue
        a = open(local).read()
        b = open(up).read()
        if norm(a) == norm(b):
            results["identical"].append((addr, label, rel))
        else:
            dl = list(difflib.unified_diff(norm(b), norm(a),
                                           fromfile="upstream/" + rel, tofile=f"{label}/" + rel, lineterm="", n=2))
            results["MODIFIED"].append((addr, label, rel, dl))

print("=" * 78)
print("OPENZEPPELIN 5.4.0 INTEGRITY DIFF")
print("=" * 78)
print(f"identical to upstream : {len(results['identical'])}")
print(f"MODIFIED              : {len(results['MODIFIED'])}")
print(f"no upstream match     : {len(results['not_found_upstream'])}")
print(f"project (non-OZ) files: {len(results['project_files'])}")

if results["not_found_upstream"]:
    print("\n--- files with no upstream counterpart in 5.4.0 ---")
    for a, l, r in results["not_found_upstream"]:
        print(f"  [{l}] {r}")

if results["MODIFIED"]:
    print("\n" + "!" * 78)
    print("MODIFIED OPENZEPPELIN FILES")
    print("!" * 78)
    seen = set()
    for a, l, r, dl in results["MODIFIED"]:
        key = (r, "\n".join(dl))
        print(f"\n### [{l}] {r}   ({len(dl)} diff lines)")
        if key in seen:
            print("   (same diff as previously shown)")
            continue
        seen.add(key)
        for ln in dl[:120]:
            print("   " + ln)

print("\n--- project (non-OZ) source files ---")
for a, l, r in results["project_files"]:
    print(f"  [{l}] {r}")

with open(os.path.join(ROOT, "ozdiff_result.json"), "w") as f:
    json.dump({k: ([list(x[:3]) for x in v] if k != "MODIFIED" else
                   [{"addr": x[0], "label": x[1], "file": x[2], "diff": x[3]} for x in v])
               for k, v in results.items()}, f, indent=2)
print("\nwrote ozdiff_result.json")
