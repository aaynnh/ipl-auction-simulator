"""Load a prepared scenario (pool, teams, squads, rules) and build engine objects."""
from __future__ import annotations
import csv, json, math, random
from pathlib import Path
from .engine import Player, Round, Rules, Team

ROOT = Path(__file__).resolve().parents[2]


def _f(x, d=None):
    try:
        v = float(x); return d if math.isnan(v) else v
    except (TypeError, ValueError):
        return d


class Scenario:
    def __init__(self, name='ipl2026', root: Path = ROOT):
        d = root / 'scenarios' / name
        self.name = name
        rj = json.loads((d / 'rules.json').read_text())
        self.rules = Rules(min_squad=rj['min_squad'], max_squad=rj['max_squad'], max_overseas=rj['max_overseas'],
                           increments=tuple(tuple(x) for x in rj['increments_lakh']), recall_rounds=rj['recall_rounds'])
        self.pool_rows = list(csv.DictReader(open(d / 'pool.csv')))
        self.team_rows = list(csv.DictReader(open(d / 'teams.csv')))
        self.squad_rows = list(csv.DictReader(open(d / 'squads.csv')))
        self.formats = json.loads((root / 'config' / 'auction_formats.json').read_text())
        self.season = '2026'
        self.fmt = self.formats['seasons'][self.season]
        cat = {}
        if self.fmt.get('catalogue') and (root / self.fmt['catalogue']).exists():
            for c in csv.DictReader(open(root / self.fmt['catalogue'])):
                if c['entry_id']: cat[c['entry_id']] = c
        self.catalogue = cat
        from .form import form_index, seasons_from_row
        self.seasons = {}
        fp = root / 'canonical' / 'features_stage2b.csv'
        if fp.exists():
            for r in csv.DictReader(open(fp)):
                if r['season'] == '2026': self.seasons[r['entry_id']] = seasons_from_row(r)
        CAT = {'BA': 'batter', 'AL': 'allrounder', 'WK': 'wk', 'FA': 'pace', 'SP': 'spin'}
        ROLE = {'batter': 'batter', 'wicketkeeper': 'batter', 'all-rounder': 'allrounder', 'bowler': 'bowler'}

        def cat_of(code):
            c = code[1:] if code.startswith('U') and code != 'ADD' else code
            return CAT.get(c[:2], '')
        self.players = [Player(pid=r['entry_id'], name=r['player'], base=int(round(_f(r['base_lakh']))),
                               overseas=r['overseas'] == '1',
                               role=ROLE.get(cat[r['entry_id']]['specialism'], r['role_use']) if r['entry_id'] in cat else r['role_use'],
                               set_no=int(cat[r['entry_id']]['set_no']) if r['entry_id'] in cat else 0,
                               set_code=cat[r['entry_id']]['set_code'] if r['entry_id'] in cat else '',
                               list_no=int(cat[r['entry_id']]['list_no']) if r['entry_id'] in cat else 0,
                               category=cat_of(cat[r['entry_id']]['set_code']) if r['entry_id'] in cat else '',
                               anchor=_f(r['anchor_cr'], 0.3), form=form_index(self.seasons.get(r['entry_id'])),
                               p_sold=min(max(_f(r['p_sold'], 0.2), 0.01), 0.99),
                               meta=dict(actual_status=r['actual_status'], actual_buyer=r['actual_buyer'],
                                         actual_price=_f(r['actual_price_lakh']), called=r['actual_called'].startswith('yes'),
                                         history=r['has_ipl_history'] == '1'))
                        for r in self.pool_rows]

    def teams(self):
        out = []
        for t in self.team_rows:
            sq = [dict(name=s['player'], role=s['role'], overseas=s['overseas'] == '1') for s in self.squad_rows if s['team'] == t['team']]
            out.append(Team(tid=t['team'], purse=int(round(float(t['purse_cr']) * 100)), squad=sq))
        return out

    def nomination_order(self, seed: int, mode: str = 'tier'):
        if mode == 'catalogue': return self.main_order(seed)
        if mode == 'sets': return self._order_sets(seed)
        return self._order_tier(seed)

    # ---- set-based schedule (real catalogue)
    def preset_codes(self):
        return list(self.formats['presets'][self.fmt['preset']])

    def main_order(self, seed: int, within_set: str = None):
        """Main-phase nomination order. Sets run in the preset order (opening sequence of that year's list); sets beyond the
        preset follow `then` (catalogue set number order, or none). Inside a set the live order is not known, so by default it
        is a seeded shuffle; 'catalogue' uses the list number instead (the list number is not the live order)."""
        mp = self.fmt['main_phase']; within = within_set or mp.get('within_set', 'shuffle')
        rng = random.Random(f'main-{self.season}-{seed}')
        codes = self.preset_codes()
        by_code = {}
        for p in self.players:
            if p.set_code: by_code.setdefault(p.set_code, []).append(p)
        order_codes = [c for c in codes if c in by_code]
        if mp.get('then') == 'catalogue_set_number':
            rest = sorted((c for c in by_code if c not in order_codes), key=lambda c: min(p.set_no for p in by_code[c]))
            order_codes += rest
        out = []
        for c in order_codes:
            blk = sorted(by_code[c], key=lambda p: p.list_no)
            if within == 'shuffle': rng.shuffle(blk)
            out += blk
        return out

    def rounds(self):
        return [Round(name=r['name'], source=r['source'], per_team=int(r['per_team']), fill_floor=bool(r['fill_floor'])) for r in self.fmt['rounds']]

    def _order_sets(self, seed: int):
        """Closer to how an IPL auction runs: two marquee sets of the biggest names first, then one set per role
        (batters, all-rounders, bowlers, then players with no role in the data), each set running from higher base
        prices to lower with a seeded shuffle inside equal base prices, and a mix of order between sets."""
        rng = random.Random(f'order-sets-{seed}')
        pl = sorted(self.players, key=lambda p: p.pid)
        star = sorted([p for p in pl if p.base >= 200], key=lambda p: -p.anchor)[:12]
        rng.shuffle(star)
        rest = [p for p in pl if p not in star]
        roles = ['batter', 'allrounder', 'bowler']; rng.shuffle(roles)
        out = list(star)
        for ro in roles + ['unknown']:
            blk = [p for p in rest if p.role == ro]; rng.shuffle(blk)
            blk.sort(key=lambda p: -p.base)
            out += blk
        assert len(out) == len(pl)
        return out

    def _order_tier(self, seed: int):
        """Assumed order (the real one is not in the data): big base prices first, then smaller ones; inside a tier,
        role blocks in a seeded random order and players shuffled inside each block."""
        rng = random.Random(f'order-{seed}')
        roles = ['batter', 'allrounder', 'bowler', 'unknown']; rng.shuffle(roles)
        tiers = [(150, 10 ** 9), (100, 150), (50, 100), (0, 50)]
        out = []
        for lo, hi in tiers:
            for ro in roles:
                blk = [p for p in self.players if lo <= p.base < hi and p.role == ro]
                blk.sort(key=lambda p: p.pid); rng.shuffle(blk)
                out += blk
        assert len(out) == len(self.players)
        return out
