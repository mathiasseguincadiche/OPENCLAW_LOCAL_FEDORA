# Revue transversale de préparation — 12 décembre 2026

Référence inventoriée : main `ac337d173aeeb3a0d7e568afddb333c4a34d7334`, après #505. Preuves de PR : [CI 49033059593](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49033059593), SHA de fusion de test `c4c391bfeb736018cd6a795d4cb6f20dd9ee655e`, 19 contrôles réussis, job release main-only ignoré. Le workflow de main était encore en cours au moment du relevé. Ne pas remplacer ses résultats par ceux de la PR.

## Périmètre et méthode

Inventaire récursif Git non tronqué : 1 054 fichiers suivis (227 sous src, 332 tests, 66 scripts, 234 docs, 52 agents, 45 config, 51 templates, autres fichiers et workflows). Il s'agit de fichiers, pas de tests ni de couverture ligne à ligne. Lecture ciblée des contrats modèles, stockage, installation, quarantaine, catalogue et réception ; lecture des résultats CI et vérification des octets de l'archive Atlas. Les suites du dépôt complètent cette lecture. **Ce relevé n'est pas un audit exhaustif indépendant de chaque fichier.** Aucune installation, inférence, interaction avec un compte réel ou modification du PC.

Le job quality (150821379998) annonce 2 640 tests réussis, 16 ignorés, 82,08 % de couverture mesurée (seuil 80 %), Ruff et Mypy réussis. C10 : dix contrôles synthétiques réussis. Workbench-browser : parcours de panneaux, interaction fictive autorisée, galerie G08 et simulations Atlas réussis. Native-openclaw : candidat approuvé, contrat natif et budget de prompts ; Fedora-45-contract : conteneur, refus de mutation headless, Python verrouillé et compilation Wayland. Les tests de conteneur ne valent pas réception matérielle. Les contrôles CodeQL, dépendances et ShellCheck réussis ne démontrent pas l'absence de vulnérabilité.

## Constats et frontière de preuve

| Domaine | Contrôlé sur la référence | Limite ou prochaine preuve |
| --- | --- | --- |
| Architecture et routage des modèles | config/core/agents.yaml, model_routing.yaml et model_catalog.yaml : sept rôles, trois modèles Ollama, aucune bascule cloud déclarée | E00/E01, qualité effective et VRAM sur B580 |
| Installation | 06_install.sh : mode plan, quarantaine, précontrôle et vérification candidat avant bootstrap | C11, disponibilité du paquet approuvé et des téléchargements au moment de l'installation |
| Stockage | storage.json et preinstall_host.py : EXT4 séparé, 50 Gio de données et 8 Gio système ; modèle ~19,85 Gio | Mesurer place réelle, sauvegarde externe et budget Podman/catalogue distinct |
| Fedora / GNOME | précontrôle exige Fedora 45 Workstation stable, GNOME 51, Wayland, SELinux, UEFI, B580 et pilote xe ; Live refusée pour installation | Live USB, ISO officielle vérifiée, veille, matériel, puis installation |
| Runtime | policy.json : candidat OpenClaw 2026.12.7, npm 12.2.3 et tar 8.1.1 approuvés ; legacy non approuvé | Vérifier ZIP de release, audit frais et gates existants, sans contournement |
| Orchestration et interface | C10, native-openclaw et workbench-browser : tests et preuves synthétiques | Réponses réelles, continuité et opérations autorisées |
| Sécurité et maintenance | CodeQL et audits de dépendances verts sur PR ; frontières documentées ; copie age facultative documentée | Recette adversariale, refus, restauration externe et reprise métier C12 |
| Recherche Web | séparation de l'inférence locale et des outils distants dans les contrats ; protocole E02 existant | Recherche contradictoire, sources datées, mode privé et comportement réseau réel |
| Documents | Atlas généré par les moteurs du dépôt ; revue PDF/DOCX/ODT/PPTX et structure XLSX aux étapes précédentes | Pas de productions autonomes, R14, recalcul natif et lecture humaine |
| Draw.io | D01–D08 préparés, index et reçus bornés, 27 variantes génériques | Checkout et RPM complets, droits, image OCI, rendu réel D08 ; autres origines que stencils compilés sans adaptateur natif |
| GitHub/Notion | intégrations et parcours synthétiques | Comptes de test, autorisations, refus et rendu réel |
| Computer Use | C05/C06 et contrats Wayland | Portail réel et consentement, observation et action contrôlée E06/E07 |

## Clôture de la finition graphique

Archive Atlas de la PR #505, artefact 16640884392, SHA-256 e5c70a55046965ba45b0612d8e13f99dc02272dfe05b4603391e2ba70576babc : 145 entrées, 144 empreintes vérifiées sans divergence. Sur 27 vues, zéro défaut de base mesuré (chevauchement, traversée, croisement, segment partagé, confinement, en-tête de frontière traversé, repère non résolu, conflit inline). Trois contacts de repères subsistent sur Kubernetes, e1, trois variantes ; les deux contacts inline réseau sont éliminés. Dix-neuf replis numérotés restent lisibles à contrôler, ce n'est pas un nombre d'erreurs. La finition synthétique s'arrête ici : conserver les signaux et demander une appréciation native, ne pas dégrader les graphes pour obtenir zéro partout. Voir [revues Atlas](../../editorial-demo/after-d08/README.md).

## Correctifs ciblés issus de la lecture

- P2 — Lecture de ressources Draw.io : le helper _read testait le chemin puis l'ouvrait en mode bloquant, avant de vérifier le descripteur. Un remplacement concurrent par un FIFO pouvait bloquer avant le contrôle ; un lien final pouvait être suivi. Le correctif utilise lstat, open O_NOFOLLOW/O_NONBLOCK, identité du descripteur et contrôle de stabilité avant/après lecture. Tests de substitution et mutation. Il ne garantit pas une isolation face au même UID ni une résolution atomique de tous les parents.
- P2 — Le test D08 couvrait surtout des composants et des mocks du précontrôle. Ajouter une miniature cohérente originale qui passe par les vrais lecteurs de palette, image, notice, stencils, snapshot, comparaison et refus d'altération. Ne pas présenter cette preuve comme lecture réussie des 69 palettes et du bundle réel complet.
- P3 — L'archive de qualification parlait encore de deux modèles. Rétablir les trois modèles dans ce passage sans promouvoir une procédure historique sur la recette globale actuelle.

Ces corrections sont proposées avec cette revue, pas encore validées en CI au moment de sa rédaction.

## Décision de passage à la cible

La CI de la PR est favorable à la poursuite des essais contrôlés ; pas de décision d'installation automatique. Après vérification du main final, suivre d'abord [Live USB](../../LIVE_USB_FEDORA45_PREQUALIFICATION.md), sans install --apply. Puis contrôler sauvegarde et disques, [installation simple](../../INSTALLATION_SIMPLE_FEDORA45.md), pré-check, candidat npm et audit frais, C11/C12 via [recette globale](../../RECETTE_GLOBALE.md). E00 est une condition de réception des autres lots E. Les [recettes D08](../../validation/DRAWIO_D08_OFFLINE.md) et [R14](../../EXCELLENCE_REDACTIONNELLE.md) sont distinctes et restent NOT_RUN. Le verdict demeure NOT_END_TO_END_QUALIFIED. Aucune note 10/10 et aucune équivalence avec un service cloud ne sont établies.
