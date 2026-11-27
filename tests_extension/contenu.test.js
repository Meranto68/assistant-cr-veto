// Parcours du panneau dans une page simulée : apprendre la page, démarrer, remplir, valider.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const racine = path.join(__dirname, "..", "extension");
const PAGE = `<!doctype html><body>
  <h2 id="nom">Filou</h2><span id="proprio">Mme Exemple</span><span id="puce">250 26 9999 999 999</span>
  <span id="espece">Chien</span>
  <textarea id="anamnese">Déjà noté</textarea><textarea id="clinique"></textarea>
  <button id="valider">Valider</button></body>`;

function ouvrir({ html = PAGE, etat = {}, liste = [], test = true } = {}) {
  const w = new JSDOM(html, { runScripts: "outside-only", url: "https://veto.exemple.fr/prestation" }).window;
  const stockage = {};
  const appels = [];
  let suite = [];
  if (test) w.__assistantCRVetoTest = true;
  Object.defineProperty(w, "crypto", { value: require("node:crypto").webcrypto, configurable: true });
  w.TextEncoder = TextEncoder;
  w.chrome = {
    runtime: {
      sendMessage: async (m) => {
        appels.push(m);
        if (m.type !== "moteur") return undefined;
        if (m.chemin === "/etat") {
          return { ok: true, donnees: Object.assign({ connexion: { etat: "connecte" }, micro: { nom: "Micro" },
            modele: { etat: "pret" }, ecoute_active: null }, etat) };
        }
        if (m.chemin.startsWith("/consultations?")) return { ok: true, donnees: liste };
        if (m.methode === "POST" && m.chemin === "/consultations") return { ok: true, donnees: { id: "a".repeat(32) } };
        return suite.length ? suite.shift() : { ok: true, donnees: { etat: "ecoute", message: "" } };
      },
    },
    storage: {
      local: {
        get: async (cle) => ({ [cle]: stockage[cle] }),
        set: async (objet) => Object.assign(stockage, objet),
      },
    },
  };
  w.eval(fs.readFileSync(path.join(racine, "lib", "page.js"), "utf8"));
  w.eval(fs.readFileSync(path.join(racine, "contenu.js"), "utf8"));
  const ombre = w.__assistantCRVetoOmbre;
  return { w, ombre, stockage, appels, prochaines: (r) => suite.push(...r) };
}

const attendre = (ms = 30) => new Promise((r) => setTimeout(r, ms));

function cliquer(w, el) {
  el.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true, composed: true }));
}

async function apprendre(w, ombre) {
  cliquer(w, ombre.querySelector(".configurer"));
  const d = w.document;
  for (const id of ["anamnese", "clinique", "nom", "proprio", "puce"]) {
    cliquer(w, d.getElementById(id));
  }
  cliquer(w, ombre.querySelector(".passer")); // vétérinaire
  cliquer(w, d.getElementById("espece"));
  for (let i = 0; i < 8; i += 1) cliquer(w, ombre.querySelector(".passer"));
  cliquer(w, d.getElementById("valider"));    // le clic d'apprentissage ne valide rien
  await attendre();
}

test("apprendre la page, démarrer, remplir à la suite, puis effacer à la validation", async () => {
  const { w, ombre, stockage, appels, prochaines } = ouvrir();
  await attendre();
  await apprendre(w, ombre);
  const cfg = stockage.pages["https://veto.exemple.fr"];
  assert.equal(cfg.anamnese.id, "anamnese");
  assert.equal(cfg.identification.id, "puce");
  assert.equal(cfg.veterinaire, undefined);

  cliquer(w, ombre.querySelector(".demarrer"));
  await attendre(80);
  const depart = appels.find((m) => m.methode === "POST" && m.chemin === "/consultations");
  assert.deepEqual(JSON.parse(JSON.stringify(depart.corps.noms)), { animal: ["Filou"], proprietaire: ["Mme Exemple"], veterinaire: [] });
  assert.equal(depart.corps.fiche.espece, "Chien");
  assert.match(depart.corps.cle, /^[0-9a-f]{64}$/);
  assert.equal(depart.corps.place_anamnese, 3000 - 9 - 4);
  assert.equal(ombre.querySelector(".tete .point").hidden, false);

  prochaines([{ ok: true, donnees: { ok: true } },
              { ok: true, donnees: { etat: "pret", resultat: { anamnese: "Se gratte", clinique: "T 38,6 °C",
                doutes: [{ champ: "clinique", extrait: "T 38,6 °C", raison: "Chiffre dit par une voix incertaine" }] } } }]);
  cliquer(w, ombre.querySelector(".terminer"));
  await attendre(120);
  assert.equal(w.document.getElementById("anamnese").value, "Déjà noté\n\nSe gratte");
  assert.equal(w.document.getElementById("clinique").value, "T 38,6 °C");
  assert.match(ombre.querySelector(".liste").textContent, /voix incertaine/);

  cliquer(w, w.document.getElementById("valider"));
  await attendre(1700);
  assert.ok(appels.some((m) => m.chemin === `/consultations/${"a".repeat(32)}/effacer`));
  w.close();
});

test("remplissage bloqué si une autre fiche est ouverte", async () => {
  const { w, ombre, prochaines } = ouvrir();
  await attendre();
  await apprendre(w, ombre);
  cliquer(w, ombre.querySelector(".demarrer"));
  await attendre(80);
  w.document.getElementById("puce").textContent = "250 26 1111 111 111";
  prochaines([{ ok: true, donnees: { ok: true } },
              { ok: true, donnees: { etat: "pret", resultat: { anamnese: "A", clinique: "B", doutes: [] } } }]);
  cliquer(w, ombre.querySelector(".terminer"));
  await attendre(120);
  assert.equal(w.document.getElementById("clinique").value, "");
  assert.match(ombre.querySelector(".msg").textContent, /bloqué/);
  w.close();
});


test("la page ne peut ni lire ni cliquer le panneau", async () => {
  const { w, ombre } = ouvrir({ test: false });
  await attendre();
  assert.equal(w.document.getElementById("assistant-cr-veto").shadowRoot, null);
  assert.equal(ombre, undefined);
  w.close();
});

test("une écoute en cours sur le poste est affichée même après rechargement", async () => {
  const { w, ombre } = ouvrir({ etat: { ecoute_active: { id: "b".repeat(32), cle: "x" } } });
  await attendre(80);
  assert.equal(ombre.querySelector(".terminer").hidden, false);
  assert.equal(ombre.querySelector(".tete .point").hidden, false);
  w.close();
});

test("un ancien compte rendu n'est jamais rempli tout seul", async () => {
  const { w, ombre, stockage, prochaines } = ouvrir();
  await attendre();
  await apprendre(w, ombre);
  const cle = await w.AssistantPage.cleFiche("250 26 9999 999 999|Filou");
  const w2 = ouvrir({ liste: [{ id: "c".repeat(32), cle, etat: "pret", rempli: false, cree_le: 1764230000 }] });
  w2.stockage.pages = stockage.pages;
  w.close();
  w2.prochaines([{ ok: true, donnees: { etat: "pret", rempli: false, cree_le: 1764230000,
    resultat: { anamnese: "Ancien", clinique: "Ancien", doutes: [] } } }]);
  await attendre(60);
  w2.w.dispatchEvent(new w2.w.Event("focus"));
  await attendre(120);
  assert.equal(w2.w.document.getElementById("clinique").value, "");
  assert.equal(w2.ombre.querySelector(".remplir").hidden, false);
  w2.w.close();
});

test("pas de remplissage si la place manque, et un seul remplissage même en double-cliquant", async () => {
  const plein = PAGE.replace("<textarea id=\"anamnese\">Déjà noté</textarea>",
    `<textarea id="anamnese">${"x".repeat(2990)}</textarea>`);
  const { w, ombre, appels, prochaines } = ouvrir({ html: plein });
  await attendre();
  await apprendre(w, ombre);
  cliquer(w, ombre.querySelector(".demarrer"));
  await attendre(80);
  prochaines([{ ok: true, donnees: { ok: true } },
              { ok: true, donnees: { etat: "pret", rempli: false, resultat: { anamnese: "y".repeat(100), clinique: "B", doutes: [] } } }]);
  cliquer(w, ombre.querySelector(".terminer"));
  await attendre(120);
  assert.equal(w.document.getElementById("anamnese").value.length, 2990);
  assert.equal(w.document.getElementById("clinique").value, "B");
  assert.match(ombre.querySelector(".msg").textContent, /place/);
  cliquer(w, ombre.querySelector(".remplir"));
  cliquer(w, ombre.querySelector(".remplir"));
  await attendre(60);
  assert.equal(w.document.getElementById("clinique").value, "B");
  assert.ok(appels.some((m) => m.chemin === `/consultations/${"a".repeat(32)}/rempli`));
  w.close();
});
