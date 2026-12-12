# Knots Method Results: Legacy vs Real Fork

Results of three sweeps (2026-09-26 to 2026-10-09) that test whether the
results from the older, scripted fork model ("legacy") still hold when the
fork is a real consensus split between Knots (RDTS/BIP-110) and Core 30.2
nodes. Design and setup are in `knots_mesh_fork_sweep_plan.md` and
`running_knots_mesh_scenarios.md`.

| Sweep | Question | Runs | Dates |
|---|---|---|---|
| `knots_method_pilot` | Do the four methods agree at all? | 24 | 2026-09-27 to 09-28 |
| `knots_method_seeds` | Does the pilot hold over 20 seeds, and what drives the real-fork outcomes? | 60 + 20 retest | 2026-10-07 to 10-08 |
| `knots_threshold_eline` | Do both methods flip at the same economic weight? | 60 | 2026-10-08 to 10-09 |

All 164 runs used here ran the full 13000 s. Every real-fork run had all
60 nodes. Raw results are in `tools/sweep/<sweep>/results_*/` (gitignored,
on this server only).

All tables here are rebuilt by `tools/sweep/analyze_knots_method.py`
(`--runs` for one line per run, `--json` to dump per-run metrics).

## Terms

**Camps.** The code keeps its older labels: `v27` = Knots, `v26` = Core.
At the start, the Knots camp has Foundry (30% of pool hashrate, prefers
Knots). Mara, Luxor, Ocean, AntPool and F2Pool prefer Core. ViaBTC and
SpiderPool are profit-only. After the first pool decision, Knots holds
34.7% of hashrate in the usual split state.

**Methods.**
- `legacy`: `partition_miner_with_pools.py`. Bitcoin Core 26.0/27.0 nodes;
  the fork is scripted by suppressing cross-version block relay with
  probability `v26_acceptance_probability` = 1 − violation rate.
- `realfork_mined`: `knots_mesh_pilot.py`, a real Knots/Core consensus
  fork. The price and pool-revenue models (the "oracle") count blocks
  *mined* per camp, as legacy does.
- `realfork`: the same real fork, with the oracle counting blocks that
  *survive* on each camp's observed chain over the last 30 blocks. Any
  orphan counts as lost (`--survival-orphans all`; the behaviour before
  commit `f19228db8`).
- `realfork_forkorphans`: `realfork` with `--survival-orphans fork` (the
  default since `f19228db8`): only blocks lost to the *other* camp's
  chain count. An ordinary stale-block race no longer counts.
- `inplace`: `realfork` plus nodes that switch software in place. Pilot
  only.

**Outcomes.** By final Knots share of pool hashrate: **Knots** (100%),
**Core** (0%), or **split** (anything else, nearly always the 34.7%
starting split). The spec's three labels don't work here: the 0.35 cutoff
would label the unchanged 34.7% split `v26_dominant`. "Converged" means
the real-fork chains ended on the same tip.

**Tolerance.** Pools switch away from their preferred fork only when the
revenue loss is over their tolerance. Foundry's is 13.3%. Pools decide
every 600 s, so cascades happen at 600, 1200, 1800 s, and so on.

## 1. Method pilot (24 runs)

Spec `tools/sweep/specs/knots_method_pilot.yaml`. Full network, E=0.55,
C=0.30. Violation rate {0.2, 0.5, 1.0} × seed {101, 102} × 4 methods. The
crashed `realfork` sweep_0000 was re-run in `results_realfork_s0/`.

| Method | Seed 101 (vr 0.2 / 0.5 / 1.0) | Seed 102 (vr 0.2 / 0.5 / 1.0) |
|---|---|---|
| legacy | split / split / split | split / split / split |
| realfork_mined | split / split / split | split / split / split |
| realfork | Knots / Knots / Knots | Core / **split** / Core |
| inplace | Knots / Knots / Knots | Core / Core / Core |

What we found:
- **legacy ≈ realfork_mined**, but only because nothing happens in either.
  No pool is ever forced off its fork; Foundry's loss peaks at 11.1–12.6%,
  under its 13.3% tolerance. So this match says nothing about cascades.
- **realfork ≈ inplace**: they match in 5 of 6 runs, and the seed alone
  sets the winner. Chain events are the same in rf_mined and realfork for
  a given seed; only how the oracle reacts to them differs.
  - Seed 101: Core reorgs 15 deep onto the Knots chain at ~566 s. Core's
    observed survival collapses, and every Core pool is forced to Knots
    at the next decision.
  - Seed 102: one early Knots orphan pushes Foundry's loss just past
    13.3%, and everything cascades to Core. realfork vr=0.5 had no orphan
    and stayed split, so this is a knife edge.
- **Violation rate has almost no effect.** Under the real fork it only sets
  how soon the first violating block appears. Under legacy, once the
  islands diverge, v26→v27 submits can't connect, so p does nothing:
  legacy vr=0.2 and vr=0.5 give identical block counts for each seed.
  The pilot really has only 2 samples (the 2 seeds).

## 2. Seed replication (`knots_method_seeds`, 60 runs + 20 retest)

Spec `tools/sweep/specs/knots_method_seeds.yaml`. Same setup as the pilot,
with vr fixed at 1.0, seeds 1001–1020, and methods legacy, realfork_mined
and realfork (inplace dropped). Two runs that failed at startup were
re-run (`results_realfork_2b`, `results_realfork_mined_1b`). After commit
`f19228db8`, the 20 seeds were run again as realfork_forkorphans.

| Method | Split | Knots | Core | Non-split vs rf_mined (Fisher, two-sided) |
|---|---|---|---|---|
| legacy | 16 | 0 | 4 | p = 0.11 |
| realfork_mined | 20 | 0 | 0 | — |
| realfork (all orphans) | 11 | 6 | 3 | p = 0.001 |
| realfork_forkorphans | 13 | 7 | 0 | p = 0.008 |

### Fork representation (legacy vs realfork_mined)

The two are not significantly different (p = 0.11). Both sit 1–3 points
under Foundry's 13.3% tolerance for most of the run, so small differences
decide the outcome. Legacy's 4 non-splits are all Foundry forced to Core:
- Seed 1015 cascades at 1200 s, and the economy follows (Knots economic
  weight goes to 0).
- Seeds 1006, 1017 and 1020 cascade late (7808, 9610 and 11411 s). Only
  hashrate moves; Knots economic weight stays at 50.1%.

Legacy seed 1007 counts as split but is different from the others. At the
first decision both profit-only pools went to Knots. Knots then held 58%
of hashrate for the rest of the run, and no pool was ever forced to move.

### Oracle input (realfork_mined vs realfork)

All 9 realfork convergences came after a chain reorg in the first 600 s:

| | Converged | Split |
|---|---|---|
| Reorg before 600 s | 9 | 3 |
| No reorg before 600 s | 0 | 8 |

Fisher p = 0.001. The side that reorged picks the winner:
- Core-side reorg: Knots wins 6 of 7.
- Knots-side reorg only: Core wins 3 of 5.

Many of these early reorgs are 1-block stale races, but they still move
Foundry's first-decision loss by about 5 points. With `all` orphans the
observed oracle can't tell an ordinary stale block from a fork wipe-out.

### Retest: fork orphans only (realfork_forkorphans)

The result is 13 split, 7 Knots, 0 Core.
- **The 3 Core wins disappear.** All three were stale-race artifacts:
  Knots never loses a block to Core's chain (by-fork orphans = 0 on the
  Knots side in all 20 runs).
- **Every Knots win follows a real Core wipe-out.** Core nodes reorg onto
  the Knots chain in the first ~5 minutes, losing 21–56 blocks to the
  fork over the run. The cascade comes at the 600 s or 1200 s decision,
  with the Core pools' losses at 38–98% of revenue.
- **It still differs from rf_mined** (7/20 vs 0/20, p = 0.008), and in
  the **opposite direction from legacy**. Legacy's non-splits move
  hashrate to Core, mostly late. The real fork moves everyone to Knots,
  early.
- **What's still sensitive:** the 30-block survival window holds only
  ~15–20 of a camp's blocks early on. A 1–2 block wipe-out is therefore a
  5–12% revenue hit, comparable to Foundry's margin under its tolerance.
- **A seed doesn't fully fix chain events across runs**, because network
  timing varies. Seed 1017 had a 12-deep Core wipe-out under rf_mined and
  rf_forkorphans but not in the first realfork run.

## 3. Threshold E-line (`knots_threshold_eline`, 60 runs)

Spec `tools/sweep/specs/knots_threshold_eline.yaml`.

Prior legacy studies (2016-block retarget, full network) put the economic
threshold at:
- F13: transition zone around 0.563
- F12: PRIM v27 box at E ≥ 0.665
- F7: flip between 0.70 and 0.78
- F8: economic override by 0.82

This sweep re-tests that line with both methods:
- E values {0.35, 0.62, 0.70, 0.78, 0.82} (Knots custody 30.1 / 62.2 /
  70.2 / 76.2 / 80.8%) × seeds 1001–1006, under legacy and
  realfork_forkorphans.
- E=0.55 (custody 50.1%) comes from the same seeds in
  `knots_method_seeds`.
- Everything else as in `knots_method_seeds`.

Seeds ending in each outcome (out of 6):

| E | legacy | realfork_forkorphans |
|---|---|---|
| 0.35 | Core 6 | Core 6 |
| 0.55 | split 5, Core 1 | split 5, Knots 1 |
| 0.62 | Knots 6 | Knots 5, split 1 |
| 0.70 | Knots 6 | Knots 6 |
| 0.78 | Knots 6 | Knots 6 |
| 0.82 | Knots 6 | Knots 6 |

The economy followed the hashrate in every E-line run that converged
(Knots economic weight 0% or 100%). In the split runs it stayed at its
starting value.

### What we found

- **Both methods flip between E = 0.55 and E = 0.62.**
  - At 0.35, Foundry is forced to Core at the first decision (600 s) in
    every run.
  - At 0.62 and above, the Core pools are forced to Knots.
- **The methods differ only at the edge.**
  - E=0.55, seed 1006: legacy goes to Core late (7808 s). realfork goes
    to Knots at 1200 s after an early Core wipe-out (56 Core blocks lost
    to the fork).
  - E=0.62, seed 1003: realfork stays split. Knots mined slowly early
    (17 vs 33 blocks at 600 s), and no Core pool ever lost money staying
    on Core. Under legacy, the Core pools were forced off at 1800 s.
- **Time to first forced switch above the threshold:**

  | E | legacy | realfork_forkorphans |
  |---|---|---|
  | 0.62 | 1200 s (4), 1800 s (1), 3600 s (1) | 1200 s (3), 1800 s (2) |
  | 0.70 | 600 s (6) | 1200 s (5), 600 s (1) |
  | 0.78 | 600 s (6) | 600 s (4), 1200 s (2) |
  | 0.82 | 600 s (6) | 600 s (6) |

  Realfork lags legacy by one decision near the threshold. This catches
  up by 0.82.
- **Legacy flips lower here than in prior studies.** It flips by 0.62,
  not in the 0.665–0.78 range. One possible cause is the pool-ID and
  pool-starting-fork fixes made while preparing the pilot (see
  `knots_mesh_fork_sweep_plan.md`, "Method pilot"). This is **unverified**.

## Conclusions

1. **The economic threshold holds under the real fork.** Both methods flip
   between E = 0.55 and 0.62, and they agree on every seed away from the
   edge.
2. **Near the threshold, the two methods disagree in direction.** Legacy
   edge cases drift to Core, late. Real-fork edge cases go to Knots,
   early, driven by real Core wipe-outs that legacy doesn't model.
3. **The oracle input matters more than how the fork is represented.**
   legacy ≈ rf_mined; the observed-chain oracle is what produces cascades.
   With fork-orphans counting, those cascades follow real wipe-outs only.
4. **Violation rate can be fixed at one level** in future sweeps.

## Open questions

- Why does legacy now flip at ≤ 0.62? Re-run one prior-study point
  (e.g. F7 at E=0.70) with the current code to check whether the pilot's
  config fixes moved the threshold.
- Is the 30-block survival window, read at the first 600 s decision, too
  sensitive? Early wipe-outs of 1–2 blocks still move revenue by 5–12%.
- Pin down the edge with more seeds at E between 0.55 and 0.62 (custody
  levels the full network can build).
