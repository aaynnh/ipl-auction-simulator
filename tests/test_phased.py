"""Phased auction: set order, nomination rounds, lot records, hot/cold interest and lookahead. Needs IPL_ZIP like the other tests."""
import pytest
from src.sim.scenario import Scenario
from src.sim.bots import Knobs, calibrate_K, DELTA
from src.sim.run import run_one, summarize

@pytest.fixture(scope='module')
def sc(): return Scenario()


@pytest.fixture(scope='module')
def KN(sc):          # the game settings (row E of reports/SIM_VALIDATION_2026.md)
    return Knobs(K=calibrate_K(sc.players, sc.teams(), sc.rules, DELTA), use_interest=True, lookahead=True, seg_sigma=True, sigma_scale=0.9, fill_override=25)


def test_main_order_follows_preset_and_keeps_sets_together(sc):
    order = sc.main_order(1)
    codes = [p.set_code for p in order]
    seen = []
    for c in codes:
        if not seen or seen[-1] != c: seen.append(c)
    assert seen == [c for c in sc.preset_codes() if c in set(codes)]      # each set is one contiguous block, in preset order
    assert len(order) == len({p.pid for p in order})


def test_order_inside_set_is_seeded_not_catalogue_order(sc):
    a = [p.pid for p in sc.main_order(1)]; b = [p.pid for p in sc.main_order(2)]
    assert a != b and sorted(a) == sorted(b)


def test_phased_run_invariants(sc, KN):
    a, _ = run_one(sc, 3, KN, 'catalogue'); s = summarize(a)
    for t in a.teams.values():
        assert t.purse >= 0 and t.size() <= sc.rules.max_squad and t.n_overseas() <= sc.rules.max_overseas
    assert sum(s['phase_sold'].values()) == len(a.owner)
    assert set(s['phase_lots']) >= {'main', 'accelerated-1'}
    for lot in a.lots:
        for k in ('seq', 'pid', 'set_no', 'set_code', 'list_no', 'phase', 'winner', 'price', 'nominated_by'): assert k in lot
    assert [l['seq'] for l in a.lots] == list(range(1, len(a.lots) + 1))


def test_sold_players_are_never_relisted(sc, KN):
    a, _ = run_one(sc, 4, KN, 'catalogue')
    sold = [l['pid'] for l in a.lots if l['winner']]
    assert len(sold) == len(set(sold))


def test_nominated_lots_are_in_catalogue_order_within_a_round(sc, KN):
    a, _ = run_one(sc, 5, KN, 'catalogue')
    for ph in {l['phase'] for l in a.lots if l['phase'] != 'main'}:
        keys = [(l['set_no'], l['list_no']) for l in a.lots if l['phase'] == ph]
        assert keys == sorted(keys)
        assert all(l['nominated_by'] for l in a.lots if l['phase'] == ph)


def test_hot_cold_interest_reduces_main_phase_sales(sc, KN):
    on = [len([1 for l in run_one(sc, s, KN, 'catalogue')[0].lots if l['phase'] == 'main' and l['winner']]) for s in range(3)]
    import dataclasses
    off_kn = dataclasses.replace(KN, use_interest=False)
    off = [len([1 for l in run_one(sc, s, off_kn, 'catalogue')[0].lots if l['phase'] == 'main' and l['winner']]) for s in range(3)]
    assert sum(on) < sum(off)


def test_same_seed_same_result(sc, KN):
    a = summarize(run_one(sc, 9, KN, 'catalogue')[0]); b = summarize(run_one(sc, 9, KN, 'catalogue')[0])
    assert a == b
