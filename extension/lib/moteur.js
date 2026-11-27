// Appel du moteur installé sur le PC (127.0.0.1 seulement).
export const ADRESSE = "http://127.0.0.1:47811";

export async function appeler(methode, chemin, corps) {
  try {
    const options = { method: methode, headers: {} };
    if (corps !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(corps);
    }
    const reponse = await fetch(ADRESSE + chemin, options);
    const donnees = await reponse.json().catch(() => ({}));
    if (!reponse.ok) {
      return { ok: false, statut: reponse.status, erreur: donnees.erreur || `Erreur ${reponse.status}` };
    }
    return { ok: true, statut: reponse.status, donnees };
  } catch (e) {
    return {
      ok: false,
      statut: 0,
      erreur: "Le moteur ne répond pas : est-il installé et lancé sur ce PC ? " +
        "(il démarre à l'ouverture de session Windows)",
    };
  }
}
