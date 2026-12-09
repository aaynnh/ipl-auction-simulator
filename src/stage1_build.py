"""Stage 1b: build canonical, validated tables from the supplied zip.

Outputs (canonical/): franchises.csv, franchise_names.csv, players.csv, player_aliases.csv,
                       auction_events.csv, auction_entries.csv, column_roles.csv
         (reports/):  proposed_links.csv
Money is stored as integer rupees. No value is invented: anything the supplied files do not contain is left blank.
"""
import argparse, hashlib, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from common import load_all, first_names_conflict, norm_name
from stage1_audit import OUTCOME_COLS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREDICTOR_PERF_PREFIX = ('ipl_', 'smat_', 'last_ipl_franchise', 'matched_to_cricsheet')


def build(zip_path):
    d = load_all(zip_path)
    a, f, st = d['auctions'].copy(), d['features'].copy(), d['stats']
    ov = pd.read_csv(os.path.join(ROOT, 'config', 'id_overrides.csv'), dtype=str).fillna('')
    add = pd.read_csv(os.path.join(ROOT, 'config', 'id_additions.csv'), dtype=str).fillna('')
    fr = pd.read_csv(os.path.join(ROOT, 'config', 'franchises.csv'))

    # ---------- player identity ----------
    a['person_id'] = f.person_id.values
    a['match_confidence'] = f.match_confidence.values
    a['link_status'] = np.where(a.person_id.notna(), 'source link', 'unlinked')
    rej = {(r.person_id, r.auction_name) for r in ov.itertuples() if r.decision == 'reject'}
    keep = {(r.person_id, r.auction_name) for r in ov.itertuples() if r.decision == 'keep'}
    m = [(p, n) in rej for p, n in zip(a.person_id, a.player)]
    a.loc[m, 'link_status'] = 'rejected (wrong merge)'; a.loc[m, 'person_id'] = np.nan
    # any collision the detector finds that has no decision yet is rejected too, and listed for review
    dd = a.dropna(subset=['person_id'])
    unresolved = []
    for pid, g in dd.groupby('person_id'):
        names = sorted(g.player.unique())
        if any(first_names_conflict(x, y) for i, x in enumerate(names) for y in names[i + 1:]):
            if not all((pid, n) in keep for n in names):
                unresolved.append(pid)
    m = a.person_id.isin(unresolved)
    a.loc[m, 'link_status'] = 'rejected (unresolved collision)'; a.loc[m, 'person_id'] = np.nan

    sn = st.groupby('player').person_id.agg(lambda s: s.dropna().unique().tolist())
    for r in add.itertuples():
        ids = sn.get(r.cricsheet_name, [])
        if len(ids) != 1:
            raise SystemExit(f'id_additions: {r.cricsheet_name!r} not found uniquely in match data ({ids})')
        m = (a.player == r.auction_name) & a.person_id.isna()
        a.loc[m, 'person_id'] = ids[0]; a.loc[m, 'link_status'] = 'manual addition'
    a['canonical_player_id'] = [('P_' + p) if isinstance(p, str) else 'U_' + hashlib.md5(k.encode()).hexdigest()[:8]
                                for p, k in zip(a.person_id, a.player_key)]

    # ---------- money as integer rupees ----------
    for c in ('base_price_lakh', 'sold_price_lakh'):
        a[c.replace('_lakh', '_inr')] = (a[c] * 1e5).round().astype('Int64')
    a['base_price_usd'] = a.base_price_usd.round().astype('Int64'); a['sold_price_usd'] = a.sold_price_usd.round().astype('Int64')

    entries = a[['season', 'auction_date', 'auction_type', 'canonical_player_id', 'person_id', 'link_status', 'player', 'nationality', 'overseas',
                 'capped', 'role', 'role_source', 'status', 'under_hammer', 'franchise_id', 'team_name_at_auction', 'base_price_inr',
                 'sold_price_inr', 'currency_original', 'fx_inr_per_usd', 'base_price_usd', 'sold_price_usd', 'base_source', 'source',
                 'data_flag']].copy()
    entries.insert(0, 'entry_id', [f'{s}-{i:04d}' for s, i in zip(entries.season, entries.groupby('season').cumcount() + 1)])
    entries.to_csv(os.path.join(ROOT, 'canonical', 'auction_entries.csv'), index=False)

    # ---------- players ----------
    pl = (entries.groupby('canonical_player_id').agg(display_name=('player', lambda s: s.value_counts().index[0]),
          person_id=('person_id', 'first'), nationality=('nationality', 'first'), n_auction_entries=('player', 'size'),
          first_auction=('season', 'min'), last_auction=('season', 'max')).reset_index())
    pl.to_csv(os.path.join(ROOT, 'canonical', 'players.csv'), index=False)
    al = entries.groupby(['canonical_player_id', 'player']).season.agg(['min', 'max', 'size']).reset_index()
    al.columns = ['canonical_player_id', 'alias', 'first_season', 'last_season', 'n_entries']
    al.to_csv(os.path.join(ROOT, 'canonical', 'player_aliases.csv'), index=False)

    # ---------- franchises ----------
    unknown = set(a.franchise_id.dropna()) - set(fr.franchise_id)
    assert not unknown, f'franchise ids missing from config/franchises.csv: {unknown}'
    fr.to_csv(os.path.join(ROOT, 'canonical', 'franchises.csv'), index=False)
    fn = a.dropna(subset=['franchise_id']).groupby(['franchise_id', 'team_name_at_auction']).season.agg(['min', 'max']).reset_index()
    fn.columns = ['franchise_id', 'name_in_source', 'first_season_seen', 'last_season_seen']
    fn.to_csv(os.path.join(ROOT, 'canonical', 'franchise_names.csv'), index=False)

    # ---------- events ----------
    ev = entries.groupby('season').agg(auction_date=('auction_date', 'first'), auction_type=('auction_type', 'first'),
                                       currency=('currency_original', 'first'), n_sold=('status', lambda s: (s == 'sold').sum()),
                                       n_retained=('status', lambda s: (s == 'retained').sum()), n_unsold=('status', lambda s: (s == 'unsold').sum()))
    ev['total_spend_inr'] = entries[entries.status == 'sold'].groupby('season').sold_price_inr.sum().astype('int64')
    ev['unsold_list_coverage'] = a.groupby('season').unsold_list_coverage.first()
    for c in ('opening_purse_inr', 'retention_deductions_inr', 'min_squad', 'max_squad', 'max_overseas', 'rtm_allowed', 'increment_schedule'):
        ev[c] = pd.NA                         # not in the supplied files; filled in Stage 3 from verified sources only
    ev.reset_index().to_csv(os.path.join(ROOT, 'canonical', 'auction_events.csv'), index=False)

    # ---------- proposed links for bought players that remain unlinked ----------
    names = st.groupby('player').agg(person_id=('person_id', 'first'), first=('date', 'min'), last=('date', 'max'), matches=('matches', 'sum')).reset_index()
    names['toks'] = names.player.map(norm_name)
    props = []
    left = entries[(entries.link_status.isin(['unlinked'])) & entries.status.isin(['sold', 'retained']) & entries.canonical_player_id.str.startswith('U_')]
    for r in left.itertuples():
        t = norm_name(r.player)
        if len(t) < 2: continue
        c = names[names.toks.map(lambda x: x and x[-1] == t[-1] and x[0] and t[0][0] in ''.join(x[:-1])) & (names['first'] < r.auction_date)]
        if 0 < len(c) <= 3:
            props.append(dict(season=r.season, auction_name=r.player, price_cr=(r.sold_price_inr or 0) / 1e7 if pd.notna(r.sold_price_inr) else None,
                              candidates=' | '.join(f"{x.player} ({x.first[:4]}-{x.last[:4]}, {int(x.matches)} m)" for x in c.itertuples())))
    pd.DataFrame(props).sort_values('price_cr', ascending=False).to_csv(os.path.join(ROOT, 'reports', 'proposed_links.csv'), index=False)

    # ---------- column roles for the features table ----------
    roles = []
    for c in f.columns:
        if c in OUTCOME_COLS: r = 'OUTCOME / do not use as predictor'
        elif c in ('player', 'player_key', 'person_id', 'match_method', 'match_confidence', 'source', 'base_source', 'data_flag', 'unsold_list_coverage', 'role_source'): r = 'identifier / provenance'
        elif c in ('season', 'auction_date', 'auction_type', 'nationality', 'overseas', 'capped', 'role', 'base_price_lakh', 'base_price_usd', 'currency_original', 'fx_inr_per_usd'): r = 'known before the auction'
        elif c.startswith(PREDICTOR_PERF_PREFIX): r = 'known before the auction (match record; verified, see LEAK1)'
        else: r = 'unclassified'
        if c == 'role': r += ' (check LEAK3: some roles copied from later lists)'
        if c.startswith('smat_'): r += ' (coverage uneven by year, see SMAT1)'
        roles.append((c, r))
    pd.DataFrame(roles, columns=['column', 'role']).to_csv(os.path.join(ROOT, 'canonical', 'column_roles.csv'), index=False)
    print({'entries': len(entries), 'players': len(pl), 'link_status': entries.link_status.value_counts().to_dict(), 'unresolved_collisions': unresolved})
    return entries, pl, ev


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--zip', required=True)
    build(ap.parse_args().zip)
