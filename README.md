# Contract Security Mapping — pre-audit surface packages

Expanded contract-graph packages for defensive security review. Each package resolves one target
address into the complete set of contracts an auditor needs in front of them: everything the target
depends on, everything that holds power over it, every proxy followed through to the logic that
actually runs, and the live chain state that decides what is currently true.

These packages **do not assess exploitability**. They exist so the audit that follows cannot be
blindsided by a contract it never looked at.

## Packages

| Target | Chain | Package |
|---|---|---|
| Staked trUSD (`strUSD`) `0x280839980a7eD0D7717F64125fE241012E5F5815` | Ethereum | [`packages/strUSD-ethereum/`](packages/strUSD-ethereum/) |

## Package layout

```
packages/strUSD-ethereum/
├── MAP.md        the resolved graph: target, downstream, upstream, proxies, live state,
│                 integrity checks, address index
├── GAPS.md       explicit blind-spot list — what could not be resolved and what it may hide
├── source/       verified source for all 19 contracts in the graph
└── evidence/     machine-readable state: role holders, live snapshot, approvals,
                  blacklist, OpenZeppelin integrity diff
```

**Read `GAPS.md` first.** It defines the edges of what the mapping step could establish.

## Method

Both directions of the graph are traced, because only one of them is obvious:

- **Downstream** — contracts the target calls, references, holds addresses for, or hands control to.
  Followed outward until the graph stopped growing. Proxies resolved through to real logic.
- **Upstream** — what holds power over the target without being the target: privileged roles,
  standing approvals, minters, trusted signers, configuration switches. A contract handed authority
  over the token is part of its attack surface even when the token's own code never names it.

Code describes intent; the chain describes reality. Every authority claim in `MAP.md` is backed by a
live read at a stated block, not by reading the source: role holders come from replaying
`RoleGranted`/`RoleRevoked`, proxy targets from EIP-1967 storage slots, balances and configuration
from `eth_call`, and pool reserves are reconciled claimed-vs-actual.

Shared building blocks are checked against their known-good originals — every vendored OpenZeppelin
file is diffed byte-for-byte against the official npm release, Safe infrastructure against the
canonical singletons, and pools against the real Curve factory registry.

## Reproducing

`tools/` holds the scripts used to build the packages. They talk to the Etherscan V2 API and cache
every response, so re-runs are cheap and offline-ish.

```bash
export ES_KEY=<etherscan-v2-key>
cd tools
python3 fetch_src.py <address>...   # fetch + unpack verified source
python3 roles.py <address>...       # enumerate live role holders from logs
python3 snapshot.py                 # anchored live-state snapshot
python3 approvals2.py               # standing-approval sweep, live-verified
python3 ozdiff.py                   # OpenZeppelin integrity diff vs official releases
```

`ec.py` is the shared client (Etherscan V2 + `eth_call`/`eth_getStorageAt`, pure-Python keccak for
selectors and topics, on-disk response cache).
