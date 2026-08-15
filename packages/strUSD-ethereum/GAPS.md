# Unresolved — where this map is blind

Companion to `MAP.md`. State anchored at block **25,761,607**.

This is the list the audit should read first, because it defines the edges of what the mapping step
could establish. Each item says what could not be resolved and what that gap could be concealing.
Nothing here is a claim that something is wrong — only that it could not be seen.

---

## 1. Resolved cleanly — stated so the audit does not re-spend effort

Recording these explicitly so they are not mistaken for gaps:

- **No unverified code on any privileged path.** Every contract that holds authority over the target,
  and every contract the target depends on, has real verified source. There is no contract in the
  graph whose behaviour had to be inferred from compiled bytecode.
- **All three proxies point where they should**, read live from EIP-1967 slots.
- **strUSD and trUSD have never been upgraded** — one `Upgraded` event each, at deployment
  (blocks 25,275,301 and 25,275,271). The code running today is the code that was verified.
- **No modified OpenZeppelin anywhere** — 151/151 files in the logic contracts byte-identical to
  5.4.0; the 8 proxy-side differences each match OZ 5.0.0/5.2.0 exactly.
- **No pending timelock operations** — 3 scheduled, 3 executed, 0 cancelled, 0 queued.
- **No pending admin transfers** — `pendingDefaultAdmin` is zero on the vault, trUSD and ToriMinting;
  `pendingOwner` is zero on the distributor.
- **Safe has no guard and no modules** — no hidden execution path around the 3-of-5 threshold.
- **All three Curve pools are genuine factory pools** and reconcile claimed vs. actual balances exactly.

---

## 2. The largest gap: off-chain collateral

**~99.6% of trUSD's backing is not on-chain and cannot be verified from chain data.**

trUSD supply is `63,963,611.35`. Total USDC + USDT visible on-chain across `ToriMinting` and its one
registered custodian is `~233,824.43`.

| Unknown | What it could hide |
|---|---|
| Where the remaining ~$63.7M of collateral actually is | Whether it exists at all, whether it is encumbered, rehypothecated, or held at a venue with counterparty risk |
| Custodian EOA `0x63392eab…1cc7` controls | Assets routed there leave the chain's view entirely; a single key stands between the protocol and its reserves |
| Whether redemptions are actually honoured | The on-chain `redeem` path only works if collateral is returned to `ToriMinting` first |

The chain can only show that collateral *left*. It cannot show what happened next. Any solvency
statement about trUSD — and therefore about the vault's shares — depends on evidence this mapping
step cannot obtain: attestations, custodian statements, or proof-of-reserves.

---

## 3. Unverified third-party contracts holding live user allowances

Six spenders with standing allowances on trUSD/strUSD have no verified source. **None of them holds
any protocol role** — these are individual holders' own approvals, so the exposure is to those users'
balances, not to the vault. Listed because they are unreadable code with live spend rights.

| Address | Code size | Note |
|---|---|---|
| `0x373cde59212d632d989ec96d2badcb482db48d6a` | 4,391 B | strUSD spender, unverified |
| `0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973` | 22,123 B | trUSD spender, unverified, largest of the set |
| `0xe69b860fb5f12552b9c7675966ef9522fb734232` | 1,645 B | trUSD spender, unverified |
| `0x4701d4f6a1cdc6c99771d612429cf3a4540ec527` | 4,264 B | trUSD spender, unverified |
| `0xb44446b0c8e56988c34f7ff73ae904982b5fdda5` | 180 B | minimal proxy, **non-standard impl slot** `0x5e12654f…35c5`; target not resolved |
| `0x00000000003ae1c51aad751c3ecc931edad7009e` | 23 B | **EIP-7702 delegation** → `0x95206021dec506f375b24d2cc3f0304f3cf3a4c2` (delegate not verified) |

**Could hide:** arbitrary spend logic against the balances of the specific users who approved them.
The 7702 entry means at least one "spender" is a delegated EOA whose delegate contract can change.

---

## 4. Every operational key is an EOA, and none of them can be attributed

The entire operational layer is single-signature. Chain data proves the addresses hold the roles; it
proves nothing about who holds the keys or how they are secured.

| Role | Address | Power |
|---|---|---|
| distributor `operator` | `0xa2adcd94…f006` | `reportLoss` → burns vault assets; `transferInRewards` |
| timelock `CANCELLER` | `0x60226cbb…d065` | can cancel any queued governance action |
| `COLLATERAL_MANAGER` | `0x39c9106e…4213` | `transferToCustody` — moves collateral out |
| `MINTER_ROLE` ×3 | `0x2ba9857e…`, `0x7713ba98…`, `0xca4317c8…` | execute signed mint orders |
| `REDEEMER_ROLE` ×3 | `0xc885cfbb…`, `0xd5b369fb…`, `0x3b45316d…` | execute signed redeem orders |
| `GATEKEEPER_ROLE` ×2 | `0xb0444060…`, `0x5a54bbae…` | disable mint/redeem, strip roles |
| `WHITELISTER_ROLE` | `0x541d53bc…3cf6` | admit senders to the mint path |
| blacklist manager | `0xb1e50b7a…a169` | freeze any holder |
| Safe owners ×5 | see `MAP.md` §4.2 | 3 of these 5 = full admin |

**Could hide:**
- **Key concentration.** Several of these could be the same operator, or the same hot wallet, or
  sit behind one signing service. Three Safe owners under common control would collapse a 3-of-5 to
  a 1-of-1. Nothing on-chain distinguishes five independent signers from five keys in one file.
- **Custody quality.** No way to tell hardware from hot, or whether any key is shared with an
  off-chain service that signs mint orders.
- **This is the shape the brief warned about.** `StakingRewardsDistributor` is a separate contract
  that was handed a role over the vault and gates it on one key — the vault's own code never names
  `0xa2adcd94…f006`, yet that key can call `reportLoss`.

Reducing this gap requires off-chain evidence: signer identities, custody policy, key-ceremony
records. Funding-history clustering of these EOAs would narrow it and is worth doing, but it was
outside what this step could establish reliably.

---

## 5. The order-signing service behind `ToriMinting`

`mint` and `redeem` execute **user-signed** EIP-712 orders, but only a `MINTER_ROLE`/`REDEEMER_ROLE`
EOA can submit them, and `verifyOrder` accepts **EIP-1271** contract signatures as well as EOA ones.

**Could hide:**
- The off-chain service that prices orders and decides `collateral_amount` vs `trusd_amount` is
  entirely invisible here. The on-chain contract enforces per-block caps and a whitelist; it does not
  enforce a price. `stablesDeltaLimit` is currently **0**.
- **Partially closed:** all 13 whitelisted senders were resolved — 12 EOAs and one contract,
  `0x5476f4e2…9083`, a `BeaconProxy` → `Caliber` (third-party). Its current implementation exposes no
  `isValidSignature`, so it cannot presently sign orders. But its logic is **swappable by a
  third-party `AccessManagerUpgradeable`** (`0x0fcefa3f…5d7f`) outside this project's control, and an
  upgrade adding `isValidSignature` would make it a live contract signer with no action by this
  project's governance. That external upgrade path is not monitorable from here.
- Identity and real-world control of the 12 whitelisted EOAs remains unknown. Two are already known
  protocol keys (the custodian `0x63392eab…` and the distributor operator `0xa2adcd94…`), which means
  the whitelist is not a set of arms-length counterparties only.

---

## 6. Third-party contracts this graph is exposed to but does not control

| Contract | Status | Gap |
|---|---|---|
| frxUSD `0xcacd6fd2…6e29` (pool C leg) | `TransparentUpgradeableProxy`, live impl `0x00000000…a4d5`, ProxyAdmin `0x0b2c3df0…4ed6` | Frax can upgrade this token; its admin was not traced to its own signer set |
| Curve factory admin `0x40907540…9968` | Curve DAO | Controls `A`, fees, admin-fee withdrawal on all three pools |
| USDC `0xa0b86991…eb48`, USDT `0xdac17f95…1ec7` | canonical, both upgradeable, both with blacklists | Issuer can freeze the collateral legs |
| PendleRouterV4, Permit2, LiFi, KyberSwap, ParaSwap, 1inch, CoW, Morpho, Enso | verified third-party | Hold large user allowances; own upgrade/admin structures not traced |
| `PendleYieldToken 0xc4bb3ec6…3203` | verified | Asset of the governance-adjacent PendleYTLock, not of the target |

These are outside the target's control and were not expanded further — expanding every third-party
router's own admin graph would not terminate. Flagged so the audit knows the boundary was drawn here
deliberately, not by omission.

---

## 7. Method limits

| Limit | Effect |
|---|---|
| Single data source | All source, logs and state came from the Etherscan V2 API. Not independently cross-checked against a second node. A wrong or withheld answer would propagate silently. |
| Role enumeration by log replay | Role holders were derived by replaying `RoleGranted`/`RoleRevoked` and are accurate only if no grant path bypasses those events. The contracts all use standard OZ `AccessControl`, so this should be complete — but it was not re-verified by calling `hasRole` for every address. |
| Approval sweep threshold | Live allowances were verified for pairs whose last explicitly-set value was ≥1,000 tokens. OZ 5.x does not emit `Approval` on `transferFrom` decrement, so smaller or partially-spent allowances below that cut are not individually enumerated. |
| Point-in-time | Everything is block 25,761,607. Roles, balances, the pool, and the impl pointers can all change in one transaction. `DEFAULT_ADMIN_ROLE` actions on the vault have **no timelock**, so §4.2 powers can be exercised immediately. |
| No bytecode-vs-source recompilation | Verified source was trusted as matching deployed bytecode on Etherscan's say-so. Not independently recompiled and compared. |
| Historical actions not audited | Only the current queue and current role set were examined; the full history of every past privileged call was not reconstructed beyond the timelock's three operations and the role-grant log. |

---

## 8. Deliberately not answered

Per the brief, this step does not assess exploitability. Several structural facts in `MAP.md` will
obviously matter to the audit — the single-key `reportLoss` path, unbounded minting of the vault's
underlying, the circular strUSD/trUSD pool with no independent value leg, admin powers with no
timelock, and the off-chain collateral — but whether any of them is reachable, economically viable,
or actually dangerous is the next step's call, not this one's.
