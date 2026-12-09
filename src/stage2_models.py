"""Stage 2b: sale-probability and conditional-price models, validated chronologically by whole auction.

Protocol
  * Folds: train on every auction before season t, test on season t (expanding window).
  * Hyper-parameters and the model family are chosen on the CV folds only.
  * The most recent auction (2026) is touched once, at the end, with the already-chosen setup.
Usage: python src/stage2_models.py   (reads canonical/features_stage2.csv)
"""
import json, os, sys, warnings
import numpy as np, pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss, brier_score_loss, roc_auc_score, mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
warnings.filterwarnings('ignore')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINAL = 2026
COMPLETE_LIST = [2012, 2013, 2014, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]
NO_BASE_FOR_UNSOLD = [2019, 2021]                 # audit: unsold players have no base price in these lists, so it would leak the label
SALE_SEASONS = [s for s in COMPLETE_LIST if s not in NO_BASE_FOR_UNSOLD]

REC = [f'{w}_{c}' for w in ('career', 'y1', 'y3') for c in ('matches', 'bat_balls', 'bat_sr', 'sixes_per_ball', 'bowl_balls', 'bowl_econ', 'wkts_per_over', 'impact')]
REC += ['days_since_last_ipl', 'years_since_ipl_debut', 'has_ipl_history']
PREV = ['n_prev_auctions', 'prev_sold_flag', 'prev_log_price', 'ever_sold_before']
POOL = ['pool_n', 'pool_overseas_share', 'pool_n_same_role', 'pool_pct_career', 'pool_pct_impact', 'pool_pct_impact_role', 'pool_n_proven']
CTX = ['year', 'is_mega', 'overseas', 'log_base']
CAT = ['role_inferred']
FULL = CTX + REC + PREV + POOL + CAT
SIMPLE = ['is_mega', 'overseas', 'log_base'] + CAT                    # the "role / base price" baseline


def load():
    F = pd.read_csv(os.path.join(ROOT, 'canonical', 'features_stage2.csv'), low_memory=False)
    partial = ~F.season.isin(COMPLETE_LIST)
    F.loc[partial, POOL] = np.nan                                      # pool columns are meaningless where the list is partial
    F['log_days_since'] = np.log1p(F.days_since_last_ipl)
    return F


def lin_matrix(df, cols, role_levels):
    X = df[[c for c in cols if c not in CAT]].copy()
    for c in X.columns:
        if c.endswith(('_matches', '_balls')) or c in ('pool_n', 'pool_n_same_role', 'pool_n_proven', 'n_prev_auctions'):
            X[c] = np.log1p(X[c])
    if 'days_since_last_ipl' in X: X['days_since_last_ipl'] = np.log1p(X['days_since_last_ipl'])
    if 'prev_log_price' in X: X['prev_missing'] = X.prev_log_price.isna().astype(int)
    for r in role_levels: X['role_' + r] = (df.role_inferred == r).astype(int)
    return X


def ece(y, p, bins=10):
    d = pd.DataFrame({'y': y, 'p': p}); d['b'] = pd.cut(d.p, np.linspace(0, 1, bins + 1), include_lowest=True)
    g = d.groupby('b', observed=True).agg(n=('y', 'size'), p=('p', 'mean'), y=('y', 'mean'))
    return float((g.n * (g.p - g.y).abs()).sum() / g.n.sum())


# ------------------------------------------------------------------ sale model
def sale_pop(F):
    S = F[F.season.isin(SALE_SEASONS) & F.status.isin(['sold', 'unsold'])].copy()
    S = S[S.overseas.notna() & S.base_price_cr.notna()]
    return S.reset_index(drop=True)


def sale_fit_predict(name, tr, te, roles, cfg=None):
    y = tr.sold.astype(int)
    if name == 'base_rate':
        return np.full(len(te), y.mean())
    if name in ('logit_simple', 'logit_full'):
        cols = SIMPLE if name == 'logit_simple' else FULL
        m = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=0.3, max_iter=3000))
        m.fit(lin_matrix(tr, cols, roles), y); return m.predict_proba(lin_matrix(te, cols, roles))[:, 1]
    if name == 'hgb':
        Xt, Xe = lin_matrix(tr, FULL, roles), lin_matrix(te, FULL, roles)
        m = HistGradientBoostingClassifier(max_depth=cfg['depth'], learning_rate=0.05, max_iter=cfg['iters'], l2_regularization=cfg['l2'], random_state=0)
        m.fit(Xt, y); return m.predict_proba(Xe)[:, 1]
    if name == 'catboost':
        m = CatBoostClassifier(depth=cfg['depth'], learning_rate=0.05, iterations=cfg['iters'], l2_leaf_reg=cfg['l2'], random_seed=0, verbose=0, cat_features=CAT, thread_count=4)
        m.fit(tr[FULL], y); return m.predict_proba(te[FULL])[:, 1]


SALE_CFG = {'catboost': [dict(depth=4, iters=300, l2=3), dict(depth=4, iters=300, l2=10), dict(depth=6, iters=300, l2=10), dict(depth=6, iters=600, l2=30)],
            'hgb': [dict(depth=3, iters=200, l2=1), dict(depth=4, iters=150, l2=10)]}


def run_sale(F):
    S = sale_pop(F); roles = sorted(F.role_inferred.unique())
    cv_seasons = [s for s in SALE_SEASONS if s != FINAL and s >= 2017]
    res, oof = {}, {}
    plan = [('base_rate', {}), ('logit_simple', {}), ('logit_full', {})] + [('catboost', c) for c in SALE_CFG['catboost']] + [('hgb', c) for c in SALE_CFG['hgb']]
    for name, cfg in plan:
        key = name + ('' if not cfg else ':' + json.dumps(cfg, sort_keys=True))
        p = pd.Series(index=S.index, dtype=float)
        for s in cv_seasons:
            tr, te = S[S.season < s], S[S.season == s]
            p[te.index] = sale_fit_predict(name, tr, te, roles, cfg)
        m = S.season.isin(cv_seasons)
        yy, pp = S.sold[m].astype(int), p[m].clip(1e-4, 1 - 1e-4)
        per = [log_loss(S.sold[S.season == s].astype(int), pp[S.season[m] == s]) for s in cv_seasons]
        res[key] = dict(model=name, cfg=cfg, logloss=log_loss(yy, pp), brier=brier_score_loss(yy, pp), auc=roc_auc_score(yy, pp), ece=ece(yy, pp), worst_fold_logloss=max(per))
        oof[key] = p
    R = pd.DataFrame(res).T.reset_index().rename(columns={'index': 'key'})
    # choose: best CV log-loss among the boosted families (selection uses CV folds only)
    best = {fam: R[R.model == fam].sort_values('logloss').iloc[0] for fam in ('catboost', 'hgb')}
    # final untouched test
    tr, te = S[S.season < FINAL], S[S.season == FINAL]
    fin = {}
    for key, name, cfg in [('base_rate', 'base_rate', {}), ('logit_simple', 'logit_simple', {}), ('logit_full', 'logit_full', {}),
                           ('catboost', 'catboost', best['catboost'].cfg), ('hgb', 'hgb', best['hgb'].cfg)]:
        p = np.clip(sale_fit_predict(name, tr, te, roles, cfg), 1e-4, 1 - 1e-4); y = te.sold.astype(int)
        fin[key] = dict(logloss=log_loss(y, p), brier=brier_score_loss(y, p), auc=roc_auc_score(y, p) if key != 'base_rate' else 0.5, ece=ece(y, p), n=len(te), sold_rate=y.mean(), preds=p)
    return S, R, best, fin, oof, cv_seasons


# ------------------------------------------------------------------ price model
def price_pop(F):
    P = F[(F.status == 'sold') & F.sold_price_cr.notna() & F.base_price_cr.notna() & F.overseas.notna()].copy()
    P['log_ratio'] = P.log_price - P.log_base
    return P.reset_index(drop=True)


def price_fit_predict(name, tr, te, roles, target, cfg=None, alpha=None):
    """Returns predictions of log price (crore)."""
    ycol = 'log_price' if target == 'level' else 'log_ratio'
    y = tr[ycol]; off_te = 0 if target == 'level' else te.log_base.values
    if name == 'mean_by_overseas':
        mu = tr.groupby('overseas')[ycol].mean(); return te.overseas.map(mu).fillna(y.mean()).values + off_te
    if name in ('ridge_simple', 'ridge_full'):
        cols = SIMPLE + ['year'] if name == 'ridge_simple' else FULL
        m = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), Ridge(alpha=10.0))
        m.fit(lin_matrix(tr, cols, roles), y); return m.predict(lin_matrix(te, cols, roles)) + off_te
    if name == 'hgb':
        m = HistGradientBoostingRegressor(max_depth=cfg['depth'], learning_rate=0.05, max_iter=cfg['iters'], l2_regularization=cfg['l2'], random_state=0)
        m.fit(lin_matrix(tr, FULL, roles), y); return m.predict(lin_matrix(te, FULL, roles)) + off_te
    if name == 'catboost':
        loss = 'RMSE' if alpha is None else f'Quantile:alpha={alpha}'
        m = CatBoostRegressor(depth=cfg['depth'], learning_rate=0.05, iterations=cfg['iters'], l2_leaf_reg=cfg['l2'], loss_function=loss, random_seed=0, verbose=0, cat_features=CAT, thread_count=4)
        m.fit(tr[FULL], y); return m.predict(te[FULL]) + off_te


PRICE_CFG = {'catboost': [dict(depth=4, iters=300, l2=3), dict(depth=4, iters=300, l2=10), dict(depth=6, iters=400, l2=10)],
             'hgb': [dict(depth=3, iters=200, l2=1), dict(depth=4, iters=150, l2=10)]}


def price_metrics(df, plog):
    err = np.exp(plog) - df.sold_price_cr.values
    spend = df.groupby('season').sold_price_cr.transform('sum').values
    return dict(mae_cr=float(np.abs(err).mean()), mae_log=float(np.abs(plog - df.log_price.values).mean()),
                rmse_log=float(np.sqrt(((plog - df.log_price.values) ** 2).mean())),
                median_ape=float(np.median(np.abs(err) / df.sold_price_cr.values)), mae_pct_of_season_spend=float((np.abs(err) / spend).mean() * 100))


def run_price(F):
    P = price_pop(F); roles = sorted(F.role_inferred.unique())
    cv_seasons = [s for s in sorted(P.season.unique()) if 2013 <= s < FINAL]
    plan = [('mean_by_overseas', 'level', {}), ('ridge_simple', 'level', {}), ('ridge_simple', 'ratio', {}), ('ridge_full', 'level', {}), ('ridge_full', 'ratio', {})]
    plan += [('catboost', t, c) for t in ('level', 'ratio') for c in PRICE_CFG['catboost']] + [('hgb', t, c) for t in ('level', 'ratio') for c in PRICE_CFG['hgb']]
    res, oof = {}, {}
    for name, target, cfg in plan:
        key = f'{name}|{target}' + ('' if not cfg else '|' + json.dumps(cfg, sort_keys=True))
        p = pd.Series(index=P.index, dtype=float)
        for s in cv_seasons:
            tr, te = P[P.season < s], P[P.season == s]
            p[te.index] = price_fit_predict(name, tr, te, roles, target, cfg)
        m = P.season.isin(cv_seasons)
        res[key] = dict(model=name, target=target, cfg=cfg, **price_metrics(P[m], p[m].values)); oof[key] = p
    R = pd.DataFrame(res).T.reset_index().rename(columns={'index': 'key'})
    for c in ('mae_cr', 'mae_log', 'rmse_log', 'median_ape', 'mae_pct_of_season_spend'): R[c] = R[c].astype(float)
    best = {fam: R[R.model == fam].sort_values('mae_log').iloc[0] for fam in ('catboost', 'hgb')}
    best_lin = R[R.model == 'ridge_full'].sort_values('mae_log').iloc[0]
    return P, R, best, best_lin, oof, cv_seasons, roles


def main():
    F = load(); out = {}
    S, SR, Sbest, Sfin, Soof, Scv = run_sale(F)
    SR.to_csv(os.path.join(ROOT, 'reports', 'stage2_sale_cv.csv'), index=False)
    P, PR, Pbest, Plin, Poof, Pcv, roles = run_price(F)
    PR.to_csv(os.path.join(ROOT, 'reports', 'stage2_price_cv.csv'), index=False)
    pd.to_pickle(dict(S=S, SR=SR, Sbest=Sbest, Sfin=Sfin, Soof=Soof, Scv=Scv, P=P, PR=PR, Pbest=Pbest, Plin=Plin, Poof=Poof, Pcv=Pcv, roles=roles),
                 os.path.join(ROOT, 'models', 'stage2_results.pkl'))
    print(SR[['key', 'logloss', 'brier', 'auc', 'ece']].round(4).to_string(index=False))
    print(PR[['key', 'mae_cr', 'mae_log', 'median_ape', 'mae_pct_of_season_spend']].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
