# Installation : provenance et intégrité des composants

**Référence du socle neuf** : Fedora 45 Workstation / GNOME 51, OpenClaw **2026.12.21**, plugin Parallel **2026.12.21**, Ollama **0.40.19**. Ces valeurs correspondent au [manifeste des versions](../config/runtime_versions.yaml). **Elles ne prouvent pas une installation réussie sur le PC cible.**

Pour la procédure quotidienne, suivre [Installer Fedora et vérifier l'atelier](INSTALLATION_SIMPLE_FEDORA45.md) : le second disque doit être monté sur `/data` et le runtime réside sous `/data/IA/Openclaw/`. **Les contrôles ci-dessous décrivent la sécurité de la chaîne d'installation, ils ne forment pas une deuxième installation à exécuter.**

## Composants et contrôles disponibles

| Élément | Origine et méthode | Garantie réellement apportée |
| --- | --- | --- |
| OpenClaw `2026.12.21` | Archive npm officielle | URL, version et SHA-512 figés dans [le manifeste d’intégrité](../config/install_artifact_integrity.json) ; correctifs `undici`, `zod` et `npm` imposés et contrôlés ([revue](audits/2026-11-02/README.md)) |
| Node.js 24 (`nodejs24`, 24.22.3 sur Fedora 45 le 26 décembre 2026) | Paquets Fedora signés | Le `nodejs` par défaut de Fedora 45 est Node 22, refusé par OpenClaw. `check_node_engine.py` vérifie la contrainte du verrou avant `npm ci` |
| Plugin Parallel `2026.12.21` | Extension OpenClaw configurée | Version fixée dans `runtime_versions.yaml`, conformité du schéma testée avec OpenClaw natif |
| Ollama `0.40.19` | [Archive officielle Linux x86_64 et manifeste SHA-256](https://github.com/ollama/ollama/releases/tag/v0.40.19) | SHA-256 vérifié **avant extraction** |
| Python de production | `pip` avec fichier de contraintes | Versions exactes et hashes SHA-256 des distributions de production contrôlées par [le verrou Python](PYTHON_RUNTIME_LOCK.md) |
| Runtime et données | Second disque monté sous `/data` | Refus avant installation si `/data` n'est pas le montage distinct attendu ; rejet des chemins non canoniques et liens symboliques dans les dossiers gérés ; services conditionnés au montage |

**Correctif de sécurité du 20 octobre 2026 :** Pillow **13.0.0** remplace 12.3.0 après le signalement de huit vulnérabilités dans Dependency Review. La nouvelle version est fixée dans `pyproject.toml`, `config/python-runtime-constraints.txt` et `config/python-runtime-hashes.txt` ; les SHA-256 des artefacts Linux x86_64 Python 3.12/3.13 proviennent de [PyPI](https://pypi.org/project/pillow/13.0.0/). Cette note décrit un changement historique ; les versions actives sont celles des contraintes et des empreintes versionnées.

Le passage à OpenClaw et Parallel 2026.12.1 ne corrige pas la copie de `tar` 7.5.22 embarquée dans `npm` 12.2.1. Le nouveau verrou ne contient plus de copie externe de `tar` ; son override devenu inapplicable est retiré. L’audit strict et la garde de déploiement restent bloquants ; voir [la quarantaine](audits/2026-12-02/README.md).

Le passage à OpenClaw et Parallel 2026.12.7 (10 décembre 2026) garde npm 12.2.1 dans le verrou historique et npm 12.2.3 reconstruit dans le verrou candidat. L’override `undici` passe à 8.14.1, la version qu’OpenClaw 2026.12.7 fixe lui-même, pour ne pas la rabaisser. Audit strict du verrou candidat : aucun avis critique ni élevé, cinq avis modérés (`glob`, `minimatch`). Le schéma, les outils et la taille des consignes ont été validés avec le vrai OpenClaw 2026.12.7. Le candidat a été reconstruit sur main (brouillon privé untagged-ca978e8de950f5a714c5) et réapprouvé par le propriétaire le 10 décembre 2026 : `deployment_approved` vaut `true`.

Le 22 décembre 2026 (G-SEC-1), l'override `parse5` 8.1.1 corrige l'avis élevé de `parse5` 8.0.1, qu'OpenClaw fixe en version exacte ; il est appliqué aux deux verrous. Le npm 12.2.3 reconstruit du verrou candidat ne contient plus `init-package-json` ni `promzard` (avis élevé sans correctif) ; seul `npm init` sans initialiseur y est refusé. Le même jour (G-SEC-2), l'override `htmlparser2` 12.0.0 retire `domutils` 3.2.2 (deux avis élevés), que seul `linkedom` tirait par une copie imbriquée de `htmlparser2` 10.1.0. Voir [la revue du 22 décembre](audits/2026-12-22/NPM_CANDIDATE.md).

Le 26 décembre 2026, OpenClaw et Parallel passent à 2026.12.21, sur demande du propriétaire. Les correctifs imposés (`parse5`, `htmlparser2`, `undici`, `ws`, `zod`, `cross-spawn`) et l'archive npm relue ne changent pas. Audit strict : aucun avis critique ni élevé, cinq modérés. `deployment_approved` reste à `false`.

Les 29 et 30 décembre 2026, le npm embarqué est reconstruit avec `tar` 8.2.3, `glob` 14.0.8, `minimatch` 11.0.28 et `postcss-selector-parser` 7.2.1, après treize nouveaux avis. OpenClaw ne change pas. L'approbation du 26 décembre ne couvre pas ce verrou. Une PR à part approuve le seul brouillon `untagged-75ba358934d24b1abb6a`. [Revue](audits/2026-12-29/README.md).

Le 31 décembre 2026, `ws` passe à 8.23.4 dans OpenClaw et `glob` à 15.0.17 dans npm, après sept nouveaux avis. L'approbation du 30 décembre ne couvre pas ce verrou. Une PR à part approuve le seul brouillon `untagged-ac46f473f6fe4a9e2645`. [Revue](audits/2026-12-31/README.md).

## Pourquoi l'installateur vérifie les archives

`scripts/linux/15_verified_installer.sh` n'exécute pas de script `curl | bash` téléchargé à la volée. Il vérifie l'archive autorisée et son empreinte officielle avant installation. OpenClaw est installé dans le préfixe utilisateur `~/.openclaw` avec `--ignore-scripts` ; le binaire Ollama est extrait sous `/usr/local`.

La fermeture npm candidate est installée par `npm ci --ignore-scripts --engine-strict` à partir du `package-lock.json` approuvé, avec le npm reconstruit, en staging hors réseau après acquisition contrôlée des archives. Le préfixe historique est quarantiné ; le pointeur actif n'est promu qu'après les contrôles prévus. Voir [la livraison npm/tar](validation/NPM_TAR8_DELIVERY.md). Le plugin Parallel utilise ce même arbre npm verrouillé, sans résolution indépendante. Les descendants embarqués (`inBundle`) sont couverts par l'empreinte de leur archive parente.

Le bootstrap Python ne fait pas de mise à niveau globale non bornée de `pip` / `setuptools` / `wheel`. Il impose les versions et SHA-256 de `config/python-runtime-hashes.txt` via `pip --require-hashes`, puis exécute `pip check` et le contrôleur de dérive dans le venv Python 3.13 dédié. Le contrôle est également exercé dans la CI Fedora 45 et sur Python 3.12/3.13.

## F06c — Complétude des preuves d'audit

Sur la [CI Dependency Audit de la PR #537](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49404424239), le 14 décembre 2026, pip-audit n'a rapporté aucun avis Python. Les deux jobs npm ont interrogé le même verrou candidat (521 noms, 550 couples nom/version), sans avis élevé ou critique, avec cinq avis modérés concernant `glob` et `minimatch`, et zéro dérogation. Ces résultats datés ne constituent pas une absence générale de vulnérabilités.

F06c renforce le contrôle Python : la CI exécute pip-audit en mode strict, conserve son code de sortie et compare les identités effectivement rapportées aux deux fichiers de contraintes (25 entrées de production et le backend de construction à cette révision). Un rapport vide, partiel, un paquet ignoré, une version inattendue, un avis mal formé ou un code de sortie incohérent entraîne un refus. Le verrou d'artefacts refuse également les doublons après normalisation des noms. Le contrôle des avis ne prouve ni l'intégrité de la base distante ni l'absence de vulnérabilités non publiées ; il complète les vérifications de hashes, Dependency Review et CodeQL. Les cinq avis modérés npm restent signalés ; aucune mise à jour non qualifiée du candidat ni nouvelle dérogation ne découle de cet audit.

## Ce qui n'est pas totalement verrouillé

- L'installation Python de production refuse les distributions sources (`--only-binary`) et vérifie les versions ainsi que les SHA-256 des wheels. Le backend `setuptools` est lui aussi fixé par version et SHA-256 via les [contraintes de construction](../config/python-build-constraints.txt) et ses [empreintes](../config/python-build-hashes.txt) ; aucun paquet `wheel` séparé n'est requis par ce verrou. Le projet est installé avec `--no-build-isolation --no-deps -e .` : aucune dépendance PEP 517 éphémère non verrouillée n'est téléchargée. Les paquets RPM de Fedora et les extras de développement ne sont pas couverts par cette chaîne de verrous.
- La fermeture transitive npm dispose d'un `package-lock.json` SHA-512 appliqué par `npm ci`.
- L'installateur et les services Fedora 45/GNOME 51 doivent encore être observés sur la machine réelle, notamment GPU/Vulkan, SELinux, Atelier et modèles.

Ces limites sont suivies dans [l'état actuel](../STATUS.md) et dans la [recette globale](RECETTE_GLOBALE.md). Aucune documentation ne doit qualifier ces dépendances de « 100 % reproductibles » avant des preuves suffisantes.

## Installation neuve et migrations

Une installation Fedora neuve **n'importe pas silencieusement** les anciens états. Une éventuelle reprise se fait uniquement par `clawfedora-ops migrate-state --source CHEMIN --apply` après examen des sources et sauvegarde. Ne jamais lancer cette migration simplement pour suivre un guide d'installation neuve.

En cas d'échec d'empreinte, ne pas contourner les protections. Vérifier les publications officielles, corriger le manifeste par une PR spécifique puis repasser la CI. Les anciennes instructions d'installation sous OpenClaw 2026.10.3/Ollama 0.40.4 relèvent uniquement de [l'historique](archives/2026/README.md).

[← Documentation](README.md) · [Installation simple](INSTALLATION_SIMPLE_FEDORA45.md) · [Verrou Python](PYTHON_RUNTIME_LOCK.md)
