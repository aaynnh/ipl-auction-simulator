"""Play the 2026 mini-auction in the terminal against nine CPU teams.

    python -m src.sim.play --team RCB --seed 7

Every bid you make goes through the same legality checks as the CPUs' (purse, minimum-squad reserve, squad size,
overseas cap, increment ladder). The CPUs never see real 2026 prices; neither do you, until the end.
"""
from __future__ import annotations
import argparse, json, random, sys
from .scenario import Scenario
from .engine import Auction, Player
from .bots import Knobs, World, make_bots, calibrate_K, DELTA

HELP = """  Enter or p   pass on this player
  b            bid the price shown
  m 12.5       bid automatically up to 12.5 crore (stops when the price goes above it)
  s            skip: pass on everything until a player worth at least your skip level (or base >= 1 cr) comes up
  x            pass on everyone from now on (the CPUs finish the auction)
  ?            this help"""


def cr(l): return f'{l / 100:.2f} cr' if l >= 100 else f'{l} lakh'


class Human:
    def __init__(self, tid, rules, skip_level=2.0, hints=True, inp=input, out=print):
        self.tid, self.rules, self.skip_level, self.hints = tid, rules, skip_level, hints
        self.inp, self.out = inp, out
        self.skip = False; self.quit = False; self.cap = None; self.passed = False; self.lot_no = 0
        self.log = []

    # ---- helpers
    def _interesting(self, p: Player): return p.anchor >= self.skip_level or p.base >= 100

    def _status(self, view):
        t = view.teams[self.tid]
        roles = {r: t.role_count(r) for r in ('batter', 'allrounder', 'bowler')}
        return (f'you {self.tid}: purse {cr(t.purse)}, squad {t.size()}/{self.rules.max_squad} (min {self.rules.min_squad}), '
                f'overseas {t.n_overseas()}/{self.rules.max_overseas}, bat {roles["batter"]} / ar {roles["allrounder"]} / bowl {roles["bowler"]}')

    def begin_lot(self, view, player):
        self.lot_no += 1; self.cap = None; self.passed = False
        if self.quit: self.passed = True; return
        if self.skip and not self._interesting(player): self.passed = True; return
        if self.skip: self.skip = False
        ok, why = view.legal(self.tid, player, player.base)
        self.out(f'\n--- lot {self.lot_no}: {player.name} | {player.role}{" | overseas" if player.overseas else ""} | base {cr(player.base)}')
        if self.hints:
            self.out(f'    model estimate if sold: {player.anchor:.2f} cr; chance of selling at all: {player.p_sold:.0%}'
                     f'{"" if player.meta.get("history") else "; no IPL history in the data"}')
        self.out('    ' + self._status(view))
        if not ok:
            self.out(f'    you cannot bid: {why}'); self.passed = True

    def wants(self, view, player, price):
        if self.passed: return False
        if self.cap is not None:
            if price <= self.cap: return True
            self.passed = True; self.out(f'    your max {cr(self.cap)} reached; out at {cr(price)}'); return False
        lead = view.leader
        while True:
            who = f'{lead} leads at {cr(view.price)}' if lead else 'opening bid'
            try:
                a = self.inp(f'    {who}. Your bid would be {cr(price)}  [Enter pass | b bid | m <cr> max | s | x | ?] > ').strip().lower()
            except EOFError:
                a = 'x'
            if a in ('', 'p'): self.passed = True; return False
            if a == 'b': self.log.append(('bid', player.pid, price)); return True
            if a.startswith('m'):
                try:
                    c = int(round(float(a.split()[1]) * 100))
                except (IndexError, ValueError):
                    self.out('    usage: m 12.5'); continue
                if c < price: self.out(f'    that is below the price shown ({cr(price)})'); continue
                self.cap = c; self.log.append(('max', player.pid, c)); return True
            if a == 's': self.skip = True; self.passed = True; self.out(f'    skipping to the next player worth >= {self.skip_level} cr'); return False
            if a == 'x': self.quit = True; self.passed = True; return False
            self.out(HELP)

    def observe(self, view, player, winner, price):
        if winner is None:
            if not (self.skip or self.quit): self.out(f'    unsold: {player.name}')
            return
        line = f'    SOLD {player.name} -> {winner} for {cr(price)}' + ('   <-- YOU' if winner == self.tid else '')
        if winner == self.tid or not (self.skip or self.quit) or price >= 200: self.out(line)

    def new_round(self, view, rnd):
        if rnd == 1: self.out('\n=== first pass over; unsold players come back once at their base price ===')

    def nominate(self, view, eligible, cap):
        """Nomination round: pick up to `cap` players by number from the eligible list (blank line = none)."""
        legal = [p for p in eligible if view.legal(self.tid, p, p.base)[0]] if hasattr(view, 'legal') else list(eligible)
        legal.sort(key=lambda p: -p.anchor)
        self.out(f'\n=== nomination round: choose up to {cap} players (best model values first) ===')
        for i, p in enumerate(legal[:60]): self.out(f'  {i:2d}  {p.name:26s} {p.role:10s} {p.set_code:5s} base {cr(p.base)}')
        try: raw = self.inp('numbers separated by spaces, "a" = auto top picks, blank = none > ').strip()
        except EOFError: raw = ''
        if raw == 'a': return [p.pid for p in legal[:cap]]
        out = []
        for tok in raw.replace(',', ' ').split():
            if tok.isdigit() and int(tok) < len(legal[:60]): out.append(legal[int(tok)].pid)
        return out[:cap]


def final_report(a: Auction, human: str, sc: Scenario, out=print):
    out('\n=========== FINAL ===========')
    for tid in sorted(a.teams):
        t = a.teams[tid]
        out(f'{tid:5s} bought {len(t.bought):2d}  spent {t.spent / 100:6.2f} cr  purse left {t.purse / 100:6.2f}  squad {t.size()}  overseas {t.n_overseas()}{"   <-- YOU" if tid == human else ""}')
    t = a.teams[human]
    out(f'\nYour buys ({human}):')
    tot_model = 0.0
    for p, pr in sorted(t.bought, key=lambda x: -x[1]):
        tot_model += p.anchor
        out(f'  {p.name:28s} {p.role:10s} {"OS" if p.overseas else "  "}  paid {pr / 100:6.2f} cr   model {p.anchor:5.2f} cr')
    out(f'  total paid {t.spent / 100:.2f} cr vs model value {tot_model:.2f} cr; squad {t.size()}' + ('' if t.size() >= sc.rules.min_squad else f'   (below the minimum of {sc.rules.min_squad})'))
    real = [(p.name, p.meta['actual_price']) for p in sc.players if p.meta['actual_status'] == 'sold' and p.meta['actual_buyer'] == human]
    if real:
        out(f'\nWhat {human} really did in 2026: spent {sum(x[1] for x in real) / 100:.2f} cr on {len(real)} players')
        for n, pr in sorted(real, key=lambda x: -x[1]): out(f'  {n:28s} {pr / 100:6.2f} cr')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--team', required=True, help='CSK DC GT KKR LSG MI PBKS RCB RR SRH')
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--skip-level', type=float, default=2.0, help='when skipping, stop at players with model value >= this many crore')
    ap.add_argument('--no-hints', action='store_true', help='hide the model estimate')
    ap.add_argument('--log', default=None, help='write the full lot-by-lot record here (json)')
    args = ap.parse_args(argv)
    sc = Scenario()
    team = args.team.upper()
    if team not in {t.tid for t in sc.teams()}: sys.exit(f'unknown team {team}')
    seed = args.seed if args.seed is not None else random.randrange(10 ** 6)
    print(f'IPL 2026 mini-auction, you are {team}. Seed {seed} (use --seed {seed} to replay the same room).')
    K = calibrate_K(sc.players, sc.teams(), sc.rules, DELTA)
    knobs = Knobs(K=K, use_interest=True, lookahead=True, seg_sigma=True, sigma_scale=0.9, fill_override=25)        # row E of reports/SIM_VALIDATION_2026.md
    teams = sc.teams(); world = World(sc.players, seed, knobs)
    ctl = make_bots([t.tid for t in teams], world, seed)
    human = Human(team, sc.rules, args.skip_level, not args.no_hints)
    ctl[team] = human
    print('\n' + human._status(type('V', (), {'teams': {t.tid: t for t in teams}})()))
    print(HELP)
    a = Auction(sc.nomination_order(seed, 'catalogue'), teams, ctl, sc.rules, seed=seed, rounds=sc.rounds(), all_players=sc.players).run()
    final_report(a, team, sc)
    if args.log:
        json.dump(dict(seed=seed, team=team, log=a.log, human=human.log), open(args.log, 'w'))
    return a


if __name__ == '__main__':
    main()
