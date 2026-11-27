// Sites où l'extension travaille (l'adresse de VetoPartner n'est pas connue d'avance).
const FICHIERS = ["lib/page.js", "contenu.js"];

function identifiant(origine) {
  return "site-" + origine.replace(/[^a-z0-9]/gi, "_");
}

export async function sites() {
  const { sites = [] } = await chrome.storage.local.get("sites");
  return sites;
}

// À appeler depuis un clic (popup ou réglages) : Chrome demande l'accord pour ce site.
export async function activerSite(origine, ongletId) {
  const accorde = await chrome.permissions.request({ origins: [origine + "/*"] });
  if (!accorde) return false;
  const script = { id: identifiant(origine), matches: [origine + "/*"], js: FICHIERS, runAt: "document_idle" };
  const existants = await chrome.scripting.getRegisteredContentScripts({ ids: [script.id] });
  if (existants.length) await chrome.scripting.updateContentScripts([script]);
  else await chrome.scripting.registerContentScripts([script]);
  const liste = await sites();
  if (!liste.includes(origine)) await chrome.storage.local.set({ sites: [...liste, origine] });
  if (ongletId !== undefined) {
    await chrome.scripting.executeScript({ target: { tabId: ongletId }, files: FICHIERS });
  }
  return true;
}

export async function oublierSite(origine) {
  try {
    await chrome.scripting.unregisterContentScripts({ ids: [identifiant(origine)] });
  } catch (e) {
    /* déjà retiré */
  }
  await chrome.permissions.remove({ origins: [origine + "/*"] }).catch(() => {});
  const liste = (await sites()).filter((s) => s !== origine);
  const { pages = {} } = await chrome.storage.local.get("pages");
  delete pages[origine];
  await chrome.storage.local.set({ sites: liste, pages });
}
