const test = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const page = require("../extension/lib/page.js");

function dom(html) {
  return new JSDOM(`<!doctype html><body>${html}</body>`).window;
}

test("un champ avec un identifiant stable est retrouvé", () => {
  const w = dom(`<form><label for="anam">Anamnèse</label><textarea id="anam"></textarea></form>`);
  const s = page.selecteurPour(w.document.getElementById("anam"));
  assert.equal(s.id, "anam");
  assert.equal(page.trouver(w.document, s), w.document.getElementById("anam"));
});

test("un identifiant qui change à chaque page n'est pas utilisé", () => {
  const html = (n) => `<div><span>x</span><textarea id="ext-gen${n}" name="clinique"></textarea></div>`;
  const s = page.selecteurPour(dom(html(1234)).document.querySelector("textarea"));
  assert.equal(s.id, undefined);
  const w2 = dom(html(9876));
  assert.equal(page.trouver(w2.document, s), w2.document.querySelector("textarea"));
});

test("sans identifiant ni nom, le chemin dans la page sert", () => {
  const html = `<table><tr><td>Nom</td><td><b>Filou</b></td></tr><tr><td>Espèce</td><td><b>Chien</b></td></tr></table>`;
  const w = dom(html);
  const cible = w.document.querySelectorAll("b")[1];
  const s = page.selecteurPour(cible);
  assert.equal(page.trouver(dom(html).document, s).textContent, "Chien");
});

test("un champ dans un cadre de la même origine est retrouvé", () => {
  const w = dom(`<iframe id="prestation"></iframe>`);
  const cadre = w.document.getElementById("prestation");
  cadre.contentDocument.body.innerHTML = `<textarea name="clinique"></textarea>`;
  const champ = cadre.contentDocument.querySelector("textarea");
  const s = page.selecteurPour(champ);
  assert.deepEqual(s.cadres, ["#prestation"]);
  assert.equal(page.trouver(w.document, s), champ);
  assert.equal(page.documents(w.document).length, 2);
});

test("un champ introuvable rend null", () => {
  assert.equal(page.trouver(dom("<p></p>").document, { id: "absent", css: "textarea" }), null);
  assert.equal(page.trouver(dom("<p></p>").document, null), null);
});

test("le texte est ajouté à la suite, jamais à la place", () => {
  const w = dom(`<textarea>Déjà écrit   </textarea><textarea></textarea>`);
  const [plein, vide] = w.document.querySelectorAll("textarea");
  const evenements = [];
  plein.addEventListener("input", () => evenements.push("input"));
  plein.addEventListener("change", () => evenements.push("change"));
  page.ajouterTexte(plein, "Nouveau");
  page.ajouterTexte(vide, "Seul");
  assert.equal(plein.value, "Déjà écrit\n\nNouveau");
  assert.equal(vide.value, "Seul");
  assert.deepEqual(evenements, ["input", "change"]);
});

test("place restante comptée comme dans VetoPartner", () => {
  const w = dom(`<textarea>a\nb</textarea><textarea></textarea>`);
  const [plein, vide] = w.document.querySelectorAll("textarea");
  assert.equal(page.longueur("a\nb"), 4);
  assert.equal(page.placeRestante(vide), 3000);
  assert.equal(page.placeRestante(plein), 3000 - 4 - 4);
});

test("lecture du texte d'un élément", () => {
  const w = dom(`<select><option>Chat</option><option selected>Chien</option></select>
                 <span>  Filou \n  le chien </span><input value=" 12,4 kg ">`);
  assert.equal(page.lireTexte(w.document.querySelector("select")), "Chien");
  assert.equal(page.lireTexte(w.document.querySelector("span")), "Filou le chien");
  assert.equal(page.lireTexte(w.document.querySelector("input")), "12,4 kg");
  assert.equal(page.lireTexte(null), "");
});

test("bouton Valider reconnu", () => {
  const w = dom(`<button id="a"><span>Valider</span></button><button id="b">Invalider</button>
                 <input type="submit" id="c" value="Valider"><a id="d">Annuler</a>`);
  const d = w.document;
  assert.equal(page.estBoutonValider(d.querySelector("#a span")), true);
  assert.equal(page.estBoutonValider(d.getElementById("b")), false);
  assert.equal(page.estBoutonValider(d.getElementById("c")), true);
  assert.equal(page.estBoutonValider(d.getElementById("d")), false);
});

test("clé de fiche : même numéro, même clé ; vide sans numéro", async () => {
  const a = await page.cleFiche("250 26 9999 999 999");
  assert.match(a, /^[0-9a-f]{64}$/);
  assert.equal(await page.cleFiche("250269999999999"), a);
  assert.equal(await page.cleFiche("  "), "");
});

test("liste des éléments à apprendre", () => {
  const requis = page.CHAMPS.filter((c) => c.requis).map((c) => c.cle);
  assert.deepEqual(requis, ["anamnese", "clinique", "animal", "proprietaire", "identification"]);
});
