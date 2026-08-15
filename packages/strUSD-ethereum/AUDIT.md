# strUSD — adversarial exploitability audit

**Target graph:** `packages/strUSD-ethereum/source/` — 19 contracts, all verified source
**State anchored at block:** 25,761,607 (from `evidence/`; no live chain access in this pass)
**Question asked:** where can a low-capital or unprivileged attacker extract protocol-scale value, or
seize authority they did not earn?

**Result: zero findings clear the disproportionality + reachability gate.**

Everything that can move protocol-scale value in this system is behind a role. The two custom
ERC-4626 vaults — the part a permissionless attacker actually touches — hold up under algebraic and
numeric attack. The system's real exposure is concentrated in single EOA keys and in off-chain
collateral, neither of which is an *attacker-reachable* defect. Those are recorded in §6 as residual
risk, explicitly not as findings.

---

## 1. System model

**What backs what.** Two nested claims:

```
off-chain collateral (USDC/USDT at a custodian EOA)
    └─ trUSD          ERC-20, minted 1:1-ish against collateral by ToriMinting
         └─ strUSD    ERC-4626 share over trUSD, price = (totalAssets+1)/(totalSupply+1)
```

The accounting identity the code must hold is therefore two-layer:

- **trUSD layer:** `trUSD.totalSupply` ≤ collateral held by ToriMinting + its custodians. Enforced
  only by `verifyStablesLimit` at mint/redeem time, and only for what actually flows through
  `ToriMinting`. The custody leg is off-chain: at the anchor block ~$233.8k of USDC+USDT is visible
  on-chain against 63,963,611.35 trUSD outstanding — **0.37%**.
- **strUSD layer:** `totalAssets() = trUSD.balanceOf(vault) − getUnvestedAmount()`, and every share
  is redeemable at `(totalAssets+1)/(totalSupply+1)`. Assets in cooldown sit in `TrUsdSilo` and are
  deliberately *outside* `totalAssets()`; they are tracked per-user in `cooldowns[u].underlyingAmount`.

**Where value enters and leaves.**

| Path | Direction | Gate |
|---|---|---|
| `ToriMinting.mint` | collateral in → trUSD out | `MINTER_ROLE` + user EIP-712/1271 signature + whitelist |
| `ToriMinting.redeem` | trUSD burned → collateral out | `REDEEMER_ROLE` + user signature |
| `ToriMinting.transferToCustody` | collateral → custodian EOAs | `COLLATERAL_MANAGER_ROLE` |
| `StakedTrUSD.deposit` / `mint` | trUSD in → shares out | **permissionless** |
| `cooldownAssets` / `cooldownShares` | shares burned → trUSD to silo | **permissionless** |
| `unstake` | silo → user, after cooldown | **permissionless** |
| `cancelCooldown` | silo → vault, shares re-minted | **permissionless** |
| `withdraw` / `redeem` | shares → trUSD | **permissionless**, but `ensureCooldownOff` — dead while `cooldownDuration = 7 days` |
| `transferInRewards` | trUSD in, vested over 8 h | `REWARDER_ROLE` |
| `reportLoss` | **burns vault trUSD** | `REWARDER_ROLE` |
| `rescue*` / `redistributeLockedAmount` / `seizeCooldown` | value out | `DEFAULT_ADMIN_ROLE`, **no timelock** |
| `PendleYTLock` deposit/withdraw/`claimYield` | YT in/out, SY yield out | **permissionless** |
| Curve pools A/B/C | swaps | **permissionless** |

**Authority model.** Two tiers, and the vault's own code names neither of the important ones:

- `TIMELOCK_ADMIN_ROLE` → `ToriTimelock` (1-day delay) → gates `_authorizeUpgrade` on strUSD, trUSD
  and PendleYTLock, plus `setMinter`, `addAllowedToken`, `addCustodianAddress`, `setStablesDeltaLimit`.
  Bootstrap (`initializeTimelockAdmin`) is spent on all three; `grantRole`/`revokeRole`/`renounceRole`
  are overridden to refuse the role, so `setTimelockAdmin` (timelock-only) is the sole transfer path.
- `DEFAULT_ADMIN_ROLE` → 3-of-5 Safe, **no delay on use**.
- Operational roles → **all plain EOAs**: distributor `operator`, `MINTER_ROLE` ×3, `REDEEMER_ROLE` ×3,
  `COLLATERAL_MANAGER`, `WHITELISTER`, `GATEKEEPER` ×2, blacklist manager, timelock `CANCELLER`.

---

## 2. Invariants derived from the model

These are the targets. A vulnerability is a reachable state that breaks one *and* clears §5's gate.

| # | Invariant | Status |
|---|---|---|
| I1 | `trUSD.balanceOf(vault) ≥ getUnvestedAmount()` — else `totalAssets()` underflows and reverts, bricking the vault *and* Curve pool A | **holds** |
| I2 | `(totalAssets+1)/(totalSupply+1)` never decreases as a result of any permissionless call | **holds** (proved, §4.1) |
| I3 | `Σ cooldowns[u].underlyingAmount ≤ trUSD.balanceOf(silo)` | **holds** |
| I4 | Assets in the silo are never counted in `totalAssets()` and never double-spent against shares | **holds** |
| I5 | `totalSupply == 0 ∨ totalSupply ≥ MIN_SHARES (1e18)` on every share-changing path | **holds** |
| I6 | The vault never spends a trUSD allowance granted by anyone other than the immediate caller | **holds** |
| I7 | trUSD can be created only by `ToriMinting`, and only against collateral that clears `verifyStablesLimit` | **holds on-chain**; the collateral leg is off-chain and unverifiable |
| I8 | Per-block mint/redeem caps cannot be exceeded or wrapped | **holds** |
| I9 | A signed order executes at most once, cannot cross order types, cannot cross chains | **holds** |
| I10 | Collateral leaving `ToriMinting` reaches only timelock-registered custodians | **holds** |
| I11 | `TIMELOCK_ADMIN_ROLE` is obtainable only via `setTimelockAdmin` from the incumbent | **holds** |
| I12 | PendleYTLock: `Σ userYieldAccrued ≤ reservedYieldAmount ≤ SY.balanceOf(lock)` | **holds** (proved, §4.3) |
| I13 | PendleYTLock: yield accrues strictly time-weighted; new shares cannot claim pre-existing yield | **holds** |
| I14 | No role can be granted without the matching admin role | **holds** |

---

## 3. Triage — where the money is

| Contract | Custody at anchor | Depth spent |
|---|---|---|
| `StakedTrUSD` + `TrUsdSilo` | **45,451,397 trUSD** (~$45.4M) | maximum — line-by-line + numeric simulation |
| Curve pool B / C | 2.71M USDC + 2.57M frxUSD — **the only real-asset exit ramps on-chain** | high, via "can trUSD be conjured?" |
| Curve pool A | 5.08M strUSD + 4.92M trUSD | high — established it consumes the vault as an oracle (§4.2) |
| `ToriMinting` | 6,558 USDC held, but **unbounded mint of the vault's underlying** | high |
| `PendleYTLock` | 0 strUSD / 0 trUSD; Pendle YT + SY yield | high — most novel logic in the graph |
| `StakingRewardsDistributor` | 57,014 trUSD + unlimited allowance to the vault | high |
| `ToriTimelock`, Safe, `CreateCall`, `Caliber`, beacons | 0 | authority-only review |

The decisive framing: an attacker's only on-chain route to *real* assets (USDC, frxUSD) is pools B and
C. That requires trUSD they did not pay for — which requires either `MINTER_ROLE`, or breaking the
vault's share math to conjure strUSD and dump it through pool A. Both were attacked directly.

---

## 4. Findings

**None.** Every candidate that survived falsification failed the disproportionality or reachability
gate. The three deepest lines of attack and why they die are recorded here, because "we looked and it
holds" is the actual deliverable.

### 4.1 The vault's share math is monotone — verified, not assumed

`cancelCooldown()` is the function that does not exist in the Ethena `StakedUSDeV2` lineage this
contract derives from, so it carries no inherited review. It re-mints shares against assets sitting in
the silo:

```solidity
// StakedTrUSD.sol:328-338
uint256 shares = previewDeposit(assets);
if (shares == 0) revert InvalidAmount();
$.silo.withdraw(address(this), assets);   // assets enter totalAssets() only here
_mint(msg.sender, shares);
_checkMinShares();
```

The ordering is the thing to check: `previewDeposit` is evaluated **before** the silo→vault transfer,
so it prices against pre-credit `totalAssets()`. That is the correct deposit ordering. Algebraically,
with `S = totalSupply`, `A = totalAssets`:

- `cooldownAssets(a)` burns `s = ceil(a(S+1)/(A+1))` ⇒ `(A−a+1)/(S−s+1) ≥ (A+1)/(S+1)`
- `cancelCooldown` mints `s'' = floor(a(S−s+1)/(A−a+1)) ≤ s`, with equality only in the exact case

I brute-forced 400,000 randomized integer traces over `deposit`, `mint`, `cooldownAssets`,
`cooldownShares` and both cooldown→cancel round trips, across supplies from 1e18 to the live
44,822,874.649276831360000096 shares, with non-zero unvested balances:

```
400k randomized traces: no rate decrease, no profitable round trip.
max shares gained on cooldown->cancelCooldown round trip: 0
```

Zero wei of gain in every trace. `cancelCooldown` also bypasses `_deposit`, so I confirmed it still
picks up the blacklist check (via `_update`), `_checkMinShares`, a zero-shares guard and
`nonReentrant`. No invariant break, therefore nothing to gate.

### 4.2 Curve pool A prices strUSD off `convertToAssets()` — and that coupling is not exploitable

Not recorded in `MAP.md`, and worth stating because it changes the blast radius of anything that moves
the vault's share price. Pool A registers strUSD as StableSwap-NG **asset type 3 (ERC4626)**, so
`_stored_rates()[0]` is a live call to `strUSD.convertToAssets(1e18)`. Reconstructing the pool's `D`
from the recorded balances:

| assumed `stored_rates[0]` | implied `get_virtual_price()` | live value |
|---|---|---|
| `1e18` (plain ERC-20) | `996637342786196615` | `1003651781625214241` |
| `strUSD.convertToAssets(1e18)` | `1003651699113477916` | `1003651781625214241` |

The residual on the second row is `1.63e-7` relative, and solving for the exact implied rate gives
`1013863066274463554` — exactly **48.0 seconds** of reward vesting past the recorded
`convertToAssets` read (the snapshot is not atomic; see §7). Decisive: the pool reads the vault.

So: can an attacker move `convertToAssets()` and monetise it?

- **Upward** — donate `D` trUSD to the vault. `getUnvestedAmount()` only tracks `transferInRewards`,
  so a raw donation is an *instant* step in `totalAssets()`. It raises the price of all
  44,822,874.65 shares by `D/S` each. Pool A's 5,077,761 strUSD leg gains `5,077,761/44,822,875 ×
  D = 0.1133·D`. To profit the attacker must own the shares that appreciate: gain is `X·D/S` for `X`
  shares held, so profit requires `X > S` — more than the entire supply. **Profit is strictly
  proportional to (and strictly less than) the attacker's own position.** Flash-loaning strUSD does not
  help: realising the gain means selling into a 4.92M-trUSD pool at 0.1% fee, and the theoretical
  ceiling is still `0.1133·D < D`.
- **Downward** — the only writes that lower the price are `reportLoss` (`REWARDER_ROLE`) and
  `redistributeLockedAmount` (`DEFAULT_ADMIN_ROLE`). No permissionless path exists: I2 is proved
  monotone for every unprivileged entry point. Deposits and cooldowns move `S` and `A` together.

Dismissed on disproportionality. The finding-shaped consequence belongs to §6.1 instead: a single
operator key calling `reportLoss(L)` burns `L` inside the vault **and** instantly marks pool A's
strUSD leg down by a further `0.1133·L`, with no vesting smoothing.

### 4.3 PendleYTLock's yield reserve is provably sufficient

The novel accounting here is a cumulative `yieldIndex` (1e27-scaled SY per share) with a per-harvest
**ceiling** reserve:

```solidity
// PendleYTLock.sol:572-584
uint256 indexDelta = ((balance - committed) * YIELD_INDEX_PRECISION) / supply;
uint256 payable_   = (indexDelta * supply) / YIELD_INDEX_PRECISION;
if (payable_ == 0) return 0;
distributed = payable_ * YIELD_INDEX_PRECISION == indexDelta * supply ? payable_ : payable_ + 1;
```

Two properties have to hold together, and both do:

- **Backing:** `distributed = ceil(indexDelta·supply/P) ≤ balance − committed`, because
  `indexDelta = floor((balance−committed)·P/supply)`. The reserve never exceeds SY actually held.
- **Sufficiency:** `_update` harvests *before* it settles, and settles *before* any balance moves, so
  each holder's balance is constant across every window the index advances in. Summing,
  `Σᵢ floor(sᵢ·Δᵢ/P) ≤ Σ_h indexDelta_h·supply_h/P ≤ Σ_h distributed_h`. The `_claimYield` cap
  (`amount = min(booked, reserved)`) therefore never truncates an honest claim, and no claimant can
  drain another's booking.

The obvious attack — flash-deposit YT, `claimPendleYield()`, withdraw — captures nothing, because
`_deposit` mints *before* pulling the YT and `_mint` routes through `_update` → `_harvest(strict)`, so
the pre-existing interest is attributed to the pre-existing supply while the attacker's shares still do
not exist. A direct SY donation is distributed pro-rata: an attacker holding fraction `f` recovers
`f·D < D`. The `supply == 0` orphan branch cannot underflow (`balance <= committed` returns first).

---

## 5. The gate, applied

Every surviving candidate was scored on the three tests before being dropped:

| Candidate | Gain vs. cost | Reachable by the listed capabilities? | Verdict |
|---|---|---|---|
| `cancelCooldown` round trip | 0 wei, in 400k traces | yes | **no invariant break** |
| `convertToAssets` inflation via donation | gain ≤ 0.1133 × cost; scales with attacker's own stake | yes | **fails disproportionality** |
| PendleYTLock yield capture | 0; reserve provably sufficient | yes | **no invariant break** |
| `reportLoss` drains the vault | gain ≈ $45.4M, cost ≈ 0 | **no** — needs the operator EOA key | **fails reachability** |
| Unbounded trUSD mint | gain ≈ pool B+C real assets (~$5.3M) | **no** — needs `MINTER_ROLE` | **fails reachability** |
| UUPS upgrade to a malicious impl | unbounded | **no** — needs 3-of-5 Safe + 1-day timelock | **fails reachability** |

Key compromise, admin error and third-party governance are not in the attacker capability list, so the
bottom three do not qualify as findings no matter how large the loss would be. They are the system's
dominant risk and are recorded as such below.

---

## 6. Residual risk — real, but not attacker-reachable (explicitly not findings)

### 6.1 One EOA key can burn the entire vault, and the loss is amplified into Curve pool A

`StakedTrUSD.reportLoss` has no cap against `totalAssets()`; it burns up to the vault's whole trUSD
balance. `REWARDER_ROLE` is held by the Safe **and** by `StakingRewardsDistributor`, whose entry point
is `if (msg.sender != operator) revert OnlyOperator();` — a single EOA, `0xa2adcd94…f006`. The same
contract holds an **unlimited** standing trUSD allowance to the vault. Per §4.2, a burn of `L` also
instantly reprices pool A's 5.08M strUSD leg by `−0.1133·L` with no vesting smoothing, and would move
any external venue that consumes `convertToAssets()` (strUSD carries live Morpho allowances).
*Minimal mitigation:* bound `reportLoss` to a fraction of `totalAssets()` per interval, and put
`setOperator` behind the timelock rather than only the Safe.

### 6.2 The timelock's role set is frozen forever, including an EOA veto

`ToriTimelock`'s constructor passes `admin = address(this)` to `TimelockController` and then
`_revokeRole(DEFAULT_ADMIN_ROLE, address(this))`. In OZ 5.x every role is admined by
`DEFAULT_ADMIN_ROLE`, so after that line **nobody — not even the timelock — can ever grant or revoke
`PROPOSER_ROLE`, `EXECUTOR_ROLE` or `CANCELLER_ROLE`.** `CANCELLER_ROLE` sits on EOA
`0x60226cbb…d065` and `cancel(id)` needs only that key. That key therefore holds a **permanent,
irrevocable veto** over every timelock operation on strUSD, trUSD, ToriMinting and PendleYTLock —
including all upgrades and `setTimelockAdmin`. If it is lost or hostile, governance of the entire
family is dead with no recovery path short of migrating every contract. Symmetrically,
PROPOSER/EXECUTOR are pinned to the current Safe forever. No attacker *gains* here, which is why it is
not a finding — but it is the most consequential structural defect in the graph.

### 6.3 `DEFAULT_ADMIN_ROLE` acts on the vault with no delay

`rescueTokens`, `rescueSiloTokens`, `rescueOrphanFunds`, `redistributeLockedAmount`, `seizeCooldown`,
`setCooldownDuration` and `initializeTimelockAdmin` all execute in one Safe transaction. 3-of-5, no
guard, no modules, five EOA owners with no on-chain evidence of independence.

### 6.4 ~99.6% of trUSD's backing is unverifiable on-chain

63,963,611.35 trUSD outstanding against ~$233.8k of visible USDC+USDT. I7 cannot be checked from
chain data. Not a code defect; it is the solvency assumption everything above rests on.

---

## 7. Coverage map — candidates considered and dismissed

One line each. This is coverage, not findings.

**StakedTrUSD (the $45.4M target)**
- `cancelCooldown` share re-mint — no gain in 400k integer traces; preview precedes the silo credit. *No break.*
- `cancelCooldown` bypasses `_deposit` — still hits `_update` blacklist, `_checkMinShares`, zero-guard, `nonReentrant`. *Mitigated.*
- Share-price monotonicity across all permissionless paths — proved algebraically and numerically. *No break.*
- ERC-4626 inflation / first-depositor — `MIN_SHARES = 1e18` + OZ virtual offset; 44.8M shares live. *Unreachable.*
- `totalAssets()` underflow bricking the vault and pool A — `maxWithdraw` caps total withdrawals at `totalAssets`, and `reportLoss` provably cuts unvested by ≥ the burn. *Unreachable.*
- Silo solvency (I3) — every mutation paired; `rescueSiloTokens` refuses trUSD; immutables verified live. *Mitigated.*
- `unstake` lacks `nonReentrant` — state cleared before the silo call, and trUSD has no transfer hook. *Not reentrant.*
- `transferInRewards` sets vesting before pulling tokens (transient underflow window) — no hook between the two, trUSD is not fee-on-transfer. *Unreachable, and REWARDER-gated.*
- Vault spending third-party allowances (21 owners have granted trUSD to the vault) — it only ever calls `safeTransferFrom(msg.sender, …)`. *Mitigated.*
- Cooldown as a free put on `reportLoss` (park in silo, cancel after a loss) — trigger is admin-only, and parking forgoes yield. *Out of scope: privileged + front-running.*
- `maxWithdraw`/`maxRedeem` not zeroed while `cooldownDuration != 0`, so `withdraw`/`redeem` revert against a non-zero max — ERC-4626 conformance bug, no value path. *Not an extraction.*
- Permit domain name `"strUSD"` ≠ `name()` `"Staked trUSD"` — integration friction; `DOMAIN_SEPARATOR()` is exposed. *Not an extraction.*
- Hand-rolled storage root `0x3c4d…3c00` (not ERC-7201-derived) — checked against every OZ 5.4.0 namespace in the inheritance chain, 256-slot aligned, no collision; decoded live slot+3 matches the getters. *No break.*
- `reportLoss` / `redistributeLockedAmount` / `seizeCooldown` / all `rescue*` / `setCooldownDuration` — role-gated. *Fails reachability;* see §6.1, §6.3.

**Curve pool A oracle coupling**
- strUSD priced by `convertToAssets()` (asset type 3, established in §4.2) — upward manipulation costs more than it pays and scales with the attacker's own stake; no permissionless downward path exists. *Fails disproportionality.*

**trUSD**
- Public `burn`/`burnFrom` from `ERC20Burnable` — the vault approves nobody, so only it can burn its own balance. *Mitigated.*
- `mint` gated solely on `msg.sender == minter`, no cap — `minter` is ToriMinting. *Fails reachability.*

**TrUsdSilo**
- `withdraw` / `rescueToken` — `onlyStakingVault`; `rescueToken` refuses trUSD; `stakingVault`/`trUSD` immutables confirmed live. *Mitigated.*

**ToriMinting**
- Every value-moving entry point is role-gated; the only permissionless function, `setApprovedRecipient`, writes solely under `msg.sender`'s own key. *Unreachable.*
- Per-block caps — uint128 **checked** arithmetic, modifier check precedes the body increment, no wrap-around bypass. *Mitigated.*
- `verifyStablesLimit` with `stablesDeltaLimit = 0` — bounds mint/redeem in the protocol's favour to under 1 bp. *Mitigated.*
- Nonce bitmap truncates to 128 bits (`uint128(nonce) >> 8`) — the signature commits to the full 256-bit nonce, so a collision can only invalidate one of the user's *own* orders. *No replay.*
- Route not covered by the signature — `verifyRoute` restricts it to timelock-registered custodians summing to 10,000 bps. *Mitigated.*
- EIP-1271 branch + the one whitelisted contract sender (`BeaconProxy` → `Caliber`) — Caliber exposes no `isValidSignature`, no `fallback`, no `receive` (ABI and 994 lines of source checked), and a high-level call to a fallback-less address reverts; `MINTER_ROLE` is required regardless. *Unreachable.* The beacon is third-party-swappable, so re-check if that implementation changes.
- `transferToCustody` moving any ERC-20 out — `COLLATERAL_MANAGER_ROLE`. *Fails reachability.*

**StakingRewardsDistributor**
- `transferInRewards` / `reportLoss` on one `operator` EOA, plus an unlimited standing allowance to the vault. *Fails reachability;* see §6.1.

**ToriTimelock**
- `updateDelay` bound guard in `_execute` — not bypassable via `executeBatch` (the override runs per call), via a helper contract (`updateDelay` requires `msg.sender == address(this)`), or via calldata padding (both decoders read the same first word). *Mitigated.*
- `DEFAULT_ADMIN_ROLE` renounced in the constructor, freezing all roles permanently. *No attacker gain;* see §6.2.

**PendleYTLock**
- Yield-index accounting — reserve provably sufficient and provably backed (§4.3). *No break.*
- Flash deposit → `claimPendleYield` → withdraw — mint harvests strictly before the new shares exist. *No gain.*
- Direct SY donation or a third-party `redeemDueInterestAndRewards` push — distributed pro-rata; attacker recovers `f·D < D`. *Fails disproportionality.*
- `_harvest` orphan branch `balance − reserved − orphaned` underflow — guarded by the preceding `balance <= committed` early return. *Unreachable.*
- `_deposit` mints before pulling the YT, opening a window where `totalAssets > backing` — no attacker-controlled callback exists on that path (SY and YT are plain ERC-20s) and every value-moving function shares the reentrancy guard. *Unreachable.*
- `initializeYieldDistribution()` is `reinitializer(2)` with the role check inside the body — an unauthorized call reverts the whole transaction, so the version slot cannot be burned by a griefer. *Mitigated.*
- `_pinYieldTokens` asserts SY↔payout 1:1 only at pin time — later drift below 1.0 bricks claims (liveness), above 1.0 overpays in payout-token terms while SY accounting stays exact. Third-party parameter, no attacker gain. *Not an extraction.*

**Cross-cutting integrity**
- Vendored OpenZeppelin tampering — the package's own diff covers 8 of 10 code contracts (151 files identical to 5.4.0). It **omits PendleYTLock and Caliber**; I cross-diffed PendleYTLock's OZ tree byte-for-byte against the verified-clean StakedTrUSD tree (identical, plus one extra file, `PausableUpgradeable.sol`, reviewed by hand). I independently re-read `Math.mulDiv`, `ERC20Upgradeable._update`/`_spendAllowance`, all six `AccessControlDefaultAdminRulesUpgradeable` role overrides, and `TimelockController`'s constructor and `cancel`. *No tampering found.*
- Curve pool implementations — all three source files byte-identical (`md5 b55a76743edc6bc13e9002c1b6abfd4f`), stock `CurveStableSwapNG` Vyper 0.3.10. Pool parameters belong to Curve DAO. *Out of scope.*
- Implementation contracts self-initialized/`selfdestruct`-bricked — all three call `_disableInitializers()` in their constructors, and UUPS `onlyProxy` blocks direct `upgradeToAndCall`. *Mitigated.*
- Protocol-owned standing approvals — swept `approvals_live.json`; the only one originating from a protocol contract is distributor → vault. *Mitigated.*
- Off-chain collateral (~99.6% of trUSD) — not a code defect. *Out of scope;* see §6.4.

---

## 8. Assumptions and limitations

**Assumed about external components.**

- **trUSD and strUSD are plain OZ ERC-20s** — no fee-on-transfer, no rebasing, no transfer hooks, no
  second entrypoint. Verified from source. *If trUSD were ever upgraded to add a hook or a transfer
  fee, three dismissals reopen:* `transferInRewards`'s set-vesting-then-pull ordering (would strand
  `totalAssets()` in permanent underflow), `unstake`'s missing `nonReentrant`, and the I3 silo-solvency
  proof.
- **Pendle SY/YT behaviour** is taken from `IPendleYieldToken.sol`'s documented contract; Pendle's own
  source is not in the package. Specifically assumed: `redeemDueInterestAndRewards` pays in SY with no
  receiver callback, and SY `redeem` burns from `msg.sender`. *If SY transfers had a receiver hook,
  PendleYTLock's `transfer()` path — the one value-adjacent function without `nonReentrant` — would
  need re-examination.*
- **USDC/USDT report 6 decimals and trUSD 18**, for the `verifyStablesLimit` normalisation.
- **Verified source matches deployed bytecode.** Etherscan's word, per `GAPS.md` §7; no recompilation
  was possible here.
- **Curve pool A's asset type** is inferred, not read: §4.2 derives it from `get_virtual_price` to
  1.6e-7. A direct `stored_rates()` call would settle it. If pool A were *not* type 3, §4.2 and §6.1's
  amplification claim fall away; nothing else changes.

**Limits of this pass.**

- **No live chain access.** Every state value comes from `evidence/`. Nothing was re-read at head, and
  roles can change in one transaction.
- **The evidence snapshot is not atomic**, which matters for anyone reconciling it. `MAP.md` §5.1 says
  `totalAssets = balance − unvested` "reconciles exactly"; on the recorded numbers it is off by
  `1.827380952380952381` trUSD — exactly 12 seconds (one block) of vesting drift, so `unvested` was
  sampled one block after `totalAssets`. Independently, `convertToAssets` was sampled 48 seconds before
  `get_virtual_price`. Both are collection-script artifacts, not contract behaviour, but the anchor
  should not be treated as a single block.
- **Not fully traced:** `Caliber`'s internal Weiroll execution and Merkle instruction gating (994 lines,
  third-party, holds no authority over this graph and cannot presently sign); the Safe singleton,
  `CompatibilityFallbackHandler` and `CreateCall` (taken as canonical on address match); the six
  unverified spender contracts in `GAPS.md` §3 (user-side allowances only, no protocol role).
- **Not in scope by construction:** the off-chain collateral, key custody quality, and whether the five
  Safe owners are independent.

---

## 9. Calibration

Severity was scored strictly on the disproportionality scale — attacker gain relative to attacker cost
— and confidence on genuine certainty after falsification. On that scale nothing here rates above
informational for an unprivileged attacker, so nothing is reported as a finding.

Confidence that the permissionless surface of `StakedTrUSD` is sound is **high**: the share-price
invariant is proved algebraically and confirmed over 400,000 randomized integer traces including the
live supply. Confidence in `PendleYTLock` is **high** for the accounting and **medium** for the
Pendle-side integration, bounded by the assumptions above. Confidence in `ToriMinting` and `ToriTimelock`
is **high** — their surface is almost entirely role-gated, so the review reduces to checking that the
gates hold, and they do.

The honest summary: this codebase is not where this system will be attacked. Its exposure is
`0xa2adcd94…f006`, `0x60226cbb…d065`, three `MINTER_ROLE` keys, five Safe owners, and a custodian EOA
holding collateral for 63.9M trUSD.
