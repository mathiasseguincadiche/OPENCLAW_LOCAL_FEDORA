# Historique des versions

Ce fichier suit le format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et la numérotation [SemVer](https://semver.org/lang/fr/). La version courante est dans le fichier `VERSION`.

## [Non publié]

### Alertes npm sur `ws` et `glob` — 31 décembre 2026

- `ws` passe à 8.23.4 dans OpenClaw (quatre avis élevés) et `glob` à 15.0.17 dans npm (trois avis) : zéro alerte critique ou élevée, zéro exception. Les deux avis modérés déjà acceptés sur le `minimatch` d'OpenClaw restent. [Revue](docs/audits/2026-12-31/README.md).
- `deployment_approved` repasse à `false` : ce verrou demande un nouveau brouillon et une nouvelle approbation de Mathias.
- Candidat reconstruit sur `main` (run 53000780422, brouillon privé `untagged-ac46f473f6fe4a9e2645`) ; politique rattachée à ce brouillon, `deployment_approved` passe à `true` par la fusion de Mathias. L'installation refuse toute autre archive, y compris celle du 30 décembre.
- D-NPM-2 : Mathias accepte provisoirement les copies de `ws` embarquées dans `playwright-core` 1.66.0 et `chrome-devtools-mcp` 1.12.0. À revoir avant l'installation. [Détail](docs/audits/2026-12-31/README.md).
- Nouveau contrôle dans la CI, `check_ws_glob_behaviour.mjs` : connexion, authentification, flux, interruption, reprise, sélections de fichiers, et les sept avis rejoués. L'ancien candidat y échoue exactement sur les sept avis.
- `compare_npm_matchers.cjs` passe de 37 à 46 cas : noms accentués ou spéciaux, fichiers cachés, contenu réel des archives, reconstruction, cache abîmé.
- Les 32 vérifications `check_native_surfaces.py` tournent dans la CI sur le candidat reconstruit et bloquent `native-openclaw`. Le contrôle refuse un banc d'essai faussé (liens physiques, processus morts jamais ramassés) et signale une mémoire pleine. [Comparaison des deux distributions](docs/audits/2026-12-31/surfaces.md).

### Alertes npm : candidat reconstruit — 29 et 30 décembre 2026

- npm embarqué reconstruit avec `tar` 8.2.3, `glob` 14.0.8, `minimatch` 11.0.28 et `postcss-selector-parser` 7.2.1 : plus aucune alerte dans npm, zéro exception. OpenClaw est inchangé, octet pour octet.
- Deux avis modérés restent sur le `minimatch` 10.2.6 qu'OpenClaw fixe lui-même : la version 11 casse sa lecture des fichiers systemd par motif, sans erreur. Mathias a validé le maintien de l'OpenClaw officiel (option A) pour ces deux avis seulement. [Revue](docs/audits/2026-12-29/README.md).
- `deployment_approved` repasse à `false` : ce verrou demande un nouveau brouillon et une nouvelle approbation de Mathias.
- Candidat reconstruit sur `main` (run 52677137561, brouillon privé `untagged-75ba358934d24b1abb6a`) ; politique rattachée à ce brouillon, `deployment_approved` passe à `true` par la fusion de Mathias. L'installation refuse toute autre archive, y compris celle du 26 décembre.
- Nouveaux gardes : une seule copie de chaque paquet corrigé, à la version relue ; résolution figée dans le temps ; comparaison du npm reconstruit avec le npm officiel (`compare_npm_matchers.cjs`), dans la CI.
- CA-612-01 : exposition aux deux avis mesurée avec les vraies fonctions d'OpenClaw (`check_minimatch_exposure.py`, dans la CI). L'un demande une action d'administrateur, l'autre n'est pas atteignable dans la configuration vérifiée.
- CA-612-02 : la comparaison des deux npm exige un résultat écrit à l'avance pour chaque cas. Deux npm qui échouent pareil ne passent plus.
- CA-612-03 : la CI lance aussi un vrai OpenClaw pour l'exposition à `minimatch`. La configuration est mesurée avant et après chaque agent et chaque demande ; une preuve périmée, absente ou interrompue est refusée.

### Dossier de changement trop gros à relire — 30 décembre 2026

- Un dossier de plus de 16 Mo était écrit, puis bloquait la lecture de tous les dossiers du projet. Il est maintenant refusé avant l'écriture : le dossier précédent reste intact. Même règle pour l'export.
- Un dossier plein peut toujours être clos ou abandonné : ClawFedora l'écrit alors sans indentation, soit un quart de moins. Un dossier existant proche de la limite reste utilisable.
- Une suggestion par sujet ne fait jamais franchir cette limite : elle est écartée, et c'est dit. Limites inchangées.
- Dixième candidat, 31 décembre : un dossier plein n'arrête plus la reprise des autres dossiers du projet, et son erreur n'empêche plus de les clore. Après une restauration, chaque dossier est marqué « à relire », même plein. [Détail](docs/validation/G11_6_RESULTATS.md#17-dixième-candidat-un-dossier-plein-nen-bloque-aucun-autre).
- Onzième candidat, 31 décembre (CA-611-13 à CA-611-15) : un dossier saturé peut toujours être abandonné, ou clos s'il est traité ; ses preuves restent intactes. Une lecture faite avant une restauration n'est plus jamais présentée comme récente. Un envoi interrompu est signalé dans son dossier, même plein. [Détail](docs/validation/G11_6_RESULTATS.md#18-onzième-candidat-ca-611-13-à-ca-611-15).
- Douzième candidat, 31 décembre (CA-611-16 à CA-611-18) : si les derniers états d'un dossier plein manquent ou ne correspondent pas, il est signalé et jamais deviné ; les autres dossiers restent utilisables. L'heure ne rend plus une ancienne lecture récente. Une erreur de projet ne part que si sa cause exacte est résolue. [Détail](docs/validation/G11_6_RESULTATS.md#19-douzième-candidat-ca-611-16-à-ca-611-18).
- Treizième candidat, 1er janvier 2027 (CA-611-19 et CA-611-20) : un dossier plein dont le fichier principal manque est signalé au lieu de disparaître, et l'export incomplet est refusé. Un dossier illisible empêche d'annoncer que toutes les destinations sont relues. [Détail](docs/validation/G11_6_RESULTATS.md#20-treizième-candidat-ca-611-19-et-ca-611-20).
- Quatorzième candidat, 1er janvier 2027 (CA-611-21) : le dépôt indiqué par un dossier abîmé n'est cru que si le registre le confirme. Un recalcul dû n'est plus oublié, et l'abandon ne peut plus attribuer ce dossier à un dépôt que l'état du projet contredit. [Détail](docs/validation/G11_6_RESULTATS.md#21-quatorzième-candidat-ca-611-21).
- Quinzième candidat, 1er janvier 2027 (CA-611-22 et CA-611-23) : une entrée mal formée du registre ne prouve plus rien, et un état de projet mal formé fait refuser l'abandon avec sa raison. La copie locale d'un commit dit aussi à quel dépôt appartient un dossier abîmé. [Détail](docs/validation/G11_6_RESULTATS.md#22-quinzième-candidat-ca-611-22-et-ca-611-23).
- Seizième candidat, 1er janvier 2027 (CA-611-24 à CA-611-26) : le numéro de schéma doit être exact, un commit partagé avec un fork ne désigne plus le propriétaire d'un dossier, et une erreur illisible est signalée et gardée au lieu d'arrêter la consultation. [Détail](docs/validation/G11_6_RESULTATS.md#23-seizième-candidat-ca-611-24-à-ca-611-26).
- Dix-septième candidat, 2 janvier 2027 (CA-611-27 à CA-611-30) : une livraison n'efface plus une erreur indépendante, une analyse incomplète ou une ligne incohérente ne permet plus d'abandonner un dossier, un état distant vide n'arrête plus la consultation, et un contenu mal formé n'est plus affiché. [Détail](docs/validation/G11_6_RESULTATS.md#24-dix-septième-candidat-ca-611-27-à-ca-611-30).
- Dix-huitième candidat, 2 janvier 2027 (CA-611-31 à CA-611-34) : une empreinte vide ou malformée ne permet plus d'abandonner un dossier, une carte documentaire réparée laisse partir son erreur à la reprise, des règles malformées ne sont plus affichées, et une seconde erreur n'efface plus la première. [Détail](docs/validation/G11_6_RESULTATS.md#25-dix-huitième-candidat-ca-611-31-à-ca-611-34).
- Dix-neuvième candidat, 2 janvier 2027 (CA-611-35 à CA-611-39) : une marque, une date ou un numéro de schéma mal écrit ne prouve plus rien, une livraison refusée n'est plus oubliée, et une erreur revenue pendant la reprise n'est plus levée avec l'ancienne. [Détail](docs/validation/G11_6_RESULTATS.md#26-dix-neuvième-candidat-ca-611-35-à-ca-611-39).
- Vingtième candidat, 2 janvier 2027 (CA-611-40) : une livraison remplacée sur le disque avant son analyse n'est plus enregistrée sous l'empreinte de la première. Elle est refusée avec un message, ou analysée sous son propre nom si elle a été validée. [Détail](docs/validation/G11_6_RESULTATS.md#27-vingtième-candidat-ca-611-40).
- Vingt et unième candidat, 2 janvier 2027 (CA-611-41) : après un refus, la reprise n'analyse plus qu'une livraison déjà approuvée. Toute autre livraison posée sur le disque attend une validation humaine. [Détail](docs/validation/G11_6_RESULTATS.md#28-vingt-et-unième-candidat-ca-611-41).

### Contradictions documentaires mieux prouvées — 2 janvier 2027

- Troisième jeu réservé joué par ChatGPT : `FAIL`, cinq critères bloquants sur six. Mesure faite sous Windows ; l'exécution native Linux reste `NOT_RUN`.
- Le moteur n'affirme une contradiction que pour un vrai lien cassé, une ancre perdue ou deux versions incompatibles. Une simple mention d'un fichier supprimé, une copie incomplète ou une version écrite autrement restent à relire, sans être affirmées. Les pages proposées ne changent pas sur les 267 cas publics. [Détail](docs/validation/G11_6_RESULTATS.md#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve).
- Contre-audit de ChatGPT : `NO_GO`, trois défauts (CA-616-01 à CA-616-03), corrigés. Un dossier vide n'est plus dit inexistant, un fichier exclu au nom trop long n'est plus dit absent, et un exemple de code ne cache plus une ancre perdue. Aucun écart sur les 267 cas publics. [Détail](docs/validation/G11_6_RESULTATS.md#30-contre-audit-de-la-correction--ca-616-01-à-ca-616-03).

### Repérage des conséquences, huitième candidat — 30 décembre 2026

- CA-611-12 : une suggestion par sujet ne fait plus refuser un dossier dont une page a déjà 1 000 motifs. Elle n'entre que s'il reste de la place, et une suggestion écartée est annoncée. Limites inchangées. [Détail](docs/validation/G11_6_RESULTATS.md#15-huitième-candidat-ca-611-12).

### Repérage des conséquences, septième candidat — 30 décembre 2026

- CA-611-11 : une suggestion par sujet ne retire plus aucune page établie du résumé envoyé aux agents. La taille du résumé se choisit sans elle ; elle ne prend que la place restante. Budget de 24 000 octets inchangé. [Détail](docs/validation/G11_6_RESULTATS.md#14-septième-candidat-ca-611-11).
- Un dossier de changement déjà plein n'est plus refusé à cause d'une page au sujet proche : elle n'est pas ajoutée, et c'est dit.

### Repérage des conséquences, sixième candidat — 30 décembre 2026

- CA-611-07 : un rapprochement par sujet ne prend que la place laissée par les autres indices, dans la liste à lire comme dans le résumé pour un agent.
- CA-611-08 : un fichier illisible ou trop gros n'est plus comparé comme s'il était vide.
- CA-611-09 : une règle déclarée ou une contradiction suffit ; le dernier recours ne s'y ajoute plus.
- CA-611-10 : grandes pages répétitives comparées bien plus vite, travail borné, limite atteinte toujours écrite. [Mesures](docs/validation/G11_6_RESULTATS.md#13-sixième-candidat-ca-611-07-à-ca-611-10).

### Repérage des conséquences, cinquième candidat — 30 décembre 2026

- Second jeu réservé joué par ChatGPT sur le quatrième candidat : `FAIL`, aucun gain de rappel implicite. [Résultat](docs/validation/G11_6_RESULTATS.md#11-second-jeu-réservé--fail).
- Quand aucun autre indice n'existe, le moteur rapproche un changement et un passage qui parlent du même sujet, en français ou en anglais (`SAME_NOTIONS`). Trois pages au plus, toujours comme simple indice, et jamais un mot lu dans le contenu modifié.
- Dix projets variés, figés avant le réglage, servent à mesurer ce rapprochement. [Mesures et limites](docs/validation/G11_6_RESULTATS.md#12-cinquième-candidat). Troisième jeu réservé : `NOT_RUN`.

### Repérage des conséquences, troisième candidat — 30 décembre 2026

- CA-611-04 : un texte sur plusieurs lignes, un bloc ou un guillemet échappé ne peut plus donner un faux nom de réglage dans un rapport. Dans le doute, le moteur se tait.
- CA-611-05 : une commande retirée n'est plus cachée par la même commande d'un autre dossier. Quand la page ne dit pas où la taper, le rapport demande de vérifier.
- Mesures connues identiques cas par cas. [Résultats](docs/validation/G11_6_RESULTATS.md#9-troisième-candidat-ca-611-04-et-ca-611-05).
- CA-611-06, quatrième candidat : un `#` collé à `$(…)`, à des accents graves ou à une autre partie de mot n'est plus pris pour un commentaire. Un texte privé ne devient plus un nom de réglage. [Détail](docs/validation/G11_6_RESULTATS.md#10-quatrième-candidat-ca-611-06).

### Qualification logicielle G11-5A — 29 décembre 2026

- Les 74 scénarios G11 sont rejoués sur un seul commit : [résultats](docs/validation/G11_5A_RESULTATS.md) et [relevé](docs/validation/G11_5A_RELEVE.md). Jeu réservé `NOT_RUN` ; réception physique `NOT_RUN`.
- Contrôle candidat `scripts/validation/check_native_changes.py` (hors CI) : sept parcours d'un changement, de la livraison à la clôture, dans OpenClaw réel, avec modèles et services simulés.
- G11-5A-03 : la fusion de notre propre PR ne rouvre plus une ligne prouvée quand le document écrit la version suivie, ou quand il a changé pendant le dossier.
- Contre-audit (développeur, non indépendant) : douze scénarios joués sur les données exactes de la matrice, relevé plus strict, un test Draw.io rendu indépendant de l'ordre.
- G11-5A-01 : l'état du projet donne la date de la dernière relecture GitHub ou Notion, au lieu de dire « non contrôlé » après une relecture réussie.

### Corrections du contre-audit indépendant de G11-5A — 29 décembre 2026

- CA-609-04 : un ancien code refusé ou périmé n'annule plus une préparation plus récente du même texte. Chaque aperçu a sa propre identité.
- CA-610-01 : le relevé des 74 scénarios montre les échecs avant tout, distingue absent, ignoré, incomplet et contradictoire, et compte les garanties de nettoyage, de jetons et d'envoi.
- CA-610-02 : chaque preuve porte le commit réellement essayé et l'OpenClaw réellement installé ; une preuve d'un autre code est refusée. Les [preuves utiles](docs/validation/preuves/G11_5A_PREUVES.json) sont conservées.
- CA-610-03 : le parcours OpsDesk contrôle le document et sa ligne avant la préparation, PR ouverte, après fusion et à la clôture, sur deux commits fixes.
- CA-610-04 : après une restauration ou un import, une destination relue retrouve sa date ; les autres restent signalées.
- [Procédure du jeu réservé](docs/validation/G11_5A_JEU_RESERVE.md), prête pour ChatGPT ou Mathias. Scénario 73 : `NOT_RUN`.

### Contre-audit de la PR 609 par le développeur — 29 décembre 2026

- CA-609-01 : un bloc Notion dont l'origine n'est pas prouvée ne partage plus un code.
- CA-609-02 : un texte Notion préparé avant un changement des sources est refusé, seul ou en groupe.
- CA-609-03 : une ligne à examiner reste à part, sans bloquer les autres.

### Un code pour plusieurs destinations G11-4B — 29 décembre 2026

- `/depot ensemble` montre jusqu'à cinq destinations GitHub et Notion d'un dossier, puis donne un seul code. Chaque envoi est contrôlé, fait une fois et prouvé séparément. [Guide](docs/G11_CHANGEMENT.md#plusieurs-destinations-avec-un-seul-code).
- Une reprise ne refait pas ce qui est réussi ; un envoi incertain est relu avant tout. Un document personnel garde son propre code.
- Plusieurs blocs Notion peuvent être préparés à la suite.
- G11-4B-01 : un second code pour la même ligne n'efface plus le suivi d'une PR déjà ouverte.
- [Résultats et limites](docs/validation/G11_4B_RESULTATS.md) : GitHub, Notion et modèles simulés ; réception physique `NOT_RUN`.

### Second contre-audit de la PR 606 — 29 décembre 2026

- CA-606-04 : une source jointe avec `avec` reste suivie après la publication, et dans les dossiers suivants. `/changement detacher` arrête ce suivi, avec une raison.
- Deux documents écrits par la même mission ne se rendent plus périmés l'un l'autre à la publication.

### Contre-audit de la PR 606 — 28 décembre 2026

- CA-606-01 : une PR qui reprend un texte Notion privé est refusée, par toutes les voies d'envoi. `/depot passages` montre les passages ; un accord écrit et limité permet de les rendre publics.
- CA-606-02 : seule la fusion lue sur GitHub vaut publication ; un contenu identique ne suffit plus.
- CA-606-03 : une publication GitHub devient obsolète quand ses sources changent, comme sur Notion.

### Publications suivies G11-4A — 28 décembre 2026

- Un dossier de changement suit chaque destination GitHub ou Notion : état, reçu, preuve, historique. Une PR créée n'est pas une publication vérifiée. [Guide](docs/G11_CHANGEMENT.md#publier-et-vérifier).
- `/depot actualiser` garde un nouveau commit depuis OpenClaw, après un code (CLAUDE-604-25). `/depot verifier` et `/page verifier` relisent sans écrire.
- Après une réponse perdue ou une coupure, l'état est `INCERTAINE` : rien n'est renvoyé avant une relecture.
- `/page suivre`, `/page modifier … pour`, `/page retour` : bloc rattaché à une ligne, ancien texte gardé en privé avant chaque envoi, retour préparé avec un nouveau code.
- `/changement destinations`, `divergence`, `trancher`, `destination` : cinq décisions possibles, aucune fusion automatique.
- `PROPOSE` devient `VERIFIE` quand chaque destination a été relue identique. Le retour de sa propre publication n'ouvre aucun dossier.
- `/depot livrables` accepte une liste de fichiers, nomme ceux qu'il n'envoie pas et envoie les schémas d'une mission par paires.
- Le script `github_pr` refuse les fichiers d'une mission.
- [Résultats et limites](docs/validation/G11_4A_RESULTATS.md) : GitHub, Notion et modèles simulés ; réception physique `NOT_RUN`.

### Missions de mise à jour G11-3 — 28 décembre 2026

- `/changement mission` prépare les nouvelles versions des lignes choisies dans un projet séparé, après un code à usage unique. Les documents actuels ne sont jamais remplacés. [Guide](docs/G11_CHANGEMENT.md#préparer-les-nouvelles-versions).
- Sources contrôlées fichier par fichier au commit du dossier ; une mission sur une ancienne référence refuse de commencer ; un résultat dépassé est gardé mais non publiable.
- L'audit indépendant est lié au projet, au dossier, à la mission, aux fichiers et au commit. `/changement audit` rend possible la clôture d'un changement structurant.
- Le niveau structurant est proposé avec sa raison, jamais imposé (CLAUDE-604-26).
- Import d'une partie déclarée d'un dépôt de plus de 240 fichiers texte : `/depot lire` avec une liste de chemins, ou `clawfedora-sources --path`.
- `/depot livrables` montre les différences avec la bonne base.
- Contre-audit CA-605 : une source jointe qui change rend la proposition obsolète ; un schéma et son SVG sont refaits seulement si les deux sont intacts ; l'origine d'un document est propre à son dépôt ; le remplacement d'un document personnel est signalé jusque dans la PR ; une mission ne passe que par `/depot livrables`.
- [Résultats et limites](docs/validation/G11_3_RESULTATS.md) : réponses de modèles simulées ; réception physique `NOT_RUN`.

### Pillow, prolongation unique — 28 décembre 2026

- Exception CVE-2026-137940 prolongée jusqu'au 19 janvier 2027 au plus, faute de version corrigée publiée. Des tests vérifient que `ImageMath` n'est jamais utilisé. [Justification](docs/audits/2026-12-28/README.md).

### Dossier de changement G11-2 — 27 décembre 2026

- Nouveau dossier JSON local par projet et dépôt, avec conséquences, décisions contextualisées, historique, réserves et clôture calculée. [Guide](docs/G11_CHANGEMENT.md).
- Analyse déterministe après livraison `COMPLETE` ou actualisation GitHub approuvée, rattrapage par `/projet`, `/reprise` et `/changement`, sans modèle ni surveillance permanente.
- Commande native `/changement` (toolkit 0.14.0) : consultation, analyse, décisions humaines, détail, pagination et demande de clôture. Les missions G11-3 et publications G11-4 ne sont pas incluses.
- Export privé vérifié, import limité au même dépôt, sauvegarde/restauration avec recalcul du contexte et destinations distantes explicitement non reconfirmées.
- Correctifs CA-604 : clôture bloquée par une analyse du même dépôt à reprendre, règles locales comparées même à commit identique, preuves d’audit liées et relues, clôture possible distinguée de la clôture effective, réserves conservées dans les vues globales et conséquences préfixées par leur dossier.
- Second audit du 28 décembre 2026 : clôture refusée si la carte ou le commit connu a changé depuis l'analyse ; aucun changement sauté après un échec ; contenu livré conservé lors d'un recalcul ; publication du même contenu acceptée après clôture ; `/changement niveau` ; plusieurs lignes nommées avec une raison ; affichage en phrases.
- CA-604-10 : une réserve n'est levée que par une vérification dans un dossier clos ; elle est rappelée tant qu'elle reste ouverte, même si le document a été déplacé.
- Persistance : le `fsync` du répertoire confine le temporaire normalisé à son parent exact, sans modifier les opérations historiques de promotion et de nettoyage ; les alertes CodeQL introduites par les premières versions sont corrigées sans désactiver le contrôle.
- [Résultats et limites](docs/validation/G11_2_RESULTATS.md) : contre-audit et décision de fusion restent requis ; réception physique `NOT_RUN`.

### Repérage des documents à relire — 27 décembre 2026

`clawfedora_impact` compare maintenant deux états d'un projet. [Résultats, limites et mode d'emploi](docs/validation/G11_1B_RESULTATS.md).

- Il cherche les anciennes valeurs, versions, réseaux, durées, listes et commandes encore écrits, et les liens cassés par le changement.
- Il lit le texte des schémas SVG et Draw.io, reconnaît les déplacements et accepte 5 000 documents au lieu de 350.
- Chaque document non lu est nommé, avec sa raison. L'import GitHub nomme aussi ce qu'il laisse de côté.
- Nouvelle règle `review` dans le contrat documentaire : « si ceci change, relire cela ».
- Deux listes : à relire maintenant, à consulter ensuite. Les anciens appels de l'outil marchent toujours.

### Audit final avant installation — 26 décembre 2026

L'installation complète a été répétée pour la première fois sur un vrai systemd isolé. Elle s'arrêtait à trois endroits ; tous sont corrigés. [Rapport](docs/validation/V1_QUALIFICATION.md).

- Service du Gateway : OpenClaw refuse de l'installer quand son état est hors de `~/.openclaw`, ce qui est notre cas. ClawFedora écrit et retire lui-même cette unité.
- Guide : `/data/IA/Openclaw` restait à root et le précontrôle le refusait.
- Avec `umask 077` dans le terminal, Ollama n'était utilisable que par root.
- Relais du navigateur : l'activation échouait, car le Gateway se redémarrait tout seul entre deux réglages.
- La désinstallation retire aussi la veille de nuit et la porte d'inférence.
- Le service OpenClaw d'une autre installation n'est plus jamais arrêté, désactivé ou modifié : la commande s'arrête avant (contre-audit CA-599-01).
- Guide : sur un compte neuf, l'installation est à relancer après la reconnexion.
- Nouvelle procédure pour tout reconstituer après une panne de disque, et procédures détaillées des essais N01 à N16.

### Fin des propositions automatiques — 26 décembre 2026

- Dependabot n'ouvre plus de PR de mise à jour (`.github/dependabot.yml` retiré, décision de Mathias). Les mises à jour se font à la demande, regroupées dans une PR. L'audit de sécurité hebdomadaire reste.

### OpenClaw 2026.12.21 — 26 décembre 2026

- OpenClaw et le plugin Parallel passent de 2026.12.7 à 2026.12.21, six dépendances Python à leur dernière version, et la CI au Node de Fedora 45 (24.22.3). [Rapport](docs/validation/G05_MISE_A_JOUR_2026_12_21.md).
- `python scripts/validation/update_openclaw.py` met tous les verrous à jour en une commande. Les versions et les empreintes ne sont plus recopiées dans les scripts ; un test l'interdit.
- L'approbation du candidat est liée au verrou relu : elle ne passe plus d'une version à la suivante.
- Porte d'inférence : les outils qu'OpenClaw joint maintenant à une demande de résumé sont retirés avant Ollama. `/compact` marche avec la 2026.12.21.
- Porte d'inférence : le titre automatique qu'OpenClaw demande au modèle est refusé. Il pouvait prendre la place de la première question d'une conversation neuve, qui échouait.
- L'outil `message`, proposé d'office aux rôles par la nouvelle version, est interdit : les outils des sept rôles ne changent pas. Un contrôle signale tout outil ajouté par OpenClaw.
- Porte d'inférence : un résumé fait pendant un tour part lui aussi sans outils (audit).
- `/garder` ne prend plus une ancienne réponse après une question refusée pour son fichier, qu'OpenClaw n'enregistre plus.
- Contrôle du relais : la clé que le navigateur garde est essayée sans son mot de passe, avec l'autre identité, en direct et après retour arrière.
- Candidat reconstruit sur `main` (run 52000068706, brouillon privé `untagged-6e555e54750b7cd35ad9`) ; politique rattachée à ce brouillon, `deployment_approved` passe à `true` par la fusion de Mathias. L'installation refuse toute autre archive.

### Revue des alertes de sécurité — 26 décembre 2026

- Les 45 alertes GitHub sont rattachées à leur source : aucune alerte élevée dans la version à installer. Aucune version changée. [Revue](docs/audits/2026-12-26/README.md).

### G05-R18 — Droits de l'identité quotidienne

- `quotidien` passe de `operator.read`/`operator.write` à `operator.sessions.read`/`operator.sessions.write` : ses conversations, et rien d'autre. Les commandes du toolkit demandent ces droits.
- Le terminal ouvre la conversation `terminal` du rôle au lieu de `main`, que le navigateur utilise.
- Contrôle candidat `scripts/validation/check_native_rights.py` (hors CI, 14 verdicts PASS) : chaque méthode d'OpenClaw appelée avec ces droits. [Rapport](docs/validation/G05_R18_DROITS_QUOTIDIENS.md).

### G05 — Confort de l'interface OpenClaw

- Contrôle candidat `scripts/validation/check_native_comfort.py` (hors CI, 17 verdicts PASS) : français, thèmes, tailles, zoom, clavier seul, panne. [Rapport](docs/validation/G05_CONFORT_INTERFACE.md).
- Guide : une commande tapée seule demande deux fois Entrée dans le navigateur.

### G05-T7 — Consolidation

- Les 27 cas de test de G05 sont reliés à leurs preuves, avec leur niveau et ce qui manque ; `tests/test_consolidation_g05.py` contrôle ces liens. [Rapport](docs/validation/G05_T7_CONSOLIDATION.md).
- Carnet E00 : 16 essais propres à OpenClaw, tous `NOT_RUN`. Les 21 étapes existantes ne changent pas.
- Guides : discuter, conduire un projet et dépanner dans OpenClaw, annoncé « en préparation ». L'Atelier y est « l'interface par défaut ».
- Un test vérifie que les appels directs à Ollama prennent le verrou commun (R17). Aucun code de l'application modifié.

### G05 — Dossier OpenClaw

- [Dossier](docs/validation/G05_DOSSIER_OPENCLAW.md) pour la décision de Mathias : version, Node, `skill-workshop`, ClawHub, et étapes jusqu'à l'installation. Les quatre premières recommandations sont acceptées ; le candidat reste non approuvé.
- Le module amont `skill-workshop` est coupé. La garde du Gateway refuse de démarrer s'il revient, et la CI vérifie la coupure avec les vraies commandes d'OpenClaw.
- Guide d'installation : le brouillon de release cité contient l'ancien verrou ; c'est maintenant écrit.

### G05-T6b — OpenClaw seul au quotidien

- `./menu.sh --action bascule-status|bascule-enable|bascule-disable` : OpenClaw devient la seule interface de tous les jours (navigateur par le relais, et terminal), ou l'Atelier revient. L'Atelier reste le défaut.
- La bascule archive d'abord les discussions et vérifie leur sauvegarde. Rien n'est supprimé, un échec remet l'état précédent.
- Installation, mise à niveau, désinstallation et contrôles de réception respectent l'interface choisie.
- Correction : avec le relais, le terminal OpenClaw était refusé (« unauthorized ») tant que le worker n'avait pas travaillé.
- Contrôle candidat `scripts/validation/check_native_bascule.py` (hors CI, 9 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T6B_BASCULE.md).

### G05-T6a — Relais local du navigateur

- `scripts/linux/28_relay.sh` active, retire ou montre un relais local (Caddy) devant la Control UI : une adresse `quotidien` sans droit d'administration, une adresse `admin`. Désactivé par défaut ; `./menu.sh --action relay-status|relay-enable|relay-disable`.
- Le Gateway reste en boucle locale. Le relais vit seul dans un réseau privé, invisible depuis le réseau local.
- Retour arrière en une commande, sans supprimer de données ; la désinstallation le fait d'abord.
- Contrôle candidat `scripts/validation/check_native_relay.py` (hors CI, 21 verdicts PASS, vrai Caddy, inférence simulée). [Rapport](docs/validation/G05_T6A_RELAIS.md).

### G05-T5d — GitHub et Notion depuis une conversation

- Commandes natives `/depot` et `/page` (toolkit 0.13.0) : lire un dépôt ou une page, préparer une PR brouillon, remplacer un bloc Notion. Contenu montré en entier, puis `/approuver lecture|publication <CODE>`.
- Un processus détaché lit le jeton au moment de l'opération approuvée. Le Gateway et les modèles ne le reçoivent pas. Une seule tentative, avec un reçu dans le projet.
- `scripts/linux/27_remote_tokens.sh` enregistre un jeton sans l'afficher ; `./menu.sh --action remote-tokens` liste ceux qui sont présents. Les jetons sont exclus des sauvegardes.
- L'Atelier et les commandes du terminal gardent leurs variables d'environnement, sans changement.
- Une publication contenant un jeton Notion, `ghs_` ou `ghr_` est désormais refusée, dans l'Atelier aussi.
- Contrôle candidat `scripts/validation/check_native_remote.py` (hors CI, 44 verdicts PASS, services et jetons fictifs). [Rapport](docs/validation/G05_T5D_GITHUB_NOTION.md).

### G05-T5c — Compaction des conversations

- `/compact` fonctionne dans une conversation native (toolkit 0.12.0) : le résumé est admis comme une réponse, sous le même verrou, sans aucun outil. Décision d'activation à la fusion.
- En cas d'échec, d'arrêt (Gateway compris) ou d'atelier occupé : historique intact et verrou rendu. Le projet de la conversation ne change pas.
- Contrôle candidat `scripts/validation/check_native_compaction.py` (hors CI, 32 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T5C_COMPACTION.md).

### G05-T5b — Pièces jointes

- Commande native `/joindre` (toolkit 0.11.0) : les fichiers joints entrent dans le projet rattaché, après contrôle du contenu, tout ou rien, sans modèle.
- Une question peut porter jusqu'à quatre images si le modèle du rôle les lit. Un document, une autre commande avec fichier ou un format inconnu : refusés sans être lus.
- `gateway.uploads.enabled: true` (décision de réouverture à la fusion) ; analyse annexe des médias coupée (`tools.media`).
- Corrigé : un ajout de sources refusé (secret, nom déjà pris) pouvait effacer les textes déjà extraits du projet.
- Corrigé : un ajout de sources interrompu (délai, arrêt, coupure) laissait le projet à moitié modifié. Il est maintenant annulé, `/importer` et sources GitHub/Notion compris.
- Contrôle candidat `scripts/validation/check_native_attachments.py` (hors CI, 38 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T5B_PIECES_JOINTES.md).

### G05-T5a — Recherches, documents et capacités

- Corrigé (R07, R20) : le Gateway pouvait prendre la connexion personnelle de `gh`, chercher et cloner sur GitHub. `gateway.github` désigne maintenant la boucle locale.
- Commandes natives `/sources`, `/chercher`, `/garder`, `/propositions`, `/voir`, `/accepter`, `/refuser`, `/livrables`, `/fichiers` et `/capacites` (toolkit 0.10.0) : traitées sans modèle, scopes de la personne vérifiés deux fois.
- `/approuver proposition <CODE>` : une réponse gardée rejoint les notes du projet après relecture intégrale.
- Contre-audit CA-583 : aucun texte de l'interface ne modifie plus un document montré avant accord, et le code couvre aussi le titre et le modèle ; `/garder` refuse une ancienne réponse après une question restée sans réponse ; taille, empreinte et aperçu d'un livrable viennent d'une seule lecture.
- Risque résiduel R07 : la connexion volontaire « Connect My GitHub » n'est ni fermée ni qualifiée.
- Écritures GitHub et Notion inchangées, dans l'Atelier (lot T5d proposé).
- Contrôle candidat `scripts/validation/check_native_integrations.py` (hors CI, 27 verdicts PASS, inférence et `gh` simulés). [Rapport](docs/validation/G05_T5A_INTEGRATIONS.md).

### G05-T4b — Dialogues, terminal et historique

- Corrigé : la sauvegarde, donc la mise à niveau et la réparation, était refusée dès que le Gateway OpenClaw 2026.12.7 avait tourné (liens symboliques de son dossier temporaire).
- Corrigé : une réponse native arrêtée à la limite de longueur ou par une panne porte maintenant une mention visible, dans la Control UI comme dans le terminal.
- Commande native `/etat` (toolkit 0.9.0) : état de l'atelier en lecture seule, sans modèle.
- `./menu.sh --action terminal` et `scripts/linux/26_terminal.sh` : conversation OpenClaw dans un terminal, approuvé une fois par identifiant exact.
- `./menu.sh --action uncertain-status` et `uncertain-recover` : récupération d'une fin incertaine, sans rien relancer.
- `clawfedora-ops atelier-history export|check` : archive en lecture seule et rejouable des discussions de l'Atelier, contrôlée contre une sauvegarde restaurée. Aucune suppression, aucun import.
- Contre-audit CA-582 : une demande en attente ne quitte l'archive que par son abandon enregistré ; `READY` exige chaque fichier cité, vérifié dans la sauvegarde restaurée ; l'Atelier, l'export et le contrôle s'excluent par un verrou commun.
- Contrôle candidat `scripts/validation/check_native_dialogues.py` (hors CI, 33 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T4B_DIALOGUES.md).

### G05-T4a — Missions depuis une conversation native

- Commandes natives `/creer`, `/importer`, `/analyser`, `/questions`, `/repondre`, `/planifier`, `/valider`, `/approuver`, `/lancer`, `/pause`, `/pratique`, `/auditer`, `/relire`, `/modifier` et `/livrer` : traitées sans modèle, scopes de la personne vérifiés deux fois, sur le seul projet de la conversation.
- Nouveau module `clawfedora.native_missions` : mêmes moteur, audits et codes à usage unique que l'Atelier. Un code de création n'est valable que dans sa conversation.
- Traitements longs dans un processus détaché, un seul à la fois, sans nouveau service. Une interruption est annoncée par `/projet` et rien n'est relancé tout seul.
- Contre-audit CA-581 : le contenu à approuver est montré en entier, code après la dernière page ; un code est lié à l'identité complète du projet et à son état ; un projet recréé n'affiche rien de l'ancien ; seul le traitement qui tient le verrou est annoncé en cours ; le découpage en pages avance toujours, même sur une longue suite de caractères échappés. L'Atelier reçoit les mêmes corrections.
- Contrôle candidat `scripts/validation/check_native_missions.py` (hors CI, 27 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T4A_MISSIONS.md).

### G05-T3 — Projets en lecture, une conversation par projet

- Commandes natives `/projets`, `/projet` et `/reprise` : exécutées par le Gateway sans modèle, scopes de la personne vérifiés deux fois.
- Nouveau module `clawfedora.session_projects` : rattachement privé d'une session (rôle, clé, identifiant fixés par le Gateway) à un projet canonique, à vie. Une copie de conversation n'accepte que le projet exact de sa source exacte (identifiant et date de création, CA-580-01).
- Nouvel outil `clawfedora_project` (toolkit 0.7.0), en lecture seule et sans paramètre de projet, offert seulement dans une session rattachée.
- Fuite fermée : hors d'un tour du worker, un rôle ne lit plus les copies de tâches laissées dans son espace (`before_tool_call`, liste d'autorisation).
- Rattachement en échec fermé (CA-580-02) : un premier projet exige une conversation dont l'historique OpenClaw est démontré vierge. Rattachement perdu, conversation déjà utilisée ou session du worker : refus.
- `/projets <mot>` filtre avant de limiter et annonce toute troncature (CA-580-03).
- Téléversements du Gateway désactivés temporairement (`gateway.uploads.enabled: false`) ; intégration sécurisée prévue au lot T5b, avant T6.
- Contrôle candidat `scripts/validation/check_native_projects.py` (hors CI, 27 verdicts PASS, inférence simulée). [Rapport](docs/validation/G05_T3_PROJECTS_READ.md).
- Constat : la compaction manuelle d'une conversation native est refusée par la porte d'inférence T2b (échec sûr, conservé) ; qualification prévue au lot T5c, avant T6.
- Aucun changement de version, de modèle, de dépendance ou de workflow. Réception Fedora `NOT_RUN`.

### G05-T2b — Surfaces natives, démarrage sans admission, rôle quotidien

- Neutralisations du §5.1 fixées explicitement dans `openclaw_config.py` : `terminal.enabled`, `controlUi.experimental.templates`, `controlUi.experimental.customPlugins`, `controlUi.automaticallyFetchFavicons`, `controlUi.communityInvite`, `cliAgents.enabled`, `nodes.pairing.autoApproveLocal` et `nodes.pairing.sshVerify` à `false`.
- `models.catalogRefresh.enabled: false` : plus d'appel à `catalog.openclaw.ai` au démarrage (CA-573-02).
- Nouvelle porte d'inférence `clawfedora.inference_gate` (R02, CA-573-01), service utilisateur `clawfedora-inference-gate` requis par le Gateway : l'unique fournisseur du Gateway passe par `127.0.0.1:11435`, et une génération n'est relayée vers Ollama que pendant un tour admis par T2a dont le détenteur tient `worker.lock`. Refus explicite en `400`.
- Porte liée au propriétaire du tour (CA-573-04) : une génération n'est relayée que si la socket appelante appartient au processus qui a demandé l'admission (Gateway ou CLI `--local`, vivant, même date de démarrage). Requête étrangère, même modèle et pendant un tour admis, ou registre ancien après un redémarrage du Gateway : refusées.
- Génération amont suivie et drainée (CA-573-05) : registre `upstream` par génération relayée, une seule à la fois ; déconnexion du client surveillée dès l'envoi, avant les en-têtes compris ; arrêt attesté par Ollama (`keep_alive: 0` puis `/api/ps`), sinon état `uncertain` résolu par la récupération T2a. Ce registre bloque générations, worker, maintenance et profil jeux.
- Admission atomique (CA-573-07) : la porte publie son registre `upstream`, puis vérifie la décision une seconde fois (tour, détenteur de `worker.lock`, propriétaire, socket, modèle) avant d'ouvrir la connexion vers Ollama ; sinon, elle retire le registre et refuse. Une maintenance ou un worker qui prend le verrou pendant la transition arrête la génération.
- Récupération sûre (CA-573-08) : bail `flock` sur chaque registre `upstream` (`native_admission.lease_write`, `try_lease`), tenu par la porte tant qu'elle peut envoyer ou attendre la requête (`active`, `draining`), rendu à `uncertain` ou à sa mort. `recover()` refuse un registre sous bail, même avec `/api/ps` vide, et garde le bail jusqu'au retrait ; la réconciliation de la porte prend le même bail.
- Même tour aux deux vérifications (CA-573-09) : la porte épingle le tour en cours à l'acceptation de la connexion et l'exige avant et après la publication du registre. Une requête tardive du tour A est refusée sous l'admission du tour B, même Gateway et même modèle.
- Rien d'abandonné avant le relais (CA-573-10) : `prompt_bound()` ne lève plus sur un substitut Unicode isolé ; toute exception entre la publication du registre `upstream` et le relais retire le registre, rend le bail et refuse la requête sans citer le message d'erreur.
- Inférences annexes du même Gateway pendant un tour admis mesurées (scénario `side_inferences`, verdict dédié) ; rattachement des générations à l'empreinte du message admis mesuré (`bound`) : non réalisable, OpenClaw enveloppe le message.
- Routage exclusif par la porte (CA-573-06) : `gateway_guard.routing_problems` refuse toute configuration divergente en `ExecStartPre --before-start`, en `ExecStartPost` et à chaque tour (helper d'admission).
- Garde `clawfedora.gateway_guard` réécrit (CA-573-02), en `ExecStartPost` avec `$MAINPID` : lecture locale de la configuration et de l'attestation `state/toolkit/hook-<pid>.json` écrite par le toolkit après l'enregistrement du hook. Aucune RPC, aucun réseau.
- Validation `scripts/validation/check_native_surfaces.py` (hors CI) étendue : 7 défaillances du toolkit × 5 surfaces, porte arrêtée, appelants locaux, témoin réseau (`native_probe/net_witness.cjs`, validation seulement). Puis scénarios adversariaux CA-573-04/05/06 (profils `gate-adversarial`, `bypass-direct`, `bypass-extra-provider`). Preuve `docs/validation/evidence-g05-t2b/surfaces-report.json` (31 verdicts PASS). Admission T2a rejouée à travers la porte (`admission-gated-report.json`, 19 verdicts PASS).
- `check_prompt_size.py` (job candidat de la CI) passe par la vraie porte devant son faux Ollama, avec une configuration `0600` comme en production, au lieu d'un fournisseur direct que l'admission refuse désormais.
- Option C (R03, CA-573-03) : étude et prototype `scripts/validation/check_native_identity.py` avec proxy de substitution isolé (`run_identity_netns.sh`, `native_probe/identity_proxy.py`, `identity_client.mjs`). Preuve `identity-report.json` (13 verdicts PASS). Intégration de production non réalisée, décisions au nouveau `docs/REGISTRE_DECISIONS_ARCHITECTURE.md`.
- `ws_client.mjs` peut lister les méthodes annoncées (`listMethods`) ; `ui_session.mjs` accepte des identifiants HTTP et plusieurs secrets à rechercher dans le stockage.
- ADR : R02, R03, R05, R18, R20, R21 mis à jour ; §5.1 complété (terminal, appairage local, porte, catalogue de modèles, `update.run`).
- Aucun changement de version, de modèle, de dépendance ou de workflow. Réception Fedora `NOT_RUN`.

### G-SEC-2 — domutils 3.2.2 retiré du candidat npm

- Deux avis élevés sur `domutils` (GHSA-42h4-gpjh-8xhf, GHSA-67qx-9g9r-35qr), publiés après G-SEC-1, bloquaient de nouveau l'audit strict de `main`.
- La copie vulnérable 3.2.2 venait seulement du `htmlparser2` 10.1.0 imbriqué sous `linkedom`. Override `htmlparser2` 12.0.0 (version déjà utilisée par OpenClaw) dans `config/npm-runtime/package.json` et `config/runtime_versions.yaml` : sept entrées imbriquées quittent les deux verrous, rien n'est ajouté.
- Archive npm inchangée ; nouveaux manifeste et verrou candidats. Audit strict sans exception, 0 avis critique ou élevé.
- Extraction d'article d'OpenClaw (`linkedom` + Readability) vérifiée hors réseau sur le candidat : résultat identique à l'ancien.
- Preuve G05-T1 requalifiée sur le nouveau candidat. `deployment_approved` reste `false`.
- [Revue](docs/audits/2026-12-22/NPM_CANDIDATE.md#g-sec-2--domutils-322-le-même-jour).

### G-SEC-1 — Candidat npm reconstruit (parse5, promzard)

- Deux avis élevés publiés le 22 décembre bloquaient l'audit strict du verrou candidat sans qu'il ait changé : `parse5` 8.0.1 (dépendance exacte d'OpenClaw) et `promzard` 4.0.0 (embarqué dans npm, sans correctif).
- Override `parse5` 8.1.1 dans `config/npm-runtime/package.json` et `config/runtime_versions.yaml`, appliqué aux deux verrous.
- npm 12.2.3 dérivé sans `init-package-json` ni `promzard` (`stage_npm_tar8_source.py`). `npm init` sans initialiseur y refuse explicitement ; le reste est inchangé. De nouveaux gardes refusent leur réapparition dans le verrou régénéré et dans l'archive.
- Nouvelles empreintes (verrou régénéré, archive, archive portable, manifeste et verrou candidats). Audit strict sans exception, 0 avis critique ou élevé, 5 modérés.
- `deployment_approved` repasse à `false` jusqu'au rattachement de la release reconstruite sur main et à la décision de Mathias, selon le précédent #441.
- Tests de non-régression : migration de `npm init`, retrait du manifeste, verrou et inventaire.
- CI : les sondes natives s'exécutent sur le candidat du commit reconstruit dans le même runner, sans artefact candidat de PR ni téléchargement d'un ancien candidat main. Le contrôle obligatoire `native-openclaw` échoue fermé si le résultat ou le SHA attesté manque. Les seuils et les noms des contrôles restent inchangés.
- [Revue](docs/audits/2026-12-22/NPM_CANDIDATE.md). Aucun changement de version d'OpenClaw ou de modèle.

### G05-T2a — Admission commune des tours OpenClaw

- Nouveau module `clawfedora.native_admission` :
  - tickets privés à usage unique, liés au détenteur de `worker.lock`, lu dans `/proc/locks` ;
  - helper appelé par le Gateway, qui rend `internal`, `native` ou `refused` ;
  - contrôle du roster partagé avec le runner (`verify_roster`).
- Toolkit 0.6.0, chargé au démarrage : hooks `before_agent_run` (échec fermé, délai interne de 10 s) et `agent_end`. Les outils sont inchangés.
- `allowConversationAccess` accordée au seul `clawfedora-toolkit`, sur décision de Mathias (R04).
- `openclaw_runner` et la source SSE de l'Atelier émettent un ticket sous le verrou qu'ils détiennent ; sans ce verrou, aucun tour ne démarre.
- Contrôles réels du job `native-openclaw` adaptés :
  - `check_prompt_size.py` exerce le vrai hook (refus sous verrou, admission par ticket) ;
  - `check_termination_contract.py` tient le verrou comme un appelant de production.
- Nouvelle validation `scripts/validation/check_native_admission.py` (hors CI), [rapport](docs/validation/G05_T2A_NATIVE_ADMISSION.md) et preuve `docs/validation/evidence-g05-t2a/admission-report.json`.
- Corrections du contre-audit CA-572 :
  - CA-572-01 : registre des tours en cours, retiré seulement par `agent_end` du même tour. Le worker et la source SSE attendent cette fin attestée. Sans elle, la génération est incertaine et `worker_lock`, les tickets, les tours natifs, `maintenance_lock` et `claw_lock_worker` (maintenance, profil jeux) refusent jusqu'à `python -m clawfedora.native_admission recover`. Cette récupération est refusée tant que le Gateway propriétaire vit et ne rejoue rien. Plus de libération sur `gateway_stop` ;
  - CA-572-02 : correspondance exacte du ticket (agent, clé de session, identifiant de session pour la CLI, empreinte) ; tests adversariaux et mesure sur le candidat ;
  - CA-572-03 : une relance n'est plus admise sur le seul `runId` (même contexte complet, helper vivant, verrou toujours détenu) ; tests de relance modifiant fournisseur, modèle, agent, session et message.
- Corrections du second contre-audit CA-572 :
  - CA-572-04 : `agent_end` n'atteste un tour que si l'événement et son contexte reprennent exactement le tour admis (`runId`, agent, session, fournisseur, modèle, origine). Le helper revérifie la fin contre le registre ; sinon le registre reste. Tests adversariaux Python et Node, mesure des 14 fins sur le candidat ;
  - CA-572-05 : tickets liés à leur surface (`cli` ou `http`), déduite des champs que le Gateway place dans le contexte du hook ; `chat.send`, `sessions.send` et tout autre tour ne consomment jamais un ticket. Le tableau de bord n'expose plus l'identifiant de session du worker. Mesure sur le candidat d'un `chat.send` avec la clé et le message exacts d'un ticket HTTP ;
  - CA-572-06 : la récupération exige qu'Ollama n'ait plus de modèle chargé (`/api/ps`, lecture seule) ou soit arrêté, et archive cette attestation. Procédure opérateur sans nouveau service (rapport T2a §7.1).
- ADR mise à jour : R01 fermé sur le candidat, R04 décidé, R15 levé, R16 traité (fins incertaines bloquantes) ; T2 découpé en T2a et T2b.
- Aucun changement de version, de modèle, de dépendance ou de workflow. Inférence simulée ; réception Fedora `NOT_RUN`.

### G05-T1 — Prototype isolé des surfaces natives d'OpenClaw

- Sonde `scripts/validation/probe_native_surfaces.py` et ses ressources `scripts/validation/native_probe/` :
  - plugin d'observation limité au profil jetable ;
  - client WebSocket ;
  - pilote de navigateur.

  La sonde démarre OpenClaw 2026.12.7 dans un profil jetable, avec un faux Ollama et des données synthétiques, et écrit un rapport JSON anonymisé.
- Rapport [`docs/validation/G05_T1_NATIVE_SURFACES.md`](docs/validation/G05_T1_NATIVE_SURFACES.md) et preuve brute `docs/validation/evidence-g05-t1/probe-report.json`. Principaux constats :
  - R01 confirmé par mesure sur 8 chemins, dont la Control UI, `sessions.send` et `--local` Gateway arrêté ;
  - `before_agent_run` émis sur tous les chemins qui infèrent, en échec fermé sur refus, erreur et expiration ;
  - prémisse de R15 démontrée ; R16 et R03 confirmés ;
  - scopes déclarés appliqués ; appairage, Stop, historique et pièces jointes observés dans le navigateur ;
  - projets non Git refusés ;
  - anomalies AN-09 (liste des projets) et AN-10 (avertissement de sécurité Node).
- Verdicts `CANDIDATE_SUPPORTED`, `BLOCKED` ou `NOT_RUN` par capacité.
- Corrections du contre-audit CA-571 :
  - rejeu complet sur la distribution npm/tar8 candidate approuvée, avec les étapes du job `native-openclaw` et les empreintes documentées ;
  - isolation stricte : loopback seul, non root, environnement reconstruit, valeurs sentinelles, nettoyage vérifié des processus et des sockets, y compris sur erreur ou expiration ;
  - preuves mesurées : état du verrou à chaque requête, corrélation par nonce et `runId`, distinction entre blocage, échec d'exécution et échec du dispositif ;
  - anonymisation déterministe ;
  - tests comportementaux.
- Corrections finales CA-571-05 à 07 :
  - un blocage n'est attesté que par un `agent_end` corrélé qui signale un échec ;
  - chaque tour est attribué au nonce le plus récemment émis, pour que l'historique ne le contamine pas ;
  - le bouton Stop et la pièce jointe ont chacun leur tour et leur preuve ;
  - les statuts RPC de `projects.list` sont conservés (AN-09 : liste vide, et non interrogation échouée) ;
  - le rapport précise que `allowConversationAccess` n'est accordée qu'au plugin expérimental ; en production, elle reste soumise à décision (R04) ;
  - le test des sentinelles restaure exactement l'environnement de pytest.
- Aucun changement de runtime, version, modèle, permission, dépendance ou workflow. Inférence simulée ; réception Fedora `NOT_RUN`.

### G05-T0 — Étude de transition vers OpenClaw natif (documentaire)

- Nouveau document [`docs/ARCHITECTURE_TRANSITION_OPENCLAW.md`](docs/ARCHITECTURE_TRANSITION_OPENCLAW.md). Il contient :
  - l'ADR-G05-001 : OpenClaw natif exclusif en cible, avec le worker, les sept agents, Ollama et les trois modèles conservés ;
  - la cartographie code → contrôle → test → capacité amont ;
  - les anomalies relevées dans les documents de mandat ;
  - les risques P0–P3 ;
  - le plan G05-T1..T7 avec les identifiants U01–U12 et T-01..T-27 conservés.
- `STATUS.md` rapproche les fusions #567 et #569 sans effacer l'historique et distingue la décision de sa réalisation. Les index, le programme E00–E13 et la page de l'Atelier pointent vers l'ADR.
- Corrections du contre-audit CA-570 :
  - admission des tours déjà admis par le worker et des tours natifs (double acquisition de `worker.lock`, fins incertaines, expiration des hooks, chemins d'inférence directe vers Ollama) ;
  - cartographie des RPC natives et de leurs scopes (`sessions.create`, `sessions.send`, `agent`, `sessions.patch`, `projects.add`, `projectGitUrl`, Talk, `/tools/invoke`, clones GitHub publics, portée de `operator.write`) ;
  - séparation entre outils de modèle et commandes humaines ;
  - articulation C11/C12 = E00 ;
  - interdiction de suppression limitée à G05-T0 ;
  - annexes U01–U12, T-01..T-27 et sources amont exactes.
- Aucun changement de runtime, modèle, permission, dépendance, workflow ou composant. La réception Fedora reste `NOT_RUN`.

### G04-1 — Reçus de citation Web hors ligne

- `project research` accepte facultativement un couple `passage`/`passage_sha256`, borné à 4 000 caractères par passage et quatre sources, avec refus des reçus incomplets ou divergents.
- Les statuts `NOT_VERIFIED`, `HASH_MATCHED_NOT_FETCH_VERIFIED` et `INVALID` distinguent les sources legacy, la seule cohérence du hash et les reçus altérés ; le statut est recalculé à la lecture.
- La déduplication conserve les passages distincts d'une même URL. Le texte intégral reste dans la note privée, tandis que les métadonnées de recherche l'excluent et ignorent les champs inconnus.
- Aucun fetch Web n'est exécuté : `web_fetch_verification` reste `NOT_RUN`. La recherche approfondie E02, ses modes, ses consultations réelles et sa qualification Fedora/B580 restent ouverts.
- Correctifs de contre-audit CF-561-01 et CF-561-02 : un passage non encodable en UTF-8 est refusé à l'écriture et marqué `INVALID` à la lecture sans interrompre l'index ; les valeurs non-liste falsy sont refusées au lieu d'être converties en absence de sources.

### G04-2 — Plan de recherche et couverture de reçus hors ligne

- `project research` accepte facultativement un `research_plan` déclaré : question, une à quatre sous-questions et budget de un à quatre reçus conservés. Chaque source liée porte un `subquestion_id` validé ; les plans automatiques par modèle ne sont pas livrés.
- La couverture distingue `RECEIPTS_COVERED`, `INCOMPLETE`, `BUDGET_EXHAUSTED` et `INVALID`, avec identifiants couverts, manquants et non vérifiés. Elle est recalculée à la lecture et ne croit jamais le statut stocké.
- La déduplication préserve les liens distincts d'une même citation vers plusieurs sous-questions. Les dépassements de budget sont refusés à l'écriture et invalident la couverture à la lecture.
- Le plan complet et les passages restent hors de l'index. Le budget compte les reçus conservés, pas des appels ou coûts réseau ; aucune recherche successive, lecture Web, contradiction résolue ou qualification E02 n'est revendiquée.

### G04-3 — Indépendance déclarée des sources hors ligne

- Les plans acceptent facultativement `required_independent_sources` ; chaque source doit alors déclarer `source_kind` et `independence_id`, sans que ces champs soient acceptés sans seuil.
- `research_independence` distingue `DECLARED_SATISFIED`, `DECLARED_INSUFFICIENT` et `INVALID`, séparément de la couverture de reçus, et recalcule les groupes primaires à hash cohérent à la lecture.
- Un même groupe sur plusieurs URL ne compte qu'une fois. Une URL comparée sans fragment ne peut pas changer de groupe ou de type dans le plan ; les déclarations divergentes sont refusées et invalidées à la lecture.
- Les types et groupes restent des déclarations non authentifiées : aucune indépendance éditoriale, pertinence ou contradiction n'est déduite des passages, et aucun fetch Web ou qualification E02 n'est revendiqué.
- Correctif CF-563-01 : `build_independence` refuse également les dépassements de `max_receipts` ; après altération, la couverture et l'indépendance deviennent toutes deux `INVALID` au lieu d'afficher des statuts contradictoires.

### G04-4 — Contradictions déclarées entre reçus hors ligne

- Les plans acceptent facultativement `contradiction_review: true`, avec un seuil `required_independent_sources` obligatoire ; chaque source déclare alors `claim_id` et `claim_stance` (`supports` ou `contradicts`), champs refusés sans cette revue.
- `research_contradictions` recense les claims `DECLARED_CONTESTED`, `DECLARED_ONE_SIDED` ou `DECLARED_UNVERIFIED` et produit un statut global `DECLARED_CONTRADICTION_PRESENT`, `DECLARED_CONTRADICTION_NOT_ESTABLISHED` ou `INVALID`, recalculé à la lecture sans croire le rapport stocké.
- Seuls les reçus primaires à hash cohérent comptent, une fois par groupe déclaré et par position. Les positions divergentes d'une même URL sans fragment ou d'un même groupe sont refusées ; un dépassement de budget invalide la couverture, l'indépendance et les contradictions.
- Les passages et identifiants invalides sont exclus des métadonnées de recherche. `semantic_detection`, `resolution` et `web_fetch_verification` restent `NOT_RUN` : aucune comparaison sémantique, détection automatique, résolution ou consultation Web n'est revendiquée.
- Correctif CF-564-01 : un `claim_id` ne peut plus être associé à plusieurs `subquestion_id` dans une note ; cette réutilisation est refusée à l'écriture et invalide `research_contradictions` à la lecture au lieu de disperser les positions dans des claims unilatéraux.

### G04-5 — Journal déclaratif et budget d'appels hors ligne

- Les plans acceptent facultativement `max_calls`, de un à huit. Le journal `research_calls` est alors requis, même vide ; chaque entrée déclare un `call_id` unique, `kind` (`query` ou `fetch`), `subquestion_id` et `outcome` (`DECLARED_SUCCEEDED` ou `DECLARED_FAILED`). Les champs inconnus, les doublons et la valeur `null` sont refusés.
- `research_call_budget` recompte les appels, requêtes, consultations et résultats à la lecture. Son statut distingue `CALLS_REMAINING`, `BUDGET_EXHAUSTED`, `RECEIPTS_COVERED` et `INVALID`, avec `budget_exhausted` pour rendre visible un budget atteint en même temps que la couverture.
- Les budgets de reçus et d'appels restent distincts. Un dépassement de `max_calls` invalide seulement le rapport d'appels ; une couverture invalide invalide aussi le motif d'arrêt dérivé. Les rapports stockés falsifiés sont ignorés.
- Le journal brut et les `call_id` restent hors de l'index. Ces entrées sont des déclarations non authentifiées : aucun appel réseau, retry, temps, coût ou recherche successive automatique n'est exécuté ou mesuré, et `web_fetch_verification` reste `NOT_RUN`.

### G04-6 — Banc de recherche synthétique hors ligne

- `research_synthetic` rejoue des scénarios JSON validés en mémoire, avec des origines HTTPS limitées au domaine réservé `.test`, sans port explicite ni userinfo. Aucun socket, DNS, fetch Web ou service local n'est ouvert.
- Le replayer borne les appels et les reçus avant chaque étape, déduplique les reçus, journalise les échecs et refuse toute redirection sans suivre `location`. Les contenus sont traités uniquement comme données non fiables.
- L'arrêt précoce exige la couverture et, selon le plan, l'indépendance satisfaite, hors revue de contradictions. Celle-ci rejoue les étapes jusqu'aux budgets ou à une redirection afin de conserver les contradictions précoces et tardives. Les motifs distinguent couverture, budget d'appels, budget de reçus, étapes épuisées et redirection refusée.
- `scripts/validation/demo_synthetic_research.py` et `docs/exemples/e02-synthetic-scenarios.json` fournissent huit scénarios ; la sortie ne contient que des résumés assainis et le verdict `SYNTHETIC_E02_REPLAY_NOT_QUALIFIED`. Les 50 tests dédiés couvrent les scénarios E02, les destinations interdites, les falsifications et l'intégration à `store_note`.
- Correctifs CF-566-01 et CF-566-02 : la revue de contradictions ne s'arrête plus après deux groupes et peut donc lire une contradiction tardive ; les userinfo ou ports vides, labels DNS malformés et noms d'hôte trop longs sont refusés.

### G04-7 — Rejeu CLI persistant et indexation vérifiée

- `clawfedora project research-replay` rejoue un scénario seul ou une entrée unique du corpus avec `--scenario-id`, sans croire les résultats `expected`. Sans `--apply`, le dry-run retourne avant le contrôle de stockage et le verrou worker : aucune écriture n'est effectuée.
- Avec `--apply`, la commande distingue `note_stored` et `note_indexed`. Le succès `STORED_AND_INDEXED` exige l'identité dérivée du payload sérialisé avant écriture puis liée à la vérification intégrale du fichier et de l'index, dans une vérification SQLite en lecture seule et sous le verrou worker jusqu'à l'annonce.
- Les erreurs de rejeu, de persistance et d'indexation, y compris `sqlite3.Error`, sont assainies. Les dates `accessed_at` originales et leurs fuseaux sont conservés dans la note et les métadonnées, sans transformer le rejeu en consultation Web ou qualification E02.
- Vingt-trois tests CLI dédiés couvrent l'absence d'écriture et de verrou en dry-run, la persistance, les digests et chunks falsifiés, une note ignorée, modifiée ou substituée avant ou après l'écriture, les erreurs SQLite, l'annonce sous verrou et sa libération, les sélections de corpus, les valeurs `expected` falsifiées et la conservation des dates.
- Correctifs CF-567-01 à CF-567-03 : les erreurs SQLite ne s'échappent plus, la recherche refuse les chunks de notes qui divergent de leur attente recalculée et un second worker ne peut plus modifier l'index entre la vérification et l'annonce du succès.
- Correctifs CA-567-01 à CA-567-05 : toute substitution de la note est refusée, la recherche et `note_indexed` comparent tous les chunks sur un snapshot SQLite cohérent, la reconstruction répare les chunks absents, supplémentaires, dupliqués ou altérés sans perdre le chemin rapide valide, les métadonnées malformées sont ignorées et les fichiers non réguliers sont refusés sans blocage. Quatorze régressions avant/après couvrent ces défauts.
- Correctifs résiduels CA-567-01a et CA-567-01b : l'identité attendue est dérivée des octets JSON préparés avant `write_json`, jamais d'une relecture après écriture, et `note_indexed` exige cette identité pour le fichier, le document et tous les chunks sur le même instantané. Deux reproductions couvrent la substitution immédiatement après écriture et la restauration après indexation de la note substituée.

### Consolidation G04 — lot 1

- **A02** : la relecture des notes réapplique `_validated_source` à chaque reçu persistant, avec les mêmes URL, dates, limites de passage, champs facultatifs et déclarations qu'à l'enregistrement. Les rapports sont recalculés sur les reçus validés ; une anomalie produit une marque `INVALID` minimale sans recopier de contenu imbriqué. Une correspondance de hash reste `HASH_MATCHED_NOT_FETCH_VERIFIED`, jamais une preuve Web.
- **A03** : `canonical_source_url` est partagé par l'indépendance et les contradictions. Schéma et hôte sont comparés sans casse, les fragments sont retirés et les ports HTTP(S) par défaut neutralisés, tandis que chemins, paramètres et ports non par défaut restent distincts. Les URL originales affichées ne sont pas réécrites et l'indépendance reste déclarative.
- **A04** : la déduplication conserve le `accessed_at` le plus ancien des reçus identiques, indépendamment de leur ordre et du chemin direct ou synthétique. Les compteurs d'appels et budgets sont inchangés ; les reçus réellement récents restent non périmés.
- **A06** : une note avec `expires_at` invalide est exclue avec `skipped.reason="expires_at invalide"` et ne peut plus interrompre les autres recherches, y compris depuis un ancien index. Les notes valides restent exploitables.
- **CA-568-01** : le plan persistant est validé structurellement avant toute validation de reçu, puis seul le plan normalisé est transmis aux validateurs. Un plan invalide produit des marques et rapports `INVALID` assainis sans interrompre la réindexation des autres notes.
- **CA-568-02** : le chemin HTTP(S) vide est canonisé en `/`, à l'enregistrement comme à la relecture. Les distinctions entre `/a` et `/a/`, la casse des chemins, les paramètres et les ports non standards sont préservées.
- **CA-568-03** : la relecture réapplique `notes.max_sources` et l'obligation de sources pour une note de recherche. Une collection invalide est réduite à une marque `INVALID` ; les décisions sans source et les anciennes recherches légitimes `NOT_VERIFIED` sont préservées.
- Vingt-cinq régressions adverses et témoins couvrent ce lot et ses correctifs ; les 274 tests knowledge/synthèse/contrats/CLI passent sous Python 3.12, et les 203 tests knowledge/synthèse sous Python 3.13 avec deux FIFO exclus localement. La suite Python 3.12 complète compte 3 862 réussites et 21 ignorés, avec 84 % de couverture.

### G03-3 — Rédaction progressive par les agents

- Le plan `document_draft` crée une tâche par chapitre, avec un ordre imposé, une source Markdown contrôlée et la reprise entre deux tâches.
- La commande `clawfedora project edition` assemble les contributions en mémoire. La publication exige la clôture humaine du projet, les deux audits à jour et l’identifiant de l’édition relue.
- Après le rendu, la publication revérifie le statut `COMPLETE`, les contributions, les audits, le plan et le paquet. Une modification concurrente est refusée sans créer de livraison.

### G03-4 — Continuité éditoriale des chapitres

- Le brief de rédaction progressive accepte facultativement les registres R09 `continuity.facts` et `continuity.terms`, ainsi que les déclarations `depends_on`, `facts` et `terms` de chaque section. Les anciens briefs et les dépendances séquentielles du worker sont inchangés. Chaque tâche reçoit seulement les registres globaux, sa déclaration et l’ordre des sections, sans recopier les autres chapitres dans son prompt.
- Les déclarations incohérentes sont refusées au plan puis revérifiées à la collecte. À l’assemblage, la revue R09 compare les chapitres aux empreintes SHA-256 des reçus `self-history` et signale toute modification.
- Le rapport ne divulgue pas les valeurs des registres et conserve `DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT` avec revue humaine requise : aucune correction automatique, certification sémantique ou nouveau droit de publication.
- Correctif de contre-audit : les fiches de chapitre sont comparées au brief canonique avant inférence et dans le collecteur. Le JSON sérialisé des tâches R09 est refusé au-delà de 12 000 octets UTF-8, y compris avec des caractères Unicode.

### G03-5 — Démonstrations comparatives synthétiques

- La source fictive `docs/editorial-demo/r14-synthetic.json` et le script `scripts/validation/demo_editorial_comparison.py` exercent le comparateur R14 sur les six briefs et les trois sections du dossier long, soit huit paires baseline/candidate.
- Les rapports sont générés dans un dossier privé hors Git avec des permissions restrictives. Ils conservent `NOT_QUALIFIED`, `DECLARED_REVIEW_INCOMPLETE`, un score nul et les revues humaine/native `NOT_RUN` : aucune production de modèle, qualification réelle ou publication n'est revendiquée.
- Correctifs de contre-audit CF-559-01 et CF-559-02 : les chemins de sortie liés sont refusés avant toute écriture et toutes les sections sont validées avant la création du dossier, ce qui évite les artefacts partiels sur source invalide.
- Correctifs CF-560-01 et CF-560-02 : la génération utilise un staging privé, une copie par descripteurs et un renommage sans écrasement ; les conditions et les briefs sont validés avant publication, avec des régressions de course et d'erreur tardive.

### Consolidation G03 — lot 2

- **A01** : la liaison d'une tâche documentaire est déterminée par le plan canonique et son identifiant approuvé, et non par la seule présence du champ `chapter`. Elle est vérifiée avant inférence, collecte et écriture ; suppression du champ ou objectif divergent sont refusés, tandis que les tâches ordinaires sans chapitre et la limite de 12 000 octets UTF-8 sont préservées.
- **A05** : après le rendu et avant `assembly.publish`, l’intégrité des inventaires `intake` et `sources` est revérifiée en plus du statut, des contributions, des audits, du plan et du paquet. Une modification pendant le rendu refuse la publication sans rapport favorable.
- **A07** : le défaut est confirmé sous Linux : un fichier stagé modifié après construction du manifeste pouvait être publié avec des octets différents de ses hashes. Une seconde comparaison intégrale après `_before_publish` et avant le renommage refuse désormais cette altération ; le rejeu valide confirme que chaque fichier publié correspond au manifeste. Ce contrôle ne qualifie pas la comparaison éditoriale R14, qui reste `NOT_RUN`.
- **CA-569-01** : la fiche documentaire doit correspondre à l'identifiant de tâche sélectionné dans l'assignation approuvée, et pas seulement à son propre champ `id`. La substitution d'une fiche entre deux chapitres est refusée avant inférence et collecte, sans appeler le runner ni modifier le livrable précédent.
- **CA-569-02** : le générateur de démonstration R14 vérifie par descripteurs l'inventaire exact, les hashes et les octets de `report.json` avant puis après le renommage atomique. Toute altération entre le rapport en mémoire, le staging et la destination refuse la publication ; cela ne constitue pas une qualification éditoriale R14, qui reste `NOT_RUN`.
- Les cinq régressions CA-569 et les 241 tests ciblés passent ; la suite Python 3.12 complète compte 3 874 réussites et 21 ignorés, avec 84 % de couverture.
- Les reproducteurs initiaux comptent cinq échecs et quatre témoins passés ; les témoins ordinaires et UTF-8 passent également. Les 377 tests G03/R14 pertinents passent avec trois ignorés locaux ; la suite Python 3.12 complète compte 3 869 réussites et 21 ignorés, avec 84 % de couverture.

### G03-2 — Assemblage, reprise et publication documentaire

- Contre-audit #553 (B1, M1, M2) — isolation et verrouillage de l’état, nettoyage limité aux fichiers reconnus, contrôle de la provenance et de l’inventaire obligatoire avant reconstruction.
- Nouveau parcours `clawfedora-doc-bundle --plan plan.json` : sections ordonnées à identifiants stables (distincts des noms de fichier), une seule édition assemblée puis rendue une fois en PDF, DOCX et ODT. L'édition a un titre, un sommaire, une pagination continue, des signets hiérarchiques et des liens entre chapitres. Un titre présent dans plusieurs sections est qualifié (`#reseau.vérification`) ; un lien ambigu ou inconnu est refusé, jamais redirigé.
- Section lue une seule fois, de façon bornée ; empreintes de l'original et de la source normalisée (CRLF, BOM). Une section qui déborde sur la suivante (bloc de code ouvert, liste prolongée) est refusée avec son nom et la correction.
- Reprise : état privé `.clawfedora-state/` (0700) enregistré après chaque section ; sections réutilisées, recalculées ou refusées affichées ; état tronqué, étranger ou moteur modifié → recalcul complet. La prévisualisation n'écrit rien dans la livraison ; `--apply` exige `--approve <edition_id>` et refuse une édition modifiée depuis la relecture.
- Publication en un seul renommage sans écrasement d'un répertoire `<nom>/` préparé en privé, vérifié puis publié. Ctrl-C (130), SIGTERM (143), erreur d'écriture ou collision tardive : rien n'est publié. Un arrêt brutal peut laisser une préparation privée, retirée par `--clean` si elle est complète et vérifiable.
- `--verify` (manifestes 2.0.0 et 1.0.0) signale fichier manquant, modifié ou inattendu et version incompatible ; `--rebuild` compare une reconstruction en mémoire, sans jamais régénérer la livraison. `--formats docx,odt` permet une édition sans PDF.
- Limites propres à `--plan`, mesurées : 192 000 octets, 2 400 blocs, 200 pages PDF. Limites des agents, révisions, ingestion et du mode plat inchangées (12 000 / 60 000 octets, 500 blocs, 80 pages).
- Mode plat `--part` : sorties identiques à l'octet, empreinte du manifeste calculée sur les octets assemblés (constat F15), retrait des seuls fichiers publiés par la commande après une erreur, un Ctrl-C ou un SIGTERM (F16). Ses limites (publication fichier par fichier) et la migration sont documentées dans `docs/ASSEMBLAGE_DOCUMENTS.md`.

### G03-1b — Navigation professionnelle et fidélité éditoriale (PDF, DOCX, ODT)

- Identifiants de titres stables et documentés (compatibles GitHub, doublons suffixés) ; liens Markdown `[x](#id)` actifs dans les trois formats ; cible inconnue ou ambiguë refusée avec les identifiants proches. Les liens externes restent du texte.
- Vérification lien par lien dans le fichier produit : une permutation, une mauvaise destination, une destination absente, un lien supprimé, deux liens fusionnés ou un mauvais titre sur la bonne page refusent l'export (constat du contre-audit sur l'appariement PDF).
- PDF : signets H1–H6, sommaire cliquable avec numéros de page réels (passes bornées, refus si instable). DOCX/ODT : champ et index de table des matières natifs, entrées liées sans numéro inventé (mise à jour par F9 ou « Mettre à jour l'index »).
- Gras, italique, gras italique, code en ligne, listes natives imbriquées et numérotées, langage des blocs de code, dans les listes, tableaux et citations.
- Exports Markdown neutres : titre issu du premier H1, pied « titre · page », plus d'identité « Atelier IA local » imposée. Métadonnées titre et langue en PDF, DOCX et ODT ; polices DOCX DejaVu (plus de polices de thème) ; pied de page ODT présent dès la page 1.
- Contre-audit #552 : un `|` dans du code en ligne ne coupe plus une cellule de tableau GitHub ; les espaces multiples du code en ligne sont conservées en PDF ; un lien dans un titre, une cellule d'en-tête ou une cellule d'état est rendu en DOCX et ODT au lieu d'être refusé ; une liste peut commencer à 0 ; les numéros à deux et trois chiffres ne touchent plus le texte en DOCX et ODT.
- Contrat V1.1 facultatif (marques, listes imbriquées, `start`, `toc`) ; V1.0 inchangé ; Notion, PPTX et XLSX refusent explicitement les ajouts V1.1.
- Changements visibles : un retour à la ligne simple de la source devient une espace, le langage d'un bloc de code est affiché ; les exports antérieurs ne sont pas reproduits à l'octet près. Limites inchangées (500 blocs), mesures dans `docs/PRINT_DOCUMENTS.md`.

### G03-1a — Fiabilité et lisibilité du rendu PDF, DOCX et ODT

- Lien vers le premier titre fusionné avec le titre du document : l'ancre est conservée sur le bandeau. Le PDF n'échoue plus et les liens DOCX et ODT ne sont plus morts. Chaque lien interne est vérifié avant et après rendu.
- Limites documentaires déclarées une seule fois (`document_limits.py`), par couche et avec leur unité ; valeurs inchangées, aucune configuration utilisateur.
- Refus typés et lisibles (taille, pagination, lien, typographie, structure, moteur) au lieu de « hors limites ou moteur indisponible » ; l'outil agent ne conseille plus de réduire un document dont la taille n'est pas en cause.
- PDF : polices DejaVu 2.37 embarquées et vérifiées par SHA-256 (environ 3 Mo, gras italique compris), refus d'un caractère non imprimable avec son code Unicode et sa position, blocs de code en police à chasse fixe avec repli marqué en marge, tableaux à cellules longues coupés entre les pages au lieu d'échouer.
- La limite de 80 pages, propre au PDF, est signalée comme telle ; le message indique que DOCX et ODT ne sont pas concernés.
- Contre-audit #551 : un lien PDF replié sur plusieurs lignes n'est plus refusé (une seule annotation par lien, vérification de présence et de destination) ; le texte extrait d'un PDF restitue les caractères au-delà de U+FFFF (table ToUnicode UTF-16BE).

### G02 — Frontières d'environnement et du service local

- Finition G02.5 (contre-audit #549) : le retour arrière Ollama remet à zéro une unité restée « failed », ignore une seconde interruption pendant la restauration et conserve le code 130/143 d'une interruption.

- G02.5 / G10 pré-installation : configuration Ollama avec vérification HTTP bornée et retour arrière du drop-in, de la capacité héritée et de l'état du service ; refus des unités ou chemins incompatibles. Clé opérateur nettoyée lors d'un arrêt SIGTERM, schéma Basic insensible à la casse, requêtes tronquées refusées sans réexécution des actions. Pré-check Podman informatif, instructions stables de livraison et procédure de traitement des avis npm sans dérogation active. Firefox et GPU restent à qualifier sur le poste.

- Atelier natif : tous les POST exigent désormais une clé opérateur distincte, renouvelée au démarrage (fichier privé de session logind, HTTP Basic sur boucle locale). Pour écrire dans l'Atelier, exécuter `./menu.sh --action atelier-key` et cliquer sur « Activer les actions » ; les consultations GET restent possibles, les confirmations humaines restent obligatoires. Ne pas enregistrer cette clé dans le navigateur. Limite : aucune isolation entre processus du même UID.

- Les jetons opérateur GitHub/Notion ne sont plus hérités par OpenClaw ou ses outils. Les clés Parallel héritées ne donnent plus accès à l'offre payante depuis les agents (offre gratuite nominale). Les variables de proxy héritées sont aussi filtrées : une recherche Web derrière un proxy obligatoire peut échouer. L'opérateur conserve son environnement.
- Ollama : migration de la capacité de fichier `cap_perfmon=ep` vers la seule unité systemd gérée ; refus des autres capacités de fichier et des unités incompatibles. Durcissement de l'unité, préservation des chemins de modèles et des périphériques Vulkan. Requalification matérielle Fedora/B580 requise.
- Diagnostics `.env` et veille `--runtime-root` corrigés ; port Gateway et désactivation de l'auto-update explicites dans la configuration gérée.

### Documentation : alignée sur l'architecture livrée

- Archivées sous `docs/archives/2026/` (liens mis à jour) : architecture hybride, stratégie cloud-first, passerelle cloud, recette FinOps, ancienne fiche 12 (cloud) et liste de contrôle WebUI/OpenRouter. Le guide compte onze fiches.
- Pages actives corrigées : plus de DeepSeek, d'accord cloud, d'Open WebUI ni de voix présentés comme disponibles (guide, sommaire, fiches 01 et 02, parcours DevOps, évaluations, recherche locale, qualification, GitHub, Notion, streaming SSE, frontières de confiance, état).
- Le prompt du mentor ne cite plus l'ancien WebUI.

### Simplification : un seul endroit pour le modèle de chaque rôle

- `config/core/agents.yaml` est la seule source du modèle de chaque rôle (`model`). `model_routing.yaml` ne garde que la politique (local uniquement, trois alias Ollama, aucun repli) ; la validation échoue si les modèles des rôles y sont recopiés.
- Le champ `fallback`, toujours égal au modèle principal et jamais transmis à OpenClaw (`fallbacks: []`), est supprimé ; un rôle qui déclare un repli est refusé.
- Nouveau test de parité : le greffon `clawfedora-toolkit` (JavaScript) propose chaque outil exactement aux rôles autorisés par `agent_tools.TOOL_ROLES` (Python). Exigé en CI là où Node est installé.
### Simplification : retrait d'Open WebUI

- L'Atelier natif (`127.0.0.1:18890`) est la seule interface. Supprimés : greffon `plugins/openwebui`, scripts `13_openwebui.sh` et `14_webui_canary.sh`, actions `webui-*` du menu, option `--with-webui`, `webui_setup`, audit de migration, liaison de dossiers WebUI, serveur vocal et ses verrous, `webui_policy.yaml`, stockage Podman dédié.
- `webui_bridge` devient `chat_gateway` (et `webui_stream` devient `chat_gateway_stream`) : passerelle privée démarrée en mémoire par le chat natif, port temporaire, jeton d'un seul tour. Même contrôle d'admission, mêmes validations humaines, même refus des modèles cloud ; plus de route HTTP publique (`/v1/models` et les liens signés répondent 404), texte uniquement.
- Retirés avec l'interface : pièces jointes du chat, commande `!soumettre` (la soumission guidée passe par l'onglet Projets), liens signés de fichiers. La limite d'historique du chat est désormais `chat.max_history_bytes` dans `openclaw_policy.yaml`.
- Marqueurs déplacés sous `state/atelier/` (streaming natif, vision locale). La désinstallation arrête encore les anciennes unités WebUI si elles existent ; les sauvegardes excluent toujours `state/webui`.

### Simplification : suppression du code cloud dormant

- Supprimés : passerelle OpenRouter, budget, filtre de confidentialité, accord cloud par projet, CLI `cloud`, `clawfedora-model-qualify`, `14_cloud.sh` et l'action `local-retire-cloud`, routes `/api/cloud*` du tableau de bord, commande `!budget` du chat, comparaisons cloud/FinOps de `clawfedora-evals`, ancien contrat `cloud_policy.yaml`. Le worker ne connaît plus que la route locale.
- Garde conservée et testée : `fleet_policy.local_only`, routage Ollama seul, `cloudgw` retiré d'une ancienne configuration, service `clawfedora-cloud-gateway` désactivé à chaque configuration, variables OpenRouter jamais transmises aux agents, validation en échec si `cloud_policy.yaml` réapparaît, modèle `openclaw-cloud/*` refusé par le chat.
- La file de projets n'a plus d'état `BLOCKED` lié à un accord cloud.

### Projets : file d'attente persistante (#124)

- `clawfedora project queue` : file FIFO enregistrée de quatre projets au plus, servie par le worker GPU unique, passage par passage et à la demande de l'opérateur. Rotation après chaque passage, refus explicite d'un cinquième projet, réponse `BUSY` si le GPU est occupé.
- Pause, reprise et retrait idempotents ; un passage interrompu par un arrêt est remis en file.

### Recherche Web : indicateur visible (#126)

- Accueil de l'Atelier : case « Recherche Web des agents » (privée, connectée, ou à vérifier si le marqueur est altéré) avec explication au survol ; `clawfedora-ops web-access status` imprime la même ligne. Un marqueur ambigu n'affirme aucun mode et bloque la génération de la configuration OpenClaw.

### Actions Fedora en lecture seule (#235, lot 3, premier volet)

- `clawfedora fedora-read plan|run` : quatre lectures allowlistées (ressources, services de session, état réseau sans adresses, journal d'un service de l'atelier), arguments typés, commande fixe, sans shell ni `sudo`. Le plan affiche la commande et sa portée ; l'exécution exige son empreinte, une seule fois ; reçu avec sortie bornée et expurgée.
- `exec` reste refusé aux sept agents ; aucune action qui modifie le système. Non qualifié sur le vrai Fedora 45.

### Notion : parcours entre pages du wiki

- Option `"sequence": true` de la navigation du studio : chaque nouvelle sous-page reçoit un paragraphe « Parcours » avec ses liens précédent et suivant (l'accueil avant la première), vers les seules pages créées par le plan. Chaque lien est relu après écriture et listé dans le reçu ; la maquette HTML l'affiche. Activée dans la démonstration du parcours.

### OpenClaw et Parallel 2026.12.7

- OpenClaw et le plugin Parallel passent de 2026.12.1 à 2026.12.7 (dernière version stable du registre npm au 10 décembre 2026) ; SHA-512 de l'archive, verrous historique et candidat, Dependabot et contrôles de version mis à jour.
- Override `undici` relevé à 8.14.1, la version fixée par OpenClaw 2026.12.7, pour ne jamais la rabaisser.
- Validé avec le vrai OpenClaw 2026.12.7 : schéma et migration, outils de l'atelier, taille des consignes des sept rôles (32 768 tokens). Audit strict du verrou candidat : aucun avis critique ni élevé.
- `deployment_approved` repasse à `false` : la release candidate doit être reconstruite sur `main` depuis ce verrou, puis réapprouvée par le propriétaire.
- Candidat reconstruit sur `main` (run 48607793451, brouillon privé `untagged-ca978e8de950f5a714c5`) ; politique rattachée à ce brouillon et réapprouvée par le propriétaire le 10 décembre 2026 (`deployment_approved: true`).

### Suite OpsDesk : modèles, veille, bac à sable, skills

- Réflexion par modèle : `thinking_default` dans `config/model_catalog.yaml`, `low` pour Ornith seulement ; l'ingénieur DevOps raisonne, les six autres rôles restent à `off` dans OpenClaw comme dans les tâches de l'atelier. Un niveau sur un modèle sans capacité `thinking` est refusé.
- Le profil GPU lit le contexte attendu dans le contrat au lieu de 32 768 en dur ; la sonde de contexte accepte 65 536. Bascule 64K + cache `q8_0` documentée dans la fiche Réglages, contrôlée avec le vrai OpenClaw 2026.12.7 (`PROMPT_SIZE=PASS context=65536`) ; 32K reste le défaut tant que la mémoire vidéo n'est pas mesurée.
- Veille de nuit `clawfedora-night-watch` : versions figées comparées aux publiées, place disque, preuves de jalons à requalifier ; lecture seule, sans agent ni mise à jour. Minuteur utilisateur à 03:30 (`./menu.sh --action night-watch-install --apply`) ; le planificateur d'OpenClaw reste désactivé.
- Bac à sable Podman : validateurs hors ligne `helm-lint`, `promtool-rules` et `k6-inspect` (aucune charge envoyée) ; l'image des validateurs attend `helm`, `promtool` et `k6`.
- Skill `charge-k6` pour le DevOps : paliers bornés, seuil p95 écrit d'avance, arrêt automatique si le service se dégrade.
- Skills complétés : HTTPS par l'AC interne (`compose-exploitation`), migrations Alembic et retour arrière (`contrat-de-service`), lecture de « must be replaced » et reprise d'une VM par import (`terraform-libvirt`).
- Fiche projet OpsDesk publique (`docs/projets/OPSDESK_FICHE_PROJET.md`) à joindre à la création du projet : architecture V3 figée à trois VM, GitHub public et Notion privé, signature, pas de corrigé, l'agent guide sans faire l'exercice.

### Socle documentaire pour OpsDesk

- Notion : encadrés par ton V26 (`tone` : objectif, en_bref, analogie, attention, irreversible, preuve), qui posent l'icône et la couleur ; verts et rouges acceptés ; « En bref » suivi de une à cinq puces relues après création ; une icône de ton refuse une couleur contraire.
- Nouveau module `clawfedora.public_boundary`, commun aux schémas, au Markdown GitHub et aux PR : adresses privées (dont 192.168.150.x), domaines internes (`.lan`…) et courriels refusés dans les fichiers Markdown et texte d'une proposition, dans le titre et la description d'une PR ; le refus nomme la nature, jamais la valeur. Une adresse privée en fin de phrase est désormais détectée.
- Word, PDF et ODT : auteur des métadonnées = signataire déclaré ou projet (plus « Atelier IA local ») ; page 1 avec le seul bandeau de titre, en-tête courant à partir de la page 2 ; premier titre identique au titre du document non répété ; plus de « Réf. déclarées » sous chaque bloc ; encadrés V26 colorés ; états Avancement et Contrôle colorés dans les tableaux ; signature facultative en fin de texte.
- Contrat documentaire : bloc `callout` et champ `signature` facultatifs, rendus aussi sur GitHub et Notion.
- Feuille de route de projet en version 2 : axes Avancement (Prévu, En cours, Réalisé, Abandonné) et Contrôle (Non vérifié, Vérifié, Échec constaté) ; « Vérifié » exige une preuve de jalon ; `BLOCKED` devient En cours bloqué ; fichiers v1 lus sans migration, réécrits au premier changement. Nouvelle commande `clawfedora project roadmap-control` ; `roadmap-set` prend `--blocked`.
- Deux skills : `k3s-exploitation` (namespaces, quotas, sondes, Helm, ingress HTTPS) pour le DevOps, `supervision-alertes` (Prometheus, Grafana, règles testées, courriel, port-forward) pour le DevOps et la sécurité.

### Audit A13 : installation refusée depuis une session Live

- `00_bootstrap.sh --apply` s'arrête avant toute modification quand la ligne de démarrage contient `rd.live.image` ou `root=live:` ; nouvelle fonction `claw_is_live_session` dans `scripts/linux/lib/runtime.sh`.
- Précontrôle d'installation : ligne bloquante `not-live`, donc `PRECHECK=BLOCKED` dans une session Live.
- Audit du 27 octobre : treize défauts sur treize corrigés.

### README en thème sombre

- Schéma d'architecture du README décliné en thème sombre (`atelier-architecture-dark.svg`, mêmes textes, palette sombre, contrastes d'au moins 6,9:1) ; GitHub l'affiche selon le thème du lecteur, comme la bannière.


### Schémas publiables et signaux de rédaction

- `clawfedora_diagram` : palette V3 corrigée (allure OpsDesk V3, contrastes mesurés) avec les familles `access` et `storage`, police Inter non intégrée, pointes de flèche à la couleur du flux, légende des seules familles de flux utilisées ; traits pleins, l'état global passant par le badge ; `audience` (une vue publique refuse adresses privées, domaines internes et courriels), `subtitle`, `status_badge` et `footnote` éditables, lisibilité rapportée à 950, 760 et 375 px.
- Nouveau `python -m clawfedora.svg_review` pour un SVG existant : lisibilité, informations privées, police intégrée, ressources externes, `<title>`.
- `clawfedora_doc_review` : rubriques V26 du README (Mon rôle, Pourquoi ces choix, Contribuer, Licence et provenance) et de la fiche de cours, et signaux de rédaction localisés.
- Numéros de flux du SVG passés de 10 à 11 px.

### Skills par rôle et référentiel V26

- Vingt-quatre skills versionnés dans `agents/_skills/`, attribués par rôle dans `config/core/agents.yaml` ; la liste de chaque rôle remplace les dix-neuf skills génériques qu'OpenClaw injectait dans tous les prompts.
- Contenu aligné sur la collection « Prompts de projets » V26 : règles de vérité, niveaux de preuve, cadrage, fiche de cours, README, Notion, procédures, schémas, évaluation.
- Modèles partagés copiés dans les skills au déploiement : fiche projet, bilan de lot, rapport d'évaluation, fiche du schéma (nouveaux, `templates/projet/`), STATUS (nouveau), README, décision, procédure et fiche de cours (réalignés).
- Trames `clawfedora_outline` ajoutées : `project_sheet`, `lot_report`, `diagram_sheet`, `course_card`, `evaluation` ; `adr`, `runbook` et `github_readme` suivent la V26.
- Socle éditorial corrigé : statuts V26 (Réalisé, Abandonné, Échec constaté), encadrés Notion à sens fixe, trois niveaux de diffusion des schémas.
- Schémas : un schéma validé montre l'architecture retenue, en traits pleins, l'état global passant par un badge ; palette V3 corrigée (allure OpsDesk V3, contrastes mesurés). Schéma `atelier-architecture` sans pointillé, avec une ligne d'état.

### Cohérence documentaire et refonte du README

- README réécrit pour une lecture en une minute : bannière claire et sombre, rôles et modèles, démarrage, état à deux axes (avancement, contrôle).
- `STATUS.md` limité à l'état courant ; les références datées passent dans `docs/archives/2026/STATUS_HISTORIQUE.md`.
- Schémas `atelier-architecture` et `atelier-roles` redessinés avec le routage réel (Qwen, Ornith, Gemma) ; le schéma de l'ancienne route cloud est archivé.
- Fiche 11 « Comment ça marche » réécrite pour l'Atelier natif et les trois modèles ; `DECISION_MODELE.md` redevient la décision active.
- Mentions périmées corrigées : « deux modèles », « six rôles sur Qwen », Open WebUI comme interface principale du mentor, cible `make native-cloud` absente du Makefile, ligne `CLOUD=` de `quick-check`.
- Nouveau `docs/SOCLE_EDITORIAL.md` : palette, typographie, statuts et règles communes à GitHub, Notion, Word, ODT, PowerPoint et tableurs.

### Sécurité npm et outillage

- cross-spawn 7.1.0 → 7.1.2 dans les verrous npm (GHSA-w3gc-668g-rf8f) ;
  candidat reconstruit sur `main`, politique rattachée au nouveau brouillon
  de release et déploiement réapprouvé par le propriétaire (#431, #432).
- Mises à jour Dependabot #427 à #430 regroupées (#433).
- `make install` applique les contraintes Python du dépôt, comme la CI.
- `STATUS.md` : #422 à #426 fusionnées, état npm actualisé.

### Consolidation fonctionnelle avant réception Fedora

- Audits documentaires Notion et GitHub liés aux preuves et corrections
  approuvées.
- Navigateur isolé : observation, navigation, champs et authentification
  fictive, sans action sur un compte réel.
- Wayland : consentement natif, capture, mouvement et clic de recette ;
  compilation libei contrôlée en CI.
- Vision locale Qwen dans ClawFedora : aperçu, approbation, rapport privé,
  récupération et refus de rejeu.
- Rapports de CI C05, C08 et C10 étendus ; recette matérielle C12 à faire.
  Aucun changement des modèles retenus.

### Provenance des validations DevOps

- Outils exécutables réservés au snapshot de la tâche DevOps active.
- Reçus sandbox liés au snapshot exact ; corrections exclues du snapshot
  et chemins non canoniques refusés.
- Référence documentaire actualisée après #262 ; anciens parcours cloud
  distingués de l'architecture locale.


### Cohérence installation, maintenance et restauration

- État privé 0700 dès le bootstrap et répertoires restaurés privés :
  les discussions et rapports GPU restent lisibles après restauration.
- Verrou de maintenance conservé pendant l'installation, la configuration,
  les changements de profils, le déploiement des agents et les modèles.
- Verrou worker : fichier régulier, privé, non tronqué, refus des liens.


### Durcissement avant réception

- Transport Ollama commun à destination fixe, sans redirection ni proxy,
  méthodes autorisées et réponse bornée.
- Verrou partagé pour les benchmarks même sans enregistrement, le contrôle
  rapide et la santé avec inférence, y compris la maintenance avec FD hérité.
- Lecture non bloquante des rapports GPU et de la configuration SSE,
  refus des fichiers spéciaux, limite de configuration.
- Statut de réception aligné sur les deux modèles et l'Atelier natif.


### Recette globale native

- Plan de réception centralisé, validation des contrats sans Fedora,
  précontrôle installé sans inférence ni appel aux intégrations distantes.
- Contrôles locaux en lecture : stockage, services natifs, matériel,
  versions et identités, cinq pages de l'Atelier. Aucun détail sensible
  dans le rapport. Les essais actifs et preuves humaines restent non exécutés.
- Distinction entre disponibilité technique et réception physique ; la
  commande ne délivre jamais de certification de bout en bout.


### Récupération manuelle des conversations interrompues

- Confirmation humaine explicite et intention exacte sous verrou du fil
  et du worker ; archivage local du tour comme `ABANDONED_UNCERTAIN`.
- Le transcript complet et les fichiers associés restent intacts.
  Aucun replay, annulation d'action, appel au modèle ou effet distant.
- Identifiants de tour uniques, compatibilité des anciens marqueurs,
  refus des confirmations périmées ou concurrentes.


### Téléchargements natifs des discussions

- Les reçus de fichiers et de schémas créés pendant un tour complet sont
  associés à la réponse, en mode JSON ou SSE. Les liens ne dépendent plus
  du port et du jeton temporaires du pont.
- Chaque téléchargement est limité au fil et au rôle enregistrés ; reçu,
  nom, taille et SHA-256 des octets servis sont revérifiés. Les fichiers
  modifiés, absents ou provenant d'un autre fil sont refusés.


### Extension contrôlée du streaming natif

- Canary v2 distinct : texte progressif des sept rôles locaux, dans les
  discussions sans projet ou liées à un projet canonique immuable. Le pont
  WebUI historique conserve son périmètre Mentor.
- Les commandes, approbations et actions de projet restent sur la route
  classique. Un verrou par fil protège les envois JSON et SSE concurrents ;
  l'interruption conserve l'intention incertaine. Aucun fallback automatique.
- Tests de périmètre, contexte canonique, concurrence et retour v1.
  [Recette Fedora différée](docs/STREAMING_DISCUSSIONS_NATIVES.md).


### Affinité du modèle résident entre projets

- Au démarrage ou à la reprise d'un worker local, lecture facultative de
  l'inventaire Ollama sous verrou après vérification des identités : seul un
  modèle résident unique, autorisé, au digest exact et au contexte 32K,
  peut orienter la sélection des tâches indépendantes déjà prêtes.
- Inventaire indisponible, ambigu ou divergent : ordre initial inchangé.
  Aucun préchargement, téléchargement, changement de routage, éviction
  forcée ou augmentation du parallélisme. Mesures physiques différées.


### Profils GPU expérimentaux réversibles

- Trois candidats contrôlés : référence f16 sans Flash Attention, Flash Attention
  + f16, Flash Attention + q8_0. Activation manuelle sous verrou de l'Atelier,
  remplacement atomique du complément systemd géré et restauration tentée en
  cas d'échec ; dry-run et statut accessibles par le menu.
- Benchmark enregistré : `--expected-profile` contrôle la propriété Environment
  de systemd avant et après la mesure, puis inscrit ce profil dans le rapport
  privé et la page Performances. Le backend réel reste non qualifié.
- Le contexte 32K, le keep-alive contractuel et le modèle unique sont inchangés.
  [Recette différée sur Fedora/B580](docs/PROFILS_GPU_EXPERIMENTAUX.md).


### Tableau de performances local Qwen / Ornith

- Nouvelle page `/performance.html` et lecture `GET /api/performance` :
  comparaison des contextes 8K/16K/32K avec débits, temps de chargement et
  VRAM résidente, uniquement si mesurés réellement sur Fedora.
- `clawfedora-gpu-benchmark --models all --apply --record --runtime-root …` :
  exécution volontaire sous verrou exclusif, rapport privé 0600 et écriture
  atomique ; jamais de lancement de modèle depuis le navigateur.
- Rapports absents/anciens/non vérifiables signalés distinctement ; aucun
  mélange de sessions, de modèles, de prompts ou de données personnelles.
- Tests de validation des rapports, des refus (permissions, liens, métriques
  invalides), du verrou de worker et de l'API en lecture seule.
  [Procédure Fedora](docs/PERFORMANCES_QWEN_ORNITH.md).


### Streaming progressif des discussions natives — canary local

- Raccordement SSE de la vue Discussions pour les questions texte du Mentor local
  sans projet, uniquement après activation opérateur de l'API OpenClaw via
  le marqueur privé existant.
- Les fragments sont affichés progressivement ; l'historique est validé
  seulement après `finish_reason=stop` et `[DONE]`. En cas de coupure,
  le marqueur `pending` impose une vérification humaine avant relance.
- Pas de jeton Gateway côté navigateur, ni de streaming d'outils, des projets
  ou des autres rôles ; la route JSON reste disponible par défaut.
- Tests hors ligne : refus de périmètre, origine HTTP, coupures, marqueur
  incertain et raccordement au faux pont OpenClaw.
  Voir [la réception Fedora](docs/STREAMING_DISCUSSIONS_NATIVES.md).


### Continuité des projets longs entre conversations

- Une nouvelle discussion liée au même projet retrouve les jalons actifs,
  les prochaines étapes possibles et les titres de décisions acceptées à
  partir des sources canoniques, sans lire l'historique privé d'un autre fil.
- Nouvelle commande déterministe `!continuer` : résumé des jalons,
  intégrité des sources et contrôle des reçus existants, sans appel au LLM,
  exécution, écriture ou certification automatique.
- Les réponses ordinaires ne déclenchent pas la vérification de l'ensemble
  des reçus : contexte compact, coût disque limité, isolation par projet.
- Tests : nouveaux fils, projets distincts, absence de modèle, refus d'un
  registre malformé ou lié, métadonnées de contrôle bornées.


### Performance des projets longs — lot de qualification

- Sélection déterministe du contexte des discussions natives : échanges récents complets, rappels lexicaux limités et budget de caractères, sans supprimer l'historique privé ni modifier les autorisations OpenClaw.
- Benchmark GPU sur Qwen **et** Ornith par alias autorisé, en lecture seule sur les réglages, avec rapport indépendant 8K/16K/32K, temps de chargement et tests de refus des modèles inconnus.
- Aucun réglage Flash Attention, cache KV, keep-alive ou pilote GPU modifié sans mesures réelles sur Fedora/B580. Documentation : [projets longs](docs/PERFORMANCE_PROJETS_LONGS.md).


### GitHub accessible depuis l'atelier

- Page GitHub dédiée dans le tableau de bord local, plans sans réseau et actions approuvées uniquement après contrôle des empreintes.
- Commandes explicites `!github` dans Open WebUI pour les projets locaux et les livrables terminés.
- Tests d'origine, refus des approbations périmées, publication en brouillon et refus de republication silencieuse.
- Collecteur local de captures réellement prises dans GitHub (clair, sombre, mobile), qui ne confond pas intégrité des images et certification de leur lisibilité.


### Gestion distante GitHub sous autorisation

- Création de dépôt privé par défaut avec approbation liée à une empreinte SHA-256.
- Rapport en lecture seule des règles de branche et permissions GitHub Actions.
- Plans séparés pour ruleset de PR obligatoire et permissions Actions en lecture seule.
- Pas d'application silencieuse, de changement de visibilité ni de fusion automatique.


### Publication GitHub sécurisée sous approbation

- `clawfedora-github-scaffold` crée une structure documentaire locale
  après accord explicite, sans licence, CI ou preuve fictive.
- `clawfedora-github-pr` affiche un plan local et peut créer une seule
  branche neuve et une **draft PR** après vérification du SHA de base,
  de l'approbation exacte et d'un jeton local aux permissions limitées.
- Rôles GitHub formalisés : DevOps mainteneur, rédacteur éditorial,
  sécurité, architecture, auditeur et chef coordinateur.
- Pas de création de dépôt distant, fusion, modification de `main`
  ou publication depuis le chat en autonome.


### Charte GitHub et auditeur local passif

- Sept gabarits GitHub universels : README, architecture/ADR, runbook,
  preuve, PR, issue et notes de version.
- `clawfedora-github-audit` produit un inventaire JSON local, sans
  réseau, exécution de code ou modification du dépôt examiné.
- Contrôles synthétiques des liens, SVG/draw.io, snapshots partiels,
  symlinks et protection des contenus sensibles.
- Répartition des tâches GitHub parmi les sept agents existants ;
  aucun rôle autonome ne publie ou ne fusionne de PR.


### Wiki Notion premium et compétences des agents

- Charte de wiki réutilisable (accueil, cinq espaces et sept familles de pages).
- Gabarits Notion natifs de page d'accueil et d'exercice, à remplir sans
  prévalider de compétences ou de résultats de laboratoire.
- Répartition entre architecte, rédacteur, DevOps/GitHub, auditeur et chef
  sans nouvel agent redondant ni écriture distante automatique.
- Clarification de la recette native, des règles de confidentialité et
  de la séparation entre modèle documentaire et tests sur Fedora.


### Novembre 2026 — Lecture contrôlée GitHub et Notion

- Ajout de `clawfedora-sources` : importation GitHub épinglée par commit,
  importation Notion de pages choisies, prévisualisation sans réseau par défaut,
  quotas et validation des chemins, provenance et empreintes dans l'intake.
- Les notes Notion sont locales par défaut et bloquent explicitement l'accord
  cloud du projet. Aucune écriture GitHub/Notion ni exécution des VM.
- Tests synthétiques sans identifiants réels, documentation des deux
  référentiels et étapes de validation sur Fedora.


### Novembre 2026 — Référence métier OpsDesk pour l'atelier InfraOps

- Étude du dépôt public OpsDesk (FastAPI/React/PostgreSQL, trois VM Rocky,
  Terraform libvirt, Ansible, Docker Compose, copie K3s, CI, supervision, PRA).
  Le dépôt OpsDesk reste inchangé et n'est pas synchronisé automatiquement.
- Nouvelle suite synthétique `clawfedora-evals --suite infraops`,
  séparée de la référence historique, avec sept scénarios métiers (un par rôle).
- Consignes Mentor/DevOps/Architecte/Auditeur renforcées sur séparation des
  environnements, respect des décisions, autonomie personnelle et preuves
  runtime distinctes de la CI. Pas de modification des permissions ou des modèles.


### Novembre 2026 — Routage cloud-first par tâche et qualification des moteurs

- Le plan peut déclarer `task_tier` (`simple`, `complex`, `critical`) : DeepSeek adapte son effort indépendamment du spécialiste, sans escalade Sol automatique.
- Sol reste réservé à la révision approuvée, à la revue finale de l'auditeur et au choix explicite.
- Nouvelle commande `clawfedora-model-qualify` : comparaison hors ligne de Qwen, DeepSeek et Sol avec résultats humains et facturation attestée ; n'exécute aucune requête ni désinstallation.
- Le laboratoire Podman rootless accepte `kubeconform` avec schémas locaux, sans réseau, après accord explicite.
- Les tests et guides documentent les limites : Qwen reste requis par l'installation ; aucun benchmark matériel ni appel OpenRouter réel n'est validé ici.

### 9 novembre 2026 — Revue documentaire et d'outillage

Aucun changement de comportement du code : documentation, schémas, en-têtes de scripts et aide du Makefile.

- `README.md` : premier écran recentré (problème, objectif, état réel), tableau « État en un coup d'œil », section « Ce qui vient d'où » (composants tiers et code du dépôt), limites connues et trois points à retenir.
- `STATUS.md` : la référence CI (PR #165) est présentée comme antérieure à la release 0.2.0 ; ajout du contrôle local du 9 novembre (`pytest`, `ruff`, `mypy`, `shellcheck`, `clawfedora validate`).
- `docs/ARCHITECTURE_HYBRIDE.md` : le schéma Mermaid est remplacé par `docs/diagrams/routes-inference.drawio` et son aperçu `.svg` ; le second modèle cloud (V4 Pro) est mentionné. `SECURITY.md` aligné.
- `docs/README.md` : pages d'approfondissement classées par besoin (comprendre, faire, consulter, vérifier, historique) ; `ASSEMBLAGE_DOCUMENTS.md` est enfin indexé.
- Schémas `atelier-architecture` et `atelier-roles` : trois textes passés au contraste d'au moins 4,5:1 (`.drawio` et `.svg`).
- `scripts/linux/` : en-tête Rôle / Usage / Effets / Prérequis / Appelé par sur chaque script (commentaires seulement).
- `Makefile` : cible `help` par défaut, cible `docs` ; `CONTRIBUTING.md` décrit les nouvelles conventions.

## [0.2.0] - 2026-11-03

**Audit corrigé, prêt pour la réception sur le PC.** Cette version corrige les douze défauts relevés par l'audit du 27 octobre (A01 à A12), ajoute un modèle cloud de raisonnement profond et outille la maintenance du dépôt. **Elle n'a pas encore tourné sur le PC cible** : la [liste de contrôle de réception](docs/archives/2026/RECEPTION_ETAPE3.md) décrit cette campagne.

En bref :

- **Sécurité et fiabilité :**
  - l'accord cloud vise toujours le projet ouvert (A03) ;
  - la désinstallation arrête le Gateway de façon vérifiée (A02) et la purge ne peut plus être partielle (A07) ;
  - sauvegarde et réparation sont refusées pendant une génération (A04) ;
  - un livrable modifié après les audits ne peut plus être livré (A05) ;
  - le CLI est trouvé depuis un terminal neuf (A06) ;
  - les délais dépassés terminent les traitements (A08), un reste d'écriture ne bloque plus les reprises (A09) ;
  - une liste privée illisible refuse le cloud (A10), le journal du budget se répare (A11) ;
  - l'import Office est durci (A12).
- **Dépendances (A01) :**
  - OpenClaw 2026.10.5 avec correctifs `undici`, `zod` et `npm` imposés ;
  - Node.js 24 de Fedora, dont l'absence aurait bloqué la première installation ;
  - `pypdf` 6.21.4, `setuptools` 84.2.1, et `wheel` retiré.
- **Cloud :** deux modèles au choix de l'opérateur, DeepSeek V4.1 Flash (standard) et V4 Pro (raisonnement profond), chacun avec ses plafonds de prix.
- **Maintenance du dépôt :**
  - `plugins/` vérifié par `ruff` et `mypy` ;
  - outils de développement figés ;
  - audit hebdomadaire des dépendances et Dependabot, avec règles de groupe ;
  - documents historiques rangés ;
  - liste de contrôle de réception.

Détail, du plus récent au plus ancien :

### 3 novembre 2026 — Dependabot : OpenClaw maintenu en 2026.10.5

- Dependabot ne propose plus OpenClaw ni le plugin Parallel à partir de 2026.10.6 : ces versions exigent Node ≥ 24.22.1, que Fedora 45 ne fournit pas (`nodejs24` 24.18.0). Les deux premières propositions (#175, #177) ont été fermées avec explication. La règle est à lever quand Fedora 45 fournira un Node compatible ; un test garde la version figée et la règle cohérentes.
- `httpx2` et `httpcore2` sont proposés ensemble, dans une seule PR : `httpx2` exige exactement la même version de `httpcore2`, et une mise à jour isolée (#173, fermée) rendait les dépendances de la voix impossibles à installer. Un test vérifie que les deux versions figées restent égales.
- Les actions `github/codeql-action` (`init` et `analyze`) sont proposées ensemble : montée seule, `analyze` échoue parce qu'il lit une configuration écrite par une autre version d'`init` (#178). Un test vérifie que le workflow CodeQL n'utilise qu'une seule version.

### 3 novembre 2026 — hygiène : documents historiques rangés

- Sept documents historiques quittent la racine de `docs/` pour `docs/archives/2026/` : programme d'amélioration, plan qualité, plan de migration hybride, migration OpenClaw d'octobre, plan d'intégration WebUI, audit complémentaire et revue documentaire. La racine passe de 32 à 25 pages, toutes actuelles.
- Les fichiers sont déplacés avec leur historique Git. Tous les liens relatifs du dépôt sont recalculés, sans aucun lien cassé, et aucune issue ouverte ne cite ces documents. Les tests de documentation suivent les nouveaux chemins.

### 3 novembre 2026 — hygiène : audit hebdomadaire des dépendances et Dependabot

- Nouveau workflow `Dependency Audit` : chaque lundi, à la demande, et sur les PR qui touchent les verrous. Il relance `npm audit` sur `config/npm-runtime` et `pip-audit` sur les artefacts Python de production, de construction et de voix.
- `check_dependency_audit.py` : un avis npm élevé ou critique, ou un avis Python quel qu'il soit, échoue s'il n'est pas dans `config/dependency_audit_exceptions.json`. Une exception expirée échoue aussi, et un rapport illisible échoue toujours. Les avis modérés sont signalés sans bloquer.
- Exceptions revues : les trois avis `undici` embarqués dans `npm` 12.2.1, jusqu'au 1er février 2027.
- `.github/dependabot.yml` : propositions hebdomadaires pour les actions GitHub, npm et pip, toujours soumises à toute la CI.
- Première exécution : le scan a trouvé des avis sur les outils de construction (`setuptools` 80.9.0 : GHSA-xmj3-9gf7-h52w, PYSEC-2026-3447 ; `wheel` 0.45.1 : CVE-2026-24049). `setuptools` passe en 84.2.1 avec ses empreintes PyPI, et `wheel` est retiré : `setuptools` construit lui-même les wheels depuis la version 70.1, alors que les versions corrigées de `wheel` auraient ajouté la dépendance `packaging`.

### 3 novembre 2026 — hygiène : outils de développement figés

- `ruff`, `mypy`, `pytest`, `pytest-cov` et `types-PyYAML` passent de plages de versions à des versions exactes, celles que la CI a validées le 3 novembre : `ruff` 0.17.3, `mypy` 2.4.1, `pytest` 9.2.0, `pytest-cov` 7.1.0, `types-PyYAML` 6.0.12.20261103. Une nouvelle version d'outil ne peut plus faire échouer la CI sans changement du dépôt.
- Un test refuse toute dépendance de développement non figée.

### 3 novembre 2026 — hygiène : plugins Open WebUI vérifiés en CI

- `plugins/` est désormais contrôlé par `ruff` et `mypy` en mode strict, dans la CI et dans `make lint`, comme `src/`. `open_webui` n'existe que dans le conteneur WebUI : il est déclaré comme import non résolu.
- Les 2 erreurs `ruff` et les 19 erreurs `mypy` existantes sont corrigées, sans changement de comportement : annotations de type, retours `None` explicites et types des métadonnées clarifiés.

### 3 novembre 2026 — STATUS et README alignés sur le code

- `STATUS.md` : référence CI après la PR #165 (1 205 tests, couverture 86 %, CodeQL), audit A01–A12 corrigés, A13 seul ouvert, deux modèles cloud, Node.js 24, maintenance protégée, réception sur le PC à faire selon la liste de contrôle, travaux d'hygiène restants.
- `README.md` : bandeau de qualification actualisé ; Live USB présenté comme facultatif ; renvoi vers la liste de contrôle de réception.

### 3 novembre 2026 — liste de contrôle de réception sur le PC

- Nouvelle page `docs/RECEPTION_ETAPE3.md` : douze phases, de la préparation à Fedora installée, `/data`, pré-contrôle, installation, WebUI, quick-check, chat local, premier projet jusqu'à la livraison, sauvegarde, redémarrage et mode jeu, puis cloud borné (Flash et V4 Pro) et mesures facultatives. Chaque contrôle donne le résultat attendu et la marche à suivre en cas d'échec, avec un journal de réception à remplir.
- Les correctifs A03, A04, A05 et A06 sont vérifiés en conditions réelles dans le parcours ; le Live USB est présenté comme facultatif.
- Aide de `menu.sh` : la description de `cloud-set-profile` n'est plus coupée par `cloud-set-model`.

### 2 novembre 2026 — cloud : modèle de raisonnement profond DeepSeek V4 Pro

- Deux modèles revus derrière l'alias `cloud-main` : `standard` (DeepSeek V4.1 Flash, par défaut) et `profond` (DeepSeek V4 Pro 0423). La configuration OpenClaw est inchangée : c'est la passerelle locale qui appelle le modèle choisi.
- Choix réservé à l'opérateur (`cloud-model`, `cloud-set-model --value standard|profond --apply`), refusé pendant une génération, conservé en 0600 ; jamais modifiable par un agent ou le chat.
- Chaque modèle impose ses plafonds de prix à OpenRouter (`max_price`) et au budget local, qui note le modèle facturé. V4 Pro : 1,40 $ / 3,20 $ par million, sans FP4, `data_collection: deny`, efforts `high`/`xhigh` seulement, `parallel_tool_calls` et `seed` retirés (aucun fournisseur ne les déclare).
- Chat : le bandeau des réponses cloud et `!budget` indiquent le modèle actif. Le texte d'accord des projets mentionne les deux modèles, donc un accord existant est à renouveler.
- Relevé des fournisseurs, prix et règles de confidentialité au 2 novembre : `docs/audits/2026-11-02/openrouter-deepseek-v4-pro.md`.

### 2 novembre 2026 — étape 1 : fiabilité (A04, A05, A06, A07, A09, A10, A11)

- **Livraison (A05)** : chaque verdict d'audit scelle les livrables et le plan. Un fichier modifié, ajouté ou supprimé après l'audit bloque la relecture, l'emballage et la livraison, jusqu'à une reprise approuvée.
- **Sauvegarde et réparation (A04)** : refusées pendant un chat, une tâche ou un audit ; le verrou d'un script parent est réutilisé sans blocage.
- **Terminal neuf (A06)** : diagnostic, réparation et configuration trouvent le CLI OpenClaw installé dans `~/.openclaw/bin` sans modifier les profils shell.
- **Purge (A07)** : tous les droits sont vérifiés avant la première suppression ; Ollama est arrêté puis `models/ollama` supprimé avec `sudo` de façon bornée ; ce qui reste est affiché.
- **Reprise après coupure (A09)** : temporaires uniques par tentative, nettoyés au passage suivant ; anciennes sorties intactes si la préparation échoue.
- **Confidentialité (A10)** : une liste de termes illisible ou un motif invalide refuse le cloud au lieu de disparaître.
- **Budget (A11)** : la fin du journal est réparée avant chaque ajout ; un fragment incomplet est mis de côté dans `.recovered`.

### 2 novembre 2026 — étape 0 : dépendances npm (A01)

- OpenClaw et le plugin Parallel passent de 2026.10.4 à 2026.10.5 ; archive, SHA-512, verrou npm, contrats et tests alignés.
- Trois correctifs de sécurité de même série imposés aux dépendances figées d'OpenClaw : `undici` 8.12.3, `zod` 4.6.7, `npm` 12.2.1. Ils sont déclarés dans `runtime_versions.yaml` et le validateur de verrous refuse tout correctif non revu, non exact ou non appliqué.
- Audit npm du verrou : 6 alertes élevées → 1 résiduelle (`undici` embarqué dans `npm`, sans correctif publié) ; résultats bruts et analyse dans `docs/audits/2026-11-02/`.
- Installation : `00_bootstrap.sh` installait `nodejs` (Node 22 sur Fedora 45), refusé par OpenClaw, qui exige Node ≥ 24.16.0. Il installe désormais `nodejs24` (24.18.0), et `check_node_engine.py` vérifie la version avant `npm ci`. OpenClaw reste en 2026.10.5 : à partir de 2026.10.6, Node ≥ 24.22.1 est exigé, et Fedora 45 ne le fournit pas encore.
- CI : le conteneur Fedora 45 rejoue l'installation npm avec le Node de Fedora ; `native-openclaw` utilise Node 24.18.0.

### 2 novembre 2026 — étape 0 : import Office des projets durci (A12)

- Sources DOCX/PPTX/XLSX des projets : même lecteur `defusedxml` que le chat et l'ODT ; DTD, entités et références externes refusées, document marqué illisible avec sa raison.
- Nouveaux plafonds de contrat `office_max_xml_member_bytes` et `office_max_xml_total_bytes`, contrôlés avant décompression et validés par `clawfedora validate` ; limites ZIP inchangées.
- Une partie XML abîmée est signalée dans l'index (`skipped_xml_members`) au lieu d'être ignorée en silence.

### 2 novembre 2026 — étape 0 : délais dépassés et erreurs visibles (A08)

- Chat (`!lancer`, `!auditer`, `!relire`…, brouillons d'analyse et de plan) et tableau de bord : un délai dépassé ou une erreur inattendue termine le traitement en échec visible, au lieu de le laisser « en cours ».
- `!etat` signale « interrompu » un traitement chat que plus aucun fil n'exécute (redémarrage du service, arrêt brutal).
- Bridge WebUI : un délai dépassé du modèle devient une erreur 409 lisible et le verrou de génération est libéré.
- Régressions sans appel de modèle : délai simulé, erreur inattendue, état orphelin, brouillon, tableau de bord et bridge.

### 2 novembre 2026 — étape 0 : désinstallation avec arrêt vérifié (A02)

- `10_uninstall.sh` n'ignore plus les erreurs d'arrêt : services WebUI, bridge, voix et tableau de bord installés, puis Gateway OpenClaw, doivent être arrêtés de façon vérifiée avant toute suppression.
- Nouvelle fonction commune `claw_uninstall_gateway` : CLI géré trouvé même dans un terminal neuf, état OpenClaw géré imposé, arrêt confirmé par systemd et par le port, retrait de la définition puis du complément `openclaw-daily.conf`.
- Régression : scénarios shell avec HOME temporaire et `systemctl`/`openclaw` simulés ; aucun service de l'hôte n'est touché.

### 2 novembre 2026 — étape 0 : accord cloud lié au projet ouvert (A03)

- Atelier Projets : une réponse ou une erreur tardive de `/api/cloud` pour un projet précédemment ouvert est ignorée ; les boutons d'accord et de retrait revérifient le projet ouvert avant tout envoi et préviennent si le contrôle est périmé.
- Le panneau cloud et la case d'accord affichent le nom du projet concerné.
- Régression : scénario Node exécutant le vrai `dashboard.js` (DOM minimal, API simulées, aucun appel réseau) ; Node installé explicitement dans le job CI `quality`.

### 2 novembre 2026 — sécurité PDF : pypdf 6.21.4

- `pypdf` passe de 6.21.2 à 6.21.4 (sept avis publiés, corrigés en 6.21.3/6.21.4) avec ses empreintes SHA-256 PyPI ; contraintes, verrou haché, `pyproject.toml` et test du verrou alignés. Aucun avis ignoré, aucune autre dépendance modifiée.

### 27 octobre 2026 — audit de maturité et documentation simplifiée

- Audit du code source, des scripts, des protections et des interfaces sur la référence fusionnée #155 ; défauts reproduits et priorités distinctes des limites encore à mesurer sur le PC.
- README raccourci : présentation, interfaces, essai Live USB, installation et liens utiles. Les commandes complètes d'installation restent dans les guides opérationnels.
- Parcours documentaire aligné sur le premier essai matériel en Live USB Fedora 45 / GNOME 51, sans le présenter comme un test complet de l'atelier ; blocs Markdown du guide Live réparés et calendrier Fedora sourcé.
- État des preuves actualisé, ODT rappelé dans le guide, version du canary SSE et métadonnées de stockage corrigées ; tests de navigation adaptés à la suppression des recettes dupliquées.
- Cette révision documente les anomalies ; elle ne les corrige pas dans le moteur ou les scripts de maintenance.

### 24 octobre 2026 — parcours WebUI et visibilité du travail

- Six raccourcis regroupés : sélection visuelle du projet conservée dans le fil sans effacer la réponse, état et prochaine étape, activité, création et menus d’actions/aide.
- Vue locale authentifiée en lecture seule pour les métadonnées et l’activité ; aucun historique, document ou jeton opérateur transmis à cette consultation, aucun modèle appelé.
- Atelier Projets : un sélecteur commun au dossier, aux recherches et aux décisions ; résultats tardifs d’un autre projet ignorés, prochaine étape affichée, raisons d’indisponibilité et temps écoulé connu. Le formulaire de création se replie lorsque des projets existent.
- Confirmations, phrases à usage unique, filtrage cloud et verrou de génération conservés. Streaming et arrêt effectif restent un chantier distinct à qualifier sur Fedora.

### 23 octobre 2026 — documents OpenDocument (ODT)

- Export ODT éditable depuis la même source Markdown que PDF/DOCX/TXT : titres, paragraphes, listes, citations, tableaux simples et code, sans nouvelle dépendance de production.
- Format raccordé à l’outil des sept rôles, aux liens de téléchargement du chat, aux projets et à l’assemblage de sections, avec empreintes et contrôle de la source.
- Import textuel ODT local en chat et dans les projets ; bornes ZIP/XML, refus des documents chiffrés ou mal formés, sans chargement de ressources externes ni exécution de macros.
- Consignes, README, fiches et schéma des rôles (SVG/Draw.io) harmonisés. Le Markdown reste la source canonique ; l’import ne préserve pas la présentation ni les images.

### 22 octobre 2026 — cohérence de la documentation après la PR #152

- Harmonisation du parcours README → installation → premier essai : `quick-check` suffit pour commencer ; la réception 32K reste volontaire et nécessaire pour déclarer cette capacité mesurée.
- Correction des dernières références actives à `/IA/Openclaw` et au clonage dans le dossier personnel ; les sources sont sous `/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA` et les données restent hors du dépôt Git.
- Synchronisation des sources Draw.io avec les aperçus SVG : Qwen local, DeepSeek cloud sur accord, passerelle et sept rôles ; les blocs, textes et flèches restent éditables.
- Actualisation de `STATUS.md` avec les liens de CI et CodeQL réussis après fusion de la PR #152. Les anciens chemins et versions des entrées datées ci-dessous restent historiques.

### 22 octobre 2026 — stockage `/data` et sécurité PDF — PR #152

- Configuration commune `config/storage.json` : volume EXT4 distinct monté sur `/data`, runtime `/data/IA/Openclaw`, seuils d'espace libre sur les deux SSD et UUID facultatif. Scripts et services refusent l'absence du disque et les redirections interdites.
- Stockage Podman privé pour les images et couches Open WebUI sur le SSD secondaire, avec permissions et contextes SELinux dédiés ; configuration des autres conteneurs conservée.
- Dépendance PDF `pypdf` passée de 6.19.0 à 6.21.2 avec ses empreintes corrigées, à la suite des avis de sécurité détectés par Dependency Review ; aucun avis ignoré.
- Guides de stockage, installation et sauvegarde mis à jour. Les régressions automatisées passent ; la réception réelle Fedora/B580, WebUI et restauration reste à effectuer.

### 21 octobre 2026 — pré-check obligatoire et recette Qwen 32K

- Ajout de `./menu.sh --action precheck` (sans installation) : Fedora 45/GNOME 51/Wayland, stockage `/IA`, Ryzen, RAM, B580/pilote `xe`, SELinux, UEFI, session systemd, dépendances installables et Internet. Le contrôle est relancé automatiquement par `install --apply` **avant toute installation de paquets**.
- Ajout d'une réception **volontaire après l'installation WebUI** : `./menu.sh --action acceptance-32k --apply`, qui combine `quick-check` et un test Qwen proche de 32 768 tokens avec preuve de remplissage et de VRAM ; défauts de troncature, absence de réponse et offload CPU explicitement refusés.
- Correction des droits d'exécution Git de huit scripts Fedora. La CI contrôle désormais que les scripts appelés directement sont exécutables, afin d'éviter `Permission denied` sur un clonage frais.
- Guides et tests de non-régression synchronisés ; les contrôles du menu reconnaissent les actions avec chiffres comme `acceptance-32k` et l'ordre pré-check puis installation.
- **Aucun succès matériel réel n'est encore déclaré** ; le test 32K requiert une génération locale explicitement demandée sur Fedora.



### 21 octobre 2026 — validation du premier démarrage à partir du README

- Relecture du chemin README → `menu.sh` → installation Fedora → Open WebUI → `quick-check` et activation cloud facultative.
- Ajout du prérequis `git` avec installation conditionnelle sous Fedora 45, et clonage explicitement dans le dossier personnel.
- Correction du guide qui lançait `validate` avant l'installation des dépendances Python (dont PyYAML) ; désormais exécutable après bootstrap.
- Clarification de la différence entre aperçu `install` et qualification réelle des prérequis, des droits `sudo`, du montage `/IA` et des points d'entrée CLI.
- Après déconnexion/reconnexion GNOME (groupes GPU), ajout du `cd "$HOME/OPENCLAW_LOCAL_FEDORA"` avant `webui-install`, pour éviter l'appel de `./menu.sh` depuis un nouveau terminal ouvert au mauvais endroit.
- Le service système Ollama obtient explicitement les groupes périphériques `render` et `video` dans son unité systemd, conformément au besoin d'accès GPU de son compte propre, sans ajout permanent de groupes à ce compte ; test et diagnostic associé.
- Tests empêchant la réapparition de ces erreurs dans les guides destinés à une installation vierge.



### 20 octobre 2026 — sécurité Pillow en sortie d'audit documentaire

- Dependency Review a signalé huit CVE sur Pillow 12.3.0 ; mise à jour de la dépendance directe et du verrou Python vers **Pillow 13.0.0**, version corrective indiquée par `pip-audit`.
- SHA-256 revus pour les wheels Linux x86_64 Python 3.12/3.13 et l'archive source (références publiques PyPI du 16 octobre 2026), sans désactiver la vérification des hashes ni élargir les permissions du système.
- Mise à jour du test de verrou ; recette CI complète à exécuter avant fusion.


### 20 octobre 2026 — audit transversal et synchronisation documentaire

- Revue transversale des 43 pages Markdown de `docs/` en place avant cette PR : navigation, versions, commandes de base, archives et liens aux sources de vérité.
- Mise à jour de `STATUS.md` (référence CI #148), du guide d'installation (sauts de ligne), et du guide d'intégrité Python (verrou réel des outils de build).
- Documentation consolidée des sept champs du mentor, des évaluations pédagogiques /20 et des contrôles de réception Fedora/OpenRouter ; archives historiques conservées.
- Ajout de tests de non-régression pour les commandes du menu, les références pédagogiques et les lignes d'installation, plus un rapport d'audit transparent sur les limites de la vérification.



### 20 octobre 2026 — qualification pédagogique multi-tours et préférences du mentor

- Nouvelle suite hors ligne `clawfedora-pedagogy`: quatre critères 0–5, quatre scénarios de trois tours, comparaison humaine Qwen/DeepSeek/référence externe et refus des rapports incomplets.
- Continuité volontaire: deux notes approuvées dans le tableau de bord (manière préférée d'apprendre et résumé d'acquis), sans stockage automatique ni exfiltration autonome.
- Reformulation de blocage dans les prompts communs, mentor/rédacteur et pont de chat; tests contractuels et documentation d'acceptation.
- Pas de troisième IA, pas de hausse du budget 25 €, pas de test de qualité réelle prétendu.

### 20 octobre 2026 — CI Python reproductible

- Les jobs Python 3.12/3.13, quality et native-openclaw installent les dépendances en appliquant les contraintes Python vérifiées du dépôt. Corrige la dérive `wcwidth` détectée par les tests (0.9.3 téléchargé contre 0.9.2 verrouillé), sans réécrire les empreintes de production.

### 20 octobre 2026 — pédagogie ciblée et DeepSeek V4.1 Flash 1017

- Modèle cloud épinglé à `deepseek/deepseek-v4.1-flash-1017` sans ajout de fournisseur ni changement du plafond de 25 €.
- Alignement des contrats, tests et documents sur l'identité du nouveau modèle ; endpoint réel et facturation à qualifier sur Fedora.
- Consignes du mentor et du rédacteur renforcées pour des explications courtes, concrètes, vérifiables et sans répétition inutile.
- Guide d'usage des profils d'effort manuels pour préserver le coût ; les permissions, le consentement et les garde-fous restent inchangés.

### 19 octobre 2026 — fermeture de la chaîne de construction Python

- Ajout des SHA-256 vérifiés de `setuptools 80.9.0` et `wheel 0.45.1`.
- Bootstrap Fedora, CI et service de voix : distribution binaire uniquement (`--only-binary=:all:`), `--require-hashes`, puis installation locale sans isolation PEP 517 ni résolution supplémentaire.
- Tests de modification d'empreintes et contrôle de l'installation wheel-only ; RPM et extras de développement restent hors de ce périmètre.


### 19 octobre 2026 — fermeture de dépendances appliquée à l'installation

- Fermeture npm OpenClaw/Parallel enregistrée dans `config/npm-runtime/package-lock.json` : intégrités SHA-512 et dépendances embarquées, installation `npm ci` en staging plutôt que résolution globale libre.
- Fedora 45 conserve Python 3.15 pour le système ; un venv isolé Python **3.13** est utilisé pour le runtime IA, afin de conserver la compatibilité de l'audio CTranslate2.
- Production Python : `--require-hashes` avec les SHA-256 des artefacts PyPI, suivi d'une installation du projet en `--no-deps`. CI dédiée Fedora 45 / Python 3.15.
- Les 21 dépendances optionnelles de voix sont elles aussi verrouillées par versions et SHA-256 et testées sur Fedora 45/Python 3.13 ; les RPM Fedora, les exigences PEP 517 temporaires et les extras de développement demandent encore leur propre qualification ; cette modification ne prouve pas l'installation sur le PC réel.


### Protection du disque secondaire `/IA` contre les redirections de chemins

- `claw_require_storage` refuse les chemins contenant traversées `..` ou des liens symboliques et les liens dans les dossiers sensibles (modèles, projets, configuration, services, sauvegardes). Les dossiers inexistants restent acceptés lors d'une installation neuve.
- Régressions de traversée de chemin vérifiées par des tests shell sans accès réseau ni écriture sur le disque cible. Les tests de stockage réel nécessitent toujours Fedora et le volume secondaire monté.


### Mode Web privé — transition vérifiée avant réception matérielle

- Nouveau menu `web-private` / `web-connected` : aperçu sans modification, arrêt préventif du Gateway, verrou des travaux, application native, contrôle privé du fichier de configuration et redémarrage vérifié.
- Le contrôle refuse le mauvais état des outils `web_search` et `web_fetch` dans les sept rôles, les droits de fichier trop ouverts et les chemins liés. La CI teste ces contrats sans lancer de modèle ni contacter Internet.
- La preuve d'absence effective de trafic réseau reste à faire sur Fedora ; aucun changement de fournisseur cloud ou de politique de consentement.


### 18 octobre 2026 — stockage secondaire, parcours court et refonte documentaire

- PR [#135](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/135) et [#136](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/136) : runtime et projets dans `/IA/Openclaw/` sur disque monté ; lancement des services ordonné après ce montage ; commande `quick-check` pour une réception courte, sans stress test obligatoire.
- PR [#127](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/127) à [#133](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/133) : mode Web privé explicite, migrations d’état opt-in, verrou de versions Python, vérifications Fedora 45, distinction des tests GPU 60 %/90 % et restauration synthétique de quatre projets et de la base WebUI.
- Refonte documentaire : README raccourci et hiérarchisé, sommaires utilisateur / références techniques / validations facultatives / archives, `STATUS.md` actualisé, guide de premier démarrage sans tests coûteux et références d’intégrité synchronisées.
- Les essais matériels Fedora/B580, la qualité réelle des agents et les appels/factures cloud ne sont toujours **pas** certifiés par la CI.


### 18 octobre 2026 — socle stable actualisé (qualification matérielle en attente)

- OpenClaw et plugin Parallel : 2026.10.4 ; Ollama : 0.40.6 ; Open WebUI : v0.12.3-slim dès la première installation.
- Empreintes des archives OpenClaw/Ollama reprises des publications officielles et installateur existant conservé en mode fail-closed.
- Alignement des tests de versions et du canary WebUI ; essais réels Fedora 45/B580, OpenRouter, navigateur, voix et sauvegarde non encore effectués.

### Améliorations du raisonnement DeepSeek
- Trois profils d'effort cloud bornés et enregistrés dans l'état privé : `rapide` (low/4K), `equilibre` (medium/8K), `approfondi` (xhigh/32K). Le profil par défaut reste `approfondi` pour préserver le comportement existant.
- Contrôle opérateur `cloud-profile` / `cloud-set-profile --value ... --apply`, sous verrou partagé avec le worker ; aucune modification par les agents ni paramètre libre de l'API.
- La passerelle applique le plafond de sortie avant toute réservation budgétaire et refuse tout profil local invalide. Évaluation réelle du fournisseur et du coût reportée aux tests de réception.


### Documentation du système hybride
- Le README, le guide, les rôles, le parcours DevOps, le choix de modèle et les schémas présentent désormais **Qwen 3.5 local et DeepSeek V4.1 Flash cloud comme deux moteurs complémentaires**.
- Nouvelle fiche `docs/ARCHITECTURE_HYBRIDE.md` : pourquoi DeepSeek est une **route de capacité** pour les tâches DevOps difficiles, critères de choix, parcours, consentement, budget et limites.
- Clarification essentielle : la sélection du cloud est **explicite**, l'accord s'applique au projet ; il n'existe **pas encore** de routage automatique selon la difficulté ou l'agent. Aucun nouveau comportement technique n'est annoncé comme validé sur Fedora.

### Ajouté
- **Interroger un projet depuis Open WebUI, en lecture seule** : commandes `!projets`, `!projet`, `!etat`, `!quitter`, `!aide`, comprises par le pont et jamais par le modèle ; le projet sélectionné est rappelé par un marqueur en tête des réponses ; le rôle reçoit un contexte borné en lecture seule. L'accord cloud du projet s'applique à tout le fil.

- **Garder et accepter un document depuis le chat** : `!garder`, `!propositions`, `!voir`, `!accepter`, `!refuser`. Une proposition acceptée devient une **note** du projet (jamais un livrable), uniquement avec une **phrase de confirmation** (`approuver proposition K7Q2`) générée par le pont : à usage unique, valable 15 minutes, liée à l'empreinte du contenu, valable seulement comme dernier message de l'utilisateur, jamais visible du modèle. Cinq codes faux annulent les codes en attente.

- **Créer et cadrer un projet depuis le chat** : `!creer`, `!analyser`, `!planifier`, `!valider`, `!questions`, `!repondre`. Le chat appelle les mêmes fonctions que l'atelier (`project_ui`, donc les mêmes garde-fous). La création, l'analyse et le plan s'approuvent par phrase de confirmation (`approuver creation|analyse|plan K7Q2`), liée à l'empreinte du contenu ; les brouillons du chef d'opérations sont rédigés en arrière-plan avec `!etat` pour suivre, y compris la pause cloud d'un projet autorisé. Le texte d'un modèle affiché par le pont n'a ni lien, ni image, ni phrase d'approbation copiable.

- **Conduite complète d'un projet depuis Open WebUI** : `!lancer`, `!pause`,
  `!reprendre`, `!pratique`, `!soumettre`, `!auditer`, `!relire`,
  `!modifier` et `!livrer`. Les tâches, le feedback, les audits et la livraison
  réutilisent le moteur canonique et son verrou ; les révisions et la clôture
  restent liées à une confirmation humaine à usage unique.
- **Pièces jointes Open WebUI** : filtre global réservé à l'utilisateur authentifié,
  ingestion canonique du fichier original, contrôle des chemins, empreinte SHA-256,
  refus des liens symboliques, sources figées après analyse et `!importer` comme plan B.
  Les URL d'images ne sont jamais retransmises aux modèles.
- **Voix locale** : transcription Whisper `small` CPU/int8 et synthèse `espeak-ng`,
  service loopback avec jeton privé et aucun mode d'appel mains libres.
- **Contrats et vérifications** : tests ciblés pour les commandes, les pièces jointes,
  les confirmations et l'audio ; procédure de test de fumée Fedora et vérification du cloud réel.

### Modifié
- **Documentation pédagogique** : README et guide réorganisés autour des usages réels ; description détaillée et sourcée des sept rôles, de leurs outils et de leurs limites ; parcours fictif complet de déploiement DevOps ; schémas SVG refondus pour distinguer interfaces, moteur, Qwen, cloud facultatif, données et accords humains ; contrôle automatisé des liens, noms de rôles et SVG. Cela **ne modifie pas** la version épinglée d'Open WebUI ni le niveau de validation Fedora.
- **Modèle cloud** : GLM-5.3 Flash est remplacé par **DeepSeek V4.1 Flash**, épinglé à `deepseek/deepseek-v4.1-flash` via OpenRouter. La passerelle locale, le filtre de confidentialité, le budget de 25 €, l'accord cloud par projet et le repli visible vers Qwen restent inchangés.
- Les libellés d'interface et le scope de consentement deviennent génériques à la famille DeepSeek afin que le futur passage à V4.1 Pro ne demande pas de dupliquer les sept rôles.
- Les images restent locales : V4.1 Flash est multimodal, mais le filtre de confidentialité du projet ne sait pas encore inspecter le contenu d'une image.
- README : la section « Aperçu » (captures de l'atelier avec des données d'exemple) est retirée, ainsi que les trois images.

### Corrigé
- Une réponse de modèle qui commençait comme un en-tête du pont (`📁 Projet : …`) pouvait choisir un projet pour la suite du fil : ces débuts de réponse sont désormais neutralisés.
- Le bandeau « contexte allégé » d'un long fil pouvait cacher les marqueurs de provenance et de bascule locale ; il passe maintenant après eux.

Les autres corrections viendront des premiers essais sur le PC Fedora.

## [0.1.0] - 2026-10-09

Première version complète. **Elle n'a pas encore tourné sur le PC cible** et le cloud n'a jamais été essayé avec le vrai OpenRouter : voir [STATUS.md](STATUS.md).

### Ajouté
- **Atelier local** : Qwen 3.5 9B par Ollama, sept rôles OpenClaw (mentor, recherche, architecte, DevOps, sécurité, rédacteur, auditeur), chat Open WebUI et atelier Projets, avec fichiers réels (Markdown, PDF, DOCX, YAML, Terraform, schémas Draw.io).
- **Cloud facultatif** (GLM-5.3 Flash par OpenRouter), désactivé par défaut :
  - une passerelle locale qui filtre tout ce qui part (historique et résultats d'outils compris) et qui seule détient la clé du fournisseur ;
  - un budget de 25 € réels par mois : réservation avant chaque appel, comptage de tous les appels, alerte à 80 %, arrêt au plafond ;
  - une activation contrôlée : le cloud ne s'allume que si le filtre et le budget fonctionnent ensemble ;
  - dans le chat, les modèles « · local » (mode Travail) et « · cloud (GLM) » (mode Apprendre), avec repli visible vers le local ;
  - dans l'atelier, un accord par projet lié à ses sources, une pause visible au lieu d'une bascule silencieuse, le modèle et le coût affichés.
- Consignes des rôles V2.3 avec contrôles de taille et de contrat.
- Documentation : un guide, douze fiches, la décision de modèle avec ses sources, une présentation illustrée de 17 pages et des captures de l'interface avec des données d'exemple.
- Fichiers de projet : licence MIT, contribution, sécurité, code de conduite.

### Modifié
- L'attente de l'installation porte sur les huit outils du plugin.
- Les sauvegardes n'emportent plus la clé du fournisseur ni le jeton local de la passerelle.
- La CI ne cible plus que `main`.

### Sécurité
- Un oubli corrigé avant toute utilisation : la sauvegarde, non chiffrée, emportait `state/cloud/upstream.key`. Les fichiers `*.key`, `*.token` et `*.tmp` de `state/cloud` en sont exclus.

[Non publié]: https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/releases/tag/v0.2.0
[0.1.0]: https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/tree/c971a10
