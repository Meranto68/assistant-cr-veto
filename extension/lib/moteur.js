// Appel du moteur installé sur le PC (127.0.0.1 seulement).
// Chrome n'envoie pas l'en-tête Origin sur les lectures (GET) d'une extension autorisée sur
// l'adresse : le moteur exige alors un jeton, que l'extension obtient par un envoi (POST /jeton),
// qui porte toujours Origin. Le jeton reste en mémoire, jamais enregistré.
export const ADRESSE = "http://127.0.0.1:47811";
const ENTETE_JETON = "X-Assistant-Jeton";
let jeton = null;

async function envoyer(methode, chemin, corps) {
  const options = { method: methode, headers: {} };
  if (corps !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(corps);
  }
  if (jeton) options.headers[ENTETE_JETON] = jeton;
  const reponse = await fetch(ADRESSE + chemin, options);
  const donnees = await reponse.json().catch(() => ({}));
  return { reponse, donnees };
}

function resultat({ reponse, donnees }) {
  if (!reponse.ok) {
    return { ok: false, statut: reponse.status, erreur: donnees.erreur || `Erreur ${reponse.status}` };
  }
  return { ok: true, statut: reponse.status, donnees };
}

export async function appeler(methode, chemin, corps) {
  try {
    let r = await envoyer(methode, chemin, corps);
    if (r.reponse.status === 403 && r.donnees.code === "jeton") {
      // Premier appel, ou moteur redémarré depuis : on redemande le jeton, une fois.
      const j = await envoyer("POST", "/jeton");
      if (!j.reponse.ok || !j.donnees.jeton) return resultat(j);
      jeton = j.donnees.jeton;
      r = await envoyer(methode, chemin, corps);
    }
    return resultat(r);
  } catch (e) {
    return {
      ok: false,
      statut: 0,
      erreur: "Le moteur ne répond pas : est-il installé et lancé sur ce PC ? " +
        "(il démarre à l'ouverture de session Windows)",
    };
  }
}
