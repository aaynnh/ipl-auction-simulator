"""Shared helpers: parsing the cycle files, franchise codes, and fuzzy name matching to Cricsheet IDs."""
import re, unicodedata, difflib, csv, collections

BASE = '/mnt/user-data/uploads/ipl_json/model'

FRANCHISE = {
    'Chennai Super Kings': 'CSK', 'Delhi Capitals': 'DC', 'Delhi Daredevils': 'DC',
    'Kings XI Punjab': 'PBKS', 'Punjab Kings': 'PBKS',
    'Royal Challengers Bangalore': 'RCB', 'Royal Challengers Bengaluru': 'RCB',
    'Kolkata Knight Riders': 'KKR', 'Mumbai Indians': 'MI', 'Rajasthan Royals': 'RR',
    'Sunrisers Hyderabad': 'SRH', 'Gujarat Titans': 'GT', 'Lucknow Super Giants': 'LSG',
    'Deccan Chargers': 'DCH', 'Pune Warriors': 'PWI', 'Kochi Tuskers Kerala': 'KTK',
    'Gujarat Lions': 'GL', 'Rising Pune Supergiant': 'RPS', 'Rising Pune Supergiants': 'RPS',
}

# Name aliases (lowercase, ascii) where the Wikipedia spelling differs from Cricsheet's in ways fuzzy matching cannot fix.
ALIAS = {
    'digvesh singh': 'digvesh rathi',
    'rasikh salam': 'rasikh dar',
    'rasikh salam dar': 'rasikh dar',
    'jagadeesan narayan': 'n jagadeesan',
    'narayan jagadeesan': 'n jagadeesan',
    'wanindu hasaranga': 'pwh de silva',
    'hardus viljoen': 'gc viljoen',
    'venkata satyanarayana penmetsa': 'pvsn raju',
    'kamindu mendis': 'phkd mendis',
    'dasun shanaka': 'md shanaka',
    'fabian allen': 'fa allen',
    'finn allen': 'fh allen',
    'rinku singh': 'rk singh',
    'rohit sharma': 'rg sharma',
}

# Squad names whose only fuzzy candidate is a different person (checked by hand): treat as having no Cricsheet history.
NO_MATCH = {'mangesh yadav', 'amit kumar'}


def norm_tokens(name):
    s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    s = s.replace("'", '').replace('-', ' ')
    s = re.sub(r'[^a-z\s]', ' ', s)
    s = ' '.join(s.split())
    s = ALIAS.get(s, s)
    toks = s.split()
    toks = ['mohammed' if t in ('mohammad', 'muhammad', 'mohd', 'md') else t for t in toks]
    return toks


def sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def _given_strength(w_given, c_given):
    """Compare given-name parts. 2 = a full given name matches, 1 = initials agree, 0 = no."""
    if not c_given or not w_given:
        return 1
    for wg in w_given:
        if len(wg) >= 3:
            for cg in c_given:
                if len(cg) >= 3 and sim(wg, cg) >= 0.85:
                    return 2
    initials = set()
    for cg in c_given:
        if len(cg) <= 3:
            initials.update(cg)          # Cricsheet initials such as "KD", "PVD"
        else:
            initials.add(cg[0])
    if any(wg == cg for wg in w_given for cg in c_given):
        return 3                           # identical initials, e.g. alias "fh"
    if w_given[0][0] == c_given[0][0]:
        return 1.5                         # first initial agrees
    if w_given[0][0] in initials:
        return 1
    return 0


def name_strength(wiki_toks, cs_toks):
    """0 = not the same person, 1 = initials agree, 2 = full given name agrees (surname always checked)."""
    if not wiki_toks or not cs_toks:
        return 0
    c_last, c_given = cs_toks[-1], cs_toks[:-1]
    best = 0
    w_last = wiki_toks[-1]
    if sim(w_last, c_last) >= 0.86:
        best = max(best, _given_strength(wiki_toks[:-1], c_given) if len(wiki_toks) > 1 else 1)
    if len(wiki_toks) >= 2 and sim(wiki_toks[0], c_last) >= 0.9:        # swapped order
        best = max(best, _given_strength(wiki_toks[1:], c_given))
    if len(wiki_toks) >= 3 and sim(wiki_toks[-2], c_last) >= 0.9:       # "Rasikh Salam Dar" style
        best = max(best, _given_strength(wiki_toks[:-2], c_given))
    return best


def parse_amount(x):
    try:
        return float(x)
    except Exception:
        return None


def load_cycles():
    """Return rows: dict(cycle, team, name, overseas, salary, status) where status is REL / RET / K26 / SQ."""
    rows = []
    for y in (2019, 2020, 2021, 2023, 2024, 2026):
        for line in open(f'{BASE}/data/cycle_{y}.txt', encoding='utf-8'):
            line = line.rstrip('\n')
            if not line or line.startswith('#'):
                continue
            p = line.split('|')
            st = p[0]
            if st in ('REL', 'RET'):
                rows.append(dict(cycle=y, status=st, team=p[1], name=p[2], overseas=int(p[3] == 'O'),
                                 salary=parse_amount(p[4]), src=''))
            elif st == 'SQ':
                rows.append(dict(cycle=y, status='SQ', team=p[1], name=p[2], overseas=int(p[3] == 'O'),
                                 salary=parse_amount(p[4]), src=p[5]))
            elif st == 'K26':
                rows.append(dict(cycle=y, status='K26', team=p[1], name=p[2], overseas=None, salary=None, src=''))
    for line in open('/tmp/claude-0/-home-claude/91cde498-d7c9-54d6-a51e-4a69f25c70bc/scratchpad/patches.txt', encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        p = line.split('|')
        rows.append(dict(cycle=int(p[0]), status=p[1], team=p[2], name=p[3], overseas=int(p[4] == 'O'),
                         salary=parse_amount(p[5]), src='patch'))
    return rows


def load_perf():
    perf = []
    with open(f'{BASE}/player_season_team_perf.csv', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            d = dict(r)
            d['season'] = int(d['season'])
            d['team_code'] = FRANCHISE[d['team']]
            for k in ('matches', 'innings_batted', 'runs', 'balls_faced', 'fours', 'sixes', 'dismissals',
                      'balls_bowled', 'runs_conceded', 'wickets', 'pp_balls', 'death_balls', 'death_runs',
                      'team_matches'):
                d[k] = int(d[k])
            perf.append(d)
    return perf


class Matcher:
    def __init__(self, perf):
        self.perf = perf
        self.names = {}                      # id -> display name
        self.by_id_season_team = collections.defaultdict(int)
        self.seasons_by_id = collections.defaultdict(set)
        for r in perf:
            self.names[r['player_id']] = r['player_name']
            self.by_id_season_team[(r['player_id'], r['season'], r['team_code'])] += r['matches']
            self.seasons_by_id[r['player_id']].add(r['season'])
        self.toks = {i: norm_tokens(n) for i, n in self.names.items()}

    def candidates(self, name):
        wt = norm_tokens(name)
        out = []
        for i, ct in self.toks.items():
            st = name_strength(wt, ct)
            if st:
                out.append((st, i))
        return out

    def match(self, name, team, season):
        if ' '.join(name.lower().split()) in NO_MATCH:
            return None, 'none'
        cands = self.candidates(name)
        if not cands:
            return None, 'none'

        def presence(i):
            if self.by_id_season_team.get((i, season, team), 0) > 0:
                return 3
            if season in self.seasons_by_id[i]:
                return 2
            if any(self.by_id_season_team.get((i, s, team), 0) > 0 for s in self.seasons_by_id[i]):
                return 1
            return 0

        # a name that agrees only on initials must at least have played for this franchise (or in this season)
        strong = [i for st, i in cands if st >= 1.5]
        uniq = len(strong) == 1
        scored = sorted(((st, presence(i), i) for st, i in cands
                         if st >= 2 or presence(i) >= 1 or (uniq and st >= 1.5)), reverse=True)
        if not scored:
            return None, 'none'
        scored = [(min(st, 2) if st >= 2 else st, pr, i) for st, pr, i in scored]
        scored.sort(reverse=True)
        top_st, top_pr = scored[0][0], scored[0][1]
        top = [i for st, pr, i in scored if st == top_st and pr == top_pr]
        if len(top) == 1:
            return top[0], 'ok' if top_pr >= 2 else 'weak'
        return top[0], 'ambiguous:' + ','.join(self.names[i] for i in top)
