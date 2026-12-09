"""The auction engine. It is the only code that changes money or squads.

Money is an integer number of lakh (1 crore = 100 lakh). Every bid, from a CPU or a human, goes through
`Auction.legal`, so no controller can overspend, break squad limits, or buy a player twice.

Lot mechanics (English ascending auction): the opening bid is the base price. A team that is not the current
leader may raise to the next rung of the increment ladder if the move is legal and its controller says yes.
Ties between teams that all want to bid are broken by the auction's seeded RNG. The leader after the last
raise wins at the price of that bid.
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol


@dataclass(frozen=True)
class Player:
    pid: str
    name: str
    base: int                      # lakh
    overseas: bool
    role: str                      # batter / allrounder / bowler / unknown
    anchor: float = 0.0            # model estimate of price in crore if sold
    p_sold: float = 0.2            # model probability of being bought
    set_no: int = 0                # catalogue set number (published list)
    set_code: str = ''             # catalogue set code, e.g. BA1, UAL10
    list_no: int = 0               # catalogue serial number (not the live nomination order)
    category: str = ''             # batter / allrounder / wk / pace / spin, from the set code
    form: float = 0.0              # five-season track-record index in [-1, 1] (src/sim/form.py)
    meta: dict = field(default_factory=dict, compare=False, hash=False)


@dataclass(frozen=True)
class Rules:
    min_squad: int = 18
    max_squad: int = 25
    max_overseas: int = 8
    increments: tuple = ((0, 5), (100, 10), (200, 20))     # (price >= x lakh) -> step in lakh
    recall_rounds: int = 1

    def step(self, price: int) -> int:
        s = self.increments[0][1]
        for lo, st in self.increments:
            if price >= lo: s = st
        return s

    def next_price(self, price: int) -> int:
        return price + self.step(price)

    def on_ladder(self, price: int, base: int) -> bool:
        p = base
        while p < price: p = self.next_price(p)
        return p == price


@dataclass
class Team:
    tid: str
    purse: int                     # lakh
    squad: List[dict]              # {'name','role','overseas'}; bought players are appended
    bought: List[tuple] = field(default_factory=list)       # (Player, price)
    spent: int = 0

    def size(self): return len(self.squad)
    def n_overseas(self): return sum(1 for p in self.squad if p['overseas'])
    def role_count(self, role): return sum(1 for p in self.squad if p['role'] == role)


class Controller(Protocol):
    """A bot or a human. Must only read public information from `view`."""
    def begin_lot(self, view: "View", player: Player) -> None: ...
    def wants(self, view: "View", player: Player, price: int) -> bool: ...
    def observe(self, view: "View", player: Player, winner: Optional[str], price: Optional[int]) -> None: ...
    def nominate(self, view: "View", eligible: List[Player], cap: int) -> List[str]: ...      # pids, at most cap


class View:
    """Everything a team in the room could see (purses, squads, sold results, who is still to come)."""
    def __init__(self, a: "Auction"): self._a = a
    teams = property(lambda s: s._a.teams)
    rules = property(lambda s: s._a.rules)
    leader = property(lambda s: s._a.leader)
    price = property(lambda s: s._a.price)
    results = property(lambda s: s._a.results)          # list of (Player, winner or None, price or None)
    round_no = property(lambda s: s._a.round_no)
    phase = property(lambda s: s._a.phase)
    floor_on = property(lambda s: s._a.floor_on or (s._a.rounds is None and s._a.round_no >= 2))
    def unsold_set(self): return self._a.unsold_ids
    pool = property(lambda s: s._a.all_players)
    def status(self, pid): return self._a.status(pid)          # 'upcoming' (later in this phase), 'fresh' (never put up), 'unsold', 'sold', 'current'
    def owner_of(self, pid): return self._a.owner.get(pid)
    def upcoming(self) -> List[Player]: return list(self._a.upcoming)        # still to be put up in this round (order known to the room)
    def remaining(self) -> List[Player]: return [p for p in self._a.pending if p.pid not in self._a.owner]
    def legal(self, tid, player, price): return self._a.legal(tid, player, price)
    def max_legal_price(self, tid, player): return self._a.max_legal_price(tid, player)


@dataclass(frozen=True)
class Round:
    """A nomination round after the main set-by-set phase (accelerated or recall)."""
    name: str
    source: str = 'remaining_and_unsold'      # remaining | unsold | remaining_and_unsold
    per_team: int = 10
    fill_floor: bool = False


class Auction:
    def __init__(self, players: List[Player], teams: List[Team], controllers: Dict[str, Controller],
                 rules: Rules = Rules(), seed: int = 0, rounds: Optional[List[Round]] = None, all_players: Optional[List[Player]] = None):
        """`players` is the main-phase nomination order. With `rounds` set, the auction runs in phases: main sets, then each
        nomination round in turn (teams nominate remaining or previously unsold players, run in catalogue order).
        Without `rounds` it behaves as before (one pass, then recall of unsold players at base price)."""
        self.rounds = rounds; self.phase = 'main'; self.floor_on = False
        self.all_players = list(all_players if all_players is not None else players)
        self.auctioned: set = set(); self.unsold_ids: set = set(); self.lots: List[dict] = []; self.seq = 0; self.nominated_by: Dict[str, List[str]] = {}
        self.cur: Optional[Player] = None
        self.rules = rules; self.rng = random.Random(seed)
        self.teams: Dict[str, Team] = {t.tid: t for t in teams}
        self.ctl = controllers
        self.order = list(players); self.pending: List[Player] = list(players)
        self.owner: Dict[str, str] = {}; self.sold_price: Dict[str, int] = {}
        self.unsold: List[Player] = []
        self.leader: Optional[str] = None; self.price: Optional[int] = None
        self.results: List[tuple] = []
        self.log: List[dict] = []
        self.start_purse = {t.tid: t.purse for t in teams}
        self.view = View(self)
        self._minb: Dict[str, int] = {}
        self.upcoming: List[Player] = []
        self.round_no = 1

    # ---------------------------------------------------------------- legality
    def _min_base_others(self, player: Player, overseas_ok: bool) -> int:
        key = (player.pid, overseas_ok)
        if key not in self._minb:
            c = [p.base for p in self.pending if p.pid != player.pid and p.pid not in self.owner and (overseas_ok or not p.overseas)]
            self._minb[key] = min(c) if c else 0
        return self._minb[key]

    def legal(self, tid: str, player: Player, price: int):
        t = self.teams[tid]; r = self.rules
        if player.pid in self.owner: return False, 'already sold'
        if price < player.base: return False, 'below base price'
        if not r.on_ladder(price, player.base): return False, 'not on the increment ladder'
        if t.size() >= r.max_squad: return False, 'squad full'
        if player.overseas and t.n_overseas() >= r.max_overseas: return False, 'overseas limit'
        if price > t.purse: return False, 'not enough purse'
        short = max(0, r.min_squad - (t.size() + 1))
        if short:
            cheapest = self._min_base_others(player, t.n_overseas() + (1 if player.overseas else 0) < r.max_overseas)
            if t.purse - price < short * cheapest: return False, 'would leave too little to reach the minimum squad'
        return True, ''

    def max_legal_price(self, tid: str, player: Player) -> int:
        """Highest price on the ladder this team could legally bid for the player (0 if none)."""
        t = self.teams[tid]; r = self.rules
        if not self.legal(tid, player, player.base)[0]: return 0
        p = player.base; best = p
        while True:
            q = r.next_price(p)
            if q > t.purse or not self.legal(tid, player, q)[0]: return best
            p = best = q

    # ---------------------------------------------------------------- one lot
    def run_lot(self, player: Player):
        self.leader, self.price = None, None; self._minb = {}
        for c in self.ctl.values(): c.begin_lot(self.view, player)
        bids = []; p = player.base
        while True:
            cands = sorted(tid for tid in self.teams if tid != self.leader and self.legal(tid, player, p)[0]
                           and self.ctl[tid].wants(self.view, player, p))
            if not cands: break
            tid = self.rng.choice(cands)
            self.leader, self.price = tid, p; bids.append((tid, p))
            p = self.rules.next_price(p)
        winner, price = self.leader, self.price
        self.log.append(dict(pid=player.pid, bids=bids, winner=winner, price=price))
        if winner is not None:
            t = self.teams[winner]
            ok, why = self.legal(winner, player, price); assert ok, why      # belt and braces: engine re-checks the final sale
            t.purse -= price; t.spent += price
            t.squad.append(dict(name=player.name, role=player.role, overseas=player.overseas)); t.bought.append((player, price))
            self.owner[player.pid] = winner; self.sold_price[player.pid] = price
        self.results.append((player, winner, price))
        for c in self.ctl.values(): c.observe(self.view, player, winner, price)
        self.leader, self.price = None, None
        return winner, price

    def anyone_can_buy(self) -> bool:
        pend = [p for p in self.pending if p.pid not in self.owner]
        if not pend: return False
        mb = min(p.base for p in pend)
        return any(t.size() < self.rules.max_squad and t.purse >= mb for t in self.teams.values())

    # ---------------------------------------------------------------- phased auction
    def status(self, pid: str) -> str:
        if pid in self.owner: return 'sold'
        if self.cur is not None and self.cur.pid == pid: return 'current'
        if any(p.pid == pid for p in self.upcoming): return 'upcoming'
        if pid in self.unsold_ids: return 'unsold'
        return 'fresh'

    def _lot(self, p: Player):
        self.cur = p; self.seq += 1
        nb = list(self.nominated_by.get(p.pid, []))
        w, price = self.run_lot(p)
        self.auctioned.add(p.pid)
        if w is None: self.unsold_ids.add(p.pid)
        else: self.unsold_ids.discard(p.pid)
        self.lots.append(dict(seq=self.seq, pid=p.pid, set_no=p.set_no, set_code=p.set_code, list_no=p.list_no, phase=self.phase, winner=w, price=price, nominated_by=nb))
        self.cur = None

    def _source_ok(self, p: Player, source: str) -> bool:
        un = p.pid in self.unsold_ids; fresh = p.pid not in self.auctioned
        return (source == 'unsold' and un) or (source == 'remaining' and fresh) or (source == 'remaining_and_unsold' and (un or fresh))

    def run_phased(self):
        self.pending = list(self.all_players); byid = {p.pid: p for p in self.all_players}
        main = list(self.order); self.phase = 'main'; self.round_no = 1; self.floor_on = False
        for i, p in enumerate(main):
            self.upcoming = main[i + 1:]
            if not self.anyone_can_buy(): break
            self._lot(p)
        self.upcoming = []
        for ri, rd in enumerate(self.rounds):
            if not self.anyone_can_buy(): break
            self.phase = rd.name; self.round_no = ri + 2; self.floor_on = rd.fill_floor
            elig = [p for p in self.all_players if p.pid not in self.owner and self._source_ok(p, rd.source)]
            ok_ids = {p.pid for p in elig}; noms: Dict[str, List[str]] = {}
            for tid in sorted(self.teams):
                nom = getattr(self.ctl[tid], 'nominate', None)
                picks = nom(self.view, list(elig), rd.per_team) if nom else []
                seen = set()
                for pid in picks[:rd.per_team]:
                    if pid in seen or pid not in ok_ids: continue
                    if not self.legal(tid, byid[pid], byid[pid].base)[0]: continue          # a team that could not open the bidding cannot nominate
                    seen.add(pid); noms.setdefault(pid, []).append(tid)
            queue = sorted((byid[pid] for pid in noms), key=lambda p: (p.set_no, p.list_no))
            self.nominated_by = noms
            for i, p in enumerate(queue):
                self.upcoming = queue[i + 1:]
                if not self.anyone_can_buy(): break
                self._lot(p)
            self.upcoming = []
        self.unsold = [p for p in self.all_players if p.pid not in self.owner]
        return self

    # ---------------------------------------------------------------- whole auction
    def run(self):
        if self.rounds is not None: return self.run_phased()
        todo = list(self.order)
        for rnd in range(1 + self.rules.recall_rounds):
            missed = []; self.round_no = rnd + 1
            for i, p in enumerate(todo):
                self.upcoming = todo[i + 1:]
                if not self.anyone_can_buy(): missed.append(p); continue
                w, _ = self.run_lot(p)
                if w is None: missed.append(p)
            for c in self.ctl.values():
                if hasattr(c, 'new_round'): c.new_round(self.view, rnd + 1)
            todo = missed; self.upcoming = []
            self.pending = list(todo)
            if not todo: break
        self.unsold = todo
        return self
