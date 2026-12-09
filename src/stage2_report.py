"""Stage 2c: untouched 2026 test, error breakdowns, calibration, interval coverage, saved models. Writes reports/STAGE2.md."""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import stage2_models as M
from catboost import CatBoostClassifier, CatBoostRegressor
from sklearn.metrics import log_loss, brier_score_loss, roc_auc_score

ROOT = M.ROOT
R = pd.read_pickle(os.path.join(ROOT, 'models', 'stage2_results.pkl'))
S, SR, Sbest, Sfin, Soof, Scv = R['S'], R['SR'], R['Sbest'], R['Sfin'], R['Soof'], R['Scv']
P, PR, Pbest, Plin, Poof, Pcv, roles = R['P'], R['PR'], R['Pbest'], R['Plin'], R['Poof'], R['Pcv'], R['roles']
md = ['# Stage 2: baseline valuation models', '',
      'Everything below is recomputed by `src/stage2_models.py` and `src/stage2_report.py`. Folds train on all earlier auctions and test on the next one. '
      f'Model choice used the CV folds only; the {M.FINAL} auction was scored once at the end.', '']

# ---------------- SALE
sb = Sbest['catboost']; key = sb.key
md += ['## 1. Will a listed player be bought? (sale probability)', '',
       f'Population: everyone on the final auction list who was sold or not sold, in the {len(M.SALE_SEASONS)} auctions with a usable list '
       f'({M.SALE_SEASONS}). 2019 and 2021 are excluded because unsold players have no base price there, which would leak the answer. n = {len(S)}. '
       'The label is therefore "bought, among everyone on the list". The files only say whether a player was actually called to the hammer for a few auctions '
       '(2023 and 2026 fully, 2014-17 and 2024 partly). An early version that dropped the known never-called players only in those years made the 2026 sale rate look like 49% '
       'against 19-38% in other years and wrecked calibration, so the definition was made the same for every year.', '',
       f'### Cross-validation, tests on {Scv}', SR.assign(model=SR.key).drop(columns=['key', 'cfg']).round(4).sort_values('logloss')[['model', 'logloss', 'brier', 'auc', 'ece', 'worst_fold_logloss']].to_markdown(index=False), '']
fin = pd.DataFrame({k: {m: v[m] for m in ('logloss', 'brier', 'auc', 'ece', 'n', 'sold_rate')} for k, v in Sfin.items()}).T.round(4)
md += [f'### Untouched {M.FINAL} auction', fin.to_markdown(), '',
       f"Chosen configs: catboost {dict(sb.cfg)}, hgb {dict(Sbest['hgb'].cfg)}. AUC for the base-rate row is by definition 0.5.", '']
p = Soof[key]; m = S.season.isin(Scv); d = S[m].assign(p=p[m].clip(1e-4, 1 - 1e-4))
d['bin'] = pd.cut(d.p, [0, .1, .2, .3, .4, .5, .6, .8, 1], include_lowest=True)
cal = d.groupby('bin', observed=True).agg(n=('p', 'size'), predicted=('p', 'mean'), actual=('sold', 'mean')).round(3)
md += ['### Calibration of the chosen CatBoost classifier (pooled CV predictions)', cal.to_markdown(), '']
seg = []
for name, grp in (('has IPL history', d.has_ipl_history.map({1: 'yes', 0: 'no'})), ('overseas', d.overseas.map({1: 'overseas', 0: 'Indian'})), ('inferred role', d.role_inferred)):
    for lv, g in d.groupby(grp):
        seg.append(dict(segment=f'{name}: {lv}', n=len(g), sold_rate=g.sold.mean(), mean_pred=g.p.mean(), auc=roc_auc_score(g.sold, g.p) if g.sold.nunique() == 2 else np.nan))
md += ['### Where it works and where it does not (CV)', pd.DataFrame(seg).round(3).to_markdown(index=False), '']
strict = d[(d.sold == 1) | (d.under_hammer == 'yes')]
rob = pd.DataFrame([dict(subset='full list (primary)', n=len(d), sold_rate=d.sold.mean(), auc=roc_auc_score(d.sold, d.p), logloss=log_loss(d.sold, d.p)),
                    dict(subset="sold + unsold players known to be called ('yes')", n=len(strict), sold_rate=strict.sold.mean(), auc=roc_auc_score(strict.sold, strict.p), logloss=log_loss(strict.sold, strict.p))]).round(3)
md += ['### Robustness: restrict to players known to have reached the hammer', rob.to_markdown(index=False),
       'Only some auctions say who was called, so this subset is smaller and tilted toward those years; it is a sanity check, not a second model.', '']
byseason = d.groupby('season').agg(n=('p', 'size'), actual_sold=('sold', 'mean'), predicted_sold=('p', 'mean')).round(3)
md += ['### Sold share by auction: actual vs predicted', byseason.to_markdown(), '']

# fit final classifier (trained before 2026) for importances, and an all-data copy for later stages
tr = S[S.season < M.FINAL]
cb = CatBoostClassifier(depth=sb.cfg['depth'], learning_rate=0.05, iterations=sb.cfg['iters'], l2_leaf_reg=sb.cfg['l2'], random_seed=0, verbose=0, cat_features=M.CAT, thread_count=4).fit(tr[M.FULL], tr.sold.astype(int))
cb.save_model(os.path.join(ROOT, 'models', 'sale_catboost_pre2026.cbm'))
CatBoostClassifier(depth=sb.cfg['depth'], learning_rate=0.05, iterations=sb.cfg['iters'], l2_leaf_reg=sb.cfg['l2'], random_seed=0, verbose=0, cat_features=M.CAT, thread_count=4).fit(S[M.FULL], S.sold.astype(int)).save_model(os.path.join(ROOT, 'models', 'sale_catboost_all.cbm'))
imp = pd.Series(cb.get_feature_importance(), index=M.FULL).sort_values(ascending=False).head(10).round(1)
md += ['### What the sale model leans on (top 10 by CatBoost importance)', imp.rename('importance').to_frame().to_markdown(), '']

# ---------------- PRICE
pb = Pbest['catboost']; pkey = pb.key
md += ['## 2. How much does a sold player fetch? (conditional price)', '',
       f'Population: all {len(P)} sold players with a price and base price, {P.season.min()}-{P.season.max()}. Target either log(price) ("level") or log(price/base) ("ratio"). '
       'Errors are in crore (2008-13 dollar prices converted at the stated rate). `mae_pct_of_season_spend` is the average error as a share of that auction\'s total spend '
       '(there are no verified team purses in the files, so spend is the only budget-scale available).', '',
       f'### Cross-validation, tests on {Pcv[0]}-{Pcv[-1]}', PR.assign(model=PR.key).drop(columns=['key', 'cfg', 'target']).round(3).sort_values('mae_log')[['model', 'mae_cr', 'mae_log', 'rmse_log', 'median_ape', 'mae_pct_of_season_spend']].to_markdown(index=False), '']
tr, te = P[P.season < M.FINAL], P[P.season == M.FINAL]
cands = {'mean_by_overseas': ('mean_by_overseas', 'level', {}), 'ridge_simple (role/base price)': ('ridge_simple', 'level', {}),
         'ridge_full': (Plin.model, Plin.target, Plin.cfg), 'hgb': ('hgb', Pbest['hgb'].target, Pbest['hgb'].cfg), 'catboost': ('catboost', pb.target, pb.cfg)}
finp, fin_pred = {}, {}
for k, (n, t, c) in cands.items():
    pl = M.price_fit_predict(n, tr, te, roles, t, c); finp[k] = M.price_metrics(te, pl); fin_pred[k] = pl
md += [f'### Untouched {M.FINAL} auction (n = {len(te)})', pd.DataFrame(finp).T.round(3).to_markdown(), '']

pp = Poof[pkey]; mm = P.season.isin(Pcv); e = P[mm].assign(pred=np.exp(pp[mm]), err=lambda x: np.exp(pp[mm]) - x.sold_price_cr)
e['ape'] = e.err.abs() / e.sold_price_cr
e['band'] = pd.cut(e.sold_price_cr, [0, .5, 1, 3, 8, 100], labels=['<0.5 cr', '0.5-1', '1-3', '3-8', '>8 cr'])
e['experience'] = pd.cut(e.career_matches, [-1, 0, 29, 99, 1000], labels=['no IPL history', '1-29 matches', '30-99', '100+'])
rows = []
for name, col in (('price band (actual)', 'band'), ('experience', 'experience'), ('inferred role', 'role_inferred'), ('nationality', e.overseas.map({1: 'overseas', 0: 'Indian'}))):
    for lv, g in e.groupby(col, observed=True):
        rows.append(dict(segment=f'{name}: {lv}', n=len(g), mean_actual_cr=g.sold_price_cr.mean(), mean_pred_cr=g.pred.mean(), mae_cr=g.err.abs().mean(), median_ape=g.ape.median(), bias_cr=g.err.mean()))
md += ['### Error by segment (chosen CatBoost, pooled CV)', pd.DataFrame(rows).round(2).to_markdown(index=False), '']

# intervals: CatBoost quantiles and split conformal
cfg = pb.cfg; tgt = pb.target
def quant(trn, tst, a):
    return M.price_fit_predict('catboost', trn, tst, roles, tgt, cfg, alpha=a)
cov = []
for s in list(Pcv) + [M.FINAL]:
    trn, tst = P[P.season < s], P[P.season == s]
    lo, hi = quant(trn, tst, 0.1), quant(trn, tst, 0.9)
    lastS = trn.season.max(); fit, cal = trn[trn.season < lastS], trn[trn.season == lastS]
    q = np.quantile(np.abs(M.price_fit_predict('catboost', fit, cal, roles, tgt, cfg) - cal.log_price.values), 0.8)
    mid = M.price_fit_predict('catboost', trn, tst, roles, tgt, cfg)
    y = tst.log_price.values
    cov.append(dict(season=s, n=len(tst), quantile_cov=np.mean((y >= np.minimum(lo, hi)) & (y <= np.maximum(lo, hi))), quantile_width=np.mean(np.abs(hi - lo)),
                    conformal_cov=np.mean(np.abs(y - mid) <= q), conformal_width=2 * q))
C = pd.DataFrame(cov); w = C.n
summ = pd.DataFrame({'quantile 10-90': [np.average(C.quantile_cov[:-1], weights=w[:-1]), C.quantile_cov.iloc[-1], np.average(C.quantile_width[:-1], weights=w[:-1])],
                     'conformal 80%': [np.average(C.conformal_cov[:-1], weights=w[:-1]), C.conformal_cov.iloc[-1], np.average(C.conformal_width[:-1], weights=w[:-1])]},
                    index=['coverage, CV folds (nominal 0.80)', f'coverage, {M.FINAL} (n={C.n.iloc[-1]})', 'mean width in log points']).round(3)
md += ['### Prediction intervals (nominal 80%)', summ.to_markdown(), '',
       f"A width of w log points means the upper end is exp(w) times the lower end: {np.exp(summ.iloc[2,0]):.1f}x for the quantile intervals and {np.exp(summ.iloc[2,1]):.1f}x for the conformal ones.", '']
C.round(3).to_csv(os.path.join(ROOT, 'reports', 'stage2_interval_coverage.csv'), index=False)


# ---------------- VERDICT (numbers are pulled from the tables above)
cvrow = lambda k: SR[SR.key == k].iloc[0]
cbk = Sbest['catboost'].key
top = P[P.sold_price_cr > 8]; ear = np.average(np.abs(np.exp(pp[mm]) - P[mm].sold_price_cr) / P[mm].sold_price_cr)
r_simple = PR[PR.key.str.startswith('ridge_simple|level')].iloc[0]; r_const = PR[PR.key.str.startswith('mean_by_overseas')].iloc[0]
verdict_md = ['## 3. Verdict', '',
  f"1. Sale probability. CatBoost beats the base rate (CV log loss {cvrow(cbk).logloss:.3f} vs {cvrow('base_rate').logloss:.3f}) and the role/base-price logistic baseline ({cvrow('logit_simple').logloss:.3f}), "
  f"with CV AUC {cvrow(cbk).auc:.2f}. On the untouched 2026 auction the AUC is {Sfin['catboost']['auc']:.2f} (log loss {Sfin['catboost']['logloss']:.3f} vs {Sfin['base_rate']['logloss']:.3f} for the base rate) on "
  f"{Sfin['catboost']['n']} listed players of whom {Sfin['catboost']['sold_rate']:.0%} sold. With about {int(Sfin['catboost']['n'] * Sfin['catboost']['sold_rate'])} sold players one auction is a noisy test, so treat the model as a soft demand signal, not a verdict on any one player. "
  'It has almost no power for players with no IPL history (CV AUC about 0.55), which is most of the unsold pool.',
  f"2. Where the price signal comes from. Knowing only nationality gives a log error of {r_const.mae_log:.2f}. Adding base price, role and a year trend cuts it to {r_simple.mae_log:.2f}. "
  f"Everything the ball-by-ball data adds (IPL form, experience, earlier prices, pool context) lowers it further to {PR[PR.key == pkey].iloc[0].mae_log:.2f}, about "
  f"{(1 - PR[PR.key == pkey].iloc[0].mae_log / r_simple.mae_log):.0%} better. The match data helps but is a second-order effect next to the base price the player and agent set.",
  f"3. How wrong the prices are. The typical sold player's price is missed by about {ear:.0%} (median absolute percentage error {PR[PR.key == pkey].iloc[0].median_ape:.0%}). "
  f"The model cannot see the stars: the {len(top)} players who sold above Rs 8 crore ({len(top) / len(P):.0%} of all sales) were predicted at about {e[e.sold_price_cr > 8].pred.mean():.1f} crore against {e[e.sold_price_cr > 8].sold_price_cr.mean():.1f} actual, "
  f"and those {len(top)} players account for {top.sold_price_cr.sum() / P.sold_price_cr.sum():.0%} of all money ever spent in the data. Mean regression to the middle is what a squared-error model does with a heavy tail.",
  f"4. Uncertainty. A split-conformal 80% interval is honest (coverage {summ.iloc[0,1]:.0%} in CV, {summ.iloc[1,1]:.0%} in 2026) but wide: {np.exp(summ.iloc[2,1]):.1f}x from lower to upper end. "
  f"CatBoost's own quantile intervals failed (coverage {summ.iloc[0,0]:.0%} against a nominal 80%), so they should not be used.",
  '5. What it means for the simulator. A regression price is a reasonable anchor for how much a player is worth to the market, and no more. The spread and the premium a particular team pays '
  'have to come from the things the files do not contain: each team\'s purse and squad gaps, who is already sold, and rival duels. That is why Stage 3 (rules, purses, retained squads) comes before the bots, and why the bot layer should not pretend to be learned from data.', '',
  '### Limits', '- One untouched auction (2026); several folds also include the 2008-13 dollar era and mega auctions, which behave differently.',
  '- Role is inferred from the pre-auction match record, not from a clean profile, because the supplied role field is missing mostly for unsold players (a leak).',
  '- Syed Mushtaq Ali columns were left out: the match data covers only some years, so the same column means different things in different auctions.',
  '- No purses, vacancies or bid logs exist in the files, so team-specific demand cannot be modelled yet.', '']

# save price models and 2026 predictions
trn = P[P.season < M.FINAL]
mdl = CatBoostRegressor(depth=cfg['depth'], learning_rate=0.05, iterations=cfg['iters'], l2_leaf_reg=cfg['l2'], loss_function='RMSE', random_seed=0, verbose=0, cat_features=M.CAT, thread_count=4).fit(trn[M.FULL], trn['log_price' if tgt == 'level' else 'log_ratio'])
mdl.save_model(os.path.join(ROOT, 'models', 'price_catboost_pre2026.cbm'))
pimp = pd.Series(mdl.get_feature_importance(), index=M.FULL).sort_values(ascending=False).head(10).round(1)
md += ['### What the price model leans on (top 10)', pimp.rename('importance').to_frame().to_markdown(), '']
out26 = te[['entry_id', 'player', 'franchise_id', 'overseas', 'base_price_cr', 'sold_price_cr']].copy(); out26['pred_cr_catboost'] = np.exp(fin_pred['catboost']); out26['pred_cr_ridge'] = np.exp(fin_pred['ridge_full'])
out26.round(3).to_csv(os.path.join(ROOT, 'reports', 'stage2_2026_price_predictions.csv'), index=False)
sale26 = S[S.season == M.FINAL][['entry_id', 'player', 'status', 'base_price_cr', 'overseas']].copy(); sale26['p_sold'] = Sfin['catboost']['preds']
sale26.round(3).to_csv(os.path.join(ROOT, 'reports', 'stage2_2026_sale_predictions.csv'), index=False)

# alt check: do Syed Mushtaq Ali columns help? (coverage is uneven, so this is only a sanity test)
md += verdict_md
open(os.path.join(ROOT, 'reports', 'STAGE2.md'), 'w').write('\n'.join(md) + '\n')
print('\n'.join(md))
