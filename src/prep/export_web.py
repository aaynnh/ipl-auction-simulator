"""Write web/data.json: scenario, pool with display stats, and the numeric constants the browser engine needs."""
import csv, json, math
from pathlib import Path
import pandas as pd
from src.sim.scenario import Scenario, ROOT
from src.sim.bots import calibrate_K, SIGMA_PTS, PERSONAS, ROLE_TARGET, DELTA

sc = Scenario()
f = pd.read_csv(ROOT / 'canonical' / 'features_stage2b.csv'); f = f[f.season == 2026].set_index('entry_id')
K0 = calibrate_K(sc.players, sc.teams(), sc.rules, DELTA)


def num(x, nd=1):
    return None if pd.isna(x) else round(float(x), nd)


def seasons_of(r, first_year=2025):
    """Five IPL seasons before the 16 Dec 2025 auction: bucket 1 = IPL 2025, ... bucket 5 = IPL 2021. Each [year, matches, runs, balls, sixes, bowl balls, runs conceded, wickets, dismissals]."""
    out = []
    for k in range(1, 6):
        g = lambda c: int(r[f'ipl{k}_{c}'])
        out.append([first_year - k + 1, g('matches'), g('bat_runs'), g('bat_balls'), g('sixes'), g('bowl_balls'), g('bowl_runs'), g('wickets'), g('bat_outs')])
    return out


pool = []
for p in sc.players:
    r = f.loc[p.pid]
    listed = r['role'] if isinstance(r['role'], str) else None
    c = sc.catalogue.get(p.pid, {})
    pool.append(dict(
        id=p.pid, name=p.name, base=p.base, os=int(p.overseas), role=p.role, listed=listed, nat=r['nationality'], capped=r['capped'] == 'Yes',
        setNo=p.set_no, setCode=p.set_code, listNo=p.list_no, cat=p.category, spec=c.get('specialism') or None, bat=c.get('bat') or None, bowl=c.get('bowl_style') or None,
        anchor=round(p.anchor, 4), ps=round(p.p_sold, 4), fi=round(p.form, 4),
        seasons=seasons_of(r), smat=[int(r['smat_matches']), int(r['smat_runs']), num(r['smat_bat_sr']), int(r['smat_wkts']), num(r['smat_bowl_econ'], 2)],
        form=dict(rwSr=num(r['rw_bat_sr']), rwEcon=num(r['rw_bowl_econ'], 2), trend=num(r['trend_sr']), played=int(r['seasons_played5']), sd=num(r['impact_sd5'], 2), rwImpact=num(r['rw_impact'], 2), best=num(r['impact_best5'], 2)),
        st=dict(m=int(r['career_matches']), runs=int(r['career_bat_runs']), balls=int(r['career_bat_balls']), sr=num(r['career_bat_sr']), six=int(r['career_sixes']),
                wk=int(r['career_wickets']), bb=int(r['career_bowl_balls']), econ=num(r['career_bowl_econ'], 2), ct=int(r['career_catches']),
                m3=int(r['y3_matches']), runs3=int(r['y3_bat_runs']), wk3=int(r['y3_wickets'])),
        real=dict(status=p.meta['actual_status'], buyer=p.meta['actual_buyer'] or None, price=p.meta['actual_price'])))
# wicketkeeper flag and price (crore) for squad members, used only by the estimated-XI card in the UI
WK = {r['player'] for r in csv.DictReader(open(ROOT / 'config' / 'keepers.csv'))}   # squad keepers: hand-labelled, the retained players' role labels do not say
teams = []
for t, tm in zip(sc.team_rows, sc.teams()):
    _pr = {s['player']: float(s['price_cr']) for s in sc.squad_rows if s['team'] == t['team']}
    for _m in tm.squad: _m['pr'] = _pr.get(_m['name'], 0.3); _m['wk'] = _m['name'] in WK
    teams.append(dict(id=t['team'], purse=tm.purse, vac=int(t['vacancies']), osl=int(t['overseas_slots']), squad=tm.squad,
                      prices=[dict(player=s['player'], price=float(s['price_cr']), how=s['how']) for s in sc.squad_rows if s['team'] == t['team']]))
data = dict(rules=dict(minSquad=sc.rules.min_squad, maxSquad=sc.rules.max_squad, maxOverseas=sc.rules.max_overseas, inc=[list(x) for x in sc.rules.increments]),
            teams=teams, pool=pool, K0=K0, delta=DELTA, sigmaPts=SIGMA_PTS, personas=PERSONAS, roleTarget=ROLE_TARGET,
            game=dict(form=1.0, Kmult=1.0, sigmaScale=0.9, fill=25, gamma=0.5, eta=0.5, heatN=10, cFrac=0.67, pFrac=0.39, useInterest=True, hotSlack=0.2, coldGap=0.9,
                      lookahead=True, lookPhi=0.22, lookPsi=0.10),
            format=dict(preset=sc.preset_codes(), then=sc.fmt['main_phase'].get('then'), within=sc.fmt['main_phase'].get('within_set', 'shuffle'), rounds=sc.fmt['rounds'], season=sc.season, kind=sc.fmt['type']),
            presets=sc.formats['presets'])
out = ROOT / 'web' / 'data.json'
out.write_text(json.dumps(data, separators=(',', ':')))
print(out.stat().st_size, 'bytes', len(pool), 'players', 'K0', K0)
