"""7-Tage-Schnitt je Item mitschreiben und daten/schnitt.json für die Seite schreiben ("7 % über dem 7-Tage-Schnitt").

Jeder Lauf schreibt höchstens einmal pro Stunde die aktuellen Preise mit: Bazaar das günstigste Verkaufsangebot (und unter ID|b die höchste Buy order),
Auktionshaus und Pets den niedrigsten Sofortkauf aus ah.json. Ein abgeschlossener Tag wird zum Median je Item (ein
einzelnes Mondpreis-Angebot verzieht ihn so nicht). Der Schnitt ist das Mittel aus den letzten 7 Tagen und heute,
gewichtet nach der Zahl der Stunden.

schnitt.json: d Tage, über die der Schnitt wirklich geht (höchstens 7), s Schnitt je Item-ID; Pets "TYP|SELTENHEIT|0"
(Level 1-10) und "|1" (Höchstlevel).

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
with open(AUS, 'w', encoding='utf-8') as f:
    json.dump({'t': int(JETZT * 1000), 'd': tage, 's': aus}, f, separators=(',', ':'))
print('Schnitt über', tage, 'Tage:', len(aus), 'Items,', os.path.getsize(AUS), 'Bytes; Stand', os.path.getsize(STAND), 'Bytes, Tage', len(S['tage']))
