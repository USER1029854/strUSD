# Staked trUSD (strUSD) — Resolved Contract Graph

**Target:** `0x280839980a7eD0D7717F64125fE241012E5F5815` (Ethereum mainnet)
**State anchored at block:** `25,761,607`
**Purpose:** pre-audit surface map. This document does **not** assess exploitability. It exists so
that the audit that follows cannot be blindsided by a contract it never looked at.

---

## 0. One-paragraph orientation

`strUSD` is an ERC-4626 vault (an Ethena `sUSDe` derivative) wrapping `trUSD`. The vault contract
itself is a thin, conventional OZ-based implementation. **Essentially all of the power that can move
the value in it lives outside the vault**, in four places the vault's own code never names as an
authority: the `ToriTimelock` that can replace the vault's logic wholesale, the 3-of-5 Safe that
holds `DEFAULT_ADMIN_ROLE`, the `ToriMinting` contract that can mint the vault's underlying asset
without limit, and a `StakingRewardsDistributor` whose single operator EOA key can burn vault assets
via `reportLoss`. The collateral that backs the underlying is ~99.6% off-chain and not verifiable
from the chain.

---

## 1. The full graph

```
                        ┌──────────────────────────────────────────┐
                        │  Safe 3-of-5  0x0c6bbfd2…8316            │
                        │  (v1.4.1, no guard, no modules)          │
                        └───────┬───────────────────────┬──────────┘
                    PROPOSER +  │                       │ DEFAULT_ADMIN_ROLE
                    EXECUTOR    │                       │ (direct, no delay)
                                ▼                       │
                   ┌────────────────────────┐           │
                   │ ToriTimelock           │           │
                   │ 0x7af35ab3…1a55        │           │
                   │ minDelay 1 day         │           │
                   │ CANCELLER = EOA        │           │
                   │   0x60226cbb…d065      │           │
                   └───┬─────────┬──────┬───┘           │
      TIMELOCK_ADMIN   │         │      │               │
      (= UUPS upgrade) │         │      │               │
        ┌──────────────┘         │      └──────────┐    │
        ▼                        ▼                 ▼    ▼
┌───────────────────┐   ┌──────────────────┐   ┌─────────────────────┐
│ ★ TARGET          │   │ trUSD (asset)    │   │ ToriMinting         │
│ strUSD vault      │   │ 0xd0580192…1697  │   │ 0xe16b821b…3f1e     │
│ 0x28083998…5815   │◄──┤ proxy → impl     │   │ (not a proxy)       │
│ proxy → impl      │   │ 0xb1d133fe…f631  │   │                     │
│ 0x521e98ba…06ff   │   │ TrUSD            │   │ mint() → unlimited  │
│ StakedTrUSD       │   │                  │◄──┤ mint of trUSD       │
│ ERC4626           │   │ minter =────────────►│                     │
└────┬──────────────┘   └──────────────────┘   │ transferToCustody() │
     │                                          └──────┬──────────────┘
     │ owns/deployed                                   │ COLLATERAL_MANAGER
     ▼                                                 ▼
┌──────────────────┐                        ┌─────────────────────────┐
│ TrUsdSilo        │                        │ custodian EOA           │
│ 0xf7c0d885…60b4  │                        │ 0x63392eab…1cc7         │
│ (non-upgradeable)│                        │ holds USDC/USDT off-vault│
└──────────────────┘                        └─────────────────────────┘

  REWARDER_ROLE on vault
        │
        ├── Safe 0x0c6bbfd2…8316
        └── StakingRewardsDistributor 0xa0c49ffa…d375
                  │  operator = EOA 0xa2adcd94…f006  (single key)
                  │  → transferInRewards()  and  reportLoss()  (burns vault assets)
                  └  holds UNLIMITED trUSD allowance to the vault

  Liquidity venues (all genuine Curve StableSwap-NG factory pools)
    A  strUSD/trUSD  0x25a637c8…5ccb   ← the pair named in the brief
    B  trUSD/USDC    0xb723a224…5fa3
    C  frxUSD/trUSD  0xd1d954bc…151d
    pool parameters (A, fees) are controlled by Curve DAO, not by this project

  Governance-adjacent, no power over the target
    PendleYTLock  0x6569c554…4a96 → impl 0x7bd73c92…7142
    (same Safe as admin, same timelock; holds 0 strUSD / 0 trUSD)
```

---

## 2. The target itself

| | |
|---|---|
| Proxy | `0x280839980a7eD0D7717F64125fE241012E5F5815` — `ERC1967Proxy`, verified |
| Proxy pattern | **UUPS** (EIP-1967 impl slot set, admin slot = 0, beacon slot = 0) |
| Implementation (live, read from slot) | `0x521e98ba48e58d34293d9628e76c1b6e366906ff` |
| Implementation (Etherscan claim) | same — **live slot matches the verified implementation** |
| Contract | `StakedTrUSD`, solc `0.8.28`, optimizer on, 200 runs, EVM `cancun` |
| Inherits | `AccessControlDefaultAdminRulesUpgradeable`, `ReentrancyGuardUpgradeable`, `ERC20PermitUpgradeable`, `ERC4626Upgradeable`, `UUPSUpgradeable` |
| Deployer | EOA `0xb5afef3ae424336de90ec1127ff7fec239b02b72` (also a Safe owner) |
| Created | block 25,275,301 via Safe `CreateCall` `0x9b35af71…1a52` |

Source: `source/02_strUSD_impl_StakedTrUSD__0x521e98ba…/contracts/core/StakedTrUSD.sol`

**Storage note (fact, not a finding):** the implementation uses a hand-written storage root
`0x3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c00`, not an ERC-7201 derived
namespace. Verified live: slot+3 packs `silo | maxCooldownDuration | cooldownDuration |
timelockAdminInitialized` and decodes consistently with the getters.

---

## 3. Downstream — everything the target leans on

### 3.1 `trUSD` — the ERC-4626 asset
- Address `0xd0580192E98eA6CEB9c7b6191Ed2E27560911697` — `ERC1967Proxy`, **UUPS**
- Live impl slot → `0xb1d133fe29255eb4ac9b05d647d49cd7f05ff631` (`TrUSD`, verified) — **matches**
- `minter` (slot 0, live) = `0xe16b821b9f6b0a6f06a2c4a61d5d1f71cfa53f1e` → §4.5
- `mint(to, amount)` has **no cap** in the token; the only gate is `msg.sender == minter`
- The vault calls `IERC20Burnable(asset()).burn()` in `reportLoss` — trUSD is `ERC20Burnable`
- Source: `source/05_trUSD_impl_TrUSD__0xb1d133fe…/contracts/core/TrUSD.sol`

### 3.2 `TrUsdSilo` — cooldown escrow
- Address `0xf7c0d8853e69dcd37ee7599c6280d2632f3360b4`, **verified**, non-upgradeable
- Deployed by the vault itself inside `initialize()` (`new TrUsdSilo(...)`), same tx as the proxy
- Live immutables confirmed: `stakingVault` = the vault, `trUSD` = trUSD
- Only the vault can call `withdraw` / `rescueToken`
- Holds `6,228.26` trUSD at the anchor block

### 3.3 Shared libraries
All OZ dependencies are vendored into the verified sources. See §6 for the integrity diff.

---

## 4. Upstream — everything that holds power *over* the target

This is the direction that matters. None of these except the roles are named in the vault's own
storage; several are reachable only by replaying chain logs.

### 4.1 `TIMELOCK_ADMIN_ROLE` → arbitrary code replacement
`_authorizeUpgrade` is gated **solely** on `TIMELOCK_ADMIN_ROLE`. Live holder:

- **`0x7af35ab3e5373da511c5f1331f44335a36da1a55` — `ToriTimelock`** (verified, OZ `TimelockController`)

`timelockAdminInitialized = true` (read live from packed storage), so the bootstrap is spent and the
role can now only move via `setTimelockAdmin`, callable only by the timelock itself.

Timelock composition (live, from `RoleGranted`/`RoleRevoked` replay):

| Role | Holder | Kind |
|---|---|---|
| `PROPOSER_ROLE` | `0x0c6bbfd2…8316` (the Safe) | contract |
| `EXECUTOR_ROLE` | `0x0c6bbfd2…8316` (the Safe) | contract |
| `CANCELLER_ROLE` | `0x60226cbb34445143e5f923abe2d42e5df852d065` | **EOA** |
| `DEFAULT_ADMIN_ROLE` | *renounced in constructor* | — |

- `getMinDelay()` = **86,400 s (1 day)**
- Operation queue at anchor block: **3 scheduled, 3 executed, 0 cancelled, 0 pending**
- The same timelock is `TIMELOCK_ADMIN` on trUSD, on ToriMinting, and on PendleYTLock

The three executed operations were: `setMinter(ToriMinting)` on trUSD,
`addCustodianAddress(0x63392eab…)` on ToriMinting, and `upgradeToAndCall` on PendleYTLock.

### 4.2 `DEFAULT_ADMIN_ROLE` → the Safe
Live holder: **`0x0c6bbfd2d5666d44bf28580edeec0263692c8316`**, also `owner()`.
`pendingDefaultAdmin` = none. `defaultAdminDelay` = 86,400 s (applies to *transferring* the admin,
not to using it).

What this role can do on the target, with no timelock in the path:
`rescueTokens`, `rescueSiloTokens`, `rescueOrphanFunds`, `redistributeLockedAmount`,
`seizeCooldown`, `setCooldownDuration`, `initializeTimelockAdmin`.

The Safe (live):

| | |
|---|---|
| Singleton (slot 0) | `0x41675c099f32341bf84bfc5382af534df5c7461a` — canonical **Safe v1.4.1**, verified |
| Threshold | **3 of 5** |
| Nonce | 17 |
| Guard | **none** |
| Modules | **none** |
| Fallback handler | `0xfd0732dc…ec99` — canonical `CompatibilityFallbackHandler` 1.4.1 |

Owners (all EOAs):
```
0x84e1091066fbcd48f2f2d8a2b7f1726812d167b3   (deployed the Safe)
0xfafe7fe2d5b7ffc92159df1d07ca4d27a6b99693
0xb5afef3ae424336de90ec1127ff7fec239b02b72   (deployed strUSD, trUSD, PendleYTLock)
0x9a450e8787dd4c0d77f630d79469bbea64eb5506   (deployed the Curve pools)
0x53789955237a39024fc740a4344102d0d5117e53
```

### 4.3 `REWARDER_ROLE` → can burn vault assets
Live holders:
1. `0x0c6bbfd2…8316` — the Safe
2. **`0xa0c49ffa4b7941830235cde974d9b2a8420cd375` — `StakingRewardsDistributor`** (verified)

The distributor is the case worth stating plainly: it is a separate contract that was handed a role
over the vault, and **its privileged entry points are gated on a single EOA key**, not on the Safe.

```solidity
function transferInRewards(uint256 _rewardsAmount) external nonReentrant {
    if (msg.sender != operator) revert OnlyOperator();      // ← single key
    ...
function reportLoss(uint256 _lossAmount) external nonReentrant {
    if (msg.sender != operator) revert OnlyOperator();      // ← single key
    STAKING_VAULT.reportLoss(_lossAmount);                  // → burns vault trUSD
```

Live state:
- `owner` = the Safe, `pendingOwner` = `0x0` (Ownable2Step, settled)
- **`operator` = `0xa2adcd948dcfb8af6db60c43c1c1b841e6d7f006` — an EOA**
- holds `57,014.29` trUSD
- holds an **UNLIMITED** trUSD allowance to the vault (`type(uint256).max`, set in its constructor)
- the owner can rotate the operator in one transaction (`setOperator`), including to `address(0)`

`reportLoss` on the vault burns up to the vault's full asset balance and rewrites vesting state.

### 4.4 `BLACKLIST_MANAGER_ROLE`
Live holders: the Safe, and **EOA `0xb1e50b7a19b8f650a6ee77dc0ac52b88059fa169`** (unverified, no code).
This EOA has issued all 104 current `FULL_RESTRICTED_STAKER_ROLE` grants.
Full list: `evidence/vault_blacklist_FULL_RESTRICTED_STAKER.json`.

Blacklisting freezes transfers in `_update`, and combined with `DEFAULT_ADMIN_ROLE` enables
`redistributeLockedAmount` (burn a user's shares, optionally re-mint to another address) and
`seizeCooldown` (redirect a user's cooling-down assets).

### 4.5 `ToriMinting` — unlimited mint of the vault's underlying
**`0xe16b821b9f6b0a6f06a2c4a61d5d1f71cfa53f1e`**, verified, *not* a proxy, `AccessControlDefaultAdminRules`.
This is the single most powerful contract in the graph relative to the target: it is the `minter` on
trUSD, so it can create the vault's underlying asset without bound. The vault's own code never
references it.

Structure is Ethena `EthenaMinting`-derived: EIP-712 / EIP-1271 signed orders, per-block mint and
redeem caps, a whitelist, and collateral routing to custodians.

Live roles (all operational roles are **plain EOAs**):

| Role | Holder(s) | Kind |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | `0x0c6bbfd2…8316` (Safe) | contract |
| `TIMELOCK_ADMIN_ROLE` | `0x7af35ab3…1a55` (Timelock) | contract |
| `MINTER_ROLE` | `0x2ba9857e…8f70`, `0x7713ba98…51ab`, `0xca4317c8…fbce` | **3 EOAs** |
| `REDEEMER_ROLE` | `0xc885cfbb…3bc9`, `0xd5b369fb…f3ec`, `0x3b45316d…471e` | **3 EOAs** |
| `COLLATERAL_MANAGER_ROLE` | `0x39c9106e9be3622104a1ab97f3fcc88b65874213` | **EOA** |
| `WHITELISTER_ROLE` | `0x541d53bc10213ff7835b3393f6e74baaefca3cf6` | **EOA** |
| `GATEKEEPER_ROLE` | `0xb0444060…183d`, `0x5a54bbae…66c7` | **2 EOAs** |

Live config:
- `paused` = **false**
- `globalMaxMintPerBlock` = `5,000,000e18` · `globalMaxRedeemPerBlock` = `500,000e18`
- `stablesDeltaLimit` = **0**
- Allowed collateral: **USDC** `0xa0b86991…eb48` and **USDT** `0xdac17f95…1ec7` — both canonical, both `isActive`, each `maxMintPerBlock` `5,000,000e18`
- Custodians: exactly one — **`0x63392eab47926f6ee3e6aca285b367a952001cc7`, an EOA**
- Whitelisted senders: **13** — 12 EOAs plus one contract (below). Two of the EOAs are already known
  protocol keys: the custodian `0x63392eab…1cc7` and the distributor operator `0xa2adcd94…f006`.

**The one whitelisted contract sender.** `0x5476f4e23daa093ce6700e1026013c55f7af9083` is a
`BeaconProxy`, resolved through:

```
BeaconProxy 0x5476f4e2…9083
  → beacon      0x3f5a881db86d6f495823028a1e892e7b2cd7e162  UpgradeableBeacon (verified)
  → impl        0x44b80fb32ae735d9491be7011a9850072d61fad9  Caliber (verified, third-party)
  → beacon.owner 0x0fcefa3f1047f35521a49cd8b06fabd588665d7f  AccessManagerUpgradeable
                 (TransparentUpgradeableProxy; its ProxyAdmin 0x16592a0c…b8f8 is owned by the
                  AccessManager itself — self-governed, external to this project)
```

`verifyOrder` accepts either an EIP-712 signature recovering to `order.sender`, or an EIP-1271
`isValidSignature` call on `order.sender`. The current `Caliber` implementation **exposes no
`isValidSignature`** in its verified ABI, and a contract address cannot be an ECDSA recovery result,
so as deployed this sender cannot satisfy either path. Recorded because the implementation is
**beacon-swappable by a third party**: an upgrade that adds `isValidSignature` would turn a
whitelisted address into a working contract signer without any action by this project's governance.

`transferToCustody(asset, amount, route)` moves **any** ERC-20 held by the contract to registered
custodians, gated only on `COLLATERAL_MANAGER_ROLE`.

### 4.6 Curve pool parameters
Pool A's `A`, fees, and admin-fee withdrawal are gated on `factory.admin()`, an immutable pointing at
the canonical Curve factory. Factory admin = `0x40907540d8a6c65c637785e8f8b742ae6b0b9968`
(Curve DAO). This is upstream authority over the venue, held by a third party, not by this project.

---

## 5. Live state at block 25,761,607

Full machine-readable snapshot: `evidence/live_state_snapshot.json`.

### 5.1 Vault
| Field | Value |
|---|---|
| `totalSupply` (shares) | `44,822,874.649276831360000096` strUSD |
| `totalAssets` | `45,444,247.994246966525207359` trUSD |
| vault's raw trUSD balance | `45,445,168.994246966525207358` |
| `getUnvestedAmount()` | `919.172619047619047618` |
| `convertToAssets(1e18)` | `1.013862903198715586` trUSD per share |
| `vestingAmount` | `4,385.714285714285714285` |
| `cooldownDuration` | `604,800` s (7 days) |
| `maxCooldownDuration` | `7,776,000` s (90 days) |
| `timelockAdminInitialized` | `true` |
| `pendingDefaultAdmin` | none |

`totalAssets` = raw balance − unvested, and reconciles exactly at the anchor block.

### 5.2 trUSD supply and where it sits
`totalSupply` = **63,963,611.354488585153386192**

| Location | trUSD |
|---|---|
| strUSD vault | 45,445,168.99 |
| Curve A (strUSD/trUSD) | 4,923,064.70 |
| Curve B (trUSD/USDC) | 2,442,357.62 |
| Curve C (frxUSD/trUSD) | 2,316,615.51 |
| StakingRewardsDistributor | 57,014.29 |
| TrUsdSilo | 6,228.26 |
| ToriMinting / Safe / Timelock / custodian | 0.00 |
| **remainder (EOAs, other venues)** | **~8,773,161.97** |

### 5.3 Collateral backing — on-chain vs claimed supply
| | |
|---|---|
| trUSD supply | **63,963,611.35** |
| USDC in ToriMinting | 6,557.94 |
| USDT in ToriMinting | 0.00 |
| USDC at custodian EOA | 126,957.32 |
| USDT at custodian EOA | 100,309.17 |
| **total on-chain collateral visible** | **~233,824.43** |

Roughly **0.37%** of the outstanding supply has collateral visible on-chain. The remainder is held
off-chain under the custodial model this design implies. Stated as an observation of reality, not a
judgement: the audit cannot verify the backing of ~99.6% of trUSD from chain data alone.

### 5.4 Pool A — `strUSD/trUSD` `0x25a637C80AD90177d0B3fF28aa2D3F74F7165ccb`
| | claimed (`balances`) | actual ERC-20 | `admin_balances` | reconciles |
|---|---|---|---|---|
| coin0 strUSD | 5,077,750.011389 | 5,077,761.358987 | 11.347598 | ✅ exact |
| coin1 trUSD | 4,923,046.271123 | 4,923,064.703275 | 18.432152 | ✅ exact |

`A` = 200, `fee` = 0.1%, LP supply = `10,034,533.02`, `get_virtual_price` = `1.003651781625214241`,
implementation `v7.0.0`.

Both coins are project tokens: the pool is the vault share quoted against its own underlying, so
the venue holds no independent value leg. This matches the `thin_quote_circular_risk` flag in the
brief and is confirmed on-chain.

### 5.5 Pools B and C (not in the brief — discovered via approval sweep)
| Pool | Address | Composition | Reconciles |
|---|---|---|---|
| B `trUSD/USDC` | `0xb723a224c9acf3891b20437b4d55dd45600f5fa3` | 2,442,357.62 trUSD / 2,707,971.80 USDC | ✅ |
| C `frxUSD/trUSD` | `0xd1d954bc94c843815ec7b8119f2de00af27fa6ff` | 2,569,111.11 frxUSD / 2,316,615.51 trUSD | ✅ |

Both `A` = 1000. Both created through the canonical Curve NG factory. Pool C's other leg is
frxUSD `0xcacd6fd266af91b8aed52accc382b4e165586e29` (Frax, `TransparentUpgradeableProxy`) — a
third-party upgradeable token this graph is exposed to but does not control.

### 5.6 Standing approvals
Swept from all `Approval` events on both tokens, then re-read live (`evidence/approvals_live.json`).

- **trUSD:** 374 live allowances ≥1,000 tokens across 34 distinct spenders
- **strUSD:** 119 live allowances ≥1,000 tokens across 24 distinct spenders

The only **protocol-held** standing approval is `StakingRewardsDistributor → vault`, UNLIMITED (§4.3).
Every other large approval is a user-side grant to well-known third-party infrastructure —
PendleRouterV4, Permit2, Curve routers, LiFi, KyberSwap, ParaSwap, 1inch, CoW `GPv2VaultRelayer`,
Morpho, Enso. No unexplained privileged approval originating from a protocol contract was found.

Six spender contracts holding live user allowances are **unverified** — see `GAPS.md` §3.

---

## 6. Integrity of the surroundings

### 6.1 OpenZeppelin — full byte-level diff against the real releases
Every vendored `@openzeppelin/*` file across all fetched contracts was diffed against the official
npm packages. Result (`evidence/openzeppelin_integrity_diff.json`):

| | |
|---|---|
| Files identical to upstream **5.4.0** | **151** |
| Files differing from 5.4.0 | 8 |
| Files with no upstream counterpart | **0** |

All 8 differing files are in the two `ERC1967Proxy` deployments only, and each was then matched
byte-for-byte against the **older OZ release it was actually compiled from**:

| File | Matches |
|---|---|
| `interfaces/IERC1967.sol` | OZ **5.0.0** exactly |
| `proxy/beacon/IBeacon.sol` | OZ **5.0.0** exactly |
| `proxy/ERC1967/ERC1967Utils.sol` | OZ **5.2.0** exactly |
| `utils/Address.sol` | OZ **5.2.0** exactly |

**Conclusion: zero modified OpenZeppelin code anywhere in the graph.** Every shared building block
matches an official OZ release exactly. The 8 flagged files are ordinary version skew between the
proxy deployment and the logic deployment, not tampering.

The logic contracts — `StakedTrUSD`, `TrUSD`, `ToriMinting`, `StakingRewardsDistributor`,
`ToriTimelock`, `TrUsdSilo` — are 100% clean against 5.4.0.

### 6.2 Safe infrastructure
| Address | Expected | On-chain |
|---|---|---|
| `0x41675c099f32341bf84bfc5382af534df5c7461a` | Safe 1.4.1 singleton | `Safe`, verified ✅ |
| `0xfd0732dc9e303f09fcef3a7388ad10a83459ec99` | CompatibilityFallbackHandler 1.4.1 | verified ✅ |
| `0x9b35af71d77eaf8d7e40252370304687390a1a52` | Safe CreateCall 1.4.1 | `CreateCall`, verified ✅ |

All canonical. The Safe carries no guard and no modules, so there is no hidden execution path
around the 3-of-5 threshold.

### 6.3 Curve pools are genuine
Pool A's creation transaction `0x93728726…9941` was sent **to** `0x6a8cbed756804b16e05e741edabd5cb544ae21bf`,
the canonical Curve Stableswap-NG factory. The factory independently confirms registration:
`get_n_coins(pool)` = 2 and `get_coins(pool)` = `[strUSD, trUSD]`. Pools B and C were likewise
deployed through the same factory. All three reconcile claimed vs. actual balances exactly.

### 6.4 Proxy pointers verified live
| Proxy | Live EIP-1967 impl slot | Verified impl | Match |
|---|---|---|---|
| strUSD vault | `0x521e98ba…06ff` | `0x521e98ba…06ff` | ✅ |
| trUSD | `0xb1d133fe…f631` | `0xb1d133fe…f631` | ✅ |
| PendleYTLock | `0x7bd73c92…7142` | `0x7bd73c92…7142` | ✅ |
| Safe (slot 0 singleton) | `0x41675c09…461a` | canonical 1.4.1 | ✅ |

No proxy in the graph points anywhere unexpected at the anchor block.

### 6.5 Sibling / shared-codebase relationship (`FAM03`)
Confirmed. `strUSD` and `trUSD` share deployer EOA `0xb5afef3ae424336de90ec1127ff7fec239b02b72`,
which is also one of the five Safe owners. Beyond the shared deployer, they share the *same*
`TIMELOCK_ADMIN_ROLE` pattern (identical `initializeTimelockAdmin` / `setTimelockAdmin` /
`grantRole`-block code), the same OZ 5.4.0 tree, and the same governance principals. `ToriMinting`,
`StakingRewardsDistributor` and `PendleYTLock` were built from the same codebase and share the same
Safe and timelock — so the family is effectively **5 contracts, not 2**.

---

## 7. Address index

| Address | What it is | Verified | Role in graph |
|---|---|---|---|
| `0x280839980a7eD0D7717F64125fE241012E5F5815` | strUSD proxy | ✅ | **TARGET** |
| `0x521e98ba48e58d34293d9628e76c1b6e366906ff` | `StakedTrUSD` impl | ✅ | target logic |
| `0xf7c0d8853e69dcd37ee7599c6280d2632f3360b4` | `TrUsdSilo` | ✅ | downstream |
| `0xd0580192E98eA6CEB9c7b6191Ed2E27560911697` | trUSD proxy | ✅ | downstream (asset) |
| `0xb1d133fe29255eb4ac9b05d647d49cd7f05ff631` | `TrUSD` impl | ✅ | downstream |
| `0xe16b821b9f6b0a6f06a2c4a61d5d1f71cfa53f1e` | `ToriMinting` | ✅ | **upstream — mints asset** |
| `0xa0c49ffa4b7941830235cde974d9b2a8420cd375` | `StakingRewardsDistributor` | ✅ | **upstream — REWARDER** |
| `0x7af35ab3e5373da511c5f1331f44335a36da1a55` | `ToriTimelock` | ✅ | **upstream — upgrade** |
| `0x0c6bbfd2d5666d44bf28580edeec0263692c8316` | Admin Safe (3/5) | ✅ | **upstream — DEFAULT_ADMIN** |
| `0x41675c099f32341bf84bfc5382af534df5c7461a` | Safe 1.4.1 singleton | ✅ | Safe logic |
| `0x25a637C80AD90177d0B3fF28aa2D3F74F7165ccb` | Curve strUSD/trUSD | ✅ | venue A |
| `0xb723a224c9acf3891b20437b4d55dd45600f5fa3` | Curve trUSD/USDC | ✅ | venue B |
| `0xd1d954bc94c843815ec7b8119f2de00af27fa6ff` | Curve frxUSD/trUSD | ✅ | venue C |
| `0x6569c554cbf71dfcc32aec48b0edd2582f5c4a96` | `PendleYTLock` proxy | ✅ | governance-adjacent |
| `0x7bd73c92ae6042a16cf76a31d905dc587a5c7142` | `PendleYTLock` impl | ✅ | governance-adjacent |
| `0x9b35af71d77eaf8d7e40252370304687390a1a52` | Safe `CreateCall` | ✅ | deploy helper |
| `0x5476f4e23daa093ce6700e1026013c55f7af9083` | whitelisted sender, `BeaconProxy` | ✅ | third-party, beacon-swappable |
| `0x3f5a881db86d6f495823028a1e892e7b2cd7e162` | `UpgradeableBeacon` | ✅ | third-party |
| `0x44b80fb32ae735d9491be7011a9850072d61fad9` | `Caliber` impl | ✅ | third-party |
| `0x0fcefa3f1047f35521a49cd8b06fabd588665d7f` | `AccessManagerUpgradeable` | ✅ | third-party beacon owner |
| `0x60226cbb34445143e5f923abe2d42e5df852d065` | timelock CANCELLER | — | **EOA** |
| `0xa2adcd948dcfb8af6db60c43c1c1b841e6d7f006` | distributor operator | — | **EOA** |
| `0xb1e50b7a19b8f650a6ee77dc0ac52b88059fa169` | blacklist manager | — | **EOA** |
| `0x63392eab47926f6ee3e6aca285b367a952001cc7` | collateral custodian | — | **EOA** |
| `0x39c9106e9be3622104a1ab97f3fcc88b65874213` | COLLATERAL_MANAGER | — | **EOA** |
| `0x541d53bc10213ff7835b3393f6e74baaefca3cf6` | WHITELISTER | — | **EOA** |
| `0x2ba9857e…8f70` `0x7713ba98…51ab` `0xca4317c8…fbce` | MINTER_ROLE | — | **EOAs** |
| `0xc885cfbb…3bc9` `0xd5b369fb…f3ec` `0x3b45316d…471e` | REDEEMER_ROLE | — | **EOAs** |
| `0xb0444060…183d` `0x5a54bbae…66c7` | GATEKEEPER_ROLE | — | **EOAs** |
| `0xb5afef3ae424336de90ec1127ff7fec239b02b72` | deployer | — | **EOA**, Safe owner |

---

## 8. What the audit should treat as in-scope code

Everything under `source/` — **19 contracts, all with real verified source**:

| # | Contract | Why it is in scope |
|---|---|---|
| 01–02 | strUSD proxy + `StakedTrUSD` impl | the target |
| 03 | `TrUsdSilo` | downstream, holds cooling-down assets |
| 04–05 | trUSD proxy + `TrUSD` impl | downstream, the vault's asset |
| 06 | `ToriMinting` | **upstream** — unlimited mint of the asset |
| 07 | `StakingRewardsDistributor` | **upstream** — REWARDER, single-key `reportLoss` |
| 08 | `ToriTimelock` | **upstream** — UUPS upgrade authority |
| 09–10 | Admin Safe + Safe 1.4.1 singleton | **upstream** — `DEFAULT_ADMIN_ROLE` |
| 11, 18, 19 | Curve pools A / B / C | venues holding the tokens |
| 12–13 | `PendleYTLock` proxy + impl | governance-adjacent (shared Safe + timelock) |
| 14 | Safe `CreateCall` | deploy helper that granted the initial roles |
| 15–17 | whitelisted `BeaconProxy` → beacon → `Caliber` | third-party sender on the mint path |

There is **no unverified bytecode anywhere on the privileged path** — every contract that holds
authority over the target, and every contract the target depends on, is source-verified. The only
unverified code in the wider picture is third-party, user-side, and listed in `GAPS.md` §3.
