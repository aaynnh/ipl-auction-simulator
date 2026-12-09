"""Team tastes from past auctions only (seasons 2022-2025; the 2026 auction is excluded so it can be used as a test).

For each current franchise: how its purchases differ from the league's in role mix, overseas share and star-chasing,
shrunk toward zero when the franchise has few purchases. Output: config/team_tastes.csv
"""
import csv, math, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SEASONS = {'2022', '2023', '2024', '2025'}
ROLE = {'batter': 'batter', 'batsman': 'batter', 'wicketkeeper': 'batter', 'wicket-keeper': 'batter', 'allrounder': 'allrounder',
        'all-rounder': 'allrounder', 'bowler': 'bowler'}
rows = [r for r in csv.DictReader(open(ROOT / 'canonical' / 'auction_entries.csv')) if r['season'] in SEASONS and r['status'] == 'sold' and r['sold_price_inr']]
for r in rows:
    r['r'] = ROLE.get(r['role'].strip().lower().replace(' ', ''), ROLE.get(r['role'].strip().lower(), 'unknown'))
    r['price'] = float(r['sold_price_inr']) / 1e7
    r['os'] = r['overseas'] in ('1', '1.0')
# star = in the top 10% of prices of its own auction
by = collections.defaultdict(list)
for r in rows: by[r['season']].append(r['price'])
cut = {s: sorted(v)[int(0.9 * len(v))] for s, v in by.items()}
for r in rows: r['star'] = r['price'] >= cut[r['season']]
league = dict(n=len(rows), batter=sum(r['r'] == 'batter' for r in rows), allrounder=sum(r['r'] == 'allrounder' for r in rows), bowler=sum(r['r'] == 'bowler' for r in rows),
              os=sum(r['os'] for r in rows), star=sum(r['star'] for r in rows))
K = 30.0
out = []
for t in ['CSK', 'DC', 'GT', 'KKR', 'LSG', 'MI', 'PBKS', 'RCB', 'RR', 'SRH']:
    rs = [r for r in rows if r['franchise_id'] == t]; n = len(rs)
    d = dict(team=t, n=n)
    for k, f in [('batter', lambda r: r['r'] == 'batter'), ('allrounder', lambda r: r['r'] == 'allrounder'), ('bowler', lambda r: r['r'] == 'bowler'), ('os', lambda r: r['os']), ('star', lambda r: r['star'])]:
        p_t = (sum(f(r) for r in rs) + 0.5) / (n + 1); p_l = (league[k] + 0.5) / (league['n'] + 1)
        d['tilt_' + k] = round(math.log(p_t / p_l) * n / (n + K), 4)
    out.append(d)
with open(ROOT / 'config' / 'team_tastes.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
for d in out: print(d)
print('league', league)
