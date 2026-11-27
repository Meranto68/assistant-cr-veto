# Point d'entrée des programmes construits (moteur.exe et moteur-console.exe).
import os
import sys

if sys.stdout is None:                      # moteur.exe n'a pas de fenêtre
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from moteur.cli import main  # noqa: E402

if len(sys.argv) == 1:                      # double-clic sans argument : lancer le gardien
    sys.argv.append("gardien")
raise SystemExit(main())
