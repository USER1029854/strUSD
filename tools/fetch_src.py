#!/usr/bin/env python3
"""Fetch verified source for an address and unpack into src/<addr>/ ."""
import json, os, re, sys
import ec

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")

def unpack(addr, chainid=1, quiet=False):
    addr = addr.lower()
    meta = ec.source(addr, chainid=chainid)
    out = os.path.join(SRC, addr)
    os.makedirs(out, exist_ok=True)
    info = {
        "address": addr,
        "ContractName": meta.get("ContractName", ""),
        "CompilerVersion": meta.get("CompilerVersion", ""),
        "OptimizationUsed": meta.get("OptimizationUsed", ""),
        "Runs": meta.get("Runs", ""),
        "EVMVersion": meta.get("EVMVersion", ""),
        "LicenseType": meta.get("LicenseType", ""),
        "Proxy": meta.get("Proxy", ""),
        "Implementation": meta.get("Implementation", ""),
        "ConstructorArguments": meta.get("ConstructorArguments", ""),
        "verified": bool(meta.get("SourceCode")),
        "files": [],
    }
    sc = meta.get("SourceCode") or ""
    if not sc:
        bc = ec.code(addr, chainid=chainid)
        info["bytecode_len"] = (len(bc) - 2) // 2 if bc and bc != "0x" else 0
        info["is_eoa"] = info["bytecode_len"] == 0
        with open(os.path.join(out, "_UNVERIFIED_bytecode.txt"), "w") as f:
            f.write(bc or "")
    else:
        if sc.startswith("{{"):
            j = json.loads(sc[1:-1])
            sources = j.get("sources", {})
            info["settings"] = j.get("settings", {})
        elif sc.strip().startswith("{") and '"sources"' in sc[:400]:
            j = json.loads(sc)
            sources = j.get("sources", {})
            info["settings"] = j.get("settings", {})
        elif sc.strip().startswith("{") and '"content"' in sc[:400]:
            sources = json.loads(sc)
        else:
            sources = {(meta.get("ContractName") or "Flat") + ".sol": {"content": sc}}
        for path, body in sources.items():
            safe = re.sub(r"[^A-Za-z0-9_./-]", "_", path).lstrip("/")
            dest = os.path.join(out, safe)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            content = body.get("content", "") if isinstance(body, dict) else str(body)
            with open(dest, "w") as f:
                f.write(content)
            info["files"].append({"path": path, "bytes": len(content)})
    abi = meta.get("ABI") or ""
    if abi and abi != "Contract source code not verified":
        with open(os.path.join(out, "_abi.json"), "w") as f:
            f.write(abi)
    with open(os.path.join(out, "_meta.json"), "w") as f:
        json.dump(info, f, indent=2)
    if not quiet:
        print(json.dumps({k: v for k, v in info.items() if k != "files"}, indent=2))
        print("files:", len(info["files"]))
        for fi in info["files"]:
            print("  ", fi["path"], fi["bytes"])
    return info

if __name__ == "__main__":
    for a in sys.argv[1:]:
        print("=" * 70)
        print(a)
        unpack(a)
