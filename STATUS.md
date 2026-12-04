# État du projet — Atelier IA local Fedora

**État actuel** — L’Atelier natif réunit sept rôles et trois modèles locaux.
Qwen 3.5 9B sert le mentor et la vision, Ornith 1.5 9B l’ingénieur DevOps
et Gemma 4 12B les cinq autres rôles. Ollama exécute les modèles localement.
Open WebUI (`v0.12.3`, [politique de compatibilité](config/webui_policy.yaml))
reste disponible pour la reprise d’anciens fils. OpenRouter a été retiré du
routage actif.

| Étape | État | Où vérifier |
| --- | --- | --- |
| C01 à C08 | Implémentation et recettes synthétiques par chantier | [Rapports et captures de CI](docs/RECETTE_GLOBALE.md#preuves-logicielles-par-chantier) |
| C09 | Guides actifs alignés sur le code et les preuves | [Feuille de route](docs/NOTION_PREMIUM_AGENT_TOOLS.md#feuille-de-route-et-reprise) |
| C10 | Campagne globale synthétique intégrée à la CI | [Contrôles et preuves de clôture](docs/RECETTE_GLOBALE.md#campagne-globale-c10) |
| C11 et C12 | Installation et qualification sur le PC Fedora à réaliser | [Installation simple](docs/INSTALLATION_SIMPLE_FEDORA45.md) et [réception globale](docs/RECETTE_GLOBALE.md) |

Le verdict sur le poste cible reste `NOT_END_TO_END_QUALIFIED`. Les mesures
B580, la qualité des réponses, la restauration et les essais avec les
comptes réels GitHub et Notion relèvent de C12.

## Remédiation npm/tar — qualification expérimentale du 3 décembre 2026

La [PR #416](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/416)
est fusionnée à `c64fb78c0187b4f4ec6917258daa49737906b565`.
Les cinq workflows de PR sont réussis, dont
[Distribution Rebuild](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47258208984).
La reconstruction de npm 12.2.3 avec tar 8.1.1 est reproductible ;
les deux archives ont passé 24/24 essais chacune. La fermeture candidate
compte 598 entrées verrouillées et 523 installées sur le runner.
L'audit strict des 578 couples nom/version rapporte zéro avis élevé
ou critique, cinq modérés et aucune exception. OpenClaw et Parallel
2026.12.1 ont passé le scénario de chargement hors réseau.
La [CI après fusion](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47259588742)
a réussi ses onze jobs, dont le contrat Fedora 45 existant.

La recette supplémentaire proposée vérifie la même archive portable
épinglée dans un conteneur Fedora 45 hors réseau, la relocalisation du
préfixe avec son verrou et une répétition de rollback vers un marqueur
inerte. Elle ne modifie pas l'installateur opérationnel. Les preuves
de cette recette restent à lire sur son exécution CI.

**Quarantaine de production maintenue.** Aucun artefact dérivé n'est
publié et aucun déploiement n'est autorisé. Il reste à qualifier le
chemin de livraison pérenne et l'installation réelle ; C11/C12
restent distincts et NOT_RUN sur le poste cible.

## Consolidation documentaire Premium — 3 décembre 2026

Les lots A à I du [programme documentaire](docs/DOCUMENTARY_CONSOLIDATION.md)
sont intégrés dans le périmètre logiciel. La
[PR #398](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/398)
a passé ses 17 contrôles avant fusion. Le scénario Atlas I utilise les
moteurs et le collecteur pour sept supports, avec reçus et tests de
divergence ; son artefact CI est une preuve synthétique, non une
certification graphique. Consulter les contrôles du commit courant.

Le lot J reste NOT_RUN : la [réception Atlas](docs/validation/EDITORIAL_ACCEPTANCE.md)
inclut les cas Office natifs, multiformat et revue humaine. La quarantaine
npm/tar reste bloquante pour C11/C12 ; aucun déploiement réel n'est attesté.

## Référence logicielle du 29 novembre 2026 — consolidation fonctionnelle

La [PR #360](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/360)
est fusionnée dans `main` à `8635379d0ccfbd560bc1ff7aa84fda9da4da3b6b`.
Les 15 contrôles de PR sont réussis. Dans la
[CI de la PR](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/46229444253),
les rapports désignent le SHA réellement exécuté
`c3c62ad45dd5d73243fa12162deea937be2062d4` (distinct du SHA de tête).
Le job qualité compte 2 119 tests réussis, 10 ignorés et une couverture
de 80 %. C05 : 8 groupes, C08 : 6 groupes, C10 : 10 groupes, tous PASS.
Ces chiffres sont propres à cette exécution ; ils ne qualifient pas
les révisions ultérieures ni le poste Fedora.

Les lots F01 à F07 sont intégrés. La documentation et le plan de recette
F08 doivent rester alignés sur la [feuille de route](docs/NOTION_PREMIUM_AGENT_TOOLS.md#feuille-de-route-et-reprise).
Les scénarios Chromium utilisent des données fictives ; les sessions
Wayland réelles, les inférences visuelles, la qualité des agents et les
opérations sur comptes de test restent à recevoir en C12.

## Référence historique du cycle InfraOps du 24 novembre 2026

Les PR #264 à #269 sont fusionnées. Le commit testé de la
[PR #269](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/269)
est `93ee14c927c908662de26eb95148986a074a4bf5`, dont l'arborescence
est identique au commit de fusion `16a53309298e7da1849c8843cf0592c348d17096`.
[CI de la PR](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/45518354731) :
11 jobs réussis, 1 481 tests réussis, un ignoré, couverture 81 % ;
CodeQL et Dependency Review réussis. Aucun run du commit de fusion
n'était remonté au moment de cette revue. Ces chiffres décrivent cette
référence datée, pas les futures révisions.

Alignement OpsDesk V2, pédagogie, sandbox multi-validateurs, recette de
construction OCI, parcours natif et qualité documentaire sont intégrés.
La préparation des artefacts OCI, la construction réelle, les essais
matériels, la réception visuelle et le parcours OpsDesk restent à exécuter.
Suivre la [recette globale native](docs/RECETTE_GLOBALE.md), sans imposer
Open WebUI ni modèle cloud. Le statut reste `NOT_END_TO_END_QUALIFIED`.

## Référence historique de CI du 23 novembre 2026

PR [#262](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/262),
commit testé `f5b9fd4d6f368d95a85fd97b86a3912482e289a3`, fusion dans
`main` à `8eda2a1001d8e97ba16b5a80273f8db803dcfba5` :
15 contrôles réussis, 1 453 tests réussis, un ignoré, couverture 81 %
(job quality ; les chiffres ne concernent que cette référence).
Aucun résultat matériel réel. Les optimisations #250–#262, les discussions
natives, la maintenance et la recette consolidée sont intégrées. Voir
[RECETTE_GLOBALE](docs/RECETTE_GLOBALE.md).

## État vérifiable et références datées

| Dimension | Statut | Preuve ou limite |
| --- | --- | --- |
| **Code, règles et installation** | Contrats automatisés réussis ; défauts de l’audit corrigés (A01 à A12) | Tests Python 3.12/3.13, ShellCheck, conteneurs Fedora 44/45, OpenClaw natif ; [audit et corrections](docs/AUDIT_SOURCE_2026_10_27.md) |
| **Référence historique de CI après fusion de la PR #165** | Succès | [Commit `2cab2b3`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/2cab2b3860d08b31a6f95217c5fc2116829505e4), vérifié le 3 novembre : [dix jobs réussis](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/41573194535), 1 205 tests dans le job quality, couverture 86 %. Instantané daté, antérieur à la release 0.2.0 : consulter la CI du dernier commit avant de s’y fier. |
| **Contrôle local du 9 novembre 2026** | Vérifié, portée locale | `pytest -q` : 1 215 réussis, 4 ignorés ; `ruff check src tests scripts/validation plugins`, `mypy src` (78 fichiers), `shellcheck menu.sh scripts/linux/*.sh scripts/linux/lib/*.sh` et `clawfedora validate` sans erreur. Exécutés dans un conteneur Linux (Python 3.13), **pas sur Fedora 45 ni sur le PC cible**. |
| **Analyse statique** | Succès sur cette référence | [CodeQL après fusion](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/41573194538) ; chaque nouvelle PR repasse ce contrôle |
| **Audit du 27 octobre** | 12 défauts sur 13 corrigés, avec tests de régression | A01–A12 corrigés par les PR #157 à #163. Reste A13 (installation lancée depuis une session Live), sans effet sur une installation Fedora normale. Des tests verts ne couvrent pas tous les scénarios de panne réels. |
| **Dépendances npm** | **BLOCAGE NON LEVÉ : quarantaine maintenue** | `openclaw@2026.12.1` dépend de `npm@12.2.1`, qui embarque `tar@7.5.22`. Le `package-lock.json` officiel de npm 12.2.3 contient toujours tar 7.5.22 : aucune correction amont vérifiée. Le garde refuse désormais toute copie tar embarquée antérieure à 8.0.5 ou non reconnue. **Cette garde n'est pas une preuve de correction** ; audit strict et tests requis avant C11/C12. [Diagnostic du 3 décembre](docs/audits/2026-12-03/README.md). |
| **Réception sur le PC** | **À faire** | [Recette globale native](docs/RECETTE_GLOBALE.md) et [préqualification Live USB facultative](docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md) |
| **Interface de l’Atelier** | Discussions, Projets, GitHub, Notion et diagnostic de performance. Suivi de mission et autorisations visuelles intégrés. | [CI navigateur sur données synthétiques](docs/RECETTE_GLOBALE.md#preuves-logicielles-par-chantier) et [protocole de réception visuelle sur Fedora](docs/validation/VISUAL_RECEPTION_NATIVE.md) |
| **Montage et stockage `/data/IA/Openclaw/`** | Configuration commune Bash/Python/services, à qualifier sur le poste | EXT4 distinct du système, absence du disque refusée, UUID optionnel, liens interdits, stockage Podman dédié ; [procédure](docs/STOCKAGE_DATA.md) |
| **Fedora 45 / GNOME 51 / B580** | **À faire** | Installation, pilote `xe`, Vulkan, affichage et veille sur le PC réel. Node.js : le paquet `nodejs24` (24.18.0) est installé, car le `nodejs` par défaut de Fedora 45 (Node 22) est refusé par OpenClaw (vérifié en CI dans le conteneur Fedora 45). |
| **Qwen, Ornith et Gemma** | Affectations et versions intégrées | À mesurer sur la B580 : débit, VRAM, contexte et qualité par rôle. [Qualification des modèles](docs/EXCELLENCE_NATIVE_QUALIFICATION.md) |
| **Sept rôles et projets multiples** | Contrats et reprises testés sur des dossiers synthétiques | [Recette de continuité](docs/validation/CONTINUITY_ACCEPTANCE.md) |
| **Retrait OpenRouter** | Route cloud retirée du catalogue et du worker ; ancienne clé supprimable explicitement | Réception Fedora à vérifier. |
| **Maintenance** | Désinstallation, purge, sauvegarde et réparation protégées | Arrêt vérifié avant suppression, purge sans perte partielle, maintenance refusée pendant une génération. Restauration du vrai état de l’installation **À faire**. |
| **Parcours natif simplifié** | PR #268 fusionnée ; navigateur synthétique réussi | Mentor par défaut et aide par rôle ; voir [la prise en main](docs/fiches/03-discuter.md). Rendu réel Fedora à qualifier. |
| **Documents ODT** | Export éditable et import textuel implémentés | Limites d’import [documentées](docs/fiches/06-fichiers-et-schemas.md) ; réception dans le navigateur Fedora à effectuer |
| **GitHub / Notion** | Import en lecture seule ; GitHub sous approbation ; écriture Notion sous approbation (bloc simple et lot multi-blocs) fusionnée ; panneau de revue local fusionné #216 ; édition par segment enrichi fusionnée #217 ; gestion de légendes et cellules fusionnée #218 | [Panneau Notion](docs/NOTION_DASHBOARD.md) ; [édits multi-blocs](docs/NOTION_MULTI_BLOCK.md) ; [mode texte enrichi](docs/NOTION_RICH_TEXT.md) ; [tableaux et images](docs/NOTION_TABLES_IMAGES.md) ; [recette complète](docs/validation/NOTION_GITHUB_ACCEPTANCE.md). Réception sur Fedora, compte Notion et navigateur réel **à faire**. |

Ces tests du dépôt **ne sont pas des essais sur le PC cible**. Le projet **n’a pas encore été réceptionné sur cette machine**.

## Versions déclarées pour la première installation

| Couche | Version/configuration dans le dépôt |
| --- | --- |
| Hôte | Fedora 45 Workstation, GNOME 51, Wayland ; Python système 3.15 |
| Runtime Python IA | Venv isolé Python 3.13 fourni par Fedora (compatibilité voix) |
| OpenClaw + plugin Parallel | `2026.12.1` (verrou npm exact, runtime en quarantaine) |
| Node.js | Fedora `nodejs24` (24.18.0) ; le `nodejs` par défaut (22) est refusé par OpenClaw |
| Ollama | `0.40.19` |
| Modèles locaux | `qwen3.5:9b-q4_K_M`, `ornith-1.5:9b` et `gemma4:12b-it-q4_K_M` |
| Route de modèles externe | Retirée du profil actif ; ancien fonctionnement conservé uniquement dans l'historique Git |
| Contexte et cache | Historique JSON compact, extraits vérifiés SHA-256 et ratio de cache documenté ; gain réel à mesurer. |
| Coût API de l'inférence locale | 0 € ; énergie et stockage à charge |
| Racine des données | `/data/IA/Openclaw/` sur le deuxième disque monté sous `/data` |

**Sources canoniques :** [versions](config/runtime_versions.yaml), [modèles](config/model_catalog.yaml), [plateforme](config/platform.yaml), [stockage](config/storage.json) et [politique d’inférence](config/core/cloud_policy.yaml). Le verrou des versions de production Python est décrit [ici](docs/PYTHON_RUNTIME_LOCK.md). **Une version déclarée n’est pas la preuve de sa présence sur le PC.**

**Qualification pédagogique :** `clawfedora-pedagogy --plan` produit quatre scénarios de trois tours et une grille humaine clarté/profondeur/interactivité/exactitude (/5 chacun). La commande ne lance aucun modèle et ne dépense aucun crédit. Les préférences de style et un résumé d’acquis ne sont enregistrés qu’après validation humaine depuis le tableau de bord ; ce n’est pas une mémoire automatique. Voir [le protocole](docs/EVALUATION_PEDAGOGIE.md).

Audit de cohérence préinstallation : [constats et corrections du 20 novembre 2026](docs/audits/2026-11-20/README.md). Il ne remplace pas la réception réelle sur Fedora.

## Cycle FinOps historique

| Lot | PR | Résultat intégré |
| --- | --- | --- |
| 1 | [#196](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/196) | Mesure des tokens et du cache |
| 2 | [#197](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/197) | Deux modèles cloud et plafond global |
| 3 | [#198](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/198) | Routage et enveloppes par modèle |
| 4 | [#199](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/199) | Contexte compact et provenance |
| 5 | [#200](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/200) | Prompts et guide d'outils dédupliqués |
| 6 | [#201](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/201) | Prévalidation des audits et intégrité |

La [recette FinOps historique](docs/validation/FINOPS.md) conserve les vérifications du profil cloud de l’époque. La migration [#240](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/240) a retiré OpenRouter et introduit le duo local Qwen–Ornith. L’adoption de Gemma a suivi dans la [#297](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/297). Les [guides de compatibilité WebUI](docs/OPENWEBUI_NATIVE_PROJECT_FOLDERS.md) et les [anciennes listes de contrôle](docs/RECEPTION_ETAPE3.md) restent consultables.

## Parcours de qualification retenu

1. Installer Fedora 45 Workstation stable et monter le deuxième disque sur `/data`.
2. Installer l’Atelier natif selon [la procédure simple](docs/INSTALLATION_SIMPLE_FEDORA45.md).
3. Utiliser **`./menu.sh --action acceptance-inspect`**, puis **`quick-check`** pour les courtes inférences des trois modèles.
4. Dérouler la [recette globale native](docs/RECETTE_GLOBALE.md), sans fournisseur de modèles cloud.

**Fedora 45 :** d’après la presse spécialisée, la version finale a été déclarée « GO » le 29 octobre (RC 1.4), pour une sortie le 3 novembre ([Phoronix](https://phoronix.com/news/Fedora-45-Ships-Next-Week)). Vérifier l’annonce officielle sur [fedoraproject.org](https://fedoraproject.org/) avant de choisir l’ISO.

Les benchmarks poussés, les cycles de veille et reprise et les canaries (voix, streaming, vision) sont dans [les diagnostics avancés](docs/validation/README.md), **sans obligation au premier lancement**.

## Protections et limites du fonctionnement

- **Une génération à la fois** : les projets sont persistants et indépendants, mais l’exécution GPU est partagée ; aucune file FIFO durable n’est garantie. Un traitement interrompu (délai dépassé, redémarrage) s’affiche en échec ou « interrompu », jamais « en cours » indéfiniment.
- **Pas de déploiement autonome** : les agents produisent des propositions, scripts et documents ; l’utilisateur approuve et exécute les actions sensibles. Un livrable modifié après les audits ne peut pas être livré sans reprise approuvée.
- **Cloud retiré du routage actif** ; aucune bascule cachée, y compris en cas d'échec. Les consentements historiques ne peuvent pas réactiver OpenRouter. La recherche Web de sources est distincte de l'inférence.
- Les outils `web_search` et `web_fetch` peuvent accéder à Internet même en mode local ; un [mode Web privé](docs/WEB_ACCESS_PRIVATE_MODE.md) est pilotable par `web-private --apply`, avec contrôle de la configuration enregistrée et du redémarrage du Gateway. L’absence réelle de trafic réseau reste à vérifier.
- Le streaming SSE et la vision avancée sont disponibles sous **canary contrôlé**, ni activés ni qualifiés par défaut.
- Le verrou Python fixe les versions et les hashes SHA-256 des artefacts de production ; le verrou npm SHA-512 est appliqué par `npm ci`, avec les correctifs imposés contrôlés. Les **21 dépendances de voix** sont aussi épinglées par versions et SHA-256 ; leur installation sous Fedora 45/Python 3.13 est vérifiée en CI. L'outil de construction setuptools (84.2.1, le paquet `wheel` n'étant plus nécessaire) est fixé par SHA-256 ; le runtime refuse les distributions sources et toute isolation PEP 517 non verrouillée. Les RPM Fedora et les extras de développement restent hors de ce verrou. Voir [les limites de reproductibilité](docs/PYTHON_RUNTIME_LOCK.md).
- Les sauvegardes locales ne sont **pas chiffrées** et résident sur le même volume ; garder une copie externe protégée.
- Les fichiers proposés par les agents ne prouvent pas qu’un déploiement Terraform/Ansible a réussi.

## Travaux restant ouverts

| Suivi | Pourquoi c’est encore ouvert |
| --- | --- |
| Réception sur le PC | Mesures et essais réels selon la [recette globale](docs/RECETTE_GLOBALE.md) |
| A13 | L’installateur ne refuse pas explicitement une session Live ; sans effet sur une installation normale |
| [#122](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/122) | Qualification réelle Fedora 45 / B580 |
| [#123](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/123) | Périmètre historique WebUI/OpenRouter. Voix et restauration à vérifier dans la recette native. |
| [#126](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/126) | Intégrité réseau et verrouillage transitif complet |
| [#124](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/124) | File persistante multi-projets facultative |

Les anciennes étapes d’octobre (OpenClaw 2026.10.3, Ollama 0.40.4, WebUI 0.12.1, migration depuis Fedora 44) appartiennent à [l’historique de 2026](docs/archives/2026/README.md), **pas aux versions de la nouvelle installation**.

[← Présentation](README.md) · [Documentation](docs/README.md) · [Historique des versions](CHANGELOG.md)
