"""Mayor-Tabelle aus eigenen Preisen weiterführen und daten/mayor.json für die Seite schreiben.

Grundlage: mayor_basis.json, Preis vor, im und nach jeder Amtszeit von Januar 2025 bis 02.12.2026 (aus SkyCofls
Preisverlauf, einmal geholt, wird nicht mehr abgefragt). Ab jetzt schreibt jeder Lauf einmal pro Stunde die eigenen
Preise mit (Bazaar: Mitte aus Kaufen und Verkaufen, Auktionshaus: niedrigster Sofortkauf aus ah.json), daraus wird je
Tag der Median. Ist eine Amtszeit samt 4,5 Tagen danach vorbei, kommt sie dazu, und die Tabelle wird mit derselben
Regel wie beim ersten Bau neu gerechnet.

Aufruf: mayor.py STAND AH AUS   (STAND wird gelesen und neu geschrieben; fehlt er, fängt er leer an)
Nur Python-Standardbibliothek.
"""
import datetime as dt, json, os, statistics as st, sys, time, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
STAND, AHD, AUS = sys.argv[1:4]
B = json.load(open(os.path.join(HIER, 'mayor_basis.json'), encoding='utf-8'))
I = B['i']
MT = dt.datetime(2026, 11, 30, 23, 15)   # UTC, Amtsantritt Jahr 528
MJ = dt.timedelta(seconds=446400)        # ein SkyBlock-Jahr
T = dt.timedelta(days=1)
start = lambda y: MT - (528 - y) * MJ
JETZT = dt.datetime.fromtimestamp(float(os.environ.get('JETZT') or time.time()), dt.timezone.utc).replace(tzinfo=None)
sig = lambda x: None if x is None else float(f'{x:.4g}') if x < 1e4 else int(float(f'{x:.4g}'))


def hol(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'forge-planer (github.com/ah-hypixel/forge-planer)'})
    with urllib.request.urlopen(r, timeout=30) as a:
        return json.load(a)


try:
    S = json.load(open(STAND, encoding='utf-8'))
    if S.get('n') != len(I):
        raise ValueError('andere Itemliste')
except Exception as e:
    print('Stand neu:', e)
    S = {'n': len(I), 'tage': {}, 'heute': {'d': None, 'h': {}}, 'm': {}, 'r': {}}

# 1. Tag abschließen: Median der Stundenwerte
heute = JETZT.date().isoformat()
H = S['heute']
if H['d'] != heute:
    if H['d'] and H['h']:
        S['tage'][H['d']] = [sig(st.median(v)) if v else None for v in ([h[k] for h in H['h'].values() if h[k]] for k in range(len(I)))]
    S['heute'] = H = {'d': heute, 'h': {}}

# 2. Einmal pro Stunde die eigenen Preise mitschreiben, dazu wer im Amt ist
if str(JETZT.hour) not in H['h']:
    try:
        bz = hol('https://api.hypixel.net/v2/skyblock/bazaar')['products']
        ah = json.load(open(AHD, encoding='utf-8')).get('p', {})

        def preis(i):
            q = (bz.get(i) or {}).get('quick_status') or {}
            v = [x for x in (q.get('buyPrice'), q.get('sellPrice')) if x and x > 0]
            return sig(sum(v) / len(v)) if v else sig(ah[i]) if ah.get(i) else None
        P = [preis(i) for i in I]
        if sum(p is not None for p in P) > len(I) / 2:
            H['h'][str(JETZT.hour)] = P
        print('Preise:', sum(p is not None for p in P), 'von', len(I))
    except Exception as e:
        print('Preise nicht geholt:', e)
try:
    m = hol('https://api.hypixel.net/v2/resources/skyblock/election')['mayor']
    S['m'][str(m['election']['year'])] = m['name']
except Exception as e:
    print('Mayor nicht geholt:', e)

# 3. Fertige Amtszeiten auswerten (gleiche Fenster wie beim ersten Bau)
TAGE = {dt.datetime.fromisoformat(d) + T / 2: v for d, v in S['tage'].items()}


def mitte(k, a, b):
    v = [x[k] for t, x in TAGE.items() if a <= t <= b and x[k]]
    return st.median(v) if len(v) >= 2 else None


jetzt_jahr = 528 + (JETZT - MT) // MJ
offen = [y for y in range(B['y'][-1] + 1, jetzt_jahr + 1) if str(y) not in S['r']]
for y in offen:
    s = start(y)
    if JETZT >= s + MJ + 5.5 * T:
        S['r'][str(y)] = [[sig(mitte(k, s - 4.5 * T, s - .3 * T)), sig(mitte(k, s + .3 * T, s + MJ - .1 * T)), sig(mitte(k, s + MJ + .3 * T, s + MJ + 4.5 * T))] for k in range(len(I))]
        S['t'] = int(JETZT.replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
        print('Amtszeit', y, S['m'].get(str(y)), 'ausgewertet')
offen = [y for y in offen if str(y) not in S['r']]
if offen:
    weg = (start(offen[0]) - 5 * T).date().isoformat()
    S['tage'] = {d: v for d, v in S['tage'].items() if d >= weg}
with open(STAND + '.neu', 'w', encoding='utf-8') as f:   # erst fertig schreiben, dann tauschen: ein halber Stand hieße alles neu
    json.dump(S, f, separators=(',', ':'))
os.replace(STAND + '.neu', STAND)

# 4. Tabelle neu rechnen (Regel wie beim ersten Bau: mindestens 4 Amtszeiten, Median ab 3 %, 70 % Treffer, gegen den Markt bereinigt)
Y = B['y'] + sorted(int(y) for y in S['r'])
M = {int(y): n for y, n in B['m'].items()}
M.update({int(y): n for y, n in S['m'].items()})
R = {}
for j, i in enumerate(I):
    for n, y in enumerate(B['y']):
        R[i, y] = B['r'][j][n]
    for y, l in S['r'].items():
        R[i, int(y)] = l[j]
ch = lambda a, b: b / a - 1 if a and b else None
G = {}
for y in Y:
    for k in (0, 1):
        v = [x for x in (ch(R[i, y][k], R[i, y][k + 1]) for i in I) if x is not None]
        G[y, k] = st.median(v) if v else 0


def werte(i, m, k):
    return [(y, c) for y in Y if M.get(y) == m for c in [ch(R[i, y][k], R[i, y][k + 1])] if c is not None]


def regel(w, k):
    if len(w) < 4:
        return None
    c = [x for _, x in w]
    a = st.median(c)
    b = st.median([x - G[y, k] for y, x in w])
    t = sum((x > 0) == (a > 0) for x in c)
    return (a, t, len(c)) if abs(a) >= .03 and abs(b) >= .02 and (a > 0) == (b > 0) and t / len(c) >= .7 else None


MAY = {}
for m in sorted({M[y] for y in Y if M.get(y)}):
    l = []
    for i in I:
        a, b = (regel(werte(i, m, k), k) for k in (0, 1))
        if a or b:
            z = [[y, *map(sig, R[i, y])] for y in Y if M.get(y) == m and R[i, y][1]]
            l.append([i, round(a[0] * 100, 1) if a else None, a[1] if a else 0, round(b[0] * 100, 1) if b else None, b[1] if b else 0, z])
    if l:
        MAY[m] = l
# Ohne eigene Amtszeit ist die Tabelle dieselbe wie in der Seite eingebaut: dann nur ein kleiner Platzhalter (spart 180 KB je Aufruf)
json.dump({'t': S.get('t') or B['t'], 'e': len(S['r']), **({'may': MAY} if S['r'] else {})}, open(AUS, 'w', encoding='utf-8'), separators=(',', ':'))
print('Mayor:', len(Y), 'Amtszeiten, davon', len(S['r']), 'eigene,', sum(map(len, MAY.values())), 'Einträge; Tage im Stand:', len(S['tage']), '+ heute', len(H['h']), 'Std')
