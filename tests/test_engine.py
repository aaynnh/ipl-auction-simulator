"""Engine and bot invariants. Run from the project root: python -m pytest tests -q"""
import dataclasses
import pytest
from src.sim.engine import Auction, Player, Rules, Team
from src.sim.scenario import Scenario
from src.sim.bots import Knobs, World, make_bots, calibrate_K, DELTA
from src.sim.run import run_one, summarize


def P(pid, base=30, ov=False, role='batter', **kw): return Player(pid, pid, base, ov, role, **kw)
def T(tid, purse, squad_n=0, ov_n=0):
    sq = [dict(name=f'{tid}{i}', role='batter', overseas=i < ov_n) for i in range(squad_n)]
    return Team(tid, purse, sq)


class Always:
    def __init__(self, cap): self.cap = cap
    def begin_lot(self, v, p): pass
    def wants(self, v, p, price): return price <= self.cap
    def observe(self, *a): pass


def test_ladder_and_increments():
    r = Rules()
    assert [r.step(x) for x in (30, 95, 100, 195, 200, 1000)] == [5, 5, 10, 10, 20, 20]
    assert r.next_price(95) == 100 and r.next_price(190) == 200
    assert r.on_ladder(120, 100) and not r.on_ladder(125, 100) and not r.on_ladder(205, 200)


def test_second_price_logic_and_winner():
    a = Auction([P('x', 200)], [T('A', 5000, 10), T('B', 5000, 10)], {'A': Always(1000), 'B': Always(700)}, seed=1).run()
    assert a.owner['x'] == 'A'
    assert 700 <= a.sold_price['x'] <= 720            # pays one rung above the runner-up's limit, on the ladder
    assert a.teams['A'].purse == 5000 - a.sold_price['x']


def test_unsold_when_nobody_bids_and_recall():
    a = Auction([P('x')], [T('A', 5000, 10)], {'A': Always(0)}, seed=1).run()
    assert 'x' not in a.owner and [p.pid for p in a.unsold] == ['x']


def test_recall_round_sells_at_changed_demand():
    class Late(Always):
        def wants(self, v, p, price): return v.round_no >= 2 and price <= 30
    a = Auction([P('x')], [T('A', 5000, 10)], {'A': Late(0)}, seed=1).run()
    assert a.owner['x'] == 'A' and a.sold_price['x'] == 30 and not a.unsold


def test_cannot_overspend_or_exceed_squad_or_overseas():
    rules = Rules(min_squad=2, max_squad=3, max_overseas=1)
    pl = [P('a', ov=True), P('b', ov=True), P('c'), P('d'), P('e')]
    a = Auction(pl, [T('A', 100, 0)], {'A': Always(10 ** 6)}, rules, seed=2).run()
    t = a.teams['A']
    assert t.purse >= 0 and t.size() <= 3 and t.n_overseas() <= 1
    assert t.size() == 3 and t.n_overseas() == 1          # takes the first overseas, never a second one


def test_reserve_for_minimum_squad():
    # purse 100, needs 3 more players at >=30 each: 100 - price >= 2 * 30 after the first buy, so price <= 40
    rules = Rules(min_squad=3, max_squad=25, max_overseas=8)
    a = Auction([P('a'), P('b'), P('c'), P('d')], [T('A', 100, 0)], {'A': Always(10 ** 6)}, rules, seed=3)
    ok, _ = a.legal('A', a.order[0], 40); assert ok
    ok, why = a.legal('A', a.order[0], 45); assert not ok and 'minimum squad' in why
    a.run()
    assert a.teams['A'].size() >= 3 and a.teams['A'].purse >= 0


def test_illegal_prices_rejected():
    a = Auction([P('x', 100)], [T('A', 5000, 5)], {'A': Always(0)})
    x = a.order[0]
    assert not a.legal('A', x, 95)[0]       # below base
    assert not a.legal('A', x, 105)[0]      # off the ladder
    assert a.legal('A', x, 110)[0]
    assert not a.legal('A', x, 6000)[0]     # more than purse


def test_player_owned_once_and_money_conserved():
    sc = Scenario()
    for seed in range(8):
        a, _ = run_one(sc, seed, Knobs(K=calibrate_K(sc.players, sc.teams(), sc.rules, DELTA)))
        owners = [p.pid for t in a.teams.values() for p, _ in t.bought]
        assert len(owners) == len(set(owners)) == len(a.owner)
        for t in a.teams.values():
            assert t.purse >= 0 and t.size() <= sc.rules.max_squad and t.n_overseas() <= sc.rules.max_overseas
            assert t.purse + t.spent == a.start_purse[t.tid]
            for p, price in t.bought:
                assert price >= p.base and sc.rules.on_ladder(price, p.base)
            assert t.spent == sum(pr for _, pr in t.bought)
        # a team that is below the minimum squad can only be so because nothing it could afford was left
        assert sum(t.spent for t in a.teams.values()) == sum(a.sold_price.values())


def test_deterministic_replay():
    sc = Scenario(); kn = Knobs(K=0.5)
    s1 = summarize(run_one(sc, 11, kn)[0]); s2 = summarize(run_one(sc, 11, kn)[0]); s3 = summarize(run_one(sc, 12, kn)[0])
    assert s1 == s2 and s1 != s3


def test_bots_never_see_real_outcomes():
    sc = Scenario(); kn = Knobs(K=0.5)
    base = summarize(run_one(sc, 5, kn)[0])
    for p in sc.players: p.meta.update(actual_status='unsold', actual_buyer='', actual_price=None)
    changed = summarize(run_one(sc, 5, kn)[0])
    assert base == changed


def test_nomination_order_is_a_permutation_and_base_descending_by_tier():
    sc = Scenario(); o = sc.nomination_order(3)
    assert sorted(p.pid for p in o) == sorted(p.pid for p in sc.players)
    tiers = [0 if p.base >= 150 else 1 if p.base >= 100 else 2 if p.base >= 50 else 3 for p in o]
    assert tiers == sorted(tiers)


def test_scenario_matches_verified_inputs():
    sc = Scenario(); ts = sc.teams()
    assert len(sc.players) == 352 and len(ts) == 10
    assert sum(t.purse for t in ts) == 23755
    assert sum(sc.rules.max_squad - t.size() for t in ts) == 77


def test_human_controller_scripted_session():
    from src.sim.play import Human, final_report
    sc = Scenario(); kn = Knobs(K=0.5, fill_override=25)
    teams = sc.teams(); world = World(sc.players, 3, kn); ctl = make_bots([t.tid for t in teams], world, 3)
    answers = iter(['b', 'm 5', 'x'])                      # bid once, set a 5 crore max once, then pass on everyone
    out = []
    h = Human('RCB', sc.rules, inp=lambda prompt: next(answers, ''), out=out.append)
    ctl['RCB'] = h
    a = Auction(sc.nomination_order(3), teams, ctl, sc.rules, seed=3).run()
    t = a.teams['RCB']
    assert t.purse >= 0 and t.purse + t.spent == a.start_purse['RCB']
    final_report(a, 'RCB', sc, out=out.append)
    assert any('FINAL' in str(l) for l in out)


def test_human_cannot_bypass_legality():
    class Cheater(Always):
        def wants(self, v, p, price): return True               # tries to bid on everything at any price
    rules = Rules(min_squad=2, max_squad=3, max_overseas=1)
    a = Auction([P(str(i), 100, ov=i % 2 == 0) for i in range(8)], [T('H', 250, 0)], {'H': Cheater(0)}, rules, seed=1).run()
    t = a.teams['H']
    assert t.purse >= 0 and t.size() <= 3 and t.n_overseas() <= 1
