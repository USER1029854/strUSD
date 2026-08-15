#!/usr/bin/env python3
"""Etherscan V2 helper: source fetch + live eth_call, with on-disk cache."""
import json, os, sys, time, hashlib, urllib.parse, urllib.request

KEY = os.environ.get("ES_KEY", "R6PYYNEX4CNFAXX4YX3K8W4NXSBGGG4QGJ")
BASE = "https://api.etherscan.io/v2/api"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
os.makedirs(CACHE, exist_ok=True)

_last = [0.0]

def _get(params, cache=True, chainid=1):
    p = dict(params); p["chainid"] = chainid; p["apikey"] = KEY
    qs = urllib.parse.urlencode(p)
    ck = hashlib.sha256(qs.replace(KEY, "K").encode()).hexdigest()[:24]
    cf = os.path.join(CACHE, ck + ".json")
    if cache and os.path.exists(cf):
        with open(cf) as f:
            return json.load(f)
    for attempt in range(6):
        dt = time.time() - _last[0]
        if dt < 0.26:
            time.sleep(0.26 - dt)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(BASE + "?" + qs, headers={"User-Agent": "audit-map/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode())
            msg = str(d.get("message", "")) + str(d.get("result", ""))[:80]
            if "rate limit" in msg.lower() or "Max calls" in msg:
                time.sleep(1.2 * (attempt + 1)); continue
            if cache:
                with open(cf, "w") as f:
                    json.dump(d, f)
            return d
        except Exception as e:
            if attempt == 5:
                return {"status": "0", "message": "EXC", "result": str(e)}
            time.sleep(1.5 * (attempt + 1))
    return {"status": "0", "message": "FAIL", "result": ""}

def source(addr, chainid=1):
    d = _get({"module": "contract", "action": "getsourcecode", "address": addr}, chainid=chainid)
    r = d.get("result")
    return r[0] if isinstance(r, list) and r else {}

def getabi(addr, chainid=1):
    return _get({"module": "contract", "action": "getabi", "address": addr}, chainid=chainid).get("result")

def code(addr, chainid=1):
    return _get({"module": "proxy", "action": "eth_getCode", "address": addr, "tag": "latest"}, chainid=chainid).get("result", "")

def call(to, data, chainid=1, cache=True):
    d = _get({"module": "proxy", "action": "eth_call", "to": to, "data": data, "tag": "latest"},
             cache=cache, chainid=chainid)
    return d.get("result", None)

def storage(addr, slot, chainid=1, cache=True):
    d = _get({"module": "proxy", "action": "eth_getStorageAt", "address": addr, "position": slot,
              "tag": "latest"}, cache=cache, chainid=chainid)
    return d.get("result", None)

def creation(addr, chainid=1):
    d = _get({"module": "contract", "action": "getcontractcreation", "contractaddresses": addr}, chainid=chainid)
    r = d.get("result")
    return r[0] if isinstance(r, list) and r else {}

def logs(addr, topic0=None, fromblock=0, toblock="latest", chainid=1, page=1, offset=1000, extra=None):
    p = {"module": "logs", "action": "getLogs", "address": addr, "fromBlock": fromblock,
         "toBlock": toblock, "page": page, "offset": offset}
    if topic0:
        p["topic0"] = topic0
    if extra:
        p.update(extra)
    d = _get(p, chainid=chainid)
    r = d.get("result")
    return r if isinstance(r, list) else []

def selector(sig):
    from eth_hash_shim import keccak
    return "0x" + keccak(sig.encode()).hex()[:8]

# ---- minimal keccak (pure python) for selectors/topics ----
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
       0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
       0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
       0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
       0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_R = [[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]]

def _keccak_f(A):
    M = (1 << 64) - 1
    def rol(x, n): return ((x << n) | (x >> (64 - n))) & M
    for rnd in range(24):
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ rol(C[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                A[x][y] ^= D[x]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = rol(A[x][y], _R[x][y])
        for x in range(5):
            for y in range(5):
                A[x][y] = B[x][y] ^ ((~B[(x + 1) % 5][y]) & M & B[(x + 2) % 5][y])
        A[0][0] ^= _RC[rnd]
    return A

def keccak256(data: bytes) -> bytes:
    rate = 136
    A = [[0] * 5 for _ in range(5)]
    pad = bytearray(data) + b"\x01"
    while len(pad) % rate != 0:
        pad += b"\x00"
    pad = bytearray(pad); pad[-1] ^= 0x80
    for off in range(0, len(pad), rate):
        blk = pad[off:off + rate]
        for i in range(rate // 8):
            w = int.from_bytes(blk[i * 8:i * 8 + 8], "little")
            A[i % 5][i // 5] ^= w
        A = _keccak_f(A)
    out = b""
    for i in range(4):
        out += A[i % 5][i // 5].to_bytes(8, "little")
    return out[:32]

def sel(sig: str) -> str:
    return "0x" + keccak256(sig.encode()).hex()[:8]

def topic(sig: str) -> str:
    return "0x" + keccak256(sig.encode()).hex()

def enc_addr(a):
    return a.lower().replace("0x", "").rjust(64, "0")

def enc_uint(n):
    return hex(n)[2:].rjust(64, "0")

def dec_addr(hexstr):
    if not hexstr or len(hexstr) < 42:
        return None
    return "0x" + hexstr[-40:]

def dec_uint(hexstr):
    if not hexstr or hexstr in ("0x", None):
        return None
    try:
        return int(hexstr, 16)
    except Exception:
        return None

if __name__ == "__main__":
    if sys.argv[1] == "sel":
        print(sel(sys.argv[2]))
    elif sys.argv[1] == "topic":
        print(topic(sys.argv[2]))
