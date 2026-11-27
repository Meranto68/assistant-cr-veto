import { appeler } from "./lib/moteur.js";
import { activerSite, sites } from "./lib/sites.js";

const $ = (id) => document.getElementById(id);

function ligne(id, texte, ok) {
  $(id).textContent = texte;
  $(id).className = ok ? "ok" : "ko";
}

async function afficher() {
  const etat = await appeler("GET", "/etat");
  if (!etat.ok) {
    ligne("moteur", etat.erreur, false);
  } else {
    const e = etat.donnees;
    ligne("moteur", `Moteur prêt (version ${e.version})`, true);
    const connecte = e.connexion.etat === "connecte";
    ligne("chatgpt", connecte ? `ChatGPT connecté (${e.connexion.email})` : "ChatGPT non connecté : voir Réglages", connecte);
    ligne("micro", e.micro.nom ? `Micro : ${e.micro.nom}` : "Micro non choisi : voir Réglages", Boolean(e.micro.nom));
  }
  const [onglet] = await chrome.tabs.query({ active: true, currentWindow: true });
  let origine = "";
  try {
    origine = new URL(onglet.url).origin;
  } catch (e) {
    origine = "";
  }
  if (!/^https?:/.test(origine)) {
    $("site").textContent = "Ouvrez VetoPartner dans cet onglet pour l'utiliser.";
    return;
  }
  const actifs = await sites();
  if (actifs.includes(origine)) {
    $("site").textContent = `Actif sur ${origine}`;
    $("site").className = "ok";
  } else {
    $("site").textContent = `Pas encore utilisé sur ${origine}`;
    $("activer").hidden = false;
    $("activer").onclick = async () => {
      const fait = await activerSite(origine, onglet.id);
      $("site").textContent = fait ? `Actif sur ${origine} : le panneau apparaît sur la page.` : "Autorisation refusée.";
      $("site").className = fait ? "ok" : "ko";
      $("activer").hidden = fait;
    };
  }
}

$("reglages").onclick = () => chrome.runtime.openOptionsPage();
afficher();
