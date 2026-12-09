"""Run:  IPL_ZIP=path/to/IPL_auction_data_csv.zip python -m pytest tests -q
Checks the canonical tables written by src/stage1_build.py against the raw zip."""
import os, sys
import pandas as pd, pytest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'src'))
from common import read_zip_csv, first_names_conflict

ZIP = os.environ.get('IPL_ZIP')
pytestmark = pytest.mark.skipif(not ZIP, reason='set IPL_ZIP to the supplied zip')
KNOWN_UNPRICED_SOLD = {('2025', 'Yuvraj Chaudhary')}        # sold row with no price in the source (audit INT1)


@pytest.fixture(scope='module')
def E(): return pd.read_csv(os.path.join(ROOT, 'canonical', 'auction_entries.csv'), low_memory=False)
@pytest.fixture(scope='module')
def raw(): return read_zip_csv(ZIP, 'data/auctions.csv')
@pytest.fixture(scope='module')
def stats(): return read_zip_csv(ZIP, 'data/player_match_stats.csv')


def test_row_count_preserved(E, raw): assert len(E) == len(raw) == 5586
def test_entry_ids_unique(E): assert E.entry_id.is_unique
def test_every_entry_has_player_id(E): assert E.canonical_player_id.notna().all()

def test_no_player_id_joins_different_first_names(E):
    keep = pd.read_csv(os.path.join(ROOT, 'config', 'id_overrides.csv'), dtype=str)
    ok = set(zip(keep[keep.decision == 'keep'].person_id, keep[keep.decision == 'keep'].auction_name))
    for pid, g in E.dropna(subset=['person_id']).groupby('person_id'):
        names = sorted(g.player.unique())
        if any(first_names_conflict(x, y) for i, x in enumerate(names) for y in names[i + 1:]):
            assert all((pid, n) in ok for n in names), f'{pid}: {names}'

def test_wrong_merges_are_split(E):
    for nm in ('Sanjay Yadav', 'Sonu Yadav', 'Ansh Patel', 'Upendra Yadav', 'Manan Sharma'):
        ids = set(E[E.player == nm].canonical_player_id)
        assert all(i.startswith('U_') for i in ids), nm
    assert E[E.player == 'Suryakumar Yadav'].canonical_player_id.nunique() == 1

def test_spelling_variants_share_one_id(E):
    for a, b in (('Axar Patel', 'Akshar Patel'), ('JP Duminy', 'Jean-Paul Duminy'), ('Prab Simran Singh', 'Prabhsimran Singh')):
        assert set(E[E.player == a].canonical_player_id) == set(E[E.player == b].canonical_player_id)

def test_known_players_now_linked(E, stats):
    ids = stats.groupby('player').person_id.first()
    for nm, cs in (('Dinesh Karthik', 'KD Karthik'), ('Wanindu Hasaranga', 'PWH de Silva'), ('Varun Chakravarthy', 'CV Varun'), ('Sai Sudharsan', 'B Sai Sudharsan')):
        assert set(E[E.player == nm].canonical_player_id) == {'P_' + ids[cs]}, nm

def test_one_entry_per_player_per_auction_unless_flagged(E):
    d = E[E.duplicated(['season', 'canonical_player_id'], keep=False)]
    assert d.groupby(['season', 'canonical_player_id']).size().max() <= 3      # Amit Mishra 2018: three different people share the name
    assert len(d) <= 40, 'more same-ID duplicates than the 35 same-name rows in the source'

def test_status_price_consistency(E):
    sold = E[E.status == 'sold']
    missing = {(str(r.season), r.player) for r in sold[sold.sold_price_inr.isna()].itertuples()}
    assert missing <= KNOWN_UNPRICED_SOLD, missing
    assert sold.franchise_id.notna().all()
    assert E[E.status == 'unsold'].sold_price_inr.isna().all()
    assert E[E.status == 'unsold'].franchise_id.isna().all()

def test_money_is_integer_and_matches_raw(E, raw):
    assert str(E.sold_price_inr.dtype) in ('Int64', 'int64', 'float64')
    tot = E[E.status == 'sold'].groupby('season').sold_price_inr.sum()
    ref = (raw[raw.status == 'sold'].groupby('season').sold_price_lakh.sum() * 1e5)
    assert ((tot - ref).abs() < 50).all()          # rounding to whole rupees only

def test_retained_only_2025(E): assert set(E[E.status == 'retained'].season) == {2025}
def test_auction_types(E):
    assert set(E[E.auction_type == 'mega'].season) == {2008, 2011, 2014, 2018, 2022, 2025}

def test_franchises_defined(E):
    fr = pd.read_csv(os.path.join(ROOT, 'canonical', 'franchises.csv'))
    assert set(E.franchise_id.dropna()) <= set(fr.franchise_id)
    assert fr.franchise_id.is_unique

def test_no_lookahead_for_career_matches(E, stats):
    """Career IPL matches before the auction date, recomputed from the match table, for the manually linked players."""
    ipl = stats[stats.comp == 'IPL'].copy(); ipl['d'] = pd.to_datetime(ipl.date)
    dk = E[(E.player == 'Dinesh Karthik') & (E.season == 2014)].iloc[0]
    before = ipl[(ipl.person_id == dk.person_id) & (ipl.d < pd.Timestamp(dk.auction_date))].matches.sum()
    assert 70 < before < 130                        # played 2008-2013 for Delhi/Punjab/Mumbai; none of it after the 12 Feb 2014 auction
