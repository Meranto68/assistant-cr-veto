import os
import sys
import time

import pytest

from moteur.coffre import Coffre, Identifiants
from moteur.erreurs import ServiceIndisponible


def test_coffre_vide(coffre):
    assert coffre.lire() is None


def test_coffre_aller_retour(coffre, compte):
    coffre.ecrire(compte)
    assert coffre.lire() == compte
    assert Coffre(coffre.dossier).lire() == compte


def test_coffre_ne_contient_pas_le_jeton_en_clair_sous_windows(coffre, compte):
    coffre.ecrire(compte)
    contenu = (coffre.dossier / "jetons.bin").read_bytes()
    if sys.platform == "win32":
        assert b"ancien-renouvellement" not in contenu
    else:
        assert b"ancien-renouvellement" in contenu


@pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
def test_coffre_droits_0600(coffre, compte):
    coffre.ecrire(compte)
    assert os.stat(coffre.dossier / "jetons.bin").st_mode & 0o777 == 0o600


def test_effacer_jetons_garde_le_compte(coffre, compte):
    coffre.ecrire(compte)
    coffre.effacer_jetons()
    lu = coffre.lire()
    assert (lu.client_id, lu.email, lu.sujet, lu.portees) == (
        compte.client_id, compte.email, compte.sujet, compte.portees)
    assert (lu.id_token, lu.access_token, lu.refresh_token, lu.expire_le) == ("", "", "", 0.0)


def test_coffre_illisible_vaut_vide(coffre):
    coffre.dossier.mkdir(parents=True, exist_ok=True)
    (coffre.dossier / "jetons.bin").write_bytes(b"\x00pas du json")
    assert coffre.lire() is None


def test_verrou_exclusif(tmp_path):
    coffre = Coffre(tmp_path, attente_verrou=0.2)
    with coffre.verrou():
        with pytest.raises(ServiceIndisponible):
            with Coffre(tmp_path, attente_verrou=0.2).verrou():
                pass
    with coffre.verrou():
        pass


def test_verrou_abandonne_repris(tmp_path):
    verrou = tmp_path / "jetons.verrou"
    verrou.write_text("ancien")
    vieux = time.time() - 120
    os.utime(verrou, (vieux, vieux))
    with Coffre(tmp_path, attente_verrou=0.2).verrou():
        pass
    assert not verrou.exists()


def test_identifiants_portees_en_tuple(coffre):
    coffre.ecrire(Identifiants(client_id="c", email="e", sujet="s", portees=("a", "b")))
    assert coffre.lire().portees == ("a", "b")


def test_coffre_ecrit_en_binaire_sous_windows(coffre, compte, monkeypatch):
    """Sous Windows, os.open sans O_BINARY transforme chaque octet 0x0A en 0x0D 0x0A."""
    monkeypatch.setattr(os, "O_BINARY", 0x40000000, raising=False)
    vrai_open = os.open
    drapeaux = []

    def espion(chemin, flags, *args, **kwargs):
        drapeaux.append(flags)
        return vrai_open(chemin, flags & ~0x40000000, *args, **kwargs)

    monkeypatch.setattr(os, "open", espion)
    coffre.ecrire(compte)
    assert drapeaux and all(f & 0x40000000 for f in drapeaux)
