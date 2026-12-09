"""Stage 2a: leak-safe feature table, one row per auction entry.

Every feature uses only information dated before the entry's auction date:
  - IPL match record from Cricsheet (career, last 365 days, last 1095 days) for the canonical player id
  - the player's own earlier auction history
  - pool-level context (who else was on the list that year)
Not used, on purpose (see reports/AUDIT.md): bought_by_last_franchise, listed role, any field whose
*missingness* tells you the outcome (base price for 2019/2021/2015 unsold, nationality, role).
"""
import argparse, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from common import read_zip_csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUMCOLS = ['matches', 'bat_runs', 'bat_balls', 'fours', 'sixes', 'bat_outs', 'bowl_balls', 'bowl_runs', 'dots', 'wickets', 'catches']
WINDOWS = {'career': None, 'y1': 365, 'y3': 1095}


def ipl_windows(entries, stats):
    ipl = stats[stats.comp == 'IPL'].copy()
    ipl['d'] = pd.to_datetime(ipl.date)
    pid2 = dict(zip(entries.person_id.dropna(), 'P_' + entries.person_id.dropna()))
    out = np.full((len(entries), len(WINDOWS) * len(SUMCOLS)), 0.0)
    last_day = np.full(len(entries), np.nan); first_day = np.full(len(entries), np.nan)
    ad = pd.to_datetime(entries.auction_date).values
    by = {k: g.sort_values('d') for k, g in ipl.groupby('person_id')}
    for idx, (pid, a) in enumerate(zip(entries.person_id.values, ad)):
        g = by.get(pid) if isinstance(pid, str) else None
        if g is None: continue
        dv = g.d.values
        hi = np.searchsorted(dv, a, side='left')             # matches strictly before the auction
        if hi == 0: continue
        cs = np.vstack([np.zeros(len(SUMCOLS)), g[SUMCOLS].fillna(0).values.cumsum(axis=0)])
        for w, (name, days) in enumerate(WINDOWS.items()):
            lo = 0 if days is None else np.searchsorted(dv, a - np.timedelta64(days, 'D'), side='left')
            out[idx, w * len(SUMCOLS):(w + 1) * len(SUMCOLS)] = cs[hi] - cs[lo]
        last_day[idx] = (a - dv[hi - 1]) / np.timedelta64(1, 'D'); first_day[idx] = (a - dv[0]) / np.timedelta64(1, 'D')
    cols = [f'{w}_{c}' for w in WINDOWS for c in SUMCOLS]
    df = pd.DataFrame(out, columns=cols, index=entries.index)
    df['days_since_last_ipl'] = last_day; df['years_since_ipl_debut'] = first_day / 365.25
    return df


def derived(df):
    for w in WINDOWS:
        bb, br, bo = df[f'{w}_bat_balls'], df[f'{w}_bat_runs'], df[f'{w}_bat_outs']
        wb, wr, wk = df[f'{w}_bowl_balls'], df[f'{w}_bowl_runs'], df[f'{w}_wickets']
        # shrink small samples toward a typical T20 value (SR 125, economy 8.5, 60 balls of prior weight)
        df[f'{w}_bat_sr'] = (br + 60 * 1.25) / (bb + 60) * 100
        df[f'{w}_bowl_econ'] = (wr + 60 * 8.5 / 6) / (wb + 60) * 6
        df[f'{w}_sixes_per_ball'] = df[f'{w}_sixes'] / (bb + 30)
        df[f'{w}_wkts_per_over'] = wk / (wb / 6 + 5)
        df[f'{w}_dot_rate'] = df[f'{w}_dots'] / (wb + 30)
        df[f'{w}_impact'] = (br - 1.25 * bb) / 100 + (wb * 8.5 / 6 - wr) / 100 + wk * 0.2   # crude runs-above-par + wickets
    return df


def build(zip_path, entries_path):
    E = pd.read_csv(entries_path, low_memory=False)
    stats = read_zip_csv(zip_path, 'data/player_match_stats.csv')
    E['auction_dt'] = pd.to_datetime(E.auction_date)
    F = pd.concat([E, ipl_windows(E, stats)], axis=1)
    F = derived(F)
    F['has_ipl_history'] = (F.career_matches > 0).astype(int)
    bb, wb = F.career_bat_balls, F.career_bowl_balls
    F['role_inferred'] = np.select([F.career_matches == 0, (bb >= 60) & (wb >= 36), (wb >= 36), (bb >= 36)], ['no_history', 'allrounder', 'bowler', 'batter'], 'limited')
    F['year'] = F.season; F['is_mega'] = (F.auction_type == 'mega').astype(int)
    F['base_price_cr'] = F.base_price_inr / 1e7; F['log_base'] = np.log(F.base_price_cr)
    F['sold'] = (F.status == 'sold').astype(float).where(F.status.isin(['sold', 'unsold']))
    F['sold_price_cr'] = F.sold_price_inr / 1e7; F['log_price'] = np.log(F.sold_price_cr)

    # own earlier auction history (strictly earlier auctions)
    F = F.sort_values(['canonical_player_id', 'auction_dt', 'entry_id']).reset_index(drop=True)
    g = F.groupby('canonical_player_id')
    F['n_prev_auctions'] = g.cumcount()
    F['prev_sold_flag'] = g.sold.shift(1)
    F['prev_price_cr'] = g.sold_price_cr.shift(1)
    F['prev_log_price'] = np.log(F.prev_price_cr)
    F['ever_sold_before'] = g.sold.transform(lambda s: s.shift(1).fillna(0).cummax())
    # pool context: only listed entries (sold + unsold + retained) of the same auction
    F['pool_n'] = F.groupby('season').entry_id.transform('size')
    F['pool_overseas_share'] = F.groupby('season').overseas.transform('mean')
    F['pool_n_same_role'] = F.groupby(['season', 'role_inferred']).entry_id.transform('size')
    F['pool_pct_career'] = F.groupby('season').career_matches.rank(pct=True)
    F['pool_pct_impact'] = F.groupby('season').y3_impact.rank(pct=True)
    F['pool_pct_impact_role'] = F.groupby(['season', 'role_inferred']).y3_impact.rank(pct=True)
    F['pool_n_proven'] = F.groupby('season').career_matches.transform(lambda s: (s >= 30).sum())
    return F.sort_values('entry_id').reset_index(drop=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--zip', required=True)
    a = ap.parse_args()
    F = build(a.zip, os.path.join(ROOT, 'canonical', 'auction_entries.csv'))
    F.to_csv(os.path.join(ROOT, 'canonical', 'features_stage2.csv'), index=False)
    print(F.shape); print(F.role_inferred.value_counts().to_dict())
