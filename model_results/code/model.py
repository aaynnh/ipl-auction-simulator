import numpy as np, pandas as pd, warnings
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import log_loss, brier_score_loss, roc_auc_score
warnings.filterwarnings('ignore')
SCR = '/tmp/claude-0/-home-claude/91cde498-d7c9-54d6-a51e-4a69f25c70bc/scratchpad'
tr = pd.read_csv(f'{SCR}/train_features.csv'); pr = pd.read_csv(f'{SCR}/pred_features.csv')
FEATS = ['m_share', 'm_share_prev', 'bat_load', 'bat_sr_diff', 'bowl_load', 'econ_diff', 'wkts_pm',
         'is_bowler', 'is_batter', 'tenure_team', 'years_exp', 'unknown_player', 'overseas',
         'sal_pct', 'sal_share', 'team_win', 'n_squad', 'n_overseas_team', 'overpaid', 'no_play']
CS = [0.003, 0.01, 0.03, 0.1, 0.3, 1.0]

def fit(X, y, C):
    sc = StandardScaler().fit(X)
    m = LogisticRegression(C=C, max_iter=2000).fit(sc.transform(X), y)
    return sc, m
def predict(sc, m, X): return m.predict_proba(sc.transform(X))[:, 1]

def pick_C(d):
    best = None
    for C in CS:
        ll = []
        for c in sorted(d.cycle.unique()):
            a, b = d[d.cycle != c], d[d.cycle == c]
            sc, m = fit(a[FEATS], a.label, C)
            ll.append(log_loss(b.label, predict(sc, m, b[FEATS]), labels=[0, 1]))
        v = np.mean(ll)
        if best is None or v < best[0]: best = (v, C)
    return best[1]

def run(feats):
    global FEATS
    old = FEATS; FEATS = feats
    oof = pd.Series(index=tr.index, dtype=float); chosen = {}
    for c in sorted(tr.cycle.unique()):
        a, b = tr[tr.cycle != c], tr[tr.cycle == c]
        C = pick_C(a); chosen[c] = C
        sc, m = fit(a[FEATS], a.label, C)
        oof[b.index] = predict(sc, m, b[FEATS])
    FEATS = old
    return oof, chosen

oof, chosen = run(FEATS)
print('chosen C per held-out cycle', chosen)
rows = []
for c in sorted(tr.cycle.unique()):
    b = tr[tr.cycle == c]; base = tr[tr.cycle != c].label.mean(); p = oof[b.index]
    rows.append(dict(cycle=c, n=len(b), rate=b.label.mean(), ll_model=log_loss(b.label, p), ll_base=log_loss(b.label, np.full(len(b), base)),
                     brier_model=brier_score_loss(b.label, p), brier_base=brier_score_loss(b.label, np.full(len(b), base)),
                     auc=roc_auc_score(b.label, p)))
res = pd.DataFrame(rows); print(res.round(3).to_string(index=False))
allb = np.concatenate([np.full((tr.cycle == c).sum(), tr[tr.cycle != c].label.mean()) for c in sorted(tr.cycle.unique())])
print('POOLED  logloss model %.3f base %.3f | brier model %.3f base %.3f | AUC %.3f' % (
    log_loss(tr.label, oof), log_loss(tr.sort_values('cycle').label, allb), brier_score_loss(tr.label, oof),
    brier_score_loss(tr.sort_values('cycle').label, allb), roc_auc_score(tr.label, oof)))

# calibration
tr['oof'] = oof
tr['bin'] = pd.cut(tr.oof, [0, .1, .2, .3, .4, .5, .6, .8, 1.0])
print(tr.groupby('bin', observed=True).agg(n=('label', 'size'), predicted=('oof', 'mean'), actual=('label', 'mean')).round(3))

# simple benchmark: played-nothing rule
print('AUC no-play alone', round(roc_auc_score(tr.label, tr.no_play), 3), '| 1-m_share', round(roc_auc_score(tr.label, 1 - tr.m_share), 3))

# final fit
Cfinal = pick_C(tr); sc, m = fit(tr[FEATS], tr.label, Cfinal)
print('final C', Cfinal)
coef = pd.Series(m.coef_[0], index=FEATS).sort_values(); print(coef.round(3).to_string())
pr['p_release'] = predict(sc, m, pr[FEATS])
tr.to_csv(f'{SCR}/train_oof.csv', index=False); pr.to_csv(f'{SCR}/pred_scored.csv', index=False)
coef.to_csv(f'{SCR}/coefs.csv', header=['coef_std'])
res.to_csv(f'{SCR}/cv_results.csv', index=False)
print(pr.p_release.describe().round(3))
