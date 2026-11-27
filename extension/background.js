// Service d'arrière-plan : relaie les demandes de la page vers le moteur local.
// Affiche aussi un point rouge sur l'icône tant qu'une écoute tourne sur le poste.
import { appeler } from "./lib/moteur.js";

function pastille(ecoute) {
  try {
    chrome.action.setBadgeText({ text: ecoute ? "●" : "" });
    if (ecoute) chrome.action.setBadgeBackgroundColor({ color: "#d93025" });
    chrome.action.setTitle({ title: ecoute ? "Compte rendu véto — écoute en cours" : "Compte rendu véto" });
  } catch (e) {
    // pas d'icône disponible : sans importance
  }
}

function suivreEcoute(methode, chemin, reponse) {
  if (!reponse || !reponse.ok) return;
  if (methode === "GET" && chemin === "/etat") {
    pastille(Boolean(reponse.donnees && reponse.donnees.ecoute_active));
  } else if (methode === "POST" && chemin === "/consultations") {
    pastille(true);
  } else if (methode === "POST" && /\/(terminer|effacer)$/.test(chemin)) {
    pastille(false);
  }
}

chrome.runtime.onMessage.addListener((message, expediteur, repondre) => {
  if (message && message.type === "moteur") {
    appeler(message.methode, message.chemin, message.corps).then((reponse) => {
      suivreEcoute(message.methode, message.chemin, reponse);
      repondre(reponse);
    });
    return true; // réponse asynchrone
  }
  if (message && message.type === "ouvrirReglages") {
    chrome.runtime.openOptionsPage();
  }
  return false;
});

chrome.runtime.onInstalled.addListener((details) => {
  if (details.reason === "install") chrome.runtime.openOptionsPage();
});
