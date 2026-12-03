"""Sammelt das ganze Auktionshaus von Hypixel (ohne Schlüssel) und schreibt daten/ah.json.

ah.json: t Zeit (ms), p niedrigster Sofortkauf je Item-ID (pro Stück), v geschätzte Verkäufe je Tag,
pt Pets je "TYP|SELTENHEIT": [Preis Level 1-10, Preis Höchstlevel, Verkäufe/Tag Level 1-10, Verkäufe/Tag Höchstlevel].

Verkäufe: Sofortkauf-Angebote, die vor ihrem Ablauf verschwinden (zurückgezogene zählen mit). Ein Angebot zählt erst,
wenn es auch beim nächsten Durchlauf fehlt, weil Hypixels Seiten zwischengespeichert sind und Angebote kurz fehlen können.
Dazu jedes Mal Hypixels Liste der in den letzten 60 s wirklich verkauften Auktionen (auctions_ended): Items mit mindestens
ECHT_MIN echten Sofortkäufen in den Stichproben der letzten 24 Std bekommen ihre Verkäufe/Tag daraus (hochgerechnet auf die
abgedeckte Zeit). So zählen auch Angebote, die zwischen zwei Läufen kommen und gehen; seltene Items behalten die alte Zählung.
Nur Python-Standardbibliothek, damit es auf GitHub ohne Installation läuft.
"""
import base64, gzip, io, json, os, struct, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HIER = os.path.dirname(os.path.abspath(__file__))
STAND = sys.argv[1] if len(sys.argv) > 1 else 'stand.json.gz'
AUS = sys.argv[2] if len(sys.argv) > 2 else 'ah.json'
URL = 'https://api.hypixel.net/v2/skyblock/auctions?page='
TAG = 864e5
ECHT_MIN = 8          # so viele echte Käufe braucht ein Item, damit die 60-s-Liste zählt
ECHT_FENSTER = 9e5    # und so viel abgedeckte Zeit insgesamt (15 Min Stichproben)
PL = json.load(open(os.path.join(HIER, 'petlevel.json'), encoding='utf-8'))


def hol(n):
    for k in range(4):
        try:
            r = urllib.request.Request(URL + str(n), headers={'User-Agent': 'forge-planer (github.com/ah-hypixel/forge-planer)', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(r, timeout=60) as a:
                b = a.read()
                if a.headers.get('Content-Encoding') == 'gzip':
                    b = gzip.decompress(b)
            j = json.loads(b)
            if j.get('success'):
                return j
        except Exception as e:
            print('Seite', n, 'Versuch', k + 1, e)
        time.sleep(2 + 3 * k)
    return None


def hol_ended():
    try:
        r = urllib.request.Request(URL.replace('auctions?page=', 'auctions_ended'), headers={'User-Agent': 'forge-planer (github.com/ah-hypixel/forge-planer)', 'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(r, timeout=60) as a:
            b = a.read()
            if a.headers.get('Content-Encoding') == 'gzip':
                b = gzip.decompress(b)
        j = json.loads(b)
        return j if j.get('success') else None
    except Exception as e:
        print('auctions_ended:', e)
        return None


def echt_zaehlen(st, e):
    """Eine Stichprobe aus auctions_ended in den Stand: [Zeit, abgedeckte ms, {Schlüssel: Sofortkäufe}]."""
    t = e['lastUpdated']
    alt = st.get('e_t', 0)
    if t <= alt:
        return
    fenster = min(60000, t - alt) if alt else 60000
    vorher, z, ids = set(st.get('e_ids', [])), {}, []
    for a in e.get('auctions', []):
        ids.append(a['auction_id'][:16])
        if not a.get('bin') or a['auction_id'][:16] in vorher:
            continue
        try:
            d = nbt(gzip.decompress(base64.b64decode(a['item_bytes'])))
            ea = extra(d)
            k = ea and schluessel(ea)
        except Exception:
            continue
        if k:
            z[k] = z.get(k, 0) + 1
    st['e'] = [x for x in st.get('e', []) if x[0] > t - TAG] + [[t, fenster, z]]
    st['e_t'], st['e_ids'] = t, ids


def echt_je_tag(st):
    """Verkäufe/Tag aus den Stichproben, nur für Items mit genug echten Käufen."""
    E = st.get('e', [])
    w = sum(x[1] for x in E)
    if w < ECHT_FENSTER:
        return {}
    n = {}
    for _, _, z in E:
        for k, m in z.items():
            n[k] = n.get(k, 0) + m
    return {k: round(m * TAG / w, 1) for k, m in n.items() if m >= ECHT_MIN}


# ---------- NBT ----------
def nbt(b):
    f = io.BytesIO(b)
    r = f.read

    def s():
        n = struct.unpack('>H', r(2))[0]
        return r(n).decode('utf-8', 'replace')

    def wert(t):
        if t == 1: return struct.unpack('>b', r(1))[0]
        if t == 2: return struct.unpack('>h', r(2))[0]
        if t == 3: return struct.unpack('>i', r(4))[0]
        if t == 4: return struct.unpack('>q', r(8))[0]
        if t == 5: return struct.unpack('>f', r(4))[0]
        if t == 6: return struct.unpack('>d', r(8))[0]
        if t == 7: n = struct.unpack('>i', r(4))[0]; r(n); return None
        if t == 8: return s()
        if t == 9:
            u, n = struct.unpack('>bi', r(5))
            return [wert(u) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                u = r(1)[0]
                if u == 0:
                    return d
                k = s()
                d[k] = wert(u)
        if t == 11: n = struct.unpack('>i', r(4))[0]; r(4 * n); return None
        if t == 12: n = struct.unpack('>i', r(4))[0]; r(8 * n); return None
        raise ValueError('NBT-Typ %d' % t)
    t = r(1)[0]
    s()
    return wert(t)


def extra(d):
    """ExtraAttributes (alte Form) oder minecraft:custom_data (neue Form) mit Item-ID."""
    if isinstance(d, dict):
        for k in ('ExtraAttributes', 'minecraft:custom_data'):
            x = d.get(k)
            if isinstance(x, dict) and isinstance(x.get('id'), str):
                return x
        for v in d.values():
            x = extra(v)
            if x:
                return x
    elif isinstance(d, list):
        for v in d:
            x = extra(v)
            if x:
                return x
    return None


def anzahl(d):
    i = d.get('i', [{}])[0] if isinstance(d, dict) else {}
    return max(1, int(i.get('Count') or i.get('count') or 1))


# ---------- Pets ----------
def stufe(typ, sel, xp):
    c = PL['cu'].get(typ, {})
    off = (c.get('rarity_offset') or PL['off']).get(sel, 20)
    l = PL['lv'][off:off + 99]
    if c.get('type') == 1:
        l = l + c.get('pet_levels', [])
    mx = c.get('max_level', 100)
    n, s = 1, 0
    for x in l[:mx - 1]:
        s += x
        if xp < s:
            break
        n += 1
    return n, mx


def schluessel(ea):
    """Item-ID, unter der das Angebot zählt; bei Pets 'PET:TYP|SELTENHEIT|lo' oder '|hi'; None = nicht zählen."""
    i = ea['id']
    if i == 'PET':
        try:
            p = json.loads(ea.get('petInfo') or '{}')
        except Exception:
            return None
        if p.get('heldItem') == 'PET_ITEM_TIER_BOOST' or not p.get('type') or not p.get('tier'):
            return None
        n, mx = stufe(p['type'], p['tier'], float(p.get('exp') or 0))
        b = 'lo' if n <= 10 else 'hi' if n >= mx else None
        return b and 'PET:%s|%s|%s' % (p['type'], p['tier'], b)
    if i == 'ENCHANTED_BOOK':
        e = ea.get('enchantments') or {}
        return 'ENCHANTMENT_%s_%s' % (next(iter(e)).upper(), e[next(iter(e))]) if len(e) == 1 else None
    return i


def main():
    t0 = time.time()
    j0 = hol(0)
    if not j0:
        sys.exit('Hypixel antwortet nicht')
    seiten = [j0] + list(ThreadPoolExecutor(8).map(hol, range(1, j0['totalPages'])))
    fehlt = sum(1 for x in seiten if x is None)
    jetzt = j0['lastUpdated']
    lb, lb2, akt, kaputt = {}, {}, {}, 0
    for j in seiten:
        for a in (j or {}).get('auctions', []):
            if not a.get('bin') or a.get('claimed') or a['end'] < jetzt:
                continue
            try:
                d = nbt(gzip.decompress(base64.b64decode(a['item_bytes'])))
                ea = extra(d)
                k = ea and schluessel(ea)
            except Exception:
                kaputt += 1
                continue
            if not k:
                continue
            p = a['starting_bid'] / anzahl(d)
            if not (lb.get(k, 1e300) <= p):
                if k in lb:
                    lb2[k] = lb[k]
                lb[k] = p
            elif not (lb2.get(k, 1e300) <= p):
                lb2[k] = p
            akt[a['uuid'][:16]] = [k, a['end']]
    print('Seiten', len(seiten), 'fehlen', fehlt, 'Angebote', len(akt), 'Items', len(lb), 'unlesbar', kaputt, '%.1f s' % (time.time() - t0))

    try:
        st = json.load(gzip.open(STAND, 'rt', encoding='utf-8'))
    except Exception:
        st = {'zeit': 0, 'alt': {}, 'weg': {}, 'laeufe': []}
    e = hol_ended()
    if e:
        echt_zaehlen(st, e)
    if fehlt or jetzt <= st['zeit']:
        print('kein Zählen:', 'Seiten fehlen' if fehlt else 'Hypixel nicht neu')
    else:
        z = {}
        for u, (k, end, w) in st['weg'].items():   # beim letzten Mal verschwunden: bleibt es weg, war es ein Verkauf
            if u not in akt:
                z[k] = z.get(k, 0) + 1
        st['weg'] = {u: [k, e, jetzt] for u, (k, e) in st['alt'].items() if u not in akt and e > jetzt}
        st['laeufe'] = [x for x in st['laeufe'] if x[0] > jetzt - TAG] + [[jetzt, z]]
        st['alt'], st['zeit'] = akt, jetzt
    gz = io.BytesIO()
    with gzip.open(gz, 'wt', encoding='utf-8') as f:
        json.dump(st, f, separators=(',', ':'))
    open(STAND, 'wb').write(gz.getvalue())

    l = st['laeufe']
    spanne = (jetzt - l[0][0]) if len(l) > 1 else 0
    v = {}
    if spanne > 36e5:   # erst ab einer Stunde Daten hochrechnen
        for _, z in l[1:]:
            for k, n in z.items():
                v[k] = v.get(k, 0) + n
        v = {k: round(n * TAG / spanne, 1) for k, n in v.items()}
    echt = echt_je_tag(st)
    v.update(echt)
    aus = {'t': jetzt, 'h': round(spanne / 36e5, 1), 'p': {}, 'v': {}, 'pt': {}}
    for k, p in lb.items():
        if k.startswith('PET:'):
            t, b = k[4:].rsplit('|', 1)
            x = aus['pt'].setdefault(t, [0, 0, 0, 0])
            x[0 if b == 'lo' else 1] = round(p)
        else:
            aus['p'][k] = round(p, 1) if p < 100 else round(p)
    for k, n in v.items():
        if k.startswith('PET:'):
            t, b = k[4:].rsplit('|', 1)
            aus['pt'].setdefault(t, [0, 0, 0, 0])[2 if b == 'lo' else 3] = n
        else:
            aus['v'][k] = n
    json.dump(aus, open(AUS, 'w', encoding='utf-8'), separators=(',', ':'))
    # Zweitniedrigster Sofortkauf, für den AH-Flipper der Mod (Karl 03.12.2026): steckt ein neues billiges Angebot schon
    # in diesem Abbild, ist es selbst der niedrigste Preis; verglichen wird dann mit dem nächsten.
    zw = {'t': jetzt, 'p': {}, 'pt': {}}
    for k, p in lb2.items():
        if k.startswith('PET:'):
            t, b = k[4:].rsplit('|', 1)
            zw['pt'].setdefault(t, [0, 0])[0 if b == 'lo' else 1] = round(p)
        else:
            zw['p'][k] = round(p, 1) if p < 100 else round(p)
    json.dump(zw, open(os.path.join(os.path.dirname(AUS) or '.', 'zweit.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    print('ah.json', os.path.getsize(AUS), 'Bytes, Verkaufsdaten über', aus['h'], 'Std;', len(echt), 'Items aus echten Käufen,', round(sum(x[1] for x in st.get('e', [])) / 6e4), 'Min Stichproben')


if __name__ == '__main__':
    main()
