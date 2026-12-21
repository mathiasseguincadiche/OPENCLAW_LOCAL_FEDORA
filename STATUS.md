# État du projet — Atelier IA local Fedora

**Le code est implémenté et contrôlé en CI ; la réception sur le PC cible reste à faire.** L'Atelier natif réunit sept rôles OpenClaw et trois modèles locaux exécutés par Ollama : Qwen 3.5 9B pour le mentor et la vision, Ornith 1.5 9B pour l'ingénieur DevOps, Gemma 4 12B pour les cinq autres rôles. OpenRouter a été retiré du routage actif. Open WebUI a été retiré : l'Atelier natif est aujourd'hui la seule interface. La [transition décidée vers OpenClaw natif](docs/ARCHITECTURE_TRANSITION_OPENCLAW.md) (Control UI et TUI/CLI) est une décision d'architecture, pas encore une réalisation.

| Étape | État | Où vérifier |
| --- | --- | --- |
| C01 à C08 | Implémentation et recettes synthétiques par chantier | [Rapports et captures de CI](docs/RECETTE_GLOBALE.md#preuves-logicielles-par-chantier) |
| C09 | Guides actifs alignés sur le code et les preuves | [Feuille de route](docs/NOTION_PREMIUM_AGENT_TOOLS.md#feuille-de-route-et-reprise) |
| C10 | Campagne globale synthétique intégrée à la CI | [Contrôles et preuves de clôture](docs/RECETTE_GLOBALE.md#campagne-globale-c10) |
| C11 et C12 | Installation et qualification sur le PC Fedora à réaliser | [Installation simple](docs/INSTALLATION_SIMPLE_FEDORA45.md) et [réception globale](docs/RECETTE_GLOBALE.md) |

Le verdict sur le poste cible reste `NOT_END_TO_END_QUALIFIED`. Les mesures B580, la qualité des réponses, la restauration et les essais avec les comptes réels GitHub et Notion relèvent de C12.

## État vérifiable

| Dimension | Statut | Preuve ou limite |
| --- | --- | --- |
| **Code, règles et installation** | Contrats automatisés réussis ; défauts de l’audit corrigés (A01 à A13) | Tests Python 3.12/3.13, ShellCheck, conteneurs Fedora 44/45, OpenClaw natif ; [audit et corrections](docs/AUDIT_SOURCE_2026_10_27.md) |
| **Analyse statique** | Succès sur la référence #540 | [CodeQL de la PR #540](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49420485085) ; chaque nouvelle PR repasse ce contrôle |
| **Audit du 27 octobre** | 13 défauts sur 13 corrigés, avec tests de régression | A01–A12 corrigés par les PR #157 à #163 ; A13 (refus explicite d'une installation depuis une session Live) corrigé le 10 décembre 2026. Des tests verts ne couvrent pas tous les scénarios de panne réels. |
| **Dépendances npm** | **Verrou candidat OpenClaw 2026.12.7 ; réapprouvé le 10 décembre (#441)** | npm 12.2.3 reconstruit, tar 8.1.1, cross-spawn 7.1.2, undici 8.14.1 ; audit strict du 19 décembre sans avis critique/élevé ni exception, six avis modérés suivis (521 paquets, 550 versions). Release reconstruite sur main (brouillon privé untagged-ca978e8de950f5a714c5) et réapprouvée : `deployment_approved: true` ; qualification physique à réaliser. [Contrat de livraison](docs/validation/NPM_TAR8_DELIVERY.md). |
| **Réception sur le PC** | **À faire** | [Recette globale native](docs/RECETTE_GLOBALE.md) et [préqualification Live USB facultative](docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md) |
| **Interface de l’Atelier** | Discussions, Projets, GitHub, Notion et diagnostic de performance. Suivi de mission et autorisations visuelles intégrés. | [CI navigateur sur données synthétiques](docs/RECETTE_GLOBALE.md#preuves-logicielles-par-chantier) et [protocole de réception visuelle sur Fedora](docs/validation/VISUAL_RECEPTION_NATIVE.md) |
| **Montage et stockage `/data/IA/Openclaw/`** | Configuration commune Bash/Python/services, à qualifier sur le poste | EXT4 distinct du système, absence du disque refusée, UUID optionnel, liens interdits, absence de modification du stockage Podman personnel ; [procédure](docs/STOCKAGE_DATA.md) |
| **Fedora 45 / GNOME 51 / B580** | **À faire** | Installation, pilote `xe`, Vulkan, affichage et veille sur le PC réel. Node.js : le paquet `nodejs24` (24.18.0) est installé, car le `nodejs` par défaut de Fedora 45 (Node 22) est refusé par OpenClaw (vérifié en CI dans le conteneur Fedora 45). |
| **Qwen, Ornith et Gemma** | Affectations et versions intégrées | À mesurer sur la B580 : débit, VRAM, contexte et qualité par rôle. [Qualification des modèles](docs/EXCELLENCE_NATIVE_QUALIFICATION.md) |
| **Sept rôles et projets multiples** | Contrats et reprises testés sur des dossiers synthétiques | [Recette de continuité](docs/validation/CONTINUITY_ACCEPTANCE.md) |
| **Retrait OpenRouter** | Code cloud supprimé ; une garde testée refuse tout modèle cloud, échoue si l'ancien contrat réapparaît et désactive l'ancien service | Réception Fedora à vérifier. |
| **Maintenance** | Désinstallation, purge, sauvegarde et réparation protégées | Arrêt vérifié avant suppression, purge sans perte partielle, maintenance refusée pendant une génération. Restauration du vrai état de l’installation **À faire**. |
| **Parcours natif simplifié** | PR #268 fusionnée ; navigateur synthétique réussi | Mentor par défaut et aide par rôle ; voir [la prise en main](docs/fiches/03-discuter.md). Rendu réel Fedora à qualifier. |
| **Documents multiformats** | PDF, DOCX, ODT, PPTX et XLSX intégrés ; simulations synthétiques | [Socle éditorial](docs/SOCLE_EDITORIAL.md), [recette Atlas](docs/validation/ATLAS_DOCUMENTARY_I.md) ; rendu, édition et recalcul natifs à recevoir |
| **GitHub / Notion** | Import en lecture seule ; GitHub sous approbation ; écriture Notion sous approbation (bloc simple et lot multi-blocs) fusionnée ; panneau de revue local fusionné #216 ; édition par segment enrichi fusionnée #217 ; gestion de légendes et cellules fusionnée #218 | [Panneau Notion](docs/NOTION_DASHBOARD.md) ; [édits multi-blocs](docs/NOTION_MULTI_BLOCK.md) ; [mode texte enrichi](docs/NOTION_RICH_TEXT.md) ; [tableaux et images](docs/NOTION_TABLES_IMAGES.md) ; [recette complète](docs/validation/NOTION_GITHUB_ACCEPTANCE.md). Réception sur Fedora, compte Notion et navigateur réel **à faire**. |

Ces tests du dépôt **ne sont pas des essais sur le PC cible**. Le projet **n’a pas encore été réceptionné sur cette machine**.

## Programme ClawFedora Excellence

Le [programme E00–E13](docs/PROGRAMME_CLAWFEDORA_EXCELLENCE.md) prolonge C01–C12 et fixe les dépendances, livrables et critères de réception par domaine. E00 reprend la qualification physique C11/C12 : non exécutée. Les autres chantiers sont des objectifs planifiés, non des capacités réceptionnées. Le [registre de réception E12/E13](docs/validation/EXCELLENCE_E12_E13_RECEPTION.md) clôt la préparation initiale des recettes, pas la réalisation ni la qualification des capacités avancées. La grille d'excellence ne remplace ni les preuves ni la décision de l'opérateur.

## Point G01–G04 et suite documentaire — 20 décembre 2026

Les PR #543 à #545 (G01), #546 à #550 (G02) et #551 à #556 (G03-1a à G03-3 et correctifs) sont fusionnées : contrats de terminaison et de réponse, isolation des jetons, service Ollama durci, authentification locale, puis rendu, assemblage et rédaction documentaire progressive. Ces acquisitions et leurs recettes synthétiques ne constituent pas une réception sur le PC Fedora, qui reste `NOT_END_TO_END_QUALIFIED`.

Le [contre-audit de #554](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/554#issuecomment-7861160605) a démontré un défaut P2 : une contribution, le statut ou le paquet pouvait changer pendant `assembly.render` sans revérification avant publication. La PR #555 a corrigé ce défaut en revérifiant ces états après le rendu et en refusant toute modification concurrente ; trois tests de régression reproduisent les injections avant correction. La PR #556 a consigné les preuves CI.

Les PR #557, #558 et #559 sont fusionnées : le raccord du brief progressif aux registres R09 et les corrections de son contre-audit post-fusion sont intégrés. Les fiches `context/tasks` sont comparées au brief canonique avant inférence et dans le collecteur, et tout JSON R09 dépassant 12 000 octets UTF-8 est refusé. La PR #559 ajoute des démonstrations synthétiques du comparateur R14 sur huit paires fictives, avec rapports `NOT_QUALIFIED` et `DECLARED_REVIEW_INCOMPLETE`. Le contre-audit de #559 a donné lieu aux correctifs CF-559-01 et CF-559-02 : les chemins liés sont refusés avant toute écriture et toutes les sections sont validées avant la création de la sortie, sans artefact partiel dans ces cas. Le contre-audit de #560 a ensuite identifié CF-560-01 et CF-560-02 ; les corrections livrées utilisent une préparation privée, une copie par descripteurs et un renommage sans écrasement, avec validation des conditions et des briefs et des régressions de course et d'erreur tardive. La [CI finale de #560](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50533505255) sur `3795c1211962cbdc016b5c4c73ed6f00b25c5b16` est verte (19 contrôles réussis, un contrôle `main only` ignoré) et le contre-audit technique de confirmation de ces corrections est favorable sur les cas statiques, les courses et les erreurs tardives testés. La PR #560 est fusionnée le 20 décembre 2026 à `2026-12-20T00:41:52Z`, avec le commit de fusion `422f71e9b25f4545d59857c59ddc020fb7038499`. Les productions de modèles, la revue humaine indépendante, la réception native et la qualification comparative réelle restent `NOT_RUN` ; H2e/H2f restent hors de ce lot. La qualification comparative réelle et la réception native restent à réaliser.

La PR **#561 (G04-1)** est fusionnée le 20 décembre 2026 à `2026-12-20T02:03:27Z`, avec le commit de fusion `5b91200c3cd61a304ec13de027037127b85b31b9`. Sa tête finale `0d2b5651f8b9a152d2d64980fa39defd69f720a5` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50565953320) : 3 656 tests réussis, 20 ignorés et 83,78 % de couverture. Le contre-audit initial a identifié CF-561-01 et CF-561-02 ; leurs correctifs et le contre-audit de confirmation sont favorables sur les cas synthétiques testés. Les reçus prouvent seulement la cohérence locale du hash, jamais la consultation d'une source.

La PR **#562 (G04-2)** est fusionnée le 20 décembre 2026 à `2026-12-20T02:32:54Z`, avec le commit de fusion `3bb539f656ff376a5a1567bffab4b9a3a5a32428`. Sa tête `4698f9de900f75da4b6390e3bf8067ab27f6a791` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50569193428) : 3 686 tests réussis, 20 ignorés et 83,85 % de couverture. Le contre-audit des plans, liens, budgets, index obsolètes et fuites de métadonnées est favorable sur les cas synthétiques testés.

La PR **#563 (G04-3)** est fusionnée le 20 décembre 2026 à `2026-12-20T03:30:15Z`, avec le commit de fusion `b212b459ddd18ab78dd25255eabdca30aa4a14d1`. Sa tête `e31cfe9bdeb6373d14042d835c19f3c5d8121f19` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50573462646) : 3 703 tests réussis, 20 ignorés et 83,88 % de couverture. Le contre-audit initial a identifié CF-563-01 ; le correctif invalide désormais la couverture et l'indépendance en cas de dépassement de budget, et sept cas adversariaux de confirmation passent avec les appels socket et DNS bloqués.

La PR **#564 (G04-4)** est fusionnée le 20 décembre 2026 à `2026-12-20T04:23:48Z`, avec le commit de fusion `194c530a22e13f69d207103dccbf4770e2483de9`. Sa tête `227da2236d4a56d3076ea9feaab06023207122de` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50579247343) : 3 725 tests réussis, 20 ignorés et 83,91 % de couverture. Le contre-audit initial a identifié CF-564-01 ; le correctif refuse un claim partagé entre sous-questions à l'écriture et l'invalide à la lecture. La reproduction exacte et trois contrôles d'usages légitimes passent après correction, avec socket et DNS bloqués.

La PR **#565 (G04-5)** est fusionnée le 20 décembre 2026 à `2026-12-20T05:13:29Z`, avec le commit de fusion `77d6dcdd202e8074ea9c30f7dfc4e0d6386cff7d`. Sa tête `748786fb1b52476c450d0a6c7c71dc3c5ccd8bc1` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50581602466) : 3 753 tests réussis, 20 ignorés et 83,94 % de couverture. Les contrôles natifs sont verts et le contre-audit est favorable sur huit groupes de cas, avec socket et DNS bloqués.

La PR **#566 (G04-6)** est fusionnée le 20 décembre 2026 à `2026-12-20T06:11:06Z`, avec le commit `585a62f129932935206a9443c7452c18d5d9f156`. Sa tête `cbcbd871e2f30171a016108425e05ca8ff57af87` a une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50588054698) : 3 803 tests réussis, 20 ignorés et 83,99 % de couverture. Le contre-audit initial a identifié CF-566-01 et CF-566-02 ; la revue de contradictions est désormais exhaustive dans les limites du scénario et les destinations `.test` exigent des labels DNS valides, sans userinfo ni port même vide. Les correctifs et le contre-audit de confirmation sont favorables sur les cas synthétiques testés. `network_execution` reste `NOT_RUN` et la démo `SYNTHETIC_E02_REPLAY_NOT_QUALIFIED`.

L'incrément **G04-7** fait l'objet de la PR draft **#567** sur `vibe/g04-replay-cli-beaa34`, sans fusion à ce stade. Il ajoute `clawfedora project research-replay` pour rejouer un scénario seul ou une entrée unique du corpus. Le dry-run retourne avant le contrôle de stockage et le verrou worker, sans écriture. Avec `--apply`, la commande distingue la note enregistrée de sa présence effective dans l'index et recalcule digest et chunks attendus en lecture seule. La première tête `b11daf17b55d891b2010d238f9b04f854d4af1de` avait une CI verte, mais le contre-audit a identifié CF-567-01 à CF-567-03 : erreurs SQLite non assainies, index falsifié accepté et course avant l'annonce. Les correctifs sur la même branche imposent la comparaison intégrale des notes, y compris dans la recherche, et maintiennent le verrou jusqu'à l'annonce. La tête `f7da13aaa053a22386df02ae38812765138bc3c7` a ensuite eu une [CI verte](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50596361274) avec 3 822 tests réussis, 20 ignorés et 84,02 % de couverture, mais le contre-audit indépendant a identifié CA-567-01 à CA-567-05 sur l'identité de la note, l'intégralité des chunks, la réparation de l'index, les métadonnées malformées et les fichiers non réguliers. Les nouveaux correctifs capturent l'identité à la création, comparent tous les chunks sur un snapshot SQLite cohérent, réparent les divergences sans perdre le chemin rapide valide, isolent les JSON malformés et refusent les FIFO sans blocage. Les 21 tests CLI dédiés, les 14 régressions CA-567, les 332 tests de l'ensemble pertinent et les 201 tests knowledge/replay/synthèse passent, avec Ruff, Mypy sur 231 fichiers, les contrats, 39 tests documentaires et les huit scénarios de la démo. La [CI 50599406510](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50599406510) sur la tête de code `aea00e2e5822190a43f624cce8fcfd80ce4ecfbb` est verte avec 3 836 tests réussis, 20 ignorés et 84,02 % de couverture ; CodeQL, Dependency Audit, Dependency Review et le rebuild npm sont également verts. Le contre-audit local de confirmation est favorable sur la substitution pendant l'index, le vrai rejeu dupliqué puis réparé, le chemin rapide valide, les erreurs SQLite, l'index falsifié, le dry-run et les FIFO, avec sockets bloqués ; le contre-audit indépendant de ChatGPT reste requis avant toute fusion. Sur `3bc3c7c72e3a6acdfd712d4e704c6c20936466b4`, ChatGPT a validé CA-567-02 à CA-567-05 mais reproduit les contournements résiduels CA-567-01a et CA-567-01b. Le correctif ciblé dérive désormais l'identité des octets JSON préparés avant écriture et lie cette identité au fichier, au document et à tous les chunks sur le même instantané. Les 23 tests CLI dédiés, les 334 tests de l'ensemble pertinent et les 210 tests replay/knowledge/synthèse/état JSON passent, avec Ruff, Mypy et les contrats. La [CI 50603148707](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50603148707) sur la tête de code `a595e33ac5a7819c8ade7de4da483933fd349d21` est verte avec 3 838 tests réussis, 20 ignorés et 84,03 % de couverture ; les 16 contrôles ciblés CA-567 passent également sur ce SHA. Une confirmation indépendante est encore requise avant toute fusion. `network_execution` reste `NOT_RUN` et aucun fetch Web, modèle, coût ou qualification E02/Fedora/B580/humaine n'est revendiqué.

La **consolidation G04 lot 1** fait l'objet de la [PR #568](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/568) sur `vibe/g04-lot1-consolidation-beaa34` depuis `1488608a4eca308bc129a7356992e91ff08e51ff`, sans reprendre G04-8 ni engager le lot 2. Les reproducteurs initiaux ont confirmé A02 (URL, date, passage de 4 001 caractères et `version` objet encore favorable, avec fuite du contenu imbriqué), A03 (`DECLARED_SATISFIED` et `DECLARED_CONTRADICTION_PRESENT` sur des URL canoniquement équivalentes), A04 (rejeu récent-d'abord non périmé contrairement au direct et à l'ordre inverse) et A06 (`ValueError` sur `expires_at`). Les corrections ciblées réappliquent le contrat initial aux reçus persistants, mutualisent la canonisation des URL, conservent la date la plus ancienne des doublons et excluent explicitement les expirations invalides sans interrompre les notes valides. Les reproducteurs après correction sont favorables : rapports `INVALID` sans fuite, conflit canonique refusé, fraîcheur conservative dans les deux ordres avec deux appels conservés, et seule la note valide retournée avec `skipped.reason="expires_at invalide"`. Les 18 nouvelles régressions, les 352 tests de l'ensemble pertinent et les 221 tests knowledge/synthèse/replay passent, avec Ruff et Mypy sur 231 fichiers. La suite Python 3.12 complète compte 3 855 tests réussis et 21 ignorés. Sous Python 3.13, les 18 nouvelles régressions et 196 tests knowledge/synthèse passent ; deux FIFO sont exclus parce que leur sous-processus perd les paquets du venv et la collecte CLI est bloquée par l'extension Pillow compilée pour 3.12. Les syntaxes Bash passent, mais ShellCheck est absent localement (`Error 127`). La [CI 50608648263](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50608648263) sur la tête de code `12ff6b43d1c6cbae0485a6647c40a7b75ded2f4c` est verte avec 3 856 tests réussis, 20 ignorés et 84,00 % de couverture ; ShellCheck et les jobs Python 3.12/3.13 y sont verts, ainsi que CodeQL, Dependency Audit, Dependency Review et le rebuild npm. Les 18 cas ciblés passent également sur ce SHA. Le contre-audit indépendant de ChatGPT est requis avant toute fusion. `network_execution` reste `NOT_RUN` et aucune qualification E02/Fedora/B580/humaine n'est revendiquée.

Le contre-audit indépendant sur `84519df5cd1bf71b807d1f4294a522291798e81b` a validé A04 et A06, mais confirmé trois anomalies résiduelles CA-568-01 à CA-568-03. Sur cette tête, la suppression de `subquestions` ou de l'`id` d'une sous-question levait `KeyError` et interrompait la réindexation, y compris pour une seconde note valide ; `https://docs.test` et `https://docs.test/` produisaient simultanément `DECLARED_SATISFIED` et `DECLARED_CONTRADICTION_PRESENT` ; cinq sources sans plan obtenaient toutes `HASH_MATCHED_NOT_FETCH_VERIFIED` malgré `max_sources=4`, et une collection de recherche vide était acceptée. Les nouveaux tests avant correction comptent sept échecs et un témoin passé. Les correctifs valident le plan avant de l'utiliser, canonisent le chemin vide en `/` et réappliquent les limites de collection à la relecture. Après correction, les huit contrôles ciblés et 274 tests knowledge/synthèse/contrats/CLI passent, avec Ruff, Mypy sur 231 fichiers, `CONTRACT_RESULT=PASS` et 39 tests documentaires. Sous Python 3.13, les huit contrôles ciblés et 203 tests knowledge/synthèse passent, avec deux FIFO exclus localement ; les huit reproducteurs passent également avec socket et DNS bloqués. La suite Python 3.12 complète compte 3 862 tests réussis et 21 ignorés, avec 84 % de couverture, et les huit scénarios de la démo conservent `network_execution=NOT_RUN` et `SYNTHETIC_E02_REPLAY_NOT_QUALIFIED`. Les rapports des plans invalides deviennent `INVALID` sans bloquer les autres notes, les conflits racine sont refusés à l'écriture et à la relecture, et les collections invalides sont assainies ; les décisions sans source et les anciennes recherches `NOT_VERIFIED` restent valides. Le lot 2 et G04-8 restent suspendus, sans fetch Web ni qualification E02/Fedora/B580/humaine.

La PR **#568 (consolidation G04 lot 1)** est fusionnée le 20 décembre 2026 à `2026-12-20T16:57:11Z`, avec le commit de fusion `5ad2b95c6b27a2c448f7a654b6889f5963b2029b`. Sa tête `6f9a8a2946b393ccf6bdedd4290d37d7946e586a` a une [CI verte 50651434099](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50651434099) avec 3 863 tests réussis, 20 ignorés et 84,01 % de couverture ; les 19 contrôles applicables passent.

La **consolidation G03 lot 2** est engagée sur `vibe/g03-lot2-consolidation-beaa34` depuis `5ad2b95c6b27a2c448f7a654b6889f5963b2029b`, sans reprendre G04-8. Sur la base, A01 est reproduit par la suppression de `chapter` et un objectif surdimensionné qui atteignent l'inférence, A05 par deux publications après modification d'`intake` ou de `sources` pendant le rendu, et A07 sous Linux par la publication d'un fichier stagé modifié après construction du manifeste. Les reproducteurs comptent cinq échecs et quatre témoins passés ; les tâches ordinaires et les quatre contrôles UTF-8 passent aussi. La liaison dérive désormais du plan canonique avant inférence/collecte/écriture, les entrées sont revérifiées après rendu et tous les hashes sont comparés une seconde fois après `_before_publish` ; les 18 contrôles ciblés et 377 tests G03/R14 pertinents passent, avec trois ignorés locaux. Sous Python 3.13, les dix contrôles A05/UTF-8/collecte passent ; les reproducteurs directs A01 et A07 Markdown seul confirment aussi les refus et les hashes valides, tandis que les modules complets A01/A07 sont bloqués localement par Pillow/lxml compilés pour 3.12 ; les jobs CI complets Python 3.12/3.13 sont verts. Le rejeu A07 valide compare chaque fichier publié au manifeste. La suite Python 3.12 complète compte 3 869 tests réussis et 21 ignorés, avec 84 % de couverture. Les syntaxes Bash passent ; ShellCheck est absent localement (`Error 127`), mais son job CI est vert. La [CI 50655966736](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50655966736) sur `faee2eb54b09246f35853161a8b3f1426e741b9b` est verte avec 3 870 tests réussis, 20 ignorés et 84,02 % de couverture ; CodeQL, Dependency Audit, Dependency Review et le rebuild npm sont également verts, avec 19 checks `pass` et seul `main only` ignoré. La qualification comparative R14 reste `NOT_RUN`, sans inférence cloud, fetch Web ou qualification Fedora/B580/humaine.

Le contre-audit **CA-569** sur la base `8ce5425fe4ecbfcf09605e1590ea93d5572a3fa6` a reproduit deux défauts résiduels. Pour CA-569-01, la fiche du premier chapitre substituée à celle du second était acceptée et atteignait le runner ; pour CA-569-02, trois altérations du générateur R14 étaient publiées : modification après `_work_report` avant `_copy_tree`, modification de `candidate.md` stagé avant le renommage et modification de `report.json` stagé, avec un témoin valide passé. La fiche doit désormais correspondre à l'identifiant sélectionné dans l'assignation, avant inférence et à chaque collecte, y compris dans les parcours d'apprentissage ; le runner n'est pas appelé et les hashes du livrable précédent restent inchangés. Le générateur R14 compare par descripteurs l'inventaire exact, les 56 hashes et les octets de `report.json` au rapport figé en mémoire avant puis après le renommage, et nettoie toute publication divergente. Les cinq régressions ajoutées et les **241 tests ciblés** worker/document/R14/apprentissage passent. La suite Python 3.12 complète compte **3 874 tests réussis et 21 ignorés**, avec **84 %** de couverture ; Ruff, Mypy sur 231 fichiers, `CONTRACT_RESULT=PASS`, les 39 tests documentaires et `git diff --check` passent également. Ces contrôles ne qualifient pas R14 éditorialement : la qualification comparative, les essais Fedora/B580, la revue humaine, le fetch Web et l'inférence cloud restent `NOT_RUN`, et G04-8 reste suspendu.

Sur `main` à `585a62f129932935206a9443c7452c18d5d9f156`, le [run 50589729337](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50589729337) reste en échec pour `pip-audit` après un `ReadTimeout` PyPI de 15 secondes, tandis que les deux jobs npm sont verts. La relance du seul job `156100798649` a été refusée par GitHub avec `job 156100798649 cannot be rerun`. Aucune dépendance, protection ou configuration de timeout n'a été modifiée pour contourner cet incident.

La CI de tête de #554 était verte (19 réussites, un contrôle ignoré), mais cela ne rend pas `main` verte. Sur `c50ebcf99b7ccb79ee6cb38f4da1e043ac0771f8`, [CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50437849800) et [Dependency Audit](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50437849872) ont réussi, tandis que la [CI main](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50437849859) a été annulée après deux tentatives. À la seconde, seul `fedora-45-contract` a été annulé pendant l'installation DNF, avant le checkout ; les dix autres jobs ont réussi. Aucun échec applicatif n'était démontré.

Sur la tête `5c9efe2f872c64d467594e51960e97fc2aa214a5` de la PR #555, la [tentative 2 de la CI](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50447188789) a ensuite réussi : [fedora-45-contract](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/50447188789/job/155666819029) en 5 min 53 s, avec 3 596 tests réussis et 29 ignorés, puis 19 contrôles réussis et un ignoré sur l'ensemble de la PR. L'incident DNF était donc temporaire et aucune modification du workflow n'a été nécessaire. Ce résultat daté valide ce SHA, pas `main`, une révision ultérieure ni le PC cible.

Le tri des 25 alertes Dependabot élevées transmises le 19 décembre porte sur trois avis `undici` et 22 avis `tar` affectant l'ancien verrou quarantiné `config/npm-runtime`, pas le candidat actif (`tar 8.1.1`, `undici 6.29.1` imbriqué et `8.14.1` racine). Les 16 alertes Dependabot modérées ne sont pas encore toutes identifiées ; elles ne doivent pas être confondues avec les six constats modérés du registre npm ci-dessus. Aucun verrou n'est modifié sans justification.

## Rapprochement #567–#569 et décision G05 — 20 décembre 2026

Les paragraphes ci-dessus conservent l'historique des PR au moment de leur rédaction. Rapprochement vérifié par l'API GitHub :
- La PR **#567 (G04-7)**, décrite plus haut comme brouillon, a été fusionnée le 20 décembre 2026 à `2026-12-20T09:09:40Z` avec le commit `1488608a4eca308bc129a7356992e91ff08e51ff`.
- La PR **#568** est fusionnée comme indiqué plus haut.
- La PR **#569 (consolidation G03 lot 2, y compris CA-569)** a été fusionnée le 20 décembre 2026 à `2026-12-20T19:18:27Z` avec le commit `617f999d0c76eb2f0ba032337d64c386026d71b7`.

Sur ce SHA, les runs CI 50668625984, CodeQL 50668625796, Dependency Audit 50668625695 et npm Tar8 Rebuild 50668626116 sont verts. Seule la préparation de release brouillon (`main only`) est ignorée. G04-8 reste suspendu jusqu'à une décision explicite de reprise.

**Décision G05 (ADR-G05-001).** Mathias a validé OpenClaw natif (Control UI et TUI/CLI) comme environnement utilisateur exclusif en cible. Cette décision conserve les sept agents, les trois modèles locaux, Ollama comme seul backend et le worker propriétaire des projets métier. **À la fusion de G05-T0 (#570), la réalisation n'était pas commencée** et seule l'étude était autorisée, voir [l'étude et l'ADR](docs/ARCHITECTURE_TRANSITION_OPENCLAW.md). L'étude ne modifie ni le runtime, ni les modèles, ni les permissions, ni les dépendances. L'interface quotidienne reste l'Atelier `127.0.0.1:18890` jusqu'à une bascule acceptée. Le risque P0 identifié (inférence native sans le verrou ni les contrôles d'admission ClawFedora) était structurel et non reproduit à cette date. G05-T1 l'a depuis confirmé en profil jetable (paragraphe suivant). Il doit être levé en G05-T2 avant toute bascule. Les arbitrages D09 (reprise de G04-8) et D10 (découpage G06–G10) restent ouverts. La réception Fedora reste `NOT_RUN`.

**G05-T1 — prototype isolé (PR #571 en revue, corrigée après le contre-audit CA-571).** L'étude #570 a été fusionnée le 20 décembre 2026 (`30cf646c`). G05-T1 observe le candidat exact, issu de la distribution npm/tar8 approuvée (verrou `ab3897bc…`), dans un profil jetable : réseau limité au loopback, utilisateur non root, environnement assaini, faux Ollama, données synthétiques. Le risque P0 R01 y est **confirmé par mesure** : huit chemins infèrent alors que `worker.lock` est tenu, dont la Control UI, `sessions.send` et `--local` Gateway arrêté. Un hook `before_agent_run` qui refuse, échoue ou expire empêche toute inférence ; c'est le mécanisme candidat pour T2. Chaque capacité a un verdict `CANDIDATE_SUPPORTED`, `BLOCKED` ou `NOT_RUN` ; AN-09 et AN-10 restent ouvertes. Voir le [rapport T1](docs/validation/G05_T1_NATIVE_SURFACES.md). Le runtime quotidien, les versions, les modèles, les permissions, les dépendances et la CI sont inchangés. G04-8 et G05-T2 restent suspendus. La réception Fedora reste `NOT_RUN`.

**G05-T2a — admission commune (fusionnée).** La PR #572 a été fusionnée le 21 décembre 2026 (`b51a4738`). La PR #571 l'avait été le même jour (`109b416c`). Mathias a accordé `allowConversationAccess` au seul toolkit (R04) et validé un appareil quotidien sans `operator.admin` (R03, réalisation en T2b). T2a fait passer **chaque** tour d'agent par une admission commune, déclenchée par le hook `before_agent_run` du toolkit. Les tours du worker et de l'Atelier sont admis par un ticket à usage unique, lié au détenteur de `worker.lock`. Tout autre tour doit prendre ce verrou et repasser les contrôles du worker, sinon il est refusé. Mesuré sur le candidat, en profil jetable et avec inférence simulée : sous verrou, CLI, HTTP, `chat.send` et `--local` sont refusés sans aucune requête modèle ; verrou libre, les tours natifs sont admis puis le libèrent. Après le contre-audit CA-572 (NO-GO), l'exclusivité dure jusqu'à la fin **attestée** du tour (`agent_end`). Une fin incertaine (helper tué, CLI expirée, client SSE parti, Gateway planté) bloque toute génération, la maintenance et le profil jeux jusqu'à une récupération manuelle, sans rejeu. Le ticket exige une correspondance exacte, et une relance doit garder le même contexte complet. Après le second contre-audit, une fin n'est attestée que par l'`agent_end` corrélé au tour admis (CA-572-04). Un ticket ne vaut que pour sa surface (CLI ou HTTP), déduite des champs du Gateway : un `chat.send` qui reprend la clé et le message exacts d'un ticket HTTP ne le consomme plus (CA-572-05). La récupération exige en plus qu'Ollama n'ait plus de modèle chargé (CA-572-06). Les 17 verdicts sur le candidat sont PASS ; les relances d'OpenClaw ne sont démontrées que par tests. Voir le [rapport T2a](docs/validation/G05_T2A_NATIVE_ADMISSION.md). Les versions, modèles, dépendances et workflows sont inchangés. La seule nouvelle permission est celle décidée (R04). T2b (neutralisations du §5.1, rôle quotidien) et G04-8 restent à faire ou suspendus. La réception Fedora reste `NOT_RUN`.

**G05-T2b — surfaces natives (PR en revue).** Trois apports :
- **Neutralisations.** La configuration de production fixe explicitement les neutralisations du §5.1 : terminal de l'hôte, Templates ClawHub, favicons et aperçus, UI native de plugins, agents CLI, carte Communauté, appairage local silencieux et vérification SSH des nœuds. Le schéma du candidat les accepte. Les refus du terminal, des Templates et de l'appairage silencieux sont mesurés, chacun avec un témoin aux défauts amont.
- **Garde de démarrage (R02).** Mesuré : sans le hook (toolkit désactivé, en erreur ou sans permission), le Gateway amont démarre et infère sans admission. Un garde lancé après le démarrage du service vérifie que le toolkit est actif avec sa permission, sinon il arrête le Gateway.
- **Rôle quotidien (R03).** Le Gateway applique bien `operator.read` + `operator.write` : les méthodes d'administration sont refusées sans effet, et le témoin est admis par T2a. En revanche, la Control UI ne peut pas rester durablement limitée sur ce candidat : un jeton réduit n'est pas remis au navigateur, et la saisie du secret partagé réémet l'admin. **R03 reste ouvert ; une décision de Mathias est demandée** (rapport T2b §4.3).

Les 15 verdicts sur le candidat sont PASS. Voir le [rapport T2b](docs/validation/G05_T2B_NATIVE_SURFACES.md). Versions, modèles, dépendances et workflows inchangés. La réception Fedora reste `NOT_RUN`.

## Bilan de préparation F06f — 14 décembre 2026

La [revue finale F06f](docs/audits/2026-12-14/F06F.md) consolide F01–F06 et définit les conditions de passage vers les essais physiques. La [PR #541](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/541) est fusionnée et sa CI de main est verte : le verdict de préparation est `READY_FOR_LIVE_PREFLIGHT` pour cette référence, et non une autorisation d'installation. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED`. La prochaine étape recommandée est Try Fedora sans mutation des disques internes.

La [CI de #540](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49420485230) a réussi onze jobs et cinq workflows ; 2 951 tests réussis, 16 ignorés, 82 % de couverture affichée, Ruff et Mypy (216 sources) réussis. L'arbre du SHA exécuté est identique à celui du main après #540. Ce relevé daté est détaillé dans F06f ; il ne constitue pas un run distinct sur main ni une preuve de réception physique.

La [CI main après #541](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49424124993) confirme 11/11 jobs réussis, 2 951 tests réussis, 16 ignorés et 82 % de couverture affichée pour `6f091950ae6a4de0e5ad18c3c2bc6fb5b7e75f82`. [CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49424125007) et [Dependency Audit](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49424125011) ont également réussi sur cette référence. Ces résultats datés ne se transmettent pas automatiquement à une nouvelle révision. Le [carnet E00](docs/validation/EXCELLENCE_E00_CARNET.md) constitue le support opérateur unique pour geler le SHA testé et suivre les étapes physiques.

## Référence logicielle historique — 14 décembre 2026, PR #524

La [CI de la PR #524](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49238644936) a réussi ses 11 jobs. Le [job qualité](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49238644936/job/151479527211) indique 2 752 tests réussis, 16 ignorés, 82 % de couverture affichée, Ruff et Mypy (213 fichiers) réussis. Le SHA exécuté est `19115ddf5b0ec1986e9277874513195c00a3c700` ; le SHA de fusion sur main est `66f120f1ea52facccb51b82dd87b94d0f4599fd3`. Les deux ont le même arbre Git `ddf9156854bd756fdda85ba044a0cd01caf629d7`. Cela établit l'identité des fichiers, pas une exécution distincte de CI sur main.

Les cinq workflows déclenchés sur la PR sont verts : CI, CodeQL, Dependency Review, Dependency Audit et reconstruction npm. Voir la [revue de finition documentaire F04](docs/audits/2026-12-14/README.md) pour le périmètre et les limites. Aucun essai physique n'est déclaré réussi.

## Référence logicielle historique — 12 décembre 2026, après #506

La [CI main](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49035848642) sur `353713182290cf16970e966107ed3b9453aa531f` a réussi ses contrôles. Le [job qualité](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49035848642/job/150830386583) indique 2 645 tests réussis, 16 ignorés, 82 % de couverture, Ruff et Mypy (208 fichiers) réussis. C10 : dix contrôles synthétiques réussis. Les programmes [Draw.io D01–D08](docs/DRAWIO_CATALOGUE_LOCAL.md) et [rédaction R01–R14](docs/EXCELLENCE_REDACTIONNELLE.md) disposent de leurs mécanismes et recettes ; D08 et R14 réels restent NOT_RUN. Voir la [revue transversale](docs/audits/2026-12-12/README.md) et la [simulation Atlas](docs/editorial-demo/after-d08/README.md). Ce relevé daté ne qualifie ni les révisions suivantes ni le poste cible.

## Référence logicielle historique — 11 décembre 2026, après #461

La [CI main](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614707) a réussi ses 11 jobs sur `8a284d31edc53ba6fbd82aa316c2b025a09d61fc`.
Le [job qualité](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614707/job/150214727908) compte 2 387 tests réussis, 14 ignorés et 82,07 % de couverture Python.
[CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614526), l'[audit des dépendances](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614461) et la [reconstruction npm](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614617) ont réussi. Le job facultatif de préparation d'un nouveau brouillon de release a été ignoré. Ces résultats ne qualifient ni les commits suivants ni le PC cible.

## Référence logicielle historique — 11 décembre 2026, avant #461

La [CI main](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48839529424)
a réussi ses 11 jobs sur `ecd497661a12e480cd73ea4518ab75d4fadc2f35`.
Le [job qualité](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48839529424/job/150175396535)
compte 2 381 tests réussis, 14 ignorés et 82,07 % de couverture Python.
[CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48839529475)
et l'[audit des dépendances](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48839529575)
ont également réussi sur ce SHA. Ces preuves datées ne couvrent pas les
commits suivants ni la réception physique C11/C12.

## Référence logicielle historique — 29 novembre 2026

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

## Dépendances npm — 8 décembre 2026

Les PR #416 à #422 sont fusionnées : le runtime npm 12.2.3 reconstruit
avec tar 8.1.1 est désormais le seul verrou actif, et les 23 exceptions
historiques sont archivées. Les PR #423 à #426 (mises à jour Dependabot
et recette C12-A des essais natifs) sont également fusionnées, ainsi que
la #433 (mises à jour Dependabot #427 à #430 regroupées).

Le 7 décembre 2026, l'audit strict planifié a bloqué ce verrou :
cross-spawn 7.1.0 est concerné par
[GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f)
(sévérité élevée, corrigé en 7.1.1). Le verrou passe à cross-spawn 7.1.2
(empreinte du registre vérifiée) ; l'audit strict local repasse sans avis
critique ou élevé, avec six avis modérés à suivre.

Le 10 décembre 2026, OpenClaw et Parallel passent à 2026.12.7 (PR #441).
Le run main 48607793451 a reconstruit le candidat depuis le nouveau verrou et
créé le brouillon privé de release untagged-ca978e8de950f5a714c5, auquel la
politique est rattachée. Le propriétaire a réapprouvé ce brouillon le
10 décembre 2026 : `deployment_approved` vaut `true` dans
`config/npm-tar8-candidate/policy.json`. C11 et C12 restent NOT_RUN sur le PC Fedora.
Voir [le contrat de livraison](docs/validation/NPM_TAR8_DELIVERY.md).

## Versions déclarées pour la première installation

| Couche | Version/configuration dans le dépôt |
| --- | --- |
| Hôte | Fedora 45 Workstation, GNOME 51, Wayland ; Python système 3.15 |
| Runtime Python IA | Venv isolé Python 3.13 fourni par Fedora (verrous de wheels) |
| OpenClaw + plugin Parallel | `2026.12.7` (verrou candidat exact ; brouillon reconstruit et réapprouvé le 10 décembre) |
| Node.js | Fedora `nodejs24` (24.18.0) ; le `nodejs` par défaut (22) est refusé par OpenClaw |
| Ollama | `0.40.19` |
| Modèles locaux | `qwen3.5:9b-q4_K_M`, `ornith-1.5:9b` et `gemma4:12b-it-q4_K_M` |
| Route de modèles externe | Retirée du profil actif ; ancien fonctionnement conservé uniquement dans l'historique Git |
| Contexte et cache | Historique JSON compact, extraits vérifiés SHA-256 et ratio de cache documenté ; gain réel à mesurer. |
| Coût API de l'inférence locale | 0 € ; énergie et stockage à charge |
| Racine des données | `/data/IA/Openclaw/` sur le deuxième disque monté sous `/data` |

**Sources canoniques :** [versions](config/runtime_versions.yaml), [modèles](config/model_catalog.yaml), [plateforme](config/platform.yaml), [stockage](config/storage.json) [modèle de chaque rôle](config/core/agents.yaml) et [politique d’inférence](config/core/model_routing.yaml). Le verrou des versions de production Python est décrit [ici](docs/PYTHON_RUNTIME_LOCK.md). **Une version déclarée n’est pas la preuve de sa présence sur le PC.**

**Qualification pédagogique :** `clawfedora-pedagogy --plan` produit quatre scénarios de trois tours et une grille humaine clarté/profondeur/interactivité/exactitude (/5 chacun). La commande ne lance aucun modèle et ne dépense aucun crédit. Les préférences de style et un résumé d’acquis ne sont enregistrés qu’après validation humaine depuis le tableau de bord ; ce n’est pas une mémoire automatique. Voir [le protocole](docs/EVALUATION_PEDAGOGIE.md).

Audit de cohérence préinstallation : [constats et corrections du 20 novembre 2026](docs/audits/2026-11-20/README.md). Il ne remplace pas la réception réelle sur Fedora.

## Protections et limites du fonctionnement

- **Une génération à la fois** : les projets sont persistants et indépendants, mais l’exécution GPU est partagée ; une file persistante CLI bornée à quatre projets existe, à passage explicitement déclenché ; elle ne constitue ni une file autonome de toutes les discussions ni une garantie FIFO globale. Un traitement interrompu (délai dépassé, redémarrage) s’affiche en échec ou « interrompu », jamais « en cours » indéfiniment.
- **Pas de déploiement autonome** : les agents produisent des propositions, scripts et documents ; l’utilisateur approuve et exécute les actions sensibles. Un livrable modifié après les audits ne peut pas être livré sans reprise approuvée.
- **Code cloud supprimé** ; aucune bascule cachée, y compris en cas d'échec. Aucun réglage ne peut réactiver OpenRouter. La recherche Web de sources est distincte de l'inférence.
- Les outils `web_search` et `web_fetch` peuvent accéder à Internet même en mode local ; un [mode Web privé](docs/WEB_ACCESS_PRIVATE_MODE.md) est pilotable par `web-private --apply`, avec contrôle de la configuration enregistrée et du redémarrage du Gateway. L’absence réelle de trafic réseau reste à vérifier.
- Le streaming SSE et la vision avancée sont disponibles sous **canary contrôlé**, ni activés ni qualifiés par défaut.
- Le verrou Python fixe les versions et les hashes SHA-256 des artefacts de production ; le verrou npm SHA-512 est appliqué par `npm ci`, avec les correctifs imposés contrôlés. L'outil de construction setuptools (84.2.1, le paquet `wheel` n'étant plus nécessaire) est fixé par SHA-256 ; le runtime refuse les distributions sources et toute isolation PEP 517 non verrouillée. Les RPM Fedora et les extras de développement restent hors de ce verrou. Voir [les limites de reproductibilité](docs/PYTHON_RUNTIME_LOCK.md).
- Les sauvegardes locales ne sont **pas chiffrées** et résident sur le même volume ; garder une copie externe protégée.
- Les fichiers proposés par les agents ne prouvent pas qu’un déploiement Terraform/Ansible a réussi.

## Parcours de qualification retenu

1. Geler une référence verte et suivre le [bilan F06f](docs/audits/2026-12-14/F06F.md) ; réaliser la préqualification Try Fedora recommandée.
2. Après décision opérateur, installer Fedora 45 Workstation stable et monter le deuxième disque sur `/data`.
3. Vérifier les préconditions puis installer l’Atelier natif selon [la procédure simple](docs/INSTALLATION_SIMPLE_FEDORA45.md).
4. Utiliser **`./menu.sh --action acceptance-inspect`**, puis **`quick-check`** pour les courtes inférences des trois modèles.
5. Dérouler la [recette globale native](docs/RECETTE_GLOBALE.md), sans fournisseur de modèles cloud.

**Fedora 45 :** la cible est celle du [contrat de plateforme](config/platform.yaml). Avant de choisir l'ISO, vérifier la disponibilité de l'édition Workstation stable sur [fedoraproject.org](https://fedoraproject.org/) et suivre le [contrôle Live facultatif](docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md). Une annonce de sortie ne constitue pas une preuve de compatibilité matérielle.

Les benchmarks poussés, les cycles de veille et reprise et les canaries (streaming, vision) sont dans [les diagnostics avancés](docs/validation/README.md), **sans obligation au premier lancement**.

## Travaux restant ouverts

La [revue de préparation après #505](docs/audits/2026-12-12/README.md) distingue les preuves synthétiques, les corrections ciblées et les conditions réelles de réception. Elle n'est ni une revue ligne à ligne de tout le dépôt ni un feu vert d'installation sur le poste principal.

| Suivi | Pourquoi c’est encore ouvert |
| --- | --- |
| Réception sur le PC | Mesures et essais réels selon la [recette globale](docs/RECETTE_GLOBALE.md) |
| [Qualification Fedora 45 / B580](docs/RECETTE_GLOBALE.md) | C11 et C12 à recevoir sur le PC cible |
| [Intégrité et limites de reproductibilité](docs/INSTALLATION_INTEGRITE.md) | Vérifications réseau et dépendances système à poursuivre |
| [Correcteur linguistique facultatif](docs/validation/RELECTURE_LINGUISTIQUE_R02.md) | Aucun correcteur externe activé ; Grammalecte candidat synthétique, LanguageTool suspendu ; qualification séparée avant activation |
| [Catalogue Draw.io](docs/DRAWIO_CATALOGUE_LOCAL.md) | Réception native, couverture et droits des ressources à vérifier ; pas de certification à partir des simulations |
| [Transition OpenClaw natif (G05)](docs/ARCHITECTURE_TRANSITION_OPENCLAW.md) | ADR validée ; [G05-T1](docs/validation/G05_T1_NATIVE_SURFACES.md) livré en PR (profil jetable, distribution candidate, inférence simulée) : R01 confirmé par mesure sur 8 chemins, gate `before_agent_run` en échec fermé candidat ; T2 à T7 non commencés, chacun soumis à GO ; risque P0 d'admission à lever avant bascule |
| File persistante multi-projets | CLI bornée déjà présente ; réception, concurrence et intégration à l'interface à approfondir dans E04 ; ancien suivi #124 fermé |

Les anciennes étapes d’octobre (OpenClaw 2026.10.3, Ollama 0.40.4, WebUI 0.12.1, migration depuis Fedora 44) appartiennent à [l’historique de 2026](docs/archives/2026/README.md), **pas aux versions de la nouvelle installation**.

## Historique

Les références plus anciennes (consolidation documentaire du 3 décembre, cycles du 23 et du 24 novembre, contrôle local du 9 novembre, CI de la PR #165, cycle FinOps) sont regroupées dans [l'historique de l'état du projet](docs/archives/2026/STATUS_HISTORIQUE.md). Elles décrivent des révisions passées, pas l'état actuel.

[← Présentation](README.md) · [Documentation](docs/README.md) · [Historique des versions](CHANGELOG.md)
