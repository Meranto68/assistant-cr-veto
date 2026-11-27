import os
import sys
import uuid

import pytest

from moteur.chemins import dossier_donnees, identifiant_poste


def test_dossier_donnees_suit_la_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path / "d"))
    assert dossier_donnees() == tmp_path / "d"
    assert (tmp_path / "d").is_dir()


@pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
def test_dossier_donnees_droits_0700(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path / "d"))
    dossier_donnees()
    assert os.stat(tmp_path / "d").st_mode & 0o777 == 0o700


def test_identifiant_poste_stable(tmp_path):
    premier = identifiant_poste(tmp_path)
    assert premier.startswith("urn:uuid:")
    assert uuid.UUID(premier.removeprefix("urn:uuid:")).version == 4
    assert identifiant_poste(tmp_path) == premier
