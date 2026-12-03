// Vermittler für den Forge-Planer: startet den Sammler auf GitHub, ohne dass der Schlüssel in die Seite muss.
// - POST von der Seite ("Aktualisieren"): Sammler für alle starten
// - Zeitplan alle 5 Minuten: dasselbe, weil der Takt von GitHub selbst unzuverlässig ist
// Höchstens ein Lauf auf einmal und keiner, wenn der letzte vor weniger als 2 Minuten begann.
// Der GitHub-Schlüssel liegt als Geheimnis GH_TOKEN im Worker (nur "Actions: Lesen und Schreiben" für dieses eine Repo).

const REPO = 'ah-hypixel/forge-planer', ABLAUF = 'daten.yml', SEITE = 'https://ah-hypixel.github.io';

const gh = (env, pfad, opt = {}) => fetch('https://api.github.com/repos/' + REPO + pfad, {
  ...opt,
  headers: {
    Authorization: 'Bearer ' + env.GH_TOKEN,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'forge-planer-worker',
  },
});

async function starte(env) {
  const r = await gh(env, '/actions/workflows/' + ABLAUF + '/runs?per_page=5');
  if (!r.ok) return { lauf: 'fehler', code: r.status };
  const l = (await r.json()).workflow_runs || [];
  if (l.some(x => x.status !== 'completed')) return { lauf: 'läuft' };
  if (l[0] && Date.now() - Date.parse(l[0].created_at) < 120e3) return { lauf: 'frisch' };
  const d = await gh(env, '/actions/workflows/' + ABLAUF + '/dispatches', { method: 'POST', body: JSON.stringify({ ref: 'main' }) });
  return d.status === 204 ? { lauf: 'gestartet' } : { lauf: 'fehler', code: d.status };
}

export default {
  async fetch(req, env) {
    const o = req.headers.get('Origin') || '';
    const cors = { 'Access-Control-Allow-Origin': o === SEITE || o === 'null' ? o : SEITE, 'Access-Control-Allow-Methods': 'POST, OPTIONS', Vary: 'Origin' };
    if (req.method === 'OPTIONS') return new Response(null, { headers: cors });
    if (req.method !== 'POST') return new Response('Forge-Planer', { headers: cors });
    return new Response(JSON.stringify(await starte(env)), { headers: { ...cors, 'Content-Type': 'application/json' } });
  },
  async scheduled(ev, env, ctx) {
    ctx.waitUntil(starte(env));
  },
};
