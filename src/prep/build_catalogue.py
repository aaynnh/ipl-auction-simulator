"""Official TATA IPL 2026 auction list (documents.iplt20.com, list dated 8-9 Dec 2025) joined to the scenario pool.
Writes catalogue/ipl2026_catalogue.csv with set number, set code, list number, specialism, bowling style, and the pool entry it maps to."""
import csv, re, unicodedata, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ALIAS = {33: 'Mujeeb Ur Rahman', 41: 'Auqib Nabi', 49: 'Eden Apple Tom', 68: 'Kartikeya Singh', 71: 'Mayank Agarwal', 92: 'Ben McDermott', 99: 'Lungi Ngidi',
         107: 'Waqar Salamkheil', 114: 'Aman Rao', 130: 'Saurav Chauhan', 141: 'Satyanarayana Raju', 143: 'Prithvi Raj', 149: 'Praveen Dubey', 156: 'Bevon Jacobs',
         176: 'Sahil Parekh', 177: 'Arsh Kabin Ranga', 186: 'Hrithik Shokeen', 188: 'Tanay Thyagarajan', 229: 'Josh Tongue', 240: 'Abdul Basith', 267: 'Wes Agar',
         269: 'Shoriful Islam', 270: 'Josh Little', 277: 'Rajkumar', 286: 'Rakshann Readdi', 301: 'Tian van Vuuren'}


def norm(s): return re.sub(r'[^a-z]', '', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower())


rows = [l.rstrip('\n').split('|') for l in open(ROOT / 'catalogue' / 'ipl2026_list_raw.txt') if l.strip()]
pool = list(csv.DictReader(open(ROOT / 'scenarios' / 'ipl2026' / 'pool.csv')))
pn = {norm(p['player']): p for p in pool}
out, used = [], set()
for r in rows:
    n = int(r[0]); name = ALIAS.get(n, f'{r[3]} {r[4]}'); p = pn.get(norm(name))
    if p: used.add(p['entry_id'])
    style = r[8].upper()
    bowl = 'spin' if 'SPIN' in style or 'ORTHODOX' in style or 'UNORTHODOX' in style else ('pace' if style else '')
    out.append(dict(list_no=n, set_no=int(r[1]), set_code=r[2], first=r[3], last=r[4], country=r[5], specialism=r[6].lower(), bat=r[7], bowl_style=r[8], bowl_type=bowl,
                    reserve_lakh=int(r[9]), entry_id=p['entry_id'] if p else '', in_final_pool='yes' if p else 'no (not in final shortlist)'))
late = [p for p in pool if p['entry_id'] not in used]
print('catalogue rows', len(out), 'mapped', len(used), 'catalogue-only', sum(1 for o in out if not o['entry_id']), 'pool-only (added after the list)', len(late))
for p in late: print('  late addition:', p['entry_id'], p['player'], p['role_use'], p['base_lakh'], p['actual_status'], p['actual_called'])
nxt = 360
for p in late:
    out.append(dict(list_no=nxt, set_no=43, set_code='ADD', first=p['player'], last='', country='', specialism={'batter': 'batter', 'allrounder': 'all-rounder', 'bowler': 'bowler'}.get(p['role_use'], ''), bat='', bowl_style='', bowl_type='',
                    reserve_lakh=int(float(p['base_lakh'])), entry_id=p['entry_id'], in_final_pool='added after the published list')); nxt += 1
with open(ROOT / 'catalogue' / 'ipl2026_catalogue.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
# which sets were actually called in the real auction
called = {}
by = {p['entry_id']: p for p in pool}
for o in out:
    if o['entry_id']:
        c = by[o['entry_id']]['actual_called'].startswith('yes'); k = (o['set_no'], o['set_code'])
        a = called.setdefault(k, [0, 0, 0]); a[0] += 1; a[1] += c; a[2] += by[o['entry_id']]['actual_status'] == 'sold'
print('set  code  in_pool  called  sold')
for k, v in sorted(called.items()): print(k, v)
