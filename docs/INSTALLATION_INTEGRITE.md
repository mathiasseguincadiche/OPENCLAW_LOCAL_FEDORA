# Installation : provenance et intégrité des composants

**Référence du socle neuf** : Fedora 45 Workstation / GNOME 51, OpenClaw **2026.12.7**, plugin Parallel **2026.12.7**, Ollama **0.40.19**, Open WebUI **v0.12.3-slim**. Ces valeurs correspondent au [manifeste des versions](../config/runtime_versions.yaml) et à la [politique WebUI](../config/webui_policy.yaml). **Elles ne prouvent pas une installation réussie sur le PC cible.**

Pour la procédure quotidienne, suivre [Installer Fedora et vérifier l'atelier](INSTALLATION_SIMPLE_FEDORA45.md) : le second disque doit être monté sur `/data` et le runtime réside sous `/data/IA/Openclaw/`. **Les contrôles ci-dessous décrivent la sécurité de la chaîne d'installation, ils ne forment pas une deuxième installation à exécuter.**

## Composants et contrôles disponibles

| Élément | Origine et méthode | Garantie réellement apportée |
| --- | --- | --- |
| OpenClaw `2026.12.7` | Archive npm officielle | URL, version et SHA-512 figés dans [le manifeste d’intégrité](../config/install_artifact_integrity.json) ; correctifs `undici`, `zod` et `npm` imposés et contrôlés ([revue](audits/2026-11-02/README.md)) |
| Node.js 24 (`nodejs24`, 24.18.0 sur Fedora 45) | Paquets Fedora signés | Le `nodejs` par défaut de Fedora 45 est Node 22, refusé par OpenClaw. `check_node_engine.py` vérifie la contrainte du verrou avant `npm ci` |
| Plugin Parallel `2026.12.7` | Extension OpenClaw configurée | Version fixée dans `runtime_versions.yaml`, conformité du schéma testée avec OpenClaw natif |
| Ollama `0.40.19` | [Archive officielle Linux x86_64 et manifeste SHA-256](https://github.com/ollama/ollama/releases/tag/v0.40.19) | SHA-256 vérifié **avant extraction** |
| Open WebUI `v0.12.3-slim` | Image `ghcr.io/open-webui/open-webui` | Résolution en digest SHA-256 au premier déploiement ; unité systemd enregistrée avec le digest |
| Python de production | `pip` avec fichier de contraintes | Versions exactes et hashes SHA-256 des distributions de production contrôlées par [le verrou Python](PYTHON_RUNTIME_LOCK.md) |
| Runtime et données | Second disque monté sous `/data` | Refus avant installation si `/data` n'est pas le montage distinct attendu ; rejet des chemins non canoniques et liens symboliques dans les dossiers gérés ; services conditionnés au montage |

**Correctif de sécurité du 20 octobre 2026 :** Pillow **13.0.0** remplace 12.3.0 après le signalement de huit vulnérabilités dans Dependency Review. La nouvelle version est fixée dans `pyproject.toml`, `config/python-runtime-constraints.txt` et `config/python-runtime-hashes.txt` ; les SHA-256 des artefacts Linux x86_64 Python 3.12/3.13 proviennent de [PyPI](https://pypi.org/project/pillow/13.0.0/). Ce changement doit passer intégralement la CI et ne modifie pas la politique du cloud.

Le passage à OpenClaw et Parallel 2026.12.1 ne corrige pas la copie de `tar` 7.5.22 embarquée dans `npm` 12.2.1. Le nouveau verrou ne contient plus de copie externe de `tar` ; son override devenu inapplicable est retiré. L’audit strict et la garde de déploiement restent bloquants ; voir [la quarantaine](audits/2026-12-02/README.md).

Le passage à OpenClaw et Parallel 2026.12.7 (10 décembre 2026) garde npm 12.2.1 dans le verrou historique et npm 12.2.3 reconstruit dans le verrou candidat. L’override `undici` passe à 8.14.1, la version qu’OpenClaw 2026.12.7 fixe lui-même, pour ne pas la rabaisser. Audit strict du verrou candidat : aucun avis critique ni élevé, cinq avis modérés (`glob`, `minimatch`). Le schéma, les outils et la taille des consignes ont été validés avec le vrai OpenClaw 2026.12.7. Le candidat a été reconstruit sur main (brouillon privé untagged-ca978e8de950f5a714c5) et réapprouvé par le propriétaire le 10 décembre 2026 : `deployment_approved` vaut `true`.

## Pourquoi l'installateur vérifie les archives

`scripts/linux/15_verified_installer.sh` n'exécute pas de script `curl | bash` téléchargé à la volée. Il vérifie l'archive autorisée et son empreinte officielle avant installation. OpenClaw est installé dans le préfixe utilisateur `~/.openclaw` avec `--ignore-scripts` ; le binaire Ollama est extrait sous `/usr/local`.

La fermeture npm est installée par `npm ci --ignore-scripts --engine-strict` à partir du `package-lock.json` approuvé, puis contrôlée en staging avant promotion. Le plugin Parallel utilise ce même arbre npm verrouillé, sans résolution indépendante. Les descendants embarqués (`inBundle`) sont couverts par l'empreinte de leur archive parente.

Le bootstrap Python ne fait pas de mise à niveau globale non bornée de `pip` / `setuptools` / `wheel`. Il impose les versions et SHA-256 de `config/python-runtime-hashes.txt` via `pip --require-hashes`, puis exécute `pip check` et le contrôleur de dérive dans le venv Python 3.13 dédié. Le contrôle est également exercé dans la CI Fedora 45 et sur Python 3.12/3.13.

## Ce qui n'est pas totalement verrouillé

- L'installation Python de production refuse les distributions sources (`--only-binary`) et vérifie les versions ainsi que les SHA-256 des wheels. `setuptools` et `wheel` sont eux aussi fixés par versions et SHA-256 via les [contraintes de construction](../config/python-build-constraints.txt) et leurs [empreintes](../config/python-build-hashes.txt). Le projet est installé avec `--no-build-isolation --no-deps -e .` : aucune dépendance PEP 517 éphémère non verrouillée n'est téléchargée. Les paquets RPM de Fedora et les extras de développement ne sont pas couverts par cette chaîne de verrous.
- La fermeture transitive npm dispose d'un `package-lock.json` SHA-512 appliqué par `npm ci`. Les **21 dépendances de voix** ont aussi un [verrou de versions et SHA-256](../config/python-speech-hashes.txt) vérifié sur Fedora 45/Python 3.13.
- L'image Open WebUI est figée **lors de son déploiement**, pas par un digest préétabli et signé dans le dépôt.
- L'installateur et les services Fedora 45/GNOME 51 doivent encore être observés sur la machine réelle, notamment GPU/Vulkan, SELinux, WebUI et modèle.

Ces limites sont suivies dans [l'état actuel](../STATUS.md) et dans [l'issue de reproductibilité #126](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/126). Aucune documentation ne doit qualifier ces dépendances de « 100 % reproductibles » avant des preuves suffisantes.

## Installation neuve et migrations

Une installation Fedora neuve **n'importe pas silencieusement** les anciens états. Une éventuelle reprise se fait uniquement par `clawfedora-ops migrate-state --source CHEMIN --apply` après examen des sources et sauvegarde. Ne jamais lancer cette migration simplement pour suivre un guide d'installation neuve.

En cas d'échec d'empreinte, ne pas contourner les protections. Vérifier les publications officielles, corriger le manifeste par une PR spécifique puis repasser la CI. Les anciennes instructions d'installation sous OpenClaw 2026.10.3/Ollama 0.40.4 relèvent uniquement de [l'historique](archives/2026/README.md).

[← Documentation](README.md) · [Installation simple](INSTALLATION_SIMPLE_FEDORA45.md) · [Verrou Python](PYTHON_RUNTIME_LOCK.md)
