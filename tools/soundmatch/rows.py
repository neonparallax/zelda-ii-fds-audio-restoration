"""Scores every row of a Zelda II sound test (its versions A, B, C) from the variants build it is made of.   ../../.venv/bin/python rows.py
Rows: (name, effect, value the menu puts in $21). Writes work/zelda2 rows.pkl."""
import copy, pickle, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import compare as K, measure as Q, mesen as M, games.zelda2 as G
Z = M.HERE.parents[1] / 'Zelda II FDS Audio/builds'; ROM = Z / 'variants/Zelda II - The Adventure of Link (FDS Audio variants).nes'
ROWS = [('BLOCKED HIT A', '02', 0), ('BLOCKED HIT B', '02', 1), ('BLOCKED HIT C', '02', 3), ('TAKE DAMAGE A', '10', 0), ('TAKE DAMAGE B', '10', 1), ('TAKE DAMAGE C', '10', 3), ('SPELL A', '04', 0), ('SPELL B', '04', 1),
    ('TOWN TEXT A', 'text', 0), ('TOWN TEXT B', 'text', 1), ('GAME OVER', '20', 0), ('BARRIER', '40', 5), ('LOCKED DOOR', '80', 3), ('FLUTE', '08', 0), ('RAFT', 'C0', 0)]
def item(k, v): it = copy.deepcopy(next(i for i in G.ITEMS if i['key'] == k)); it['cart']['hold'] = it['cart']['hold'] + [(0x21, v)] if v is not None else it['cart']['hold']; return it
def one(a):
    it, D, c = a; d = [Q.prepare(x['audio']) for x in D]; L = max(4800, Q.length(d[0])); out = {}
    for w in ('audio', 'exact'): b = Q.prepare(c[w]); g = Q.loud(d[0], L) - Q.loud(b, L); r = K.score(d, b, g); _, info = K.why(it, D[0], c, 0x60, r); f, o = K.verdict(it, D[0], c, 0x60, r, g, d, b, info.get('wobble_hz', 0) < 400); out[w] = dict(total=r['total'], faults=f, gain=g, **{k: o[k] for k in ('static', 'added', 'hiss', 'beat', 'tail', 'bright', 'loud')}, top=o.get('top'), same=o.get('same'))
    return out
def main():
    J = [(n, item(k, v), ROM) for n, k, v in ROWS]
    for t in ('1.1e', '1.1f'): r = Z / f'Test {t}/Zelda II - The Adventure of Link (FDS Audio Test {t}).nes'; J += [(f'game {t} {k}', item(k, None), r) for k in ('02', '10', '04', 'text', '20')]
    with ThreadPoolExecutor(8) as ex: C = list(ex.map(lambda j: K.cart_run(G, j[1], j[2]), J)); D = list(ex.map(lambda j: K.disk_run(G, j[1]), J))
    with ProcessPoolExecutor(8) as ex: R = dict(zip([j[0] for j in J], ex.map(one, [(j[1], d, c) for j, d, c in zip(J, D, C)])))
    pickle.dump(R, open(M.WORK / 'zelda2 rows.pkl', 'wb'))
    for n, o in R.items():
        for w in ('audio', 'exact'): r = o[w]; print('%-18s %-5s total %4.1f static %4.0f false %4.0f hiss %+3.0f beat %.2f tail %+5.1f bright %+.2f level %+5.1f top %s | %s' % (n, w, r['total'], r['static'], r['added'], r['hiss'] or 0, r['beat'], r['tail'], r['bright'][1] - r['bright'][0] if isinstance(r['bright'], tuple) else 0, -r['gain'], '%+.1f' % r['top'] if r['top'] is not None else '-', '; '.join(f.split(':')[0].split(' (')[0][:34] for f in r['faults']) or 'close'))
if __name__ == '__main__': main()
