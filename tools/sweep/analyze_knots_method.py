#!/usr/bin/env python3
"""
Analyze the Knots method sweeps (legacy vs real fork).

Rebuilds the tables in docs/knots_method_results.md from the results of
knots_method_pilot, knots_method_seeds and knots_threshold_eline.

Usage:
    python analyze_knots_method.py                # summary tables
    python analyze_knots_method.py --runs         # also one line per run
    python analyze_knots_method.py --json out.json  # dump per-run metrics

Layout read: tools/sweep/<sweep>/results_<method>[_<k>|_<k>b|_s0]/sweep_NNNN/
results.json, with scenario parameters from <sweep>/scenarios.json. Runs
without results.json (failed starts, *.crashed) are skipped; their re-runs
live in the _<k>b / _s0 directories.

Labels: v27 = Knots, v26 = Core. Outcome is by final Knots share of pool
hashrate: Knots (>= 0.99), Core (<= 0.01), else split.
"""

import argparse
import collections
import glob
import json
import os
import re

from scipy.stats import fisher_exact

SWEEP_DIR = os.path.dirname(os.path.abspath(__file__))
SWEEPS = ['knots_method_pilot', 'knots_method_seeds', 'knots_threshold_eline']
FIRST_DECISION_S = 600  # --pool-decision-interval; the first decision lands here


def method_of(sweep, dirname):
    name = re.match(r'results_(.*?)(_s0|_\d+b?|)$', dirname).group(1)
    # knots_threshold_eline ran realfork after f19228db8 (--survival-orphans fork default)
    if sweep == 'knots_threshold_eline' and name == 'realfork':
        name = 'realfork_forkorphans'
    return name


def outcome(hs27):
    if hs27 >= 0.99:
        return 'Knots'
    if hs27 <= 0.01:
        return 'Core'
    return 'split'


def load_run(sweep, method, run_dir, params):
    d = json.load(open(os.path.join(run_dir, 'results.json')))
    ts = d['time_series']
    fh = d['summary']['final_hashrate']
    hs27 = fh['v27'] / max(fh['v27'] + fh['v26'], 1e-9)

    dh = d['pools']['decision_history']
    t0 = dh[0]['timestamp'] - FIRST_DECISION_S if dh else 0
    forced = [(round(x['timestamp'] - t0), x['pool_id'], x['chosen_fork'], x['reason'])
              for x in dh if 'Forced' in x['reason']]
    foundry_loss = [float(m.group(1)) for x in dh if x['pool_id'] == 'pool-foundryusa'
                    for m in [re.search(r'loss ([\d.]+)%', x['reason'])] if m]

    t = ts['timestamps']
    i600 = min(range(len(t)), key=lambda i: abs(t[i] - FIRST_DECISION_S))

    run = {
        'sweep': sweep, 'method': method, 'dir': os.path.basename(os.path.dirname(run_dir)),
        'scenario': os.path.basename(run_dir),
        'E': params['economic_split'], 'seed': params['random_seed'],
        'violation_rate': params['violation_rate'],
        'duration_s': d['metadata']['duration_seconds'],
        'knots_hashrate_share': round(hs27, 3),
        'knots_economic_pct': round(d['summary']['final_economic']['v27'], 1),
        'outcome': outcome(hs27),
        'blocks_mined': (d['summary']['blocks_mined']['v27'], d['summary']['blocks_mined']['v26']),
        'blocks_at_600s': (ts['v27_blocks'][i600], ts['v26_blocks'][i600]),
        'first_forced': forced[0][:3] if forced else None,
        'first_forced_reason': forced[0][3] if forced else None,
        'foundry_max_loss_pct': max(foundry_loss) if foundry_loss else None,
    }

    cs = d.get('chain_state')
    if cs and cs.get('enabled'):
        sv = cs['survival']
        run.update({
            'nodes': len(d['outcomes']['nodes']),
            'chain_relation': cs['final']['relation'],
            'oracle': cs.get('oracle_chain_source'),
            'survival_orphans': cs.get('survival_orphans') or 'all',
            'early_reorgs': [(e['elapsed_s'], e['camp'], e['depth'])
                             for e in cs['reorg_events'] if e['elapsed_s'] < FIRST_DECISION_S],
            # blocks lost to the other camp's chain (None before f19228db8)
            'orphaned_by_fork': (sv['v27'].get('orphaned_by_fork'), sv['v26'].get('orphaned_by_fork')),
        })
    return run


def load_all():
    runs = []
    for sweep in SWEEPS:
        base = os.path.join(SWEEP_DIR, sweep)
        scenarios = {s['scenario_id']: s
                     for s in json.load(open(os.path.join(base, 'scenarios.json')))['scenarios']}
        for rdir in sorted(glob.glob(os.path.join(base, 'results_*'))):
            method = method_of(sweep, os.path.basename(rdir))
            for sdir in sorted(glob.glob(os.path.join(rdir, 'sweep_*'))):
                if os.path.exists(os.path.join(sdir, 'results.json')):
                    runs.append(load_run(sweep, method, sdir, scenarios[os.path.basename(sdir)]))
    return runs


def counts(runs):
    c = collections.Counter(r['outcome'] for r in runs)
    return ', '.join(f'{k} {c[k]}' for k in ('split', 'Knots', 'Core') if c[k])


def fisher(a, b):
    """Two-sided Fisher test on non-split counts of two run lists."""
    na = sum(r['outcome'] != 'split' for r in a)
    nb = sum(r['outcome'] != 'split' for r in b)
    return fisher_exact([[na, len(a) - na], [nb, len(b) - nb]])[1]


def report(runs):
    by = collections.defaultdict(list)
    for r in runs:
        by[(r['sweep'], r['method'])].append(r)

    print(f'{len(runs)} runs; durations {sorted({r["duration_s"] for r in runs})}; '
          f'real-fork node counts {sorted({r["nodes"] for r in runs if "nodes" in r})}')

    print('\n== knots_method_pilot (seed 101 / 102, by violation rate)')
    for m in ('legacy', 'realfork_mined', 'realfork', 'inplace'):
        rs = sorted(by[('knots_method_pilot', m)], key=lambda r: (r['seed'], r['violation_rate']))
        cells = ' | '.join(f"{r['seed']} vr{r['violation_rate']}: {r['outcome']}" for r in rs)
        loss = max((r['foundry_max_loss_pct'] or 0) for r in rs)
        print(f'  {m:<15} {cells}  (Foundry max loss {loss}%)')

    print('\n== knots_method_seeds')
    mined = by[('knots_method_seeds', 'realfork_mined')]
    for m in ('legacy', 'realfork_mined', 'realfork', 'realfork_forkorphans'):
        rs = by[('knots_method_seeds', m)]
        p = '' if m == 'realfork_mined' else f'  non-split vs rf_mined p={fisher(rs, mined):.3f}'
        print(f'  {m:<21} n={len(rs)}  {counts(rs)}{p}')

    rf = by[('knots_method_seeds', 'realfork')]
    early = [r for r in rf if r['early_reorgs']]
    none = [r for r in rf if not r['early_reorgs']]
    ne, nn = (sum(r['outcome'] != 'split' for r in x) for x in (early, none))
    p = fisher_exact([[ne, len(early) - ne], [nn, len(none) - nn]])[1]
    print(f'  realfork early reorg (<{FIRST_DECISION_S}s): converged {ne}/{len(early)}; '
          f'none: converged {nn}/{len(none)}; p={p:.3f}')
    core_side = [r for r in early if any(e[1] == 'v26' for e in r['early_reorgs'])]
    knots_side = [r for r in early if r not in core_side]
    print(f'    Core-side reorg: {counts(core_side)}; Knots-side only: {counts(knots_side)}')

    fo = by[('knots_method_seeds', 'realfork_forkorphans')]
    knots_lost = {r['orphaned_by_fork'][0] for r in fo}
    core_lost = sorted(r['orphaned_by_fork'][1] for r in fo if r['outcome'] == 'Knots')
    print(f'  forkorphans: Knots blocks lost to fork {knots_lost}; '
          f'Core blocks lost to fork in Knots wins {core_lost}')

    print('\n== knots_threshold_eline (E=0.55 from knots_method_seeds, seeds 1001-1006)')
    eline = {'legacy': ('knots_method_seeds', 'legacy'),
             'realfork_forkorphans': ('knots_method_seeds', 'realfork_forkorphans')}
    for m in eline:
        rs = by[('knots_threshold_eline', m)] + [r for r in by[eline[m]] if r['seed'] <= 1006]
        print(f'  {m}')
        for E in sorted({r['E'] for r in rs}):
            at = [r for r in rs if r['E'] == E]
            times = collections.Counter(r['first_forced'][0] // 600 * 600
                                        for r in at if r['first_forced'] and r['outcome'] != 'split')
            tstr = ', '.join(f'{t}s x{n}' for t, n in sorted(times.items()))
            print(f'    E={E:<5} {counts(at):<22} first forced switch: {tstr}')


def print_runs(runs):
    for r in sorted(runs, key=lambda r: (r['sweep'], r['method'], r['E'], r['seed'], r['violation_rate'])):
        extra = ''
        if 'nodes' in r:
            extra = f" {r['chain_relation']} early={r['early_reorgs']} by_fork={r['orphaned_by_fork']}"
        print(f"{r['sweep']:<22} {r['method']:<21} E={r['E']} seed={r['seed']} vr={r['violation_rate']} "
              f"{r['outcome']:<5} hs={r['knots_hashrate_share']} econ={r['knots_economic_pct']} "
              f"forced={r['first_forced']} b600={r['blocks_at_600s']}{extra}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--runs', action='store_true', help='print one line per run')
    ap.add_argument('--json', metavar='PATH', help='write per-run metrics as JSON')
    args = ap.parse_args()

    runs = load_all()
    report(runs)
    if args.runs:
        print()
        print_runs(runs)
    if args.json:
        with open(args.json, 'w') as f:
            json.dump(runs, f, indent=1)


if __name__ == '__main__':
    main()
