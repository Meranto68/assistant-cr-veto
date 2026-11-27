import { appeler } from "./lib/moteur.js";
import { oublierSite, sites } from "./lib/sites.js";

const $ = (id) => document.getElementById(id);
let microsCharges = false;

function message(id, texte, ok) {
  $(id).textContent = texte;
  $(id).className = ok === undefined ? "" : ok ? "ok" : "ko";
}

const ETATS_MODELE = {
  absent: "pas encore chargé (il se télécharge au premier essai ou à la première consultation)",
  chargement: "téléchargement ou chargement en cours…",
  pret: "prêt",
  erreur: "erreur",
};

async function chargerMicros(choisi, porte) {
  const r = await appeler("GET", "/micros");
  const liste = $("micros");
  liste.textContent = "";
  if (!r.ok) {
    message("micro", r.erreur, false);
    return;
  }
  if (!r.donnees.length) {
    message("micro", "Aucun micro trouvé. Vérifiez dans Windows (Paramètres > Système > Son > Entrée) " +
      "qu'un micro est activé, puis cliquez sur « Actualiser la liste ».", false);
  }
  const correspond = (m) => m.nom === choisi || (m.alias || []).includes(choisi);
  for (const m of r.donnees) {
    const option = document.createElement("option");
    option.value = m.nom;
    option.textContent = m.defaut ? `${m.nom} (micro par défaut de Windows)` : m.nom;
    option.selected = choisi ? correspond(m) : m.defaut;
    liste.append(option);
  }
  const trouve = !choisi || r.donnees.some(correspond);
  if (!trouve) message("micro", `Le micro choisi (« ${choisi} ») n'est pas branché.`, false);
  $("porte").checked = porte;
  microsCharges = true;
  return trouve && r.donnees.length > 0;
}

async function rafraichir() {
  const r = await appeler("GET", "/etat");
  if (!r.ok) {
    message("moteur", r.erreur, false);
    return;
  }
  const e = r.donnees;
  message("moteur", `Moteur prêt, version ${e.version}.`, true);
  const c = e.connexion;
  if (c.etat === "connecte") message("chatgpt", `Connecté : ${c.email}`, true);
  else if (c.etat === "en_cours") message("chatgpt", "Connexion en cours dans le navigateur…");
  else message("chatgpt", c.message || "Non connecté.", false);
  if (!microsCharges) await chargerMicros(e.micro.nom, e.micro.porte);
  for (const radio of document.querySelectorAll('input[name="modele"]')) radio.checked = radio.value === e.modele.nom;
  message("modele", `Modèle : ${ETATS_MODELE[e.modele.etat] || e.modele.etat}${e.modele.message ? " — " + e.modele.message : ""}`,
    e.modele.etat !== "erreur");
}

async function afficherSites() {
  const ul = $("sites");
  ul.textContent = "";
  const liste = await sites();
  if (!liste.length) {
    const li = document.createElement("li");
    li.textContent = "Aucun site pour l'instant.";
    ul.append(li);
  }
  for (const origine of liste) {
    const li = document.createElement("li");
    li.textContent = origine + " ";
    const bouton = document.createElement("button");
    bouton.textContent = "Oublier ce site et sa configuration";
    bouton.onclick = async () => {
      await oublierSite(origine);
      afficherSites();
    };
    li.append(bouton);
    ul.append(li);
  }
}

$("connexion").onclick = async () => {
  const r = await appeler("POST", "/connexion");
  message("chatgpt", r.ok ? "Une page de connexion s'ouvre dans le navigateur…" : r.erreur, r.ok ? undefined : false);
};
$("deconnexion").onclick = async () => {
  const r = await appeler("POST", "/deconnexion");
  message("chatgpt", r.ok ? "Déconnecté." : r.erreur, r.ok);
};
$("actualiser").onclick = async () => {
  message("micro", "Recherche des micros…");
  const r = await appeler("GET", "/etat");
  const choisi = r.ok ? r.donnees.micro.nom : "";
  const avant = $("micros").options.length;
  if (await chargerMicros(choisi, $("porte").checked)) {
    message("micro", `${$("micros").options.length} micro(s) trouvé(s)` +
      ($("micros").options.length > avant ? " (nouveaux micros ajoutés)." : "."), true);
  }
};
$("choisir").onclick = async () => {
  const r = await appeler("POST", "/micro", { nom: $("micros").value, porte: $("porte").checked });
  message("micro", r.ok ? "Micro enregistré. Faites maintenant l'essai." : r.erreur, r.ok);
};
$("essai").onclick = async () => {
  message("micro", "Parlez normalement pendant 5 secondes…");
  $("essai").disabled = true;
  const r = await appeler("POST", "/micro/essai");
  $("essai").disabled = false;
  if (!r.ok) {
    message("micro", r.erreur, false);
    return;
  }
  const d = r.donnees;
  const morceaux = [`Niveau : ${d.niveau_db} dB.`, d.message];
  if (d.texte) morceaux.push(`Entendu : « ${d.texte} »`);
  message("micro", morceaux.filter(Boolean).join(" "), d.niveau_db > -50);
};
for (const radio of document.querySelectorAll('input[name="modele"]')) {
  radio.onchange = async () => {
    const r = await appeler("POST", "/modele", { nom: radio.value });
    if (!r.ok) message("modele", r.erreur, false);
  };
}

rafraichir();
afficherSites();
setInterval(rafraichir, 2000);
