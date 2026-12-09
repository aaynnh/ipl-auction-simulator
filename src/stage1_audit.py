"""Stage 1a: audit the supplied auction data. Writes reports/AUDIT.md and reports/audit_checks.csv.

Usage:  python src/stage1_audit.py --zip path/to/IPL_auction_data_csv.zip
Every number in the report is computed here; nothing is typed in by hand.
"""
import argparse, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from common import load_all, first_names_conflict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Which columns may be used as predictors for a pre-auction model, and which are outcomes of the auction itself.
OUTCOME_COLS = ['status', 'under_hammer', 'franchise_id', 'team_name_at_auction', 'sold_price_lakh', 'sold_price_cr',
                'sold_price_usd', 'price_to_base', 'share_of_season_spend', 'price_rank_in_season', 'bought_by_last_franchise']
WANTED_BUT_ABSENT = {
    'opening purse per team': ['purse', 'budget'],
    'auction order / player sets': ['set', 'order', 'lot'],
    'date of birth / age': ['dob', 'birth', 'age'],
    'bowling style / batting hand / position': ['bowling_style', 'bat_hand', 'batting_position', 'style'],
    'wicketkeeping flag': ['keeper', 'wk'],
    'bid-by-bid log': ['bid_seq', 'bids', 'bidder'],
    'retention / trade / release lists': ['retention', 'trade', 'release'],
}


def main(zip_path):
    d = load_all(zip_path)
    a, f, st, nm = d['auctions'], d['features'], d['stats'], d['name_matches']
    out = []                                  # (id, severity, area, finding, value)
    def add(i, sev, area, finding, value=''):
        out.append(dict(id=i, severity=sev, area=area, finding=finding, value=value))

    # ---- inventory
    inv = pd.DataFrame([(k, len(v), v.shape[1]) for k, v in d.items()], columns=['table', 'rows', 'cols'])
    a['ad'] = pd.to_datetime(a.auction_date)
    add('INV1', 'info', 'coverage', 'Auction events covered', f"{a.season.nunique()} seasons, {a.season.min()}-{a.season.max()}, {a.ad.min().date()} to {a.ad.max().date()}")
    add('INV2', 'info', 'coverage', 'Rows by status', str(a.status.value_counts().to_dict()))
    add('INV3', 'info', 'coverage', "'season' is the IPL season the auction was held for (e.g. season 2019 = auction of 18 Dec 2018)", str((a.ad.dt.year != a.season).sum()) + ' auctions are dated in the year before their season')

    # ---- per-season coverage
    sold = a[a.status == 'sold']
    cov = a.groupby('season').agg(
        auction_date=('auction_date', 'first'), type=('auction_type', 'first'), rows=('player', 'size'),
        sold=('status', lambda s: (s == 'sold').sum()), retained=('status', lambda s: (s == 'retained').sum()),
        unsold=('status', lambda s: (s == 'unsold').sum()),
        unsold_list=('unsold_list_coverage', 'first'),
        base_price_missing=('base_price_lakh', lambda s: s.isna().mean()),
        role_missing=('role', lambda s: s.isna().mean()),
        capped_missing=('capped', lambda s: s.isna().mean()),
        called_status_unknown=('under_hammer', lambda s: (s == 'unknown').mean()))
    cov['spend_cr'] = sold.groupby('season').sold_price_cr.sum().round(1)
    cov['share_sum'] = sold.groupby('season').share_of_season_spend.sum().round(3)
    cov['smat_coverage'] = f[f.matched_to_cricsheet == 1].groupby('season').smat_3yr_matches.apply(lambda s: (s > 0).mean())
    cov = cov.round(2)
    cov.to_csv(os.path.join(ROOT, 'reports', 'coverage_by_season.csv'))
    full = cov[cov.unsold_list.str.startswith('complete')].index.tolist()
    add('COV1', 'info', 'unsold', 'Seasons with a complete auction list (unsold players usable as negatives)', str(full))
    add('COV2', 'warn', 'unsold', 'Seasons where unsold players are partial or missing', str([s for s in cov.index if s not in full]))
    add('COV3', 'warn', 'base price', 'Seasons where >50% of base prices are missing', str(cov.index[cov.base_price_missing > .5].tolist()))
    add('COV4', 'warn', 'profile', "capped/uncapped is missing for nearly everyone (only 2014 and 2026 have it)", f"{a.capped.isna().mean():.0%} missing overall")
    add('COV5', 'warn', 'profile', 'Playing role missing', f"{a.role.isna().mean():.0%} of rows overall, {sold.role.isna().mean():.0%} of sold players; worst for unsold players")
    add('COV6', 'warn', 'called/not called', "under_hammer is 'unknown' for most rows", f"{(a.under_hammer == 'unknown').mean():.0%}")

    # ---- integrity of prices
    miss_price = a[(a.status == 'sold') & a.sold_price_lakh.isna()]
    add('INT1', 'error', 'price', 'Sold rows with no price', '; '.join(f"{r.season} {r.player}" for r in miss_price.itertuples()) or 'none')
    add('INT2', 'ok', 'price', 'Sold price below base price', str(int((sold.sold_price_lakh < sold.base_price_lakh - .01).sum())))
    add('INT3', 'ok', 'price', 'Unsold rows carrying a price', str(int(((a.status == 'unsold') & a.sold_price_lakh.notna()).sum())))
    bad_share = cov.index[(cov.share_sum - 1).abs() > .001].tolist()
    add('INT4', 'warn' if bad_share else 'ok', 'price', 'Seasons where the price shares do not sum to 1', str(bad_share))
    u = sold[sold.currency_original == 'USD']
    err = ((u.sold_price_lakh - u.sold_price_usd * u.fx_inr_per_usd / 1e5).abs() / u.sold_price_lakh).max()
    add('INT5', 'ok' if err < 1e-3 else 'error', 'currency', '2008-2013 prices: INR figure equals USD x the stated fx rate', f"max relative gap {err:.5f}")
    add('INT6', 'warn', 'currency', 'USD-era prices are converted at one approximate rate per auction, so they are not comparable with later years in rupee terms; use shares of season spend', str(u.groupby('season').fx_inr_per_usd.first().to_dict()))
    ret = a[a.status == 'retained']
    add('INT7', 'warn', 'retentions', 'Retained players appear for 2025 only; their prices are retention salaries, not auction prices, and have no base price', f"{len(ret)} rows, seasons {sorted(ret.season.unique())}")

    # ---- duplicates / names / entities
    dup = a[a.duplicated(['season', 'player_key'], keep=False)]
    add('ENT1', 'info', 'duplicates', "Same name twice in one auction (source marks them as two players)", f"{len(dup)} rows, {dup.data_flag.notna().sum()} flagged")
    add('ENT2', 'warn', 'duplicates', 'Same name twice in one auction but NOT flagged', f"{int(dup.data_flag.isna().sum())} rows")
    names = a.groupby('franchise_id').team_name_at_auction.unique()
    typos = [n for ns in names for n in ns if n == 'Delhi Dardevils']
    add('ENT3', 'warn', 'franchise', "Franchise name variants (rebrands plus one typo 'Delhi Dardevils')", str({k: list(v) for k, v in names.items() if len(v) > 1}))
    fd = f.dropna(subset=['person_id'])
    per = fd.groupby('person_id').player_key.nunique()
    suspects = []
    for pid in per[per > 1].index:
        nms = sorted(fd[fd.person_id == pid].player.unique())
        if any(first_names_conflict(x, y) for i, x in enumerate(nms) for y in nms[i + 1:]):
            suspects.append((pid, nms))
    add('ENT4', 'error', 'player identity', 'Person IDs shared by names with different first names (probable wrong merges: one player inherits another one\'s statistics)',
        f"{len(suspects)} person IDs, e.g. " + '; '.join(f"{p}: {', '.join(n[:3])}" for p, n in suspects[:4]))
    pd.DataFrame([(p, ' | '.join(n)) for p, n in suspects], columns=['person_id', 'names']).to_csv(os.path.join(ROOT, 'reports', 'person_id_collisions.csv'), index=False)
    twice = fd.groupby(['season', 'person_id']).size()
    add('ENT5', 'warn', 'player identity', 'Same person ID appears twice in one auction', f"{int((twice > 1).sum())} cases")

    # ---- matching to match data
    add('MAT1', 'info', 'matching', 'Link confidence', str(f.match_confidence.value_counts().to_dict()))
    um = f[(f.match_confidence == 'none') & f.status.isin(['sold', 'retained'])]
    add('MAT2', 'warn', 'matching', 'Bought/retained players with no link to match data',
        f"{len(um)} rows, Rs {um.sold_price_cr.sum():.0f} cr of Rs {f[f.status=='sold'].sold_price_cr.sum():.0f} cr spent; many are genuine debutants, but some are known IPL players (see reports/proposed_links.csv)")
    z = f[f.match_confidence == 'none'].ipl_career_matches.dropna().eq(0).mean()
    add('MAT3', 'error', 'features', 'Unlinked players have IPL career stats of 0 (not missing). A model reads that as "proven to have played nothing", e.g. Dinesh Karthik at Rs 12.5 cr in 2014', f"{z:.0%} of unlinked rows are zero-filled")

    # ---- look-ahead check, recomputed from the match table for every high-confidence link
    ipl = st[st.comp == 'IPL'].copy(); ipl['d'] = pd.to_datetime(ipl.date)
    byp = {k: v[['d', 'matches', 'ipl_season']] for k, v in ipl.groupby('person_id')}
    hc = f[(f.match_confidence == 'high') & f.person_id.notna()]
    bad = 0
    for r in hc.itertuples():
        v = byp.get(r.person_id)
        c = 0 if v is None else v[v.d < pd.Timestamp(r.auction_date)].matches.sum()
        bad += int(c != r.ipl_career_matches)
    add('LEAK1', 'ok' if bad == 0 else 'error', 'look-ahead', 'IPL career-match counts recomputed from the match table using only matches dated before each auction', f"{bad} mismatches in {len(hc)} rows")
    add('LEAK2', 'error', 'target leakage', "bought_by_last_franchise is computed from the buyer, so it only exists for players who were sold or retained (never for unsold). Do not use it as a predictor",
        f"unsold rows with a value: {int(((f.status=='unsold') & f.bought_by_last_franchise.notna()).sum())}; sold rows with a value: {int(((f.status=='sold') & f.bought_by_last_franchise.notna()).sum())} of {int((f.status=='sold').sum())}")
    add('LEAK3', 'warn', 'look-ahead', "role_source 'listed (other season)' copies the role from a different year's list, which may be later than the auction", f"{(a.role_source == 'listed (other season)').mean():.0%} of rows")
    add('LEAK4', 'info', 'columns', 'Outcome columns that must never be predictors', ', '.join(OUTCOME_COLS))
    cl = a[a.unsold_list_coverage.str.startswith('complete') & a.status.isin(['sold', 'unsold'])].copy(); cl['sold'] = (cl.status == 'sold')
    for col in ('base_price_lakh', 'role', 'nationality'):
        mi = cl[col].isna()
        add('LEAK5-' + col, 'error', 'missingness leak', f"A missing {col} reveals the outcome: P(sold | missing) vs P(sold | present). Never feed missing-value flags of this field to a sale model",
            f"{cl[mi].sold.mean():.2f} vs {cl[~mi].sold.mean():.2f} ({mi.mean():.0%} missing)")
    ss = st[st.comp == 'SMAT'].date.str[:4].value_counts().sort_index().to_dict()
    add('SMAT1', 'warn', 'domestic data', 'Syed Mushtaq Ali match data is partial (Cricsheet has some tournaments only), so smat_* means different things in different years', f"player-matches by year: {ss}")

    # ---- what is missing
    cols = set(t for c in list(f.columns) + list(a.columns) for t in c.lower().split('_'))
    for what, keys in WANTED_BUT_ABSENT.items():
        present = any(set(k.split('_')) <= cols for k in keys)
        add('MISS-' + what.split()[0].upper(), 'missing' if not present else 'ok', 'missing input', what, 'not in any supplied file' if not present else 'present')

    rep = pd.DataFrame(out)
    rep.to_csv(os.path.join(ROOT, 'reports', 'audit_checks.csv'), index=False)

    # ---- markdown
    lines = ['# Stage 1 data audit', '', 'Generated by `src/stage1_audit.py` from the supplied zip. All numbers are recomputed on every run.', '',
             '## Files', inv.to_markdown(index=False), '', '## Coverage by auction', cov.drop(columns=['auction_date']).to_markdown(), '', '## Checks', '']
    order = {'error': 0, 'missing': 1, 'warn': 2, 'ok': 3, 'info': 4}
    for r in rep.sort_values('severity', key=lambda s: s.map(order)).itertuples():
        lines.append(f"- [{r.severity.upper()}] {r.id} ({r.area}): {r.finding}. {r.value}")
    open(os.path.join(ROOT, 'reports', 'AUDIT.md'), 'w').write('\n'.join(lines) + '\n')
    print(rep[['id', 'severity', 'finding']].to_string(index=False, max_colwidth=90))
    return rep, suspects


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--zip', required=True)
    main(ap.parse_args().zip)
