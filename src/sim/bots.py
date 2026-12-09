"""CPU teams. Each bot turns public information plus its own seeded private view into a ceiling price for the lot.

ceiling (crore) = K * heat^eta * m_i * need * budget * persona * exp(common_shock_i + private_noise_{t,i})
  m_i      market value = model price if sold, shifted by how likely the model thinks the player is to be bought
  heat     what sold prices so far say about the league (public, shrunk toward 1)
  need     role gaps in this team's squad
  budget   purse per open slot, relative to the league
  persona  star-chaser / value-hunter / balanced / depth
Everything random is seeded from (seed, team, player), so a run replays exactly.
"""
from __future__ import annotations
import csv, math, random, hashlib
from pathlib import Path
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional
from .engine import Player

# Demand shift per unit of logit(P(sold)). History says the price of a player who sells hardly depends on how likely he was to sell:
# slope 0.04 (s.e. 0.02) on 834 out-of-fold sales, 2013-2025 (reports/STAGE2B_SEASONS.md). 0.35, my first guess, inflated likely sellers about four times over.
DELTA = 0.05
ROLE_TARGET = {'batter': 8, 'allrounder': 7, 'bowler': 9}       # of a 25-man squad (the rest is unknown / wicketkeepers)
PERSONAS = {
    #              star tilt, need strength, fill target, private-noise multiplier
    'star':     dict(tilt=+0.15, need=0.6, fill=22, noise=1.15, save=0.7, formw=0.04),
    'value':    dict(tilt=-0.12, need=0.8, fill=23, noise=0.85, save=0.25, formw=0.12),
    'balanced': dict(tilt=0.0,   need=1.0, fill=24, noise=1.0, save=0.45, formw=0.08),
    'depth':    dict(tilt=-0.05, need=1.6, fill=25, noise=1.0, save=0.2, formw=0.05),
}


@dataclass(frozen=True)
class Knobs:
    K: float = 1.0                  # league scale; set by closed-economy calibration if left at None via calibrate()
    form: float = 1.0               # strength of the track-record tilt (multiplies each persona's formw); 0 switches it off
    delta: float = DELTA             # demand shift per unit of logit(p_sold) above the pool average
    gamma: float = 0.5              # how strongly purse per open slot moves a team's bids
    eta: float = 0.5                # how much the observed price level (heat) moves bids
    heat_n: float = 10.0            # prior weight (lots) on heat = 1
    sigma_common: float = 0.60      # hype shock every team sees (heavy tailed)
    sigma_private: float = 0.35     # team-specific disagreement
    use_need: bool = True
    use_budget: bool = True
    use_heat: bool = True
    use_persona: bool = True
    soft_reserve: bool = True
    use_interest: bool = False      # each player is hot (somebody will pay at least the base price) or cold (nobody will), drawn with the model's P(sold)
    hot_slack: float = 0.2
    cold_gap: float = 0.9
    seg_sigma: bool = False         # noise scale depends on the player's price level (from out-of-fold residuals before 2026)
    sigma_scale: float = 0.9
    lookahead: bool = False         # bots account for upcoming alternatives and for a star still to come
    look_phi: float = 0.22
    look_psi: float = 0.10
    taste: float = 0.0              # strength of franchise tastes learned from 2022-2025 auctions (0 = off)
    fill_override: Optional[int] = None     # if set, every team tries to fill its squad to this size


def load_tastes():
    f = Path(__file__).resolve().parents[2] / 'config' / 'team_tastes.csv'
    if not f.exists(): return {}
    return {r['team']: {k[5:]: float(v) for k, v in r.items() if k.startswith('tilt_')} for r in csv.DictReader(open(f))}


# spread (sd of log price around the model price) by model price level, measured on out-of-fold errors, auctions 2013-2025
SIGMA_PTS = [(0.4, 1.03), (0.75, 0.96), (1.5, 0.85), (3.0, 0.71), (6.0, 0.67)]


def sigma_at(anchor_cr):
    x = math.log(max(anchor_cr, 1e-3))
    pts = [(math.log(a), s) for a, s in SIGMA_PTS]
    if x <= pts[0][0]: return pts[0][1]
    if x >= pts[-1][0]: return pts[-1][1]
    for (x0, s0), (x1, s1) in zip(pts, pts[1:]):
        if x0 <= x <= x1: return s0 + (s1 - s0) * (x - x0) / (x1 - x0)


def logit(p): return math.log(p / (1 - p))


def _u(seed, *key):
    h = hashlib.blake2b(('|'.join(map(str, (seed,) + key))).encode(), digest_size=8).digest()
    return random.Random(int.from_bytes(h, 'big'))


def common_shock(seed, pid, sigma):
    """Heavy-tailed (Student t, 4 df, unit variance) hype factor shared by all teams."""
    r = _u(seed, 'common', pid)
    z = r.gauss(0, 1); chi = sum(r.gauss(0, 1) ** 2 for _ in range(4))
    t = z / math.sqrt(chi / 4) / math.sqrt(2)
    return sigma * max(-2.5, min(t, 3.0))


class World:
    """Per-run shared, seeded randomness plus the pool-level constants every bot knows."""
    def __init__(self, players: List[Player], seed: int, knobs: Knobs):
        self.seed = seed; self.k = knobs
        self.qbar = sum(logit(p.p_sold) for p in players) / len(players)
        self.sig_c = {p.pid: (0.67 * knobs.sigma_scale * sigma_at(p.anchor) if knobs.seg_sigma else knobs.sigma_common) for p in players}
        self.sig_p = {p.pid: (0.39 * knobs.sigma_scale * sigma_at(p.anchor) if knobs.seg_sigma else knobs.sigma_private) for p in players}
        self.shock = {p.pid: common_shock(seed, p.pid, self.sig_c[p.pid]) for p in players}
        self.hot = {}
        self.m = {p.pid: p.anchor * math.exp(knobs.delta * (logit(p.p_sold) - self.qbar)) for p in players}
        if knobs.use_interest:
            for p in players:
                hot = _u(seed, 'interest', p.pid).random() < p.p_sold
                self.hot[p.pid] = hot
                lb = math.log(max(p.base / 100.0, 1e-3) / max(knobs.K * self.m[p.pid], 1e-6))        # shock at which the typical team's ceiling equals the base price
                self.shock[p.pid] = max(self.shock[p.pid], lb - knobs.hot_slack) if hot else min(self.shock[p.pid], lb - knobs.cold_gap)
        self.tastes = load_tastes() if knobs.taste else {}
        self.m = {p.pid: p.anchor * math.exp(knobs.delta * (logit(p.p_sold) - self.qbar)) for p in players}


class Bot:
    def __init__(self, tid: str, world: World, persona: str):
        self.tid, self.w, self.persona_name = tid, world, persona
        self.persona = PERSONAS[persona] if world.k.use_persona else PERSONAS['balanced']
        self.heat_log = 0.0; self.heat_w = 0.0              # running mean of log(realised / predicted)
        self.ceiling = 0; self.explain = {}

    # public-information update after each lot
    def observe(self, view, player, winner, price):
        if winner is None or price is None: return
        pred = self.w.k.K * self.w.m[player.pid]
        if pred > 0:
            self.heat_log += math.log(max(price, 1) / 100.0 / pred); self.heat_w += 1

    def new_round(self, view, rnd): pass

    def _heat(self):
        k = self.w.k
        if not k.use_heat: return 1.0
        return math.exp(k.eta * self.heat_log / (self.heat_w + k.heat_n))

    def fill_target(self):
        f = self.w.k.fill_override
        return f if f is not None else self.persona['fill']

    # ---- what the room can see about the rest of the auction
    def _future(self, view):
        ups = {p.pid for p in view.upcoming()}; uns = view.unsold_set()
        out = []
        for q in view.pool:
            if view.owner_of(q.pid) is not None: continue
            out.append((q, 1.0 if q.pid in ups else 0.8 if q.pid in uns else 0.6))
        return out

    def _lookahead(self, view, player, t, ceil_cr, future):
        """Account for what is still to come. (1) Substitutes: comparable players of the same role and nationality type still
        available in upcoming sets, unsold, or not yet put up; plentiful substitutes lower what the team will pay now,
        thin supply when the team has a gap raises it. (2) Saving for a star: a team that rates a much bigger name still to
        come keeps part of its purse for him."""
        k, w = self.w.k, self.w
        r = view.rules
        gap = ROLE_TARGET.get(player.role, 6) - t.role_count(player.role)
        n_need = max(1, gap); m_i = w.m[player.pid]
        rivals = sum(1 for x in view.teams.values() if x.tid != self.tid and ROLE_TARGET.get(player.role, 6) - x.role_count(player.role) > 0)
        A = 0.0
        for q, wt in future:
            if q.pid == player.pid or q.role != player.role or q.overseas != player.overseas: continue
            mq = w.m[q.pid]
            if mq < 0.7 * m_i: continue
            A += wt * min(1.0, mq / m_i)
        A_eff = A / (1 + 0.25 * rivals)
        f = 1 - k.look_phi * A_eff / (A_eff + 2 * n_need)
        if gap > 0: f += k.look_psi * n_need / (n_need + A_eff + 1)
        ceil_cr *= f
        theta = self.persona.get('save', 0.4)
        if theta > 0:
            best = None
            for q, wt in future:
                if wt < 1.0 and wt < 0.8: continue                      # only players the room knows are coming
                mq = w.m[q.pid]
                if mq < max(1.5 * m_i, 2.5) or q.pid == player.pid: continue
                if q.overseas and (t.n_overseas() >= r.max_overseas): continue
                if best is None or mq > w.m[best.pid]: best = q
            if best is not None:
                price_hat = k.K * w.m[best.pid] * self._heat() * 1.15
                if price_hat <= t.purse / 100.0:
                    ceil_cr = min(ceil_cr, max(player.base / 100.0, (t.purse / 100.0) - theta * price_hat))
        return ceil_cr

    def value_for(self, view, player) -> int:
        """Ceiling price in lakh this team would pay for the player right now (0 if it cannot take another player)."""
        k, w = self.w.k, self.w
        t = view.teams[self.tid]; r = view.rules
        size = t.size(); open_slots = max(r.max_squad - size, 0)
        if open_slots == 0: return 0
        v = k.K * w.m[player.pid]
        # common-value hype and team-specific disagreement
        priv = _u(w.seed, 'priv', self.tid, player.pid).gauss(0, 1) * w.sig_p[player.pid] * self.persona['noise']
        v *= math.exp(w.shock[player.pid] + priv)
        v *= self._heat()
        # persona taste for stars / bargains
        if k.use_persona:
            v *= min(max((max(w.m[player.pid], 0.1) / 2.0) ** self.persona['tilt'], 0.7), 1.5)
        # track record over the last five seasons: value-minded teams punish a dip and reward a rise more than star-minded ones
        if k.form: v *= math.exp(k.form * self.persona.get('formw', 0.0) * player.form)
        # franchise taste from past auctions
        if k.taste and self.tid in w.tastes:
            ti = w.tastes[self.tid]
            star = min(max((math.log(max(w.m[player.pid], 0.1)) - math.log(2.0)) / math.log(3.0), 0.0), 1.0)
            tl = ti.get(player.role, 0.0) + (ti['os'] if player.overseas else 0.0) + star * ti['star']
            v *= math.exp(k.taste * tl)
        # role need
        if k.use_need and player.role in ROLE_TARGET:
            gap = ROLE_TARGET[player.role] - t.role_count(player.role)
            v *= 1 + 0.12 * self.persona['need'] * max(-2, min(gap, 3)) / 1.5
        # price of money: purse per open slot against the league
        if k.use_budget:
            tot_p = sum(x.purse for x in view.teams.values()); tot_o = sum(max(r.max_squad - x.size(), 0) for x in view.teams.values())
            ref = tot_p / max(tot_o, 1); mine = t.purse / open_slots
            v *= min(max((mine / ref) ** k.gamma, 0.35), 2.2)
        if k.lookahead:
            v = self._lookahead(view, player, t, v, self._future(view))
        ceil_l = int(v * 100)
        # keep money for filling the squad with base-price players
        if k.soft_reserve:
            target = self.fill_target(); need_more = max(target - size - 1, 0)
            ceil_l = min(ceil_l, t.purse - 30 * need_more) if need_more else min(ceil_l, t.purse)
        # fill floor: late in the auction a team that still has room will take base-price players
        if view.floor_on and size < self.fill_target():
            ceil_l = max(ceil_l, player.base)
        if size < r.min_squad and view.floor_on:
            ceil_l = max(ceil_l, player.base)
        return ceil_l

    def begin_lot(self, view, player):
        self.ceiling = self.value_for(view, player)

    def wants(self, view, player, price):
        return price <= self.ceiling

    def nominate(self, view, eligible, cap):
        """Pick up to `cap` eligible players (remaining or unsold) the team most wants to see go under the hammer: those it values
        well above their base price, limited by open slots and by what base prices it can pay."""
        t = view.teams[self.tid]; open_slots = max(view.rules.max_squad - t.size(), 0)
        n = min(cap, open_slots + 2)
        if n <= 0: return []
        scored = []
        for p in eligible:
            if not view.legal(self.tid, p, p.base)[0]: continue
            c = self.value_for(view, p)
            if c >= p.base: scored.append((math.log(c / p.base), p.pid, p.base))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out, spend = [], 0
        for sc, pid, base in scored:
            if len(out) >= n: break
            if spend + base > t.purse: continue
            out.append(pid); spend += base
        return out


def make_bots(team_ids: List[str], world: World, seed: int) -> Dict[str, Bot]:
    rng = random.Random(f'persona-{seed}')
    names = list(PERSONAS)
    out = {}
    for tid in sorted(team_ids):
        out[tid] = Bot(tid, world, rng.choice(names))
    return out


def calibrate_K(players: List[Player], teams, rules, delta: float) -> float:
    """Closed-economy scale: choose K so that the model-implied values of the N most valuable players, where N is the
    number of open slots in the league, add up to the money in the league. Uses only public scenario information
    (purses, squads, anchors), never the real 2026 prices."""
    qbar = sum(logit(p.p_sold) for p in players) / len(players)
    ms = sorted((p.anchor * math.exp(delta * (logit(p.p_sold) - qbar)) for p in players), reverse=True)
    n = sum(max(rules.max_squad - t.size(), 0) for t in teams)
    money = sum(t.purse for t in teams) / 100.0
    return money / sum(ms[:n])
