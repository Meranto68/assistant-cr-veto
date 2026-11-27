// Panneau sur la page VetoPartner : Démarrer, Terminer, relire, et remplissage des champs.
// Ne clique jamais sur « Valider » : c'est le vétérinaire qui valide.
(() => {
  "use strict";
  if (window.top !== window || window.__assistantCRVeto) return;
  window.__assistantCRVeto = true;

  const P = globalThis.AssistantPage;
  const ORIGINE = location.origin;
  const FINAUX = new Set(["pret", "erreur"]);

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
  const ombre = hote.attachShadow({ mode: "open" });
  ombre.innerHTML = `
    <style>
      .panneau { position: fixed; right: 16px; bottom: 16px; z-index: 2147483647; width: 350px;
        max-height: 80vh; overflow: auto; background: #fff; color: #1d2b2c; border: 1px solid #1f6f78;
        border-radius: 10px; box-shadow: 0 6px 24px rgba(0,0,0,.18); font: 14px system-ui, sans-serif; }
      .tete { display: flex; justify-content: space-between; align-items: center; padding: 8px 12px;
        background: #1f6f78; color: #fff; border-radius: 9px 9px 0 0; font-weight: 600; cursor: pointer; }
      .corps { padding: 10px 12px; }
      .reduit .corps { display: none; }
      p { margin: 6px 0; }
      .statut { color: #55656a; font-size: 12px; }
      .ecoute { display: none; color: #b3261e; font-weight: 600; }
      .ecoute.actif { display: block; }
      .point { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #d93025;
        margin-right: 6px; animation: battre 1s infinite; }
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
      <div class="tete"><span>Compte rendu véto</span><span class="bascule">–</span></div>
      <div class="corps">
        <p class="statut"></p>
        <p class="ecoute"><span class="point"></span><span class="temps">Écoute en cours</span></p>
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

  const etat = { consultation: null, resultat: null, minuterie: null, sondage: null, effacement: false };

  function afficher(texte, genre) {
    $(".msg").textContent = texte || "";
    $(".msg").className = "msg" + (genre ? " " + genre : "");
  }

  function boutons(visibles) {
    for (const nom of ["demarrer", "terminer", "remplir", "copierA", "copierC", "effacer"]) {
      $("." + nom).hidden = !visibles.includes(nom);
    }
  }

  function indicateurEcoute(actif, debut) {
    clearInterval(etat.minuterie);
    $(".ecoute").classList.toggle("actif", actif);
    if (!actif) return;
    const maj = () => {
      const s = Math.floor((Date.now() - debut) / 1000);
      $(".temps").textContent = `Écoute en cours — ${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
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

  async function cleDeLaPage(cfg) {
    const ident = P.lireTexte(element(cfg, "identification"));
    const repli = `${P.lireTexte(element(cfg, "animal"))}|${P.lireTexte(element(cfg, "proprietaire"))}`;
    return P.cleFiche(ident || (repli === "|" ? "" : repli));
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
    const fiche = { espece: valeur("espece") || "non précisée" };
    for (const cle of ["race", "sexe", "sterilisation", "age", "dernier_poids", "antecedents", "informations_visite"]) {
      if (valeur(cle)) fiche[cle] = valeur(cle);
    }
    fiche.lignes_facture = lignesFacture(element(cfg, "lignes_facture"));
    const noms = {
      animal: [valeur("animal")].filter(Boolean),
      proprietaire: [valeur("proprietaire")].filter(Boolean),
      veterinaire: [valeur("veterinaire")].filter(Boolean),
    };
    const cle = await cleDeLaPage(cfg);
    if (!cle) {
      afficher("Impossible de lire le numéro d'identification ou le nom de l'animal sur la page : vérifiez la fiche ou reconfigurez la page.", "ko");
      return;
    }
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
    etat.consultation = { id: r.donnees.id, cle, rempli: false, debut: Date.now() };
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
    indicateurEcoute(false);
    boutons(["effacer"]);
    afficher("Écoute terminée. Transcription puis rédaction…");
    sonder();
  }

  function programmer(delai) {
    clearTimeout(etat.sondage);
    etat.sondage = setTimeout(sonder, delai);
  }

  async function sonder() {
    if (!etat.consultation) return;
    const r = await moteur("GET", `/consultations/${etat.consultation.id}`);
    if (!r.ok) {
      if (r.statut === 404) {
        afficher("Cette consultation n'est plus sur le PC (effacée ou plus de 24 heures).", "ko");
        await oublier();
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
    if (c.etat === "pret") {
      etat.resultat = c.resultat;
      afficherDoutes(c.resultat.doutes || []);
      boutons(etat.consultation.rempli ? ["copierA", "copierC", "effacer"] : ["remplir", "copierA", "copierC", "effacer"]);
      if (!etat.consultation.rempli) await remplir(true);
      return;
    }
    afficher(c.message || c.etat, c.etat === "erreur" || c.etat === "attente" ? "ko" : "");
    boutons(["effacer"]);
    if (!FINAUX.has(c.etat)) programmer(c.etat === "attente" ? 30000 : 2000);
  }

  async function remplir(automatique) {
    if (!etat.resultat) return;
    const cfg = await config();
    const cleActuelle = await cleDeLaPage(cfg);
    if (cleActuelle !== etat.consultation.cle) {
      afficher("La fiche ouverte n'est pas celle de cette consultation : remplissage bloqué. " +
        "Ouvrez la bonne fiche, ou utilisez les boutons Copier.", "ko");
      return;
    }
    const champs = [["anamnese", etat.resultat.anamnese], ["clinique", etat.resultat.clinique]];
    const introuvables = [];
    for (const [cle, texte] of champs) {
      const el = element(cfg, cle);
      if (!texte) continue;
      if (el) P.ajouterTexte(el, texte);
      else introuvables.push(cle === "anamnese" ? "Anamnèse" : "Clinique");
    }
    if (introuvables.length === 2) {
      afficher("Champs introuvables sur la page : utilisez les boutons Copier, puis collez à la main.", "ko");
      return;
    }
    etat.consultation.rempli = true;
    await garderConsultation(etat.consultation);
    boutons(["copierA", "copierC", "effacer"]);
    const reste = introuvables.length ? ` Champ introuvable : ${introuvables[0]} (bouton Copier).` : "";
    afficher((automatique ? "Champs remplis. " : "") +
      "Relisez tout, corrigez si besoin, puis cliquez sur « Valider » dans VetoPartner." + reste, "ok");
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
    if (e.type !== "click") return;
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

  function commencerApprentissage() {
    apprentissage.actif = true;
    apprentissage.rang = 0;
    apprentissage.cfg = {};
    $(".apprendre").hidden = false;
    $(".actions").hidden = true;
    afficher("Configuration de la page : rien n'est enregistré ni validé pendant ces clics.");
    for (const doc of P.documents(document)) {
      for (const type of ["pointerdown", "mousedown", "mouseup", "click"]) {
        doc.addEventListener(type, surClic, true);
        apprentissage.gestionnaires.push([doc, type]);
      }
    }
    consigneSuivante();
  }

  async function finirApprentissage(complet) {
    for (const [doc, type] of apprentissage.gestionnaires) doc.removeEventListener(type, surClic, true);
    apprentissage.gestionnaires = [];
    apprentissage.actif = false;
    $(".apprendre").hidden = true;
    $(".actions").hidden = false;
    if (complet) {
      await sauverConfig(apprentissage.cfg);
      afficher("Page configurée. Vous pouvez démarrer une consultation.", "ok");
    } else {
      afficher("Configuration annulée.");
    }
  }

  // --- démarrage du panneau --------------------------------------------------------------------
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
  }

  async function reprendre() {
    etat.consultation = await consultationGardee();
    if (etat.consultation) {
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
    const cle = await cleDeLaPage(cfg);
    if (!cle) return;
    const r = await moteur("GET", `/consultations?cle=${cle}`);
    const pret = r.ok && r.donnees.find((c) => c.etat === "pret" || c.etat === "attente");
    if (pret) {
      etat.consultation = { id: pret.id, cle, rempli: false, debut: Date.now() };
      await garderConsultation(etat.consultation);
      afficher("Un compte rendu attend pour cette fiche.");
      sonder();
    }
  }

  $(".tete").onclick = () => {
    $(".panneau").classList.toggle("reduit");
    $(".bascule").textContent = $(".panneau").classList.contains("reduit") ? "+" : "–";
  };
  $(".demarrer").onclick = demarrer;
  $(".terminer").onclick = terminer;
  $(".remplir").onclick = () => remplir(false);
  $(".copierA").onclick = () => copier("anamnese");
  $(".copierC").onclick = () => copier("clinique");
  $(".effacer").onclick = () => effacer(false);
  $(".configurer").onclick = commencerApprentissage;
  $(".passer").onclick = () => {
    apprentissage.rang += 1;
    consigneSuivante();
  };
  $(".annulerApprentissage").onclick = () => finirApprentissage(false);
  $(".reglages").onclick = () => chrome.runtime.sendMessage({ type: "ouvrirReglages" });

  statut();
  setInterval(statut, 15000);
  surveillerValider();
  setInterval(surveillerValider, 3000);
  reprendre();
})();
