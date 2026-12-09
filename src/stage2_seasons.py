"""Stage 2c: five-season track record per auction entry (leak-safe: only matches strictly before the auction date).

For each entry it adds, per year-bucket k = 1..5 back from the auction (bucket 1 = the 365 days before the auction, which is the last IPL
season), the IPL matches, runs, balls, sixes, dismissals, bowling balls, runs conceded and wickets. It adds two domestic T20 buckets
(Syed Mushtaq Ali Trophy) and the derived measures the model and the CPU teams use:
  rw_*    recency-weighted rates (weights 0.50 0.25 0.12 0.08 0.05) with the same small-sample shrinkage as before
  trend   last-season strike rate against the four seasons before it
  seasons played in the last five, consistency (spread of season impact)
Writes canonical/features_stage2b.csv (the old table plus these columns) and canonical/player_seasons_2026.json (the per-season record shown in the UI).
Usage: python src/stage2_seasons.py --zip <IPL_auction_data_csv.zip>
"""
import argparse, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from common import read_zip_csv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ['matches', 'bat_runs', 'bat_balls', 'sixes', 'bat_outs', 'bowl_balls', 'bowl_runs', 'wickets']
W = np.array([0.50, 0.25, 0.12, 0.08, 0.05])
PRIOR_BALLS, PRIOR_SR, PRIOR_ECON = 60, 125.0, 8.5


def buckets(entries, stats, comp, nb):
    s = stats[stats.comp == comp].copy(); s['d'] = pd.to_datetime(s.date)
    by = {k: g.sort_values('d') for k, g in s.groupby('person_id')}
    out = np.zeros((len(entries), nb, len(COLS))); ad = pd.to_datetime(entries.auction_date).values
    for i, (pid, a) in enumerate(zip(entries.person_id.values, ad)):
        g = by.get(pid) if isinstance(pid, str) else None
        if g is None: continue
        dv = g.d.values; cs = np.vstack([np.zeros(len(COLS)), g[COLS].fillna(0).values.cumsum(axis=0)])
        edges = [np.searchsorted(dv, a - np.timedelta64(365 * k, 'D'), side='left') for k in range(nb + 1)]   # edges[0] = 365*0 -> handled below
        hi0 = np.searchsorted(dv, a, side='left')
        pts = [hi0] + [np.searchsorted(dv, a - np.timedelta64(365 * k, 'D'), side='left') for k in range(1, nb + 1)]
        for k in range(nb): out[i, k] = cs[pts[k]] - cs[pts[k + 1]]
    return out


def derive(F, ipl, smat):
    ci = {c: j for j, c in enumerate(COLS)}
    for k in range(5):
        for c in COLS: F[f'ipl{k + 1}_{c}'] = ipl[:, k, ci[c]]
    for k in range(2):
        for c in COLS: F[f'smat{k + 1}_{c}'] = smat[:, k, ci[c]]
    runs, balls, outs = ipl[:, :, ci['bat_runs']], ipl[:, :, ci['bat_balls']], ipl[:, :, ci['bat_outs']]
    six, bb, br, wk, mt = ipl[:, :, ci['sixes']], ipl[:, :, ci['bowl_balls']], ipl[:, :, ci['bowl_runs']], ipl[:, :, ci['wickets']], ipl[:, :, ci['matches']]
    sr_k = (runs + PRIOR_BALLS * PRIOR_SR / 100) / (balls + PRIOR_BALLS) * 100
    econ_k = (br + PRIOR_BALLS * PRIOR_ECON / 6) / (bb + PRIOR_BALLS) * 6
    imp_k = (runs - 1.25 * balls) / 100 + (bb * 8.5 / 6 - br) / 100 + wk * 0.2
    F['rw_bat_sr'] = ((runs * W).sum(1) + PRIOR_BALLS * PRIOR_SR / 100) / ((balls * W).sum(1) + PRIOR_BALLS) * 100
    F['rw_bowl_econ'] = ((br * W).sum(1) + PRIOR_BALLS * PRIOR_ECON / 6) / ((bb * W).sum(1) + PRIOR_BALLS) * 6
    F['rw_balls'] = (balls * W).sum(1); F['rw_bowl_balls'] = (bb * W).sum(1)
    F['rw_sixes_per_ball'] = (six * W).sum(1) / ((balls * W).sum(1) + 30)
    F['rw_wkts_per_over'] = (wk * W).sum(1) / ((bb * W).sum(1) / 6 + 5)
    F['rw_impact'] = (imp_k * W).sum(1)
    F['rw_matches'] = (mt * W).sum(1)
    F['seasons_played5'] = (mt > 0).sum(1); F['matches5'] = mt.sum(1)
    played = np.where(mt > 0, imp_k, np.nan)
    with np.errstate(all='ignore'):
        F['impact_sd5'] = np.nan_to_num(np.nanstd(played, axis=1), nan=0.0)
        F['impact_best5'] = np.nan_to_num(np.nanmax(played, axis=1), nan=0.0)
        F['impact_best_gap'] = F.impact_best5 - F.rw_impact.clip(lower=0)
    old_r, old_b = runs[:, 1:].sum(1), balls[:, 1:].sum(1)
    F['trend_sr'] = sr_k[:, 0] - (old_r + PRIOR_BALLS * PRIOR_SR / 100) / (old_b + PRIOR_BALLS) * 100
    F['last_season_balls'] = balls[:, 0]; F['last_season_matches'] = mt[:, 0]
    F['stale_form'] = ((mt[:, 0] == 0) & (mt[:, 1:].sum(1) > 0)).astype(int)
    sr, br2, bb2 = ipl[:, :2, ci['bat_runs']].sum(1), ipl[:, :2, ci['bat_balls']].sum(1), ipl[:, :2, ci['bowl_balls']].sum(1)
    sm = lambda c: smat[:, :, ci[c]].sum(1)
    F['smat_matches'] = sm('matches')
    F['smat_bat_sr'] = (sm('bat_runs') + 40 * 1.30) / (sm('bat_balls') + 40) * 100
    F['smat_bowl_econ'] = (sm('bowl_runs') + 40 * 8.0 / 6) / (sm('bowl_balls') + 40) * 6
    F['smat_wkts'] = sm('wickets'); F['smat_runs'] = sm('bat_runs')
    return F


NEW = ['rw_bat_sr', 'rw_bowl_econ', 'rw_balls', 'rw_bowl_balls', 'rw_sixes_per_ball', 'rw_wkts_per_over', 'rw_impact', 'rw_matches', 'seasons_played5', 'matches5',
       'impact_sd5', 'impact_best5', 'impact_best_gap', 'trend_sr', 'last_season_balls', 'last_season_matches', 'stale_form',
       'smat_matches', 'smat_bat_sr', 'smat_bowl_econ', 'smat_wkts', 'smat_runs']

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--zip', required=True); a = ap.parse_args()
    F = pd.read_csv(os.path.join(ROOT, 'canonical', 'features_stage2.csv'), low_memory=False)
    E = pd.read_csv(os.path.join(ROOT, 'canonical', 'auction_entries.csv'), low_memory=False)
    assert (F.entry_id.values == E.entry_id.values).all() or set(F.entry_id) == set(E.entry_id)
    E = E.set_index('entry_id').loc[F.entry_id].reset_index()
    stats = read_zip_csv(a.zip, 'data/player_match_stats.csv')
    ipl, smat = buckets(E, stats, 'IPL', 5), buckets(E, stats, 'SMAT', 2)
    F = derive(F, ipl, smat)
    F.to_csv(os.path.join(ROOT, 'canonical', 'features_stage2b.csv'), index=False)
    print(F.shape, 'new cols', len(NEW)); print(F[NEW].describe().T[['mean', 'min', 'max']].round(2))
