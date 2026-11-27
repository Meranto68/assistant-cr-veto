// Panneau sur la page VetoPartner : Démarrer, Terminer, relire, et remplissage des champs.
// Ne clique jamais sur « Valider » : c'est le vétérinaire qui valide.
// Le panneau est fermé à la page (racine « closed ») et n'obéit qu'aux vrais clics.
(() => {
  "use strict";
  if (window.top !== window || window.__assistantCRVeto) return;
  window.__assistantCRVeto = true;

  const P = globalThis.AssistantPage;
  const ORIGINE = location.origin;
  // Drapeau des tests : la page ne peut pas le poser, elle vit dans un autre « monde » que l'extension.
  const ESSAI = window.__assistantCRVetoTest === true;

  // --- échanges --------------------------------------------------------------------------------
  const moteur = (methode, chemin, corps) =>
    chrome.runtime.sendMessage({ type: "moteur", methode, chemin, corps });
  const lire = async (cle) => (await chrome.storage.local.get(cle))[cle];

  async function config() {
    return ((await lire("pages")) || {})[ORIGINE] || null;
  }
  async function sauverConfig(cfg) {
    const pages = (await lire("pages")) || {};
    pages[ORIGINE] = cfg;
    await chrome.storage.local.set({ pages });
  }
  async function consultationGardee() {
    return ((await lire("enCours")) || {})[ORIGINE] || null;
  }
  async function garderConsultation(c) {
    const tout = (await lire("enCours")) || {};
    if (c) tout[ORIGINE] = c;
    else delete tout[ORIGINE];
    await chrome.storage.local.set({ enCours: tout });
  }

  // --- panneau ---------------------------------------------------------------------------------
  const hote = document.createElement("div");
  hote.id = "assistant-cr-veto";
  const ombre = hote.attachShadow({ mode: "closed" });
  if (ESSAI) window.__assistantCRVetoOmbre = ombre;
  ombre.innerHTML = `
    <style>
      .panneau { position: fixed; right: 16px; bottom: 16px; z-index: 2147483647; width: 350px;
        max-height: 80vh; overflow: auto; background: #fff; color: #1d2b2c; border: 1px solid #1f6f78;
        border-radius: 10px; box-shadow: 0 6px 24px rgba(0,0,0,.18); font: 14px system-ui, sans-serif; }
      .tete { display: flex; align-items: center; gap: 8px; padding: 8px 12px;
        background: #1f6f78; color: #fff; border-radius: 9px 9px 0 0; font-weight: 600; cursor: pointer; }
      .tete .titre { flex: 1; }
      .corps { padding: 10px 12px; }
      .reduit .corps { display: none; }
      p { margin: 6px 0; }
      .statut, .fiche { color: #55656a; font-size: 12px; }
      .point { display: inline-block; width: 11px; height: 11px; border-radius: 50%; background: #ff4d40;
        box-shadow: 0 0 0 2px #fff; animation: battre 1s infinite; }
      .point[hidden] { display: none; }
      .temps { font-size: 12px; }
      @keyframes battre { 50% { opacity: .25; } }
      .msg { white-space: pre-wrap; }
      .ko { color: #a3261b; } .ok { color: #17663a; } .alerte { color: #a3261b; font-weight: 600; }
      button { font: inherit; padding: 6px 10px; margin: 4px 4px 0 0; border-radius: 6px; cursor: pointer;
        border: 1px solid #1f6f78; background: #fff; color: #1f6f78; }
      button.principal { background: #1f6f78; color: #fff; }
      button.danger { border-color: #a3261b; color: #a3261b; }
      button[hidden], .bloc[hidden] { display: none; }
      ul { margin: 6px 0; padding-left: 18px; } li { margin: 4px 0; }
      .apprendre { background: #fff4e0; border: 1px solid #e08a00; border-radius: 6px; padding: 8px; }
    </style>
    <div class="panneau">
      <div class="tete"><span class="point" hidden title="Écoute en cours"></span><span class="temps"></span>
        <span class="titre">Compte rendu véto</span><span class="bascule">–</span></div>
      <div class="corps">
        <p class="statut"></p>
        <p class="fiche"></p>
        <p class="msg"></p>
        <div class="bloc apprendre" hidden>
          <p class="consigne"></p>
          <button class="passer">Passer</button><button class="annulerApprentissage">Annuler</button>
        </div>
        <div class="bloc actions">
          <button class="demarrer principal">Démarrer</button>
          <button class="terminer principal" hidden>Terminer</button>
          <button class="remplir principal" hidden>Remplir les champs</button>
          <button class="copierA" hidden>Copier Anamnèse</button>
          <button class="copierC" hidden>Copier Clinique</button>
          <button class="effacer danger" hidden>Effacer</button>
        </div>
        <div class="bloc doutes" hidden><p><strong class="titreDoutes"></strong></p><ul class="liste"></ul></div>
        <p><button class="configurer">Configurer la page</button><button class="reglages">Réglages</button></p>
      </div>
    </div>`;
  document.documentElement.append(hote);
  const $ = (sel) => ombre.querySelector(sel);

  const etat = { consultation: null, resultat: null, minuterie: null, sondage: null,
    effacement: false, remplissage: false };

  function afficher(texte, genre) {
    $(".msg").textContent = texte || "";
    $(".msg").className = "msg" + (genre ? " " + genre : "");
  }

  function boutons(visibles) {
    for (const nom of ["demarrer", "terminer", "remplir", "copierA", "copierC", "effacer"]) {
      $("." + nom).hidden = !visibles.includes(nom);
    }
  }

  // Le point rouge est dans l'en-tête : il reste visible quand le panneau est réduit.
  function indicateurEcoute(actif, debut) {
    clearInterval(etat.minuterie);
    $(".point").hidden = !actif;
    $(".temps").textContent = "";
    if (!actif) return;
    const maj = () => {
      const s = Math.max(0, Math.floor((Date.now() - debut) / 1000));
      $(".temps").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    };
    maj();
    etat.minuterie = setInterval(maj, 1000);
  }

  function afficherDoutes(doutes) {
    const liste = $(".liste");
    liste.textContent = "";
    $(".doutes").hidden = false;
    $(".titreDoutes").textContent = doutes.length ? `À vérifier (${doutes.length})` : "Aucun passage signalé";
    const libelles = { anamnese: "Anamnèse", clinique: "Clinique", general: "Général" };
    for (const d of doutes) {
      const li = document.createElement("li");
      li.textContent = `[${libelles[d.champ] || d.champ}] ${d.raison}${d.extrait ? " : " + d.extrait : ""}`;
      liste.append(li);
    }
  }

  // --- lecture de la page ----------------------------------------------------------------------
  function element(cfg, cle) {
    return cfg && cfg[cle] ? P.trouver(document, cfg[cle]) : null;
  }

  function lignesFacture(el) {
    if (!el) return [];
    const rangees = el.querySelectorAll ? el.querySelectorAll("tr") : [];
    const lignes = rangees.length
      ? Array.from(rangees, (r) => r.textContent.replace(/\s+/g, " ").trim())
      : String(el.innerText || el.textContent || "").split(/\n+/).map((l) => l.trim());
    return lignes.filter(Boolean).slice(0, 40);
  }

  // Ce qui identifie la fiche ouverte : numéro d'identification + nom de l'animal, lus à l'instant.
  function identite(cfg) {
    const ident = P.lireTexte(element(cfg, "identification"));
    const animal = P.lireTexte(element(cfg, "animal"));
    const proprietaire = P.lireTexte(element(cfg, "proprietaire"));
    let texte = "";
    if (ident) texte = `${ident}|${animal}`;
    else if (animal) texte = `|${animal}|${proprietaire}`;
    return { ident, animal, texte };
  }

  const identifiantPlausible = (ident) => /\d/.test(ident) && ident.replace(/[^0-9a-z]/gi, "").length >= 6;

  function afficherFiche(cfg) {
    const { ident, animal } = identite(cfg);
    if (!ident && !animal) {
      $(".fiche").textContent = "";
      return;
    }
    const doute = ident && !identifiantPlausible(ident)
      ? " (numéro inhabituel : vérifiez « Configurer la page »)" : "";
    $(".fiche").textContent = `Fiche : ${animal || "?"}${ident ? " · " + ident : ""}${doute}`;
  }

  function manquants(cfg) {
    return P.CHAMPS.filter((c) => c.requis && !(cfg && cfg[c.cle])).map((c) => c.libelle);
  }

  // --- consultation ----------------------------------------------------------------------------
  async function demarrer() {
    const cfg = await config();
    const manque = manquants(cfg);
    if (manque.length) {
      afficher(`Configurez d'abord la page (manque : ${manque.join(", ")}).`, "ko");
      return;
    }
    const valeur = (cle) => P.lireTexte(element(cfg, cle));
    const id = identite(cfg);
    afficherFiche(cfg);
    if (!id.texte) {
      afficher("Impossible de lire le numéro d'identification ni le nom de l'animal sur la page : " +
        "vérifiez la fiche ou reconfigurez la page.", "ko");
      return;
    }
    const fiche = { espece: valeur("espece") || "non précisée" };
    for (const cle of ["race", "sexe", "sterilisation", "age", "dernier_poids", "antecedents", "informations_visite"]) {
      if (valeur(cle)) fiche[cle] = valeur(cle);
    }
    fiche.lignes_facture = lignesFacture(element(cfg, "lignes_facture"));
    const noms = {
      animal: [id.animal].filter(Boolean),
      proprietaire: [valeur("proprietaire")].filter(Boolean),
      veterinaire: [valeur("veterinaire")].filter(Boolean),
    };
    const cle = await P.cleFiche(id.texte);
    const anamnese = element(cfg, "anamnese");
    const clinique = element(cfg, "clinique");
    const corps = {
      fiche, noms, cle,
      place_anamnese: anamnese ? P.placeRestante(anamnese) : P.PLACE_MAX,
      place_clinique: clinique ? P.placeRestante(clinique) : P.PLACE_MAX,
    };
    afficher("Démarrage de l'écoute…");
    const r = await moteur("POST", "/consultations", corps);
    if (!r.ok) {
      afficher(r.erreur, "ko");
      return;
    }
    etat.consultation = { id: r.donnees.id, cle, identite: id.texte, rempli: false, repris: false, debut: Date.now() };
    etat.resultat = null;
    $(".doutes").hidden = true;
    await garderConsultation(etat.consultation);
    afficher("Le propriétaire est-il prévenu de l'écoute ? Parlez normalement ; dites les mesures à voix haute.");
    boutons(["terminer", "effacer"]);
    indicateurEcoute(true, etat.consultation.debut);
    sonder();
  }

  async function terminer() {
    if (!etat.consultation) return;
    const r = await moteur("POST", `/consultations/${etat.consultation.id}/terminer`);
    if (!r.ok) {
      afficher(r.erreur, "ko");
      return;
    }
    // Le véto termine ici, devant la fiche : le remplissage pourra suivre tout seul
    // (la fiche ouverte est de toute façon revérifiée juste avant d'écrire).
    etat.consultation.repris = false;
    await garderConsultation(etat.consultation);
    indicateurEcoute(false);
    boutons(["effacer"]);
    afficher("Écoute terminée. Transcription puis rédaction…");
    sonder();
  }

  function programmer(delai) {
    clearTimeout(etat.sondage);
    etat.sondage = setTimeout(sonder, delai);
  }

  function heure(secondes) {
    if (!secondes) return "plus tôt";
    const d = new Date(secondes * 1000);
    return `${String(d.getHours()).padStart(2, "0")}h${String(d.getMinutes()).padStart(2, "0")}`;
  }

  async function sonder() {
    if (!etat.consultation) return;
    const r = await moteur("GET", `/consultations/${etat.consultation.id}`);
    if (!etat.consultation) return;
    if (!r.ok) {
      if (r.statut === 404) {
        await oublier();
        afficher("Cette consultation n'est plus sur le PC (effacée, plus de 24 heures, " +
          "ou moteur redémarré pendant l'écoute).", "ko");
        return;
      }
      afficher(r.erreur, "ko");
      programmer(5000);
      return;
    }
    const c = r.donnees;
    if (c.etat === "ecoute") {
      indicateurEcoute(true, etat.consultation.debut);
      boutons(["terminer", "effacer"]);
      const retard = c.retard_s > 45 ? ` (transcription en retard de ${Math.round(c.retard_s)} s)` : "";
      afficher((c.alerte ? c.alerte + "\n" : "") + (c.message || "") + retard, c.alerte ? "alerte" : "");
      programmer(2000);
      return;
    }
    indicateurEcoute(false);
    if (c.etat === "efface") {
      await oublier();
      afficher("Consultation effacée du PC.", "ok");
      return;
    }
    if (c.etat === "pret") {
      etat.resultat = c.resultat;
      if (c.rempli) etat.consultation.rempli = true;
      afficherDoutes(c.resultat.doutes || []);
      if (etat.consultation.rempli) {
        boutons(["copierA", "copierC", "effacer"]);
      } else if (etat.consultation.repris) {
        // Un compte rendu retrouvé n'est jamais écrit tout seul : c'est le véto qui choisit.
        boutons(["remplir", "copierA", "copierC", "effacer"]);
        afficher(`Compte rendu de ${heure(c.cree_le)} prêt pour cette fiche : ` +
          "« Remplir les champs », ou « Effacer » s'il n'est plus utile.");
      } else {
        boutons(["remplir", "copierA", "copierC", "effacer"]);
        await remplir(true);
      }
      return;
    }
    afficher(c.message || c.etat, ["erreur", "attente", "interrompue"].includes(c.etat) ? "ko" : "");
    boutons(["effacer"]);
    if (!["erreur", "interrompue"].includes(c.etat)) programmer(c.etat === "attente" ? 30000 : 2000);
  }

  // Renvoie l'identité de la fiche ouverte si c'est bien celle de la consultation, sinon null.
  async function ficheVerifiee(cfg) {
    const actuelle = identite(cfg).texte;
    if (!actuelle) return null;
    if (etat.consultation.identite) return actuelle === etat.consultation.identite ? actuelle : null;
    return (await P.cleFiche(actuelle)) === etat.consultation.cle ? actuelle : null;
  }

  async function remplir(automatique) {
    if (!etat.consultation || !etat.resultat || etat.remplissage || etat.consultation.rempli) return;
    etat.remplissage = true;
    try {
      const cfg = await config();
      const verifiee = await ficheVerifiee(cfg);
      // Relue juste avant d'écrire, sans aucune attente entre cette relecture et l'écriture.
      if (!verifiee || identite(cfg).texte !== verifiee) {
        afficher("La fiche ouverte n'est pas celle de cette consultation : remplissage bloqué. " +
          "Ouvrez la bonne fiche, ou utilisez les boutons Copier.", "ko");
        return;
      }
      const remarques = [];
      let ecrits = 0;
      for (const [cle, nom] of [["anamnese", "Anamnèse"], ["clinique", "Clinique"]]) {
        const texte = etat.resultat[cle];
        if (!texte) continue;
        const el = element(cfg, cle);
        if (!el) {
          remarques.push(`${nom} : champ introuvable sur la page (bouton Copier).`);
          continue;
        }
        const place = P.placeRestante(el);
        if (P.longueur(texte) > place) {
          remarques.push(`${nom} : pas assez de place dans le champ (${P.longueur(texte)} caractères ` +
            `pour ${Math.max(0, place)} restants). Raccourcissez le texte déjà saisi, puis bouton Copier.`);
          continue;
        }
        P.ajouterTexte(el, texte);
        ecrits += 1;
      }
      if (!ecrits) {
        afficher(remarques.join("\n") || "Rien à remplir.", "ko");
        return;
      }
      etat.consultation.rempli = true;
      await garderConsultation(etat.consultation);
      boutons(["copierA", "copierC", "effacer"]);
      afficher((automatique ? "Champs remplis. " : "") +
        "Relisez tout, corrigez si besoin, puis cliquez sur « Valider » dans VetoPartner." +
        (remarques.length ? "\n" + remarques.join("\n") : ""), remarques.length ? "alerte" : "ok");
      await moteur("POST", `/consultations/${etat.consultation.id}/rempli`);
    } finally {
      etat.remplissage = false;
    }
  }

  async function copier(cle) {
    if (!etat.resultat) return;
    try {
      await navigator.clipboard.writeText(etat.resultat[cle] || "");
      afficher(`${cle === "anamnese" ? "Anamnèse" : "Clinique"} copiée : collez-la dans le champ (Ctrl+V).`, "ok");
    } catch (e) {
      afficher("Copie impossible dans ce navigateur.", "ko");
    }
  }

  async function oublier() {
    clearTimeout(etat.sondage);
    indicateurEcoute(false);
    etat.consultation = null;
    etat.resultat = null;
    await garderConsultation(null);
    $(".doutes").hidden = true;
    boutons(["demarrer"]);
  }

  async function effacer(apresValidation) {
    if (!etat.consultation) return;
    if (!apresValidation && !etat.effacement) {
      etat.effacement = true;
      $(".effacer").textContent = "Confirmer l'effacement";
      setTimeout(() => {
        etat.effacement = false;
        $(".effacer").textContent = "Effacer";
      }, 5000);
      return;
    }
    etat.effacement = false;
    $(".effacer").textContent = "Effacer";
    await moteur("POST", `/consultations/${etat.consultation.id}/effacer`);
    await oublier();
    afficher(apresValidation ? "Compte rendu validé : effacé du PC." : "Consultation effacée du PC.", "ok");
  }

  // --- détection de « Valider » (dans la page et ses cadres) -------------------------------------
  const ecoutes = new WeakSet();
  function surveillerValider() {
    for (const doc of P.documents(document)) {
      if (ecoutes.has(doc)) continue;
      ecoutes.add(doc);
      doc.addEventListener("click", async (e) => {
        if (!(e.isTrusted || ESSAI)) return;
        if (apprentissage.actif || !etat.consultation || !etat.consultation.rempli) return;
        const cfg = await config();
        const bouton = element(cfg, "valider");
        const cible = e.target;
        if (P.estBoutonValider(cible) || (bouton && (bouton === cible || bouton.contains(cible)))) {
          setTimeout(() => effacer(true), 1500);
        }
      }, true);
    }
  }

  // --- apprentissage de la page ----------------------------------------------------------------
  const apprentissage = { actif: false, rang: 0, cfg: {}, gestionnaires: [] };

  function consigneSuivante() {
    const champ = P.CHAMPS[apprentissage.rang];
    if (!champ) {
      finirApprentissage(true);
      return;
    }
    $(".consigne").textContent = `${apprentissage.rang + 1}/${P.CHAMPS.length} — Cliquez sur ${champ.libelle}` +
      (champ.requis ? "." : " (ou « Passer » s'il n'existe pas sur la page).");
    $(".passer").hidden = champ.requis;
  }

  function marquer(el) {
    const avant = el.style.outline;
    el.style.outline = "3px solid #e08a00";
    setTimeout(() => (el.style.outline = avant), 900);
  }

  function surClic(e) {
    if (!apprentissage.actif || e.composedPath().includes(hote)) return;
    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();
    if (e.type !== "click" || !(e.isTrusted || ESSAI)) return;
    const champ = P.CHAMPS[apprentissage.rang];
    let cible = e.target;
    if (champ.saisie) {
      cible = cible.closest("textarea, input, [contenteditable='true']") ||
        (cible.querySelector && cible.querySelector("textarea, input")) || cible;
    }
    apprentissage.cfg[champ.cle] = P.selecteurPour(cible);
    marquer(cible);
    apprentissage.rang += 1;
    consigneSuivante();
  }

  // Tout ce qui pourrait déclencher une action de la page pendant les clics de configuration.
  const BLOQUES = ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "dblclick",
    "touchstart", "touchend"];

  function commencerApprentissage() {
    apprentissage.actif = true;
    apprentissage.rang = 0;
    apprentissage.cfg = {};
    $(".apprendre").hidden = false;
    $(".actions").hidden = true;
    afficher("Configuration de la page : rien n'est enregistré ni validé pendant ces clics.");
    for (const doc of P.documents(document)) {
      for (const cible of [doc.defaultView, doc].filter(Boolean)) {
        for (const type of BLOQUES) {
          cible.addEventListener(type, surClic, true);
          apprentissage.gestionnaires.push([cible, type]);
        }
      }
    }
    consigneSuivante();
  }

  async function finirApprentissage(complet) {
    for (const [cible, type] of apprentissage.gestionnaires) cible.removeEventListener(type, surClic, true);
    apprentissage.gestionnaires = [];
    apprentissage.actif = false;
    $(".apprendre").hidden = true;
    $(".actions").hidden = false;
    if (complet) {
      await sauverConfig(apprentissage.cfg);
      afficherFiche(apprentissage.cfg);
      afficher("Page configurée. Vous pouvez démarrer une consultation.", "ok");
    } else {
      afficher("Configuration annulée.");
    }
  }

  // --- démarrage du panneau --------------------------------------------------------------------
  // Une écoute tourne sur le poste (onglet fermé, page rechargée…) : on la montre pour pouvoir l'arrêter.
  async function adopterEcouteActive(active) {
    if (!active || (etat.consultation && etat.consultation.id === active.id)) return;
    if (etat.consultation) {
      afficher("Attention : une autre écoute est en cours sur ce poste (autre onglet).", "alerte");
      return;
    }
    etat.consultation = { id: active.id, cle: active.cle, identite: "", rempli: false, repris: true, debut: Date.now() };
    await garderConsultation(etat.consultation);
    afficher("Une écoute est en cours sur ce poste : « Terminer » ou « Effacer ».", "alerte");
    boutons(["terminer", "effacer"]);
    indicateurEcoute(true, etat.consultation.debut);
    sonder();
  }

  async function statut() {
    const r = await moteur("GET", "/etat");
    if (!r.ok) {
      $(".statut").textContent = r.erreur;
      return;
    }
    const e = r.donnees;
    const morceaux = [
      e.connexion.etat === "connecte" ? "ChatGPT connecté" : "ChatGPT non connecté (Réglages)",
      e.micro.nom ? `Micro : ${e.micro.nom}` : "Micro non choisi (Réglages)",
    ];
    if (e.modele.etat === "chargement") morceaux.push("Modèle de transcription en préparation");
    $(".statut").textContent = morceaux.join(" · ");
    await adopterEcouteActive(e.ecoute_active);
  }

  async function reprendre() {
    const gardee = await consultationGardee();
    if (gardee) {
      // Après un rechargement : rien ne sera écrit sans un clic du véto.
      etat.consultation = Object.assign(gardee, { repris: true });
      boutons(["effacer"]);
      sonder();
      return;
    }
    boutons(["demarrer"]);
    const cfg = await config();
    if (manquants(cfg).length) {
      afficher("Première utilisation sur ce site : cliquez sur « Configurer la page ».");
      return;
    }
    afficherFiche(cfg);
    const id = identite(cfg);
    if (!id.texte) return;
    const cle = await P.cleFiche(id.texte);
    const r = await moteur("GET", `/consultations?cle=${cle}`);
    const trouve = r.ok && r.donnees.find((c) => (c.etat === "pret" || c.etat === "attente") && !c.rempli);
    if (trouve && !etat.consultation) {
      etat.consultation = { id: trouve.id, cle, identite: id.texte, rempli: false, repris: true, debut: Date.now() };
      await garderConsultation(etat.consultation);
      sonder();
    }
  }

  // Seuls les vrais clics comptent : un script de la page ne peut rien déclencher.
  const fiable = (gestionnaire) => (e) => {
    if (e && (e.isTrusted || ESSAI)) gestionnaire(e);
  };
  $(".tete").onclick = fiable(() => {
    $(".panneau").classList.toggle("reduit");
    $(".bascule").textContent = $(".panneau").classList.contains("reduit") ? "+" : "–";
  });
  $(".demarrer").onclick = fiable(demarrer);
  $(".terminer").onclick = fiable(terminer);
  $(".remplir").onclick = fiable(() => remplir(false));
  $(".copierA").onclick = fiable(() => copier("anamnese"));
  $(".copierC").onclick = fiable(() => copier("clinique"));
  $(".effacer").onclick = fiable(() => effacer(false));
  $(".configurer").onclick = fiable(commencerApprentissage);
  $(".passer").onclick = fiable(() => {
    apprentissage.rang += 1;
    consigneSuivante();
  });
  $(".annulerApprentissage").onclick = fiable(() => finirApprentissage(false));
  $(".reglages").onclick = fiable(() => chrome.runtime.sendMessage({ type: "ouvrirReglages" }));

  reprendre().then(statut);
  setInterval(statut, 15000);
  surveillerValider();
  setInterval(surveillerValider, 3000);
})();
