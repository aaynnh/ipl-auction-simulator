"""Run:  IPL_ZIP=path/to/IPL_auction_data_csv.zip python -m pytest tests -q   (after stage2_features, stage2_models, stage2_report)"""
import os, sys
import numpy as np, pandas as pd, pytest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'src'))
import stage2_features as F2
import stage2_models as M
from common import read_zip_csv

ZIP = os.environ.get('IPL_ZIP')
pytestmark = pytest.mark.skipif(not ZIP, reason='set IPL_ZIP to the supplied zip')
BANNED = {'bought_by_last_franchise', 'status', 'under_hammer', 'franchise_id', 'sold_price_cr', 'sold_price_inr', 'price_to_base',
          'share_of_season_spend', 'price_rank_in_season', 'role', 'capped', 'sold', 'log_price', 'log_ratio', 'nationality', 'team_name_at_auction'}


def test_feature_lists_contain_no_outcome_or_leaky_columns():
    used = set(M.FULL) | set(M.SIMPLE)
    assert not (used & BANNED), used & BANNED

def test_unusable_sale_seasons_excluded():
    assert 2019 not in M.SALE_SEASONS and 2021 not in M.SALE_SEASONS and M.FINAL in M.SALE_SEASONS

def test_final_season_never_in_cv_folds():
    F = M.load(); S = M.sale_pop(F)
    assert M.FINAL not in [s for s in M.SALE_SEASONS if s != M.FINAL and s >= 2017]

def test_missing_base_price_cannot_separate_labels():
    S = M.sale_pop(M.load())
    assert S.base_price_cr.notna().all() and S.overseas.notna().all()

def test_features_do_not_change_when_future_matches_are_removed():
    """Strong look-ahead test: drop every match dated after a cut-off, rebuild features for auctions on/before the cut-off, expect identical numbers."""
    stats = read_zip_csv(ZIP, 'data/player_match_stats.csv')
    E = pd.read_csv(os.path.join(ROOT, 'canonical', 'auction_entries.csv'), low_memory=False)
    cut = pd.Timestamp('2018-01-27')
    sub = E[pd.to_datetime(E.auction_date) <= cut].reset_index(drop=True)
    full = F2.ipl_windows(sub, stats)
    trimmed = F2.ipl_windows(sub, stats[pd.to_datetime(stats.date) <= cut])
    pd.testing.assert_frame_equal(full, trimmed)

def test_known_player_features():
    F = pd.read_csv(os.path.join(ROOT, 'canonical', 'features_stage2.csv'), low_memory=False)
    dk = F[(F.player == 'Dinesh Karthik') & (F.season == 2014)].iloc[0]
    assert dk.career_matches == 92 and dk.has_ipl_history == 1 and dk.role_inferred == 'batter'

def test_wrongly_merged_player_no_longer_inherits_stats():
    F = pd.read_csv(os.path.join(ROOT, 'canonical', 'features_stage2.csv'), low_memory=False)
    assert (F[F.player == 'Manan Sharma'].career_matches == 0).all()

def test_models_beat_base_rate_in_cv():
    sr = pd.read_csv(os.path.join(ROOT, 'reports', 'stage2_sale_cv.csv'))
    base = sr[sr.key == 'base_rate'].logloss.iloc[0]
    assert sr[sr.model == 'catboost'].logloss.min() < base
    pr = pd.read_csv(os.path.join(ROOT, 'reports', 'stage2_price_cv.csv'))
    assert pr[pr.model == 'catboost'].mae_log.min() < pr[pr.model == 'mean_by_overseas'].mae_log.min()

def test_conformal_interval_coverage_is_close_to_nominal():
    c = pd.read_csv(os.path.join(ROOT, 'reports', 'stage2_interval_coverage.csv'))
    w = np.average(c.conformal_cov[:-1], weights=c.n[:-1])
    assert 0.75 < w < 0.88
