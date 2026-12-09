"""Build the real-world test scenario: the IPL 2026 mini auction (16 Dec 2025).

Inputs
  canonical/features_stage2.csv           pool, base prices, real outcomes (for validation only)
  models/*.cbm + stage2_results.pkl       Stage 2 models trained on auctions BEFORE 2026 (no peeking)
  config/ipl2026_teams_verified.csv       purses / open slots / overseas slots (iplt20.com retentions page + Wisden)
  scenarios/ipl2026/squads_source.txt     retained + traded-in players per team (Wikipedia personnel-changes page)
Outputs (scenarios/ipl2026/): pool.csv, teams.csv, squads.csv, rules.json
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'src'))
import stage2_models as M
from catboost import CatBoostClassifier, CatBoostRegressor
import legacy_matcher as LM

OUT = os.path.join(ROOT, 'scenarios', 'ipl2026')
ROLE_MAP = {'Batter': 'batter', 'Wicketkeeper': 'batter', 'All-rounder': 'allrounder', 'Bowler': 'bowler'}


def career_roles(names_by_team):
    perf = LM.load_perf(); mt = LM.Matcher(perf)
    bb, wb = {}, {}
    for p in perf:
        if p['season'] <= 2025:
            bb[p['player_id']] = bb.get(p['player_id'], 0) + p['balls_faced']; wb[p['player_id']] = wb.get(p['player_id'], 0) + p['balls_bowled']
    out = {}
    for team, name in names_by_team:
        pid, how = mt.match(name, team, 2025)
        if pid is None or how.startswith('ambiguous'):
            out[(team, name)] = ('unknown', 'no match record'); continue
        b, w = bb.get(pid, 0), wb.get(pid, 0)
        out[(team, name)] = (('allrounder' if b >= 60 and w >= 60 else 'bowler' if w >= 60 else 'batter' if b >= 30 else 'unknown'), 'Cricsheet career balls')
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    F = M.load(); R = pd.read_pickle(os.path.join(ROOT, 'models', 'stage2_results.pkl'))
    pool = F[(F.season == 2026) & F.status.isin(['sold', 'unsold'])].copy().reset_index(drop=True)
    assert pool.base_price_cr.notna().all() and pool.overseas.notna().all()
    pb = R['Pbest']['catboost']; sb = R['Sbest']['catboost']
    pm = CatBoostRegressor(); pm.load_model(os.path.join(ROOT, 'models', 'price_catboost_pre2026.cbm'))
    sm = CatBoostClassifier(); sm.load_model(os.path.join(ROOT, 'models', 'sale_catboost_pre2026.cbm'))
    raw = pm.predict(pool[M.FULL]); pool['anchor_log'] = raw + (pool.log_base.values if pb.target == 'ratio' else 0)
    pool['anchor_cr'] = np.exp(pool.anchor_log); pool['p_sold'] = sm.predict_proba(pool[M.FULL])[:, 1]
    pool['role_use'] = pool.role.map(ROLE_MAP).fillna(pool.role_inferred.map({'batter': 'batter', 'bowler': 'bowler', 'allrounder': 'allrounder'})).fillna('unknown')
    out = pool[['entry_id', 'player', 'canonical_player_id', 'overseas', 'base_price_inr', 'role_use', 'anchor_cr', 'p_sold', 'has_ipl_history', 'career_matches',
                'status', 'franchise_id', 'sold_price_inr', 'under_hammer']].copy()
    out['base_lakh'] = (out.base_price_inr / 1e5).round().astype(int); out['actual_price_lakh'] = (out.sold_price_inr / 1e5).round()
    out = out.rename(columns={'status': 'actual_status', 'franchise_id': 'actual_buyer', 'under_hammer': 'actual_called'}).drop(columns=['base_price_inr', 'sold_price_inr'])
    out['overseas'] = out.overseas.astype(int); out.round(4).to_csv(os.path.join(OUT, 'pool.csv'), index=False)

    # teams (verified numbers)
    teams = pd.read_csv(os.path.join(ROOT, 'config', 'ipl2026_teams_verified.csv'))
    # squads
    rows = []
    for l in open(os.path.join(OUT, 'squads_source.txt'), encoding='utf-8'):
        p = [x.strip() for x in l.split('|')]
        if p[4] in ('retained', 'trade'): rows.append(dict(team=p[0], player=p[1], overseas=int(p[2] == 'O'), price_cr=float(p[3]), how=p[4]))
    sq = pd.DataFrame(rows)
    E = pd.read_csv(os.path.join(ROOT, 'canonical', 'auction_entries.csv'), low_memory=False)
    E['key'] = E.player.str.lower().str.replace(r'[^a-z ]', '', regex=True).str.split().str.join(' ')
    listed = E.dropna(subset=['role']).sort_values('season').groupby('key').role.last().map(ROLE_MAP)
    sq['key'] = sq.player.str.lower().str.replace(r'[^a-z ]', '', regex=True).str.split().str.join(' ')
    cr = career_roles(list(zip(sq.team, sq.player)))
    roles, srcs = [], []
    for r in sq.itertuples():
        if r.key in listed.index and pd.notna(listed[r.key]): roles.append(listed[r.key]); srcs.append('listed in an earlier auction')
        else: ro, so = cr[(r.team, r.player)]; roles.append(ro); srcs.append(so)
    sq['role'] = roles; sq['role_source'] = srcs
    sq.drop(columns='key').to_csv(os.path.join(OUT, 'squads.csv'), index=False)
    t = teams.copy()
    t['squad_listed'] = t.team.map(sq.groupby('team').size()); t['squad_implied_by_vacancies'] = 25 - t.vacancies
    t['overseas_listed'] = t.team.map(sq.groupby('team').overseas.sum()); t['overseas_implied'] = 8 - t.overseas_slots
    t.to_csv(os.path.join(OUT, 'teams.csv'), index=False)
    rules = dict(min_squad=18, max_squad=25, max_overseas=8, rtm=False, recall_rounds=1,
                 increments_lakh=[[0, 5], [100, 10], [200, 20]],      # price >= first value -> step second value; inferred from 2023-2026 sold prices
                 notes='min/max squad, overseas cap and no-RTM: Wisden and iplt20.com 2026 pages. Increment ladder: inferred from sold prices (every 2026 price is consistent with it); not an official rule text.')
    json.dump(rules, open(os.path.join(OUT, 'rules.json'), 'w'), indent=1)
    print(t.to_string(index=False)); print(sq.role.value_counts().to_dict(), sq.role_source.value_counts().to_dict())
    print(pool.shape, 'pool;', out.p_sold.describe().round(3).to_dict())


if __name__ == '__main__':
    main()
