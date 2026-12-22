# Patchbay Audio: module shop

Free modules for [Patchbay Audio](https://github.com/InWar1902/patchbay-audio), made by its users. *Français plus bas.*

- **Install:** in Patchbay Audio, click **Open the shop…** in the left panel. No account needed.
- **Publish:** right-click your module, then **Publish to the shop…**, and follow the page that opens. You need a GitHub account.
- **Report a problem:** click **Report…** next to the module in the shop.

**Rules:** share only what you made or are allowed to share, under a free licence (CC BY 4.0, CC0 1.0 or MIT, shown on each module). No links, no insults, no sounds made to hurt ears. A module can be refused or removed.

**Safety:** a module is a text file that describes sound processing. It contains no Windows program. It is checked here by a robot, accepted by the shop owner, then checked again by Patchbay Audio before it is installed.

## Français

- **Installer :** dans Patchbay Audio, clique sur **Ouvrir la boutique…** dans le panneau de gauche. Aucun compte n'est nécessaire.
- **Publier :** clic droit sur ton module, puis **Publier dans la boutique…**, et suis la page qui s'ouvre. Il faut un compte GitHub.
- **Signaler un problème :** clique sur **Signaler…** à côté du module dans la boutique.

**Règles :** partage seulement ce que tu as créé ou que tu as le droit de partager, avec une licence libre (CC BY 4.0, CC0 1.0 ou MIT, affichée sur chaque module). Pas de liens, pas d'insultes, pas de sons faits pour abîmer les oreilles. Un module peut être refusé ou retiré.

## Pour le responsable de la boutique

- **Accepter :** ouvre la demande (onglet *Issues*), lis-la, puis ajoute l'étiquette `approved`. Attends la réponse du robot avant d'accepter la suivante.
- **Refuser :** écris pourquoi, puis ferme la demande.
- **Retirer un module :** onglet *Actions* > *Publish* > *Run workflow*, écris son nom court (par exemple `voix-radio`), puis valide.
- **Contrôler le robot :** `python tools/test_shop.py`. `tools/rules.json` est fabriqué par Patchbay Audio (`--shoprules DOSSIER`) ; il faut le refaire quand le logiciel gagne de nouveaux modules, briques ou icônes.
