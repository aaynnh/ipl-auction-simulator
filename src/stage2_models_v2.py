"""Stage 2d: does the five-season track record improve the price and sale models? Same chronological protocol as stage2_models.py.
Runs the old feature set and the old set + season features side by side, then writes reports/STAGE2B_SEASONS.md and models/stage2b_results.pkl.
Usage: python -m src.stage2_models_v2   (needs canonical/features_stage2b.csv from stage2_seasons.py)"""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import stage2_models as sm
from stage2_seasons import NEW
ROOT = sm.ROOT


def load_b():
    F = pd.read_csv(os.path.join(ROOT, 'canonical', 'features_stage2b.csv'), low_memory=False)
    partial = ~F.season.isin(sm.COMPLETE_LIST); F.loc[partial, sm.POOL] = np.nan
    F['log_days_since'] = np.log1p(F.days_since_last_ipl)
    return F


if __name__ == '__main__':
    F = load_b(); base_full = list(sm.FULL); out = {}
    for tag, cols in [('base', base_full), ('seasons', base_full + NEW)]:
        sm.FULL = cols
        S, SR, Sbest, Sfin, Soof, Scv = sm.run_sale(F)
        P, PR, Pbest, Plin, Poof, Pcv, roles = sm.run_price(F)
        out[tag] = dict(S=S, SR=SR, Sbest=Sbest, Sfin=Sfin, Soof=Soof, Scv=Scv, P=P, PR=PR, Pbest=Pbest, Plin=Plin, Poof=Poof, Pcv=Pcv, roles=roles, cols=cols)
        print(tag, 'sale best cb', float(Sbest['catboost'].logloss), float(Sbest['catboost'].auc), '| price best cb mae_log', float(Pbest['catboost'].mae_log), 'rmse', float(Pbest['catboost'].rmse_log), flush=True)
    pd.to_pickle(out, os.path.join(ROOT, 'models', 'stage2b_results.pkl'))
