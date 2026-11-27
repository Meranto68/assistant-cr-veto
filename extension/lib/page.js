// Outils pour la page VetoPartner : retrouver les éléments appris, lire, ajouter du texte.
// Utilisable dans l'extension (globalThis.AssistantPage) et dans les tests Node.
(function (racine) {
  "use strict";

  const PLACE_MAX = 3000;

  // Éléments que le vétérinaire montre une fois (clic) pour que l'extension apprenne la page.
  const CHAMPS = [
    { cle: "anamnese", libelle: "le champ « Anamnèse »", requis: true, saisie: true },
    { cle: "clinique", libelle: "le champ « Clinique »", requis: true, saisie: true },
    { cle: "animal", libelle: "le nom de l'animal", requis: true },
    { cle: "proprietaire", libelle: "le nom du propriétaire", requis: true },
    { cle: "identification", libelle: "le numéro d'identification de l'animal", requis: true },
    { cle: "veterinaire", libelle: "le nom du vétérinaire", requis: false },
    { cle: "espece", libelle: "l'espèce", requis: false },
    { cle: "race", libelle: "la race", requis: false },
    { cle: "sexe", libelle: "le sexe", requis: false },
    { cle: "sterilisation", libelle: "la stérilisation", requis: false },
    { cle: "age", libelle: "l'âge", requis: false },
    { cle: "dernier_poids", libelle: "le dernier poids (avec sa date)", requis: false },
    { cle: "antecedents", libelle: "les pathologies ou allergies connues", requis: false },
    { cle: "informations_visite", libelle: "le résumé, motif ou catégorie de la visite", requis: false },
    { cle: "lignes_facture", libelle: "les lignes de facture", requis: false },
    { cle: "valider", libelle: "le bouton « Valider »", requis: false },
  ];

  function echapper(texte) {
    return String(texte).replace(/["\\]/g, "\\$&");
  }

  function idStable(id) {
    return typeof id === "string" && /^[A-Za-z][\w:-]{0,39}$/.test(id) &&
      (id.match(/\d/g) || []).length < 3;
  }

  function cssChemin(el) {
    const parties = [];
    let n = el;
    while (n && n.nodeType === 1 && n.tagName.toLowerCase() !== "html") {
      if (n !== el && idStable(n.id)) {
        parties.unshift("#" + n.id);
        return parties.join(" > ");
      }
      const tag = n.tagName.toLowerCase();
      if (tag === "body") {
        parties.unshift("body");
        break;
      }
      let rang = 1;
      for (let s = n.previousElementSibling; s; s = s.previousElementSibling) {
        if (s.tagName === n.tagName) rang += 1;
      }
      parties.unshift(`${tag}:nth-of-type(${rang})`);
      n = n.parentElement;
    }
    return parties.join(" > ");
  }

  function selecteurSimple(el) {
    if (idStable(el.id)) return "#" + el.id;
    const nom = el.getAttribute("name");
    if (nom) return `${el.tagName.toLowerCase()}[name="${echapper(nom)}"]`;
    return cssChemin(el);
  }

  function cadresDe(el) {
    const cadres = [];
    let fenetre = el.ownerDocument.defaultView;
    while (fenetre) {
      let parent = null;
      try {
        parent = fenetre.frameElement;
      } catch (e) {
        parent = null;
      }
      if (!parent) break;
      cadres.unshift(selecteurSimple(parent));
      fenetre = parent.ownerDocument.defaultView;
    }
    return cadres;
  }

  function selecteurPour(el) {
    const s = { cadres: cadresDe(el), css: cssChemin(el) };
    if (idStable(el.id)) s.id = el.id;
    const nom = el.getAttribute("name");
    if (nom) s.name = nom;
    const aria = el.getAttribute("aria-label");
    if (aria) s.aria = aria;
    return s;
  }

  function documentDuCadre(doc, cadres) {
    let d = doc;
    for (const sel of cadres || []) {
      let cadre = null;
      try {
        cadre = d.querySelector(sel);
      } catch (e) {
        return null;
      }
      try {
        d = cadre && cadre.contentDocument;
      } catch (e) {
        d = null;
      }
      if (!d) return null;
    }
    return d;
  }

  function trouver(doc, s) {
    if (!s) return null;
    const d = documentDuCadre(doc, s.cadres);
    if (!d) return null;
    const essais = [];
    if (s.id) essais.push(() => d.getElementById(s.id));
    if (s.name) essais.push(() => d.querySelector(`[name="${echapper(s.name)}"]`));
    if (s.aria) essais.push(() => d.querySelector(`[aria-label="${echapper(s.aria)}"]`));
    if (s.css) essais.push(() => d.querySelector(s.css));
    for (const essai of essais) {
      try {
        const el = essai();
        if (el) return el;
      } catch (e) {
        /* sélecteur devenu invalide : essai suivant */
      }
    }
    return null;
  }

  function documents(doc) {
    const resultat = [doc];
    for (const cadre of doc.querySelectorAll("iframe, frame")) {
      let d = null;
      try {
        d = cadre.contentDocument;
      } catch (e) {
        d = null;
      }
      if (d && d.body) resultat.push(...documents(d));
    }
    return resultat;
  }

  function lireTexte(el) {
    if (!el) return "";
    const tag = el.tagName.toLowerCase();
    if (tag === "select") {
      const option = el.options[el.selectedIndex];
      return option ? option.textContent.trim() : "";
    }
    if (tag === "input" || tag === "textarea") return String(el.value).trim();
    return String(el.textContent || "").replace(/\s+/g, " ").trim();
  }

  function longueur(texte) {
    const t = String(texte).replace(/\r\n/g, "\n");
    return t.length + (t.match(/\n/g) || []).length;
  }

  function valeur(el) {
    const tag = el.tagName.toLowerCase();
    return tag === "input" || tag === "textarea" ? String(el.value) : String(el.textContent || "");
  }

  function placeRestante(el, max = PLACE_MAX) {
    const existant = valeur(el).replace(/\s+$/, "");
    return existant ? Math.max(0, max - longueur(existant) - 4) : max;
  }

  function ajouterTexte(el, texte) {
    const existant = valeur(el).replace(/\s+$/, "");
    const nouveau = existant ? `${existant}\n\n${texte}` : texte;
    const tag = el.tagName.toLowerCase();
    if (tag === "input" || tag === "textarea") {
      // Le setter natif : les pages construites avec un framework voient bien le changement.
      const description = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value");
      if (description && description.set) description.set.call(el, nouveau);
      else el.value = nouveau;
    } else {
      el.textContent = nouveau;
    }
    const Evenement = el.ownerDocument.defaultView.Event;
    el.dispatchEvent(new Evenement("input", { bubbles: true }));
    el.dispatchEvent(new Evenement("change", { bubbles: true }));
  }

  function estBoutonValider(el) {
    const bouton = el && el.closest &&
      el.closest('button, input[type="submit"], input[type="button"], a, [role="button"]');
    if (!bouton) return false;
    const texte = String(bouton.value || bouton.textContent || "").trim();
    return /(^|\s)valider(\s|$)/i.test(texte);
  }

  async function cleFiche(identification) {
    const normalise = String(identification || "").replace(/\s+/g, "").toUpperCase();
    if (!normalise) return "";
    const octets = new TextEncoder().encode(normalise);
    if (typeof crypto !== "undefined" && crypto.subtle) {
      const empreinte = await crypto.subtle.digest("SHA-256", octets);
      return Array.from(new Uint8Array(empreinte)).map((o) => o.toString(16).padStart(2, "0")).join("");
    }
    // Page sans https (pas de crypto.subtle) : simple empreinte de rapprochement, jamais envoyée.
    let resultat = "";
    for (let graine = 0; graine < 8; graine += 1) {
      let h = (0x811c9dc5 ^ graine) >>> 0;
      for (const o of octets) h = Math.imul(h ^ o, 0x01000193) >>> 0;
      resultat += h.toString(16).padStart(8, "0");
    }
    return resultat;
  }

  const api = {
    PLACE_MAX, CHAMPS, selecteurPour, trouver, documents, lireTexte, longueur, placeRestante,
    ajouterTexte, estBoutonValider, cleFiche,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else racine.AssistantPage = api;
})(globalThis);
