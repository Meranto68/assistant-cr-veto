# -*- mode: python ; coding: utf-8 -*-
# Construction du moteur pour Windows : pyinstaller installateur/moteur.spec
import os

from PyInstaller.utils.hooks import collect_all

RACINE = os.path.abspath(os.path.join(SPECPATH, ".."))

datas, binaries, hiddenimports = [], [], []
for paquet in ("faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers",
               "sounddevice", "_sounddevice_data", "text_to_num", "jwt", "cryptography",
               "huggingface_hub", "certifi", "httpx", "httpcore"):
    try:
        d, b, h = collect_all(paquet)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

datas += [(os.path.join(RACINE, "moteur", "donnees", "vocabulaire.txt"), "moteur/donnees")]
hiddenimports += ["moteur.service", "moteur.cli"]

a = Analysis(
    [os.path.join(SPECPATH, "lanceur.py")],
    pathex=[RACINE],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

moteur_sans_fenetre = EXE(pyz, a.scripts, [], exclude_binaries=True, name="moteur",
                          console=False, upx=False)
moteur_console = EXE(pyz, a.scripts, [], exclude_binaries=True, name="moteur-console",
                     console=True, upx=False)

COLLECT(moteur_sans_fenetre, moteur_console, a.binaries, a.datas, upx=False,
        name="AssistantCRVeto")
