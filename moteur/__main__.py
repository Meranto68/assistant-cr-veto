import os
import sys

if sys.stdout is None:                      # programme sans fenêtre (moteur.exe)
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from moteur.cli import main  # noqa: E402

raise SystemExit(main())
