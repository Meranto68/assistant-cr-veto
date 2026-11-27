// Appels au moteur comme dans le vrai Chrome : pas d'en-tête Origin sur les lectures (GET),
// donc l'extension demande un jeton au moteur (POST /jeton) et le joint à ses lectures.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "extension", "lib", "moteur.js"), "utf8")
  .replace(/^export /gm, "");

function charger(fauxFetch) {
  return new Function("fetch", `${source}\nreturn { appeler };`)(fauxFetch);
}

function reponse(statut, donnees) {
  return { ok: statut >= 200 && statut < 300, status: statut, json: async () => donnees };
}

// Faux moteur : refuse les lectures sans le bon jeton, donne le jeton aux envois de l'extension.
function fauxMoteur() {
  const m = { jeton: "J1", demandes: [], extensionReconnue: true };
  m.fetch = async (url, options) => {
    const chemin = url.replace("http://127.0.0.1:47811", "");
    const entetes = options.headers || {};
    m.demandes.push({ methode: options.method, chemin, jeton: entetes["X-Assistant-Jeton"] });
    if (options.method === "POST" && chemin === "/jeton") {
      return m.extensionReconnue ? reponse(200, { jeton: m.jeton })
        : reponse(403, { erreur: "Extension refusée : ce n'est pas celle installée avec le moteur." });
    }
    if (options.method === "GET" && entetes["X-Assistant-Jeton"] !== m.jeton) {
      return reponse(403, { erreur: "Accès refusé : jeton de l'extension absent ou périmé.", code: "jeton" });
    }
    return reponse(200, { chemin });
  };
  return m;
}

test("une lecture demande d'abord le jeton, puis le réutilise", async () => {
  const m = fauxMoteur();
  const { appeler } = charger(m.fetch);
  assert.deepEqual(await appeler("GET", "/micros"), { ok: true, statut: 200, donnees: { chemin: "/micros" } });
  assert.equal((await appeler("GET", "/etat")).ok, true);
  assert.equal(m.demandes.filter((d) => d.chemin === "/jeton").length, 1);
  assert.equal(m.demandes.at(-1).jeton, "J1");
});

test("après un redémarrage du moteur (nouveau jeton), la lecture repasse toute seule", async () => {
  const m = fauxMoteur();
  const { appeler } = charger(m.fetch);
  await appeler("GET", "/etat");
  m.jeton = "J2";
  const r = await appeler("GET", "/micros");
  assert.equal(r.ok, true);
  assert.equal(m.demandes.at(-1).jeton, "J2");
});

test("une extension qui n'est pas la bonne reçoit le message clair du moteur", async () => {
  const m = fauxMoteur();
  m.extensionReconnue = false;
  const { appeler } = charger(m.fetch);
  const r = await appeler("GET", "/micros");
  assert.equal(r.ok, false);
  assert.match(r.erreur, /pas celle installée/);
});

test("moteur absent", async () => {
  const { appeler } = charger(async () => { throw new TypeError("Failed to fetch"); });
  const r = await appeler("GET", "/etat");
  assert.equal(r.ok, false);
  assert.match(r.erreur, /ne répond pas/);
});
