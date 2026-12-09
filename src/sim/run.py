"""Headless runs: many seeded auctions of one scenario."""
from __future__ import annotations
import copy, math
from dataclasses import replace
from .scenario import Scenario
from .engine import Auction
from .bots import Knobs, World, make_bots, calibrate_K


def run_one(sc: Scenario, seed: int, knobs: Knobs, order_mode: str = 'tier'):
    teams = sc.teams()
    order = sc.nomination_order(seed, order_mode)
    world = World(sc.players, seed, knobs)
    bots = make_bots([t.tid for t in teams], world, seed)
    if order_mode == 'catalogue':          # phased auction: main sets, then nomination rounds
        a = Auction(order, teams, bots, sc.rules, seed=seed, rounds=sc.rounds(), all_players=sc.players).run()
    else:
        a = Auction(order, teams, bots, sc.rules, seed=seed).run()
    return a, bots


def summarize(a):
    return dict(
        sold={pid: (a.owner[pid], a.sold_price[pid]) for pid in a.owner},
        phase_sold={ph: sum(1 for l in a.lots if l['phase'] == ph and l['winner']) for ph in sorted({l['phase'] for l in a.lots})},
        phase_lots={ph: sum(1 for l in a.lots if l['phase'] == ph) for ph in sorted({l['phase'] for l in a.lots})},
        spent={t.tid: t.spent for t in a.teams.values()},
        final_size={t.tid: t.size() for t in a.teams.values()},
        overseas={t.tid: t.n_overseas() for t in a.teams.values()},
        purse_left={t.tid: t.purse for t in a.teams.values()},
    )


def run_many(sc: Scenario, seeds, knobs: Knobs, order_mode: str = 'tier'):
    return [summarize(run_one(sc, s, knobs, order_mode)[0]) for s in seeds]
