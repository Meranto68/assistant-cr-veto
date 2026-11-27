# Assistant de compte rendu vétérinaire

Outil qui rédige les champs « Anamnèse » et « Clinique » d'une consultation vétérinaire dans VetoPartner, à partir de ce qui est dit pendant la consultation, avec un compte ChatGPT connecté (sans clé API).

Ce dépôt contient pour l'instant le **lot 1 : le moteur de rédaction**. Il part d'une consultation déjà écrite (qui parle, ce qui est dit, informations de la fiche) et ne touche ni au micro ni à VetoPartner.

- Conception : [docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md](docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md)
- Trame du compte rendu : [docs/superpowers/specs/2026-11-27-trame-compte-rendu.md](docs/superpowers/specs/2026-11-27-trame-compte-rendu.md)
- Plan du lot 1 : [docs/superpowers/plans/2026-11-27-lot1-moteur-redaction.md](docs/superpowers/plans/2026-11-27-lot1-moteur-redaction.md)

**Aucune donnée réelle de client ou de patient ne doit être ajoutée à ce dépôt.**

## Installation pour le développement

```bash
python -m venv .venv
. .venv/bin/activate          # sous Windows : .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```
