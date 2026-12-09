"""Build reports/SIM_VALIDATION_2026.md: the phased 2026 mini-auction (real set list, accelerated rounds, recall) against what happened."""
from __future__ import annotations
import csv, json, sys
from pathlib import Path
from .scenario import Scenario, ROOT
from .bots import Knobs, calibrate_K, DELTA
from .validate import Truth, evaluate

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
sc = Scenario(); tr = Truth(sc)
K0 = calibrate_K(sc.players, sc.teams(), sc.rules, DELTA)
SEEDS = range(N)
common = dict(seg_sigma=True, sigma_scale=0.9, fill_override=25)
configs = [
    ('A anchor only', Knobs(K=K0, use_need=False, use_budget=False, use_heat=False, use_persona=False, soft_reserve=False, **common)),
    ('B + purse per open slot', Knobs(K=K0, use_need=False, use_heat=False, use_persona=False, soft_reserve=False, **common)),
    ('C + role need, heat, personas, fill reserve', Knobs(K=K0, **common)),
    ('D + sale interest (hot / cold from P(sold))', Knobs(K=K0, use_interest=True, **common)),
    ('E + lookahead at later sets (game settings)', Knobs(K=K0, use_interest=True, lookahead=True, **common)),
    ('E, K x0.9', Knobs(K=K0 * 0.9, use_interest=True, lookahead=True, **common)),
    ('E, K x1.1', Knobs(K=K0 * 1.1, use_interest=True, lookahead=True, **common)),
    ('E without the track-record tilt', Knobs(K=K0, use_interest=True, lookahead=True, form=0.0, **common)),
    ('previous version: demand shift 0.35, no tilt', Knobs(K=calibrate_K(sc.players, sc.teams(), sc.rules, 0.35), delta=0.35, use_interest=True, lookahead=True, form=0.0, **common)),
]
res = {n: evaluate(sc, tr, kn, SEEDS, 'catalogue') for n, kn in configs}
f = lambda x, d=1: f'{x:.{d}f}'
rq = res[configs[0][0]]['real_q']; rsd = res[configs[0][0]]['real_sdlog']
L = ['# Simulated 2026 mini-auction versus the real one (phased, real set list)\n']
L.append(f'{N} seeded headless auctions per row. Ten CPU teams start from the verified post-retention purses, squads, vacancies and overseas slots. Real 2026 prices are used only for scoring, after the runs.\n')
L.append('## How the auction is run\n')
L.append('- Main phase: sets in the 2026 opening order BA1, AL1, WK1, FA1, SP1, UBA1, UAL1, UWK1, UFA1, USP1 (the first ten sets of the official list; in the real auction every player of these sets was called). Inside a set the live order is not known, so it is a seeded shuffle. The list number is stored but not used as the live order.')
L.append('- Then three accelerated rounds and one recall round (`config/auction_formats.json`). In each, every team nominates remaining or previously unsold players (caps 12 / 8 / 8 / 6 per team), the union is run in catalogue order, and teams with room take base-price players in the later rounds. The number of rounds and the caps are configuration choices, not published rules.')
L.append('- Catalogue set number, set code, list number, nomination sequence and phase are stored separately for every lot (`Auction.lots`).')
L.append('- Each player is hot (some team will pay at least the base price) or cold (none will), drawn with the sale model\'s P(sold). Prices of hot players come from the price model with noise that depends on the price level. The league scale K comes from a closed-economy rule using purses and slots only.')
L.append('- Each team also reads the five-season track record (`src/sim/form.py`): last season against the earlier ones, with a small tilt that is largest for value-minded teams and smallest for star-minded ones. This is a design choice; the price model showed no bias on players whose form dipped.')
L.append('- Bots look ahead: they discount what they pay when comparable players of the same role are still to come, pay a little more when supply is thin and they have a gap, and a team that rates a much bigger name still to come keeps part of its purse for him.\n')
L.append('## What was tuned\n')
L.append('Nothing in rows A to E was fitted to 2026 prices. The demand shift for likely sellers (`bots.DELTA`) is 0.05, taken from the slope of price on P(sold) in 834 sales from 2013 to 2025 (0.04, s.e. 0.02). My first guess, 0.35, made likely sellers about four times too expensive: the last row shows that version. Two settings come from 2026 behaviour I observed: every team tries to fill its squad to 25 (all 77 real slots were filled), and the accelerated and recall round structure (the real auction called all of sets 1-10 and then selected players from later sets). The noise scale comes from out-of-fold errors before 2026. Rows with K x0.9 and x1.1 show sensitivity.\n')
L.append('## Totals, prices and phases\n')
L.append('| run | total spend (cr) | players sold | lots called | sold in main phase (of 70) | sold in later rounds | top 1 | 10th highest | median (lakh) | sd of log price |')
L.append('|---|---|---|---|---|---|---|---|---|---|')
L.append(f"| **real 2026** | {f(tr.total/100)} | {len(tr.sold)} | {tr.called} | {tr.main_sold} | {len(tr.sold)-tr.main_sold} | {f(rq['top1']/100)} | {f(rq['top10']/100)} | {f(rq['median'],0)} | {f(rsd,2)} |")
for n, r in res.items():
    ps = r['phase_sold']; pl = r['phase_lots']; later = sum(v for k, v in ps.items() if k != 'main')
    L.append(f"| {n} | {f(r['total_cr'])} ± {f(r['total_sd'])} | {f(r['nsold'])} | {f(sum(pl.values()),0)} | {f(ps.get('main',0))} | {f(later)} | {f(r['q']['top1']/100)} | {f(r['q']['top10']/100)} | {f(r['q']['median'],0)} | {f(r['sdlog'],2)} |")
L.append('\n## Who sold, how much, who bought\n')
L.append('| run | AUC of sold-frequency vs real sold | Jaccard of sold set | log-price correlation, sim / model price (same 77 players) | per-team spend error (cr) | buyer matches real |')
L.append('|---|---|---|---|---|---|')
r0 = res[configs[0][0]]
L.append(f"| baseline (model P(sold), model price, spend proportional to purse) | {f(r0['auc_model'],3)} | {f(r0['jaccard_model'],3)} | - / {f(r0['price_corr_anchor'],2)} | {f(r0['team_mae_prop_cr'],2)} | 0.10 (chance) |")
for n, r in res.items():
    L.append(f"| {n} | {f(r['auc_sim'],3)} | {f(r['jaccard'],3)} | {f(r['price_corr_sim'],2)} / {f(r['price_corr_anchor'],2)} | {f(r['team_mae_cr'],2)} | {f(r['buyer_agree'],2)} |")
L.append('\nWith 77 real sales the standard error is about 0.03 for AUC and larger for the correlations, so differences between neighbouring rows are mostly noise. The sold-set overlap and buyer identity are not predicted better than the baselines.\n')
rf = res[configs[4][0]]
L.append('## Per-team spend (cr), game settings (row E)\n')
L.append('| team | purse | real spend | simulated spend |'); L.append('|---|---|---|---|')
for t in sorted(rf['sim_spend']):
    pu = [float(x['purse_cr']) for x in sc.team_rows if x['team'] == t][0]
    L.append(f"| {t} | {f(pu)} | {f(rf['real_spend'][t])} | {f(rf['sim_spend'][t])} |")
(ROOT / 'reports' / 'SIM_VALIDATION_2026.md').write_text('\n'.join(L) + '\n')
json.dump({n: {k: v for k, v in r.items() if k != 'freq'} for n, r in res.items()}, open(ROOT / 'reports' / 'sim_validation_2026.json', 'w'), indent=1, default=float)
with open(ROOT / 'reports' / 'sim_2026_player_frequency.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['player', 'set_code', 'list_no', 'role', 'overseas', 'base_lakh', 'anchor_cr', 'p_sold_model', 'sim_sold_freq', 'actual_status', 'actual_buyer', 'actual_price_lakh'])
    for p in sc.players:
        w.writerow([p.name, p.set_code, p.list_no, p.role, int(p.overseas), p.base, round(p.anchor, 3), round(p.p_sold, 3), round(rf['freq'][p.pid], 3), p.meta['actual_status'], p.meta['actual_buyer'], p.meta['actual_price']])
print('\n'.join(L))
