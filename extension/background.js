// Service d'arrière-plan : relaie les demandes de la page vers le moteur local.
import { appeler } from "./lib/moteur.js";

chrome.runtime.onMessage.addListener((message, expediteur, repondre) => {
  if (message && message.type === "moteur") {
    appeler(message.methode, message.chemin, message.corps).then(repondre);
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
