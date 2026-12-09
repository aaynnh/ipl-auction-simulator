import sys, csv, collections, math, re
sys.path.insert(0, '/tmp/claude-0/-home-claude/91cde498-d7c9-54d6-a51e-4a69f25c70bc/scratchpad')
from common import *
import pandas as pd, numpy as np

SCR = '/tmp/claude-0/-home-claude/91cde498-d7c9-54d6-a51e-4a69f25c70bc/scratchpad'
perf = load_perf()
M = Matcher(perf)
allrows = load_cycles()

# ---------- labelled rows ----------
lab = []
for r in allrows:
    if r['status'] in ('REL', 'RET'):
        r = dict(r); r['label'] = int(r['status'] == 'REL'); lab.append(r)
# 2026: SQ rows labelled by absence from K26 list
sq26 = [r for r in allrows if r['status'] == 'SQ' and r['cycle'] == 2026]
k26 = [r for r in allrows if r['status'] == 'K26']
k26_ids, k26_names = set(), set()
for r in k26:
    pid, how = M.match(r['name'], r['team'], 2025)
    if pid and how in ('ok', 'weak'):
        k26_ids.add(pid)
    k26_names.add(' '.join(norm_tokens(r['name'])))
unmatched_k26 = 0
sq_ids = set()
for r in sq26:
    r = dict(r)
    pid, how = M.match(r['name'], r['team'], 2025)
    in_k = (' '.join(norm_tokens(r['name'])) in k26_names) or (pid is not None and how in ('ok', 'weak') and pid in k26_ids)
    r['label'] = int(not in_k)
    lab.append(r)

# ---------- team win rates ----------
wins = collections.Counter(); played = collections.Counter()
for m in csv.DictReader(open(f'{BASE}/matches.csv', encoding='utf-8')):
    s = int(m['season'])
    for t in (m['team1'], m['team2']):
        played[(s, FRANCHISE[t])] += 1
    if m['winner']:
        wins[(int(m['season']), FRANCHISE[m['winner']])] += 1
def win_rate(s, t):
    n = played.get((s, t), 0)
    return wins.get((s, t), 0) / n if n else 0.5

# ---------- perf indexes ----------
by_pid_season = collections.defaultdict(list)
for p in perf:
    by_pid_season[(p['player_id'], p['season'])].append(p)
first_season = {}
for p in perf:
    first_season[p['player_id']] = min(first_season.get(p['player_id'], 9999), p['season'])
seasons_team = collections.defaultdict(set)
for p in perf:
    seasons_team[(p['player_id'], p['team_code'])].add(p['season'])

league = {}
for s in sorted({p['season'] for p in perf}):
    rs = [p for p in perf if p['season'] == s]
    runs = sum(p['runs'] for p in rs); balls = sum(p['balls_faced'] for p in rs)
    rc = sum(p['runs_conceded'] for p in rs); bb = sum(p['balls_bowled'] for p in rs)
    league[s] = dict(bat_rpb=runs / balls, bowl_rpb=rc / bb)

K_BAT, K_BOWL = 60, 60

def perf_feats(pid, S, team):
    f = dict(m_share=0., m_share_prev=0., bat_load=0., bat_sr_diff=0., bowl_load=0., econ_diff=0.,
             wkts_pm=0., is_bowler=0, is_batter=0, tenure_team=0, years_exp=0, unknown_player=1,
             death_bowl_share=0.)
    if pid is None:
        return f
    f['unknown_player'] = 0
    cur = by_pid_season.get((pid, S), [])
    tm = [p for p in cur if p['team_code'] == team]
    tot_m = sum(p['matches'] for p in cur)
    team_m = sum(p['matches'] for p in tm)
    tmatches = max([p['team_matches'] for p in tm] or [14])
    f['m_share'] = min(1.0, team_m / tmatches) if tm else min(1.0, tot_m / 14.0)
    prev = by_pid_season.get((pid, S - 1), [])
    f['m_share_prev'] = min(1.2, sum(p['matches'] for p in prev) / 14.0)
    runs = sum(p['runs'] for p in cur); balls = sum(p['balls_faced'] for p in cur)
    rc = sum(p['runs_conceded'] for p in cur); bb = sum(p['balls_bowled'] for p in cur)
    wk = sum(p['wickets'] for p in cur); db = sum(p['death_balls'] for p in cur)
    L = league[S]
    mm = max(tot_m, 1)
    f['bat_load'] = balls / mm / 10.0
    f['bat_sr_diff'] = (((runs + K_BAT * L['bat_rpb']) / (balls + K_BAT)) - L['bat_rpb']) * 100 / 10.0
    f['bowl_load'] = bb / 6.0 / mm
    f['econ_diff'] = (((rc + K_BOWL * L['bowl_rpb']) / (bb + K_BOWL)) - L['bowl_rpb']) * 6
    f['wkts_pm'] = wk / mm
    f['death_bowl_share'] = (db / bb) if bb else 0.0
    f['is_bowler'] = int(bb >= 36); f['is_batter'] = int(balls >= 60)
    f['tenure_team'] = len([s for s in seasons_team.get((pid, team), set()) if s <= S])
    f['years_exp'] = S - first_season[pid] + 1 if first_season[pid] <= S else 0
    return f

def build(rows, season_of):
    out = []
    for r in rows:
        S = season_of(r)
        pid, how = M.match(r['name'], r['team'], S)
        if how.startswith('ambiguous') or how == 'none':
            pid = None
        d = dict(cycle=r['cycle'], team=r['team'], name=r['name'], pid=pid, how=how.split(':')[0],
                 overseas=int(r['overseas']), salary=r['salary'], label=r.get('label'))
        d.update(perf_feats(pid, S, r['team']))
        d['team_win'] = win_rate(S, r['team'])
        out.append(d)
    df = pd.DataFrame(out)
    # salary context within cycle
    df['salary_missing'] = df['salary'].isna().astype(int)
    df['salary'] = df.groupby('cycle')['salary'].transform(lambda x: x.fillna(x.median()))
    df['log_sal'] = np.log(df['salary'].clip(lower=0.1))
    df['sal_pct'] = df.groupby('cycle')['salary'].rank(pct=True)
    tot = df.groupby(['cycle', 'team'])['salary'].transform('sum')
    df['sal_share'] = df['salary'] / tot * 25          # relative to an equal share among 25
    df['n_squad'] = df.groupby(['cycle', 'team'])['name'].transform('count')
    df['n_overseas_team'] = df.groupby(['cycle', 'team'])['overseas'].transform('sum')
    df['overpaid'] = df['sal_pct'] * (1 - df['m_share'])
    df['no_play'] = (df['m_share'] == 0).astype(int)
    return df

if __name__ == '__main__':
    train = build(lab, lambda r: r['cycle'] - 1)
    train.to_csv(f'{SCR}/train_features.csv', index=False)
    print(train.groupby('cycle')['label'].agg(['count', 'sum', 'mean']))
    print(train['how'].value_counts())

    pred_rows = []
    for l in open(f'{SCR}/pred_2027.txt', encoding='utf-8'):
        p = l.strip().split('|')
        pred_rows.append(dict(cycle=2027, team=p[0], name=p[1], overseas=int(p[2] == 'O'), salary=float(p[3]),
                              status='PRED', src=p[4]))
    pred = build(pred_rows, lambda r: 2026)
    pred['src'] = [r['src'] for r in pred_rows]
    pred.to_csv(f'{SCR}/pred_features.csv', index=False)
    print(len(pred), pred['how'].value_counts().to_dict())
