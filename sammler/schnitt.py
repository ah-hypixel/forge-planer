"""7-Tage-Schnitt je Item mitschreiben und daten/schnitt.json für die Seite schreiben ("7 % über dem 7-Tage-Schnitt").

Jeder Lauf schreibt höchstens einmal pro Stunde die aktuellen Preise mit: Bazaar das günstigste Verkaufsangebot (und unter ID|b die höchste Buy order),
Auktionshaus und Pets den niedrigsten Sofortkauf aus ah.json. Ein abgeschlossener Tag wird zum Median je Item (ein
einzelnes Mondpreis-Angebot verzieht ihn so nicht). Der Schnitt ist das Mittel aus den letzten 7 Tagen und heute,
gewichtet nach der Zahl der Stunden.

schnitt.json: d Tage, über die der Schnitt wirklich geht (höchstens 7), s Schnitt je Item-ID, s24 Bazaar über 24 Std; Pets "TYP|SELTENHEIT|0"
(Level 1-10) und "|1" (Höchstlevel).

Dazu werden die Verkäufe/Tag aus ah.json einmal pro Stunde mitgeschrieben und in ah.json durch ihren Schnitt über
dieselben Tage ersetzt (Karl 06.12.2026), h dort = abgedeckte Stunden.

Aufruf: schnitt.py STAND AH AUS   (STAND wird gelesen und neu geschrieben; fehlt er, fängt er leer an)
Nur Python-Standardbibliothek.
"""
import datetime as dt, gzip, json, os, statistics as st, sys, time, urllib.request

STAND, AHD, AUS = sys.argv[1:4]
JETZT = float(os.environ.get('JETZT') or time.time())
U = dt.datetime.fromtimestamp(JETZT, dt.timezone.utc)
HEUTE, STD = U.date().isoformat(), str(U.hour)
MIN = 6    # so viele Stundenwerte braucht ein Item, vorher gibt es keinen Schnitt (Karl 04.12.2026 nachts: jetzt schon zeigen, vorher 12)
sig = lambda x: float(f'{x:.4g}') if x < 1e4 else int(float(f'{x:.4g}'))

if os.path.exists(STAND):   # unlesbar: lieber abbrechen (der alte Stand bleibt liegen) als still neu anfangen
    with gzip.open(STAND, 'rt', encoding='utf-8') as f:
        S = json.load(f)
else:
    print('Stand neu')
    S = {'t0': JETZT, 'i': [], 'tage': {}, 'heute': {'d': HEUTE, 'h': {}}}
I = S['i']


def spalten(h):
    """je Item die Stundenwerte eines Tages (Listen können kürzer sein, wenn Items später dazukamen)"""
    return [[x[k] for x in h.values() if k < len(x) and x[k]] for k in range(len(I))]


# 1. Tag abschließen: [Zahl der Stundenwerte, Median] je Item
H = S['heute']
if H['d'] != HEUTE:
    if H['h']:
        S['tage'][H['d']] = [[len(v), sig(st.median(v))] if v else 0 for v in spalten(H['h'])]
    S['gestern'] = H if (U.date() - dt.timedelta(days=1)).isoformat() == H['d'] else {'d': '', 'h': {}}   # Stundenwerte für den 24-Std-Schnitt
    S['heute'] = H = {'d': HEUTE, 'h': {}}
grenze = (U.date() - dt.timedelta(days=7)).isoformat()
S['tage'] = {d: v for d, v in S['tage'].items() if d >= grenze}

# 2. Einmal pro Stunde die Preise mitschreiben
if STD not in H['h']:
    try:
        r = urllib.request.Request('https://api.hypixel.net/v2/skyblock/bazaar', headers={'User-Agent': 'forge-planer (github.com/ah-hypixel/forge-planer)'})
        with urllib.request.urlopen(r, timeout=30) as a:
            bz = json.load(a)['products']
        with open(AHD, encoding='utf-8') as f:
            ah = json.load(f)
        P = dict(ah['p'])
        for k, x in ah['pt'].items():
            P[k + '|0'], P[k + '|1'] = x[0], x[1]
        for k, x in bz.items():
            P[k] = x['buy_summary'][0]['pricePerUnit'] if x.get('buy_summary') else 0
            P[k + '|b'] = x['sell_summary'][0]['pricePerUnit'] if x.get('sell_summary') else 0   # höchste Buy order (Karl 04.12.2026)
        da = set(I)
        I.extend(k for k in P if k not in da)
        H['h'][STD] = [sig(P[k]) if P.get(k) else 0 for k in I]
        print('Preise:', sum(1 for x in H['h'][STD] if x))
    except Exception as e:
        print('Preise nicht geholt:', e)

# 2b. Verkäufe/Tag einmal pro Stunde mitschreiben (Karl 06.12.2026: Verkäufe/Tag als Schnitt über 7 Tage, nicht nur 24 Std).
#     ah.json hat je Item die hochgerechneten Verkäufe der letzten 24 Std; fehlt ein Item dort, wurde es nicht verkauft
#     und zählt als 0. Je Tag: [Zahl der Stunden, Summe je Item]. Pets als "P:TYP|SELTENHEIT|0" bzw. "|1".
VI = S.setdefault('vi', [])
VH = S.setdefault('vheute', {'d': HEUTE, 'std': [], 's': []})
if VH['d'] != HEUTE:
    if VH['std']:
        S.setdefault('vtage', {})[VH['d']] = [len(VH['std']), VH['s']]
    S['vheute'] = VH = {'d': HEUTE, 'std': [], 's': []}
S['vtage'] = {d: v for d, v in S.get('vtage', {}).items() if d >= grenze}
try:
    with open(AHD, encoding='utf-8') as f:
        AH = json.load(f)
except Exception as e:
    AH = None
    print('ah.json nicht gelesen:', e)
if AH and AH.get('h', 0) >= 1 and STD not in VH['std']:
    V = {k: n for k, n in AH['v'].items() if n}
    for k, x in AH['pt'].items():
        for b in (0, 1):
            if x[2 + b]:
                V['P:%s|%d' % (k, b)] = x[2 + b]
    da = set(VI)
    VI.extend(k for k in V if k not in da)
    pos = {k: i for i, k in enumerate(VI)}
    s = VH['s'] + [0] * (len(VI) - len(VH['s']))
    for k, n in V.items():
        s[pos[k]] += n
    VH['s'] = [round(x, 1) for x in s]
    VH['std'].append(STD)

with gzip.open(STAND + '.neu', 'wt', encoding='utf-8') as f:
    json.dump(S, f, separators=(',', ':'))
os.replace(STAND + '.neu', STAND)

# 3. Schnitt: nach Stunden gewichtetes Mittel der Tagesmediane
aus = {}
heute = spalten(H['h'])
for k, i in enumerate(I):
    v = [t[k] for t in S['tage'].values() if k < len(t) and t[k]] + ([[len(heute[k]), st.median(heute[k])]] if heute[k] else [])
    n = sum(x[0] for x in v)
    if n >= MIN:
        aus[i] = sig(sum(a * b for a, b in v) / n)
tage = round(min(7, (JETZT - S['t0']) / 86400), 2)

# 3b. 24-Std-Schnitt nur für Bazaar-Items (cquwbie 08.12.2026, Quick Orders in der Mod): Median der Stundenwerte der letzten 24 Std
#     (heute alle, von gestern die Stunden nach der jetzigen); s24 je ID und ID|b, ab MIN Stundenwerten.
G = S.get('gestern', {'h': {}})
h24 = list(H['h'].values()) + [x for k, x in G['h'].items() if int(k) > U.hour]
bzk = {k[:-2] for k in I if k.endswith('|b')}
aus24 = {}
for k, i in enumerate(I):
    if i in bzk or i.endswith('|b'):
        v = [x[k] for x in h24 if k < len(x) and x[k]]
        if len(v) >= MIN:
            aus24[i] = sig(st.median(v))
with open(AUS, 'w', encoding='utf-8') as f:
    json.dump({'t': int(JETZT * 1000), 'd': tage, 's': aus, 's24': aus24}, f, separators=(',', ':'))
print('Schnitt über', tage, 'Tage:', len(aus), 'Items, 24 Std:', len(aus24), 'Items,', os.path.getsize(AUS), 'Bytes; Stand', os.path.getsize(STAND), 'Bytes, Tage', len(S['tage']))

# 4. Verkäufe/Tag in ah.json durch den Schnitt über alle mitgeschriebenen Stunden ersetzen (Seite und Mod lesen sie dort).
#    h = Stunden, die der Schnitt abdeckt: 24 Std vom ersten Abbild plus jede weitere Stunde, höchstens 7 Tage.
#    Klappt hier etwas nicht, bleibt ah.json mit den Werten der letzten 24 Std stehen.
VT = list(S['vtage'].values()) + ([[len(VH['std']), VH['s']]] if VH['std'] else [])
nv = sum(x[0] for x in VT)
if AH and nv:
    sv = [0.0] * len(VI)
    for _, s in VT:
        for i, x in enumerate(s):
            sv[i] += x
    pt = AH['pt']
    for x in pt.values():
        x[2] = x[3] = 0
    v = {}
    for i, k in enumerate(VI):
        m = round(sv[i] / nv, 1)
        if not m:
            continue
        if k.startswith('P:'):
            t, b = k[2:].rsplit('|', 1)
            if t in pt:
                pt[t][2 + int(b)] = m
        else:
            v[k] = m
    AH['v'] = v
    AH['h'] = round(min(168, AH.get('h', 0) + nv - 1), 1)
    with open(AHD + '.neu', 'w', encoding='utf-8') as f:
        json.dump(AH, f, separators=(',', ':'))
    os.replace(AHD + '.neu', AHD)
    print('Verkäufe/Tag als Schnitt über', nv, 'Stunden,', len(v), 'Items, h =', AH['h'])
