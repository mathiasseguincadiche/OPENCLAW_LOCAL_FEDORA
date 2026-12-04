# Faisabilité — externalisation de npm pour ClawFedora

**Date : 3 décembre 2026. Verdict : PISTE PLAUSIBLE, NON QUALIFIÉE.**
La quarantaine reste intégralement active. Aucun paquet modifié,
aucune installation native, aucun remplacement de tar testé.

## Périmètre et preuves

ClawFedora au commit `916ce432106ed7f63a3963050b71dfa0f436204d`.
OpenClaw au tag `v2026.12.1`, commit
`6a27c358fd6ccffdaa274b0760eb99085835b588`.
Inspection ciblée de fichiers sources, pas audit exhaustif de tous
les bundles compilés, extensions ou artefacts publiés.

| Point vérifié | Observation |
| --- | --- |
| [Manifest OpenClaw](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/package.json) | npm 12.2.1 est une dépendance directe ; pnpm sert au développement et à la construction |
| [Résolution npm](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/infra/npm-command.ts) | Node utilise la commande npm du PATH ; Bun résout la CLI empaquetée et échoue si elle manque |
| [Entrées de processus](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/infra/runtime-process-dependency-manifest.ts) | npm et npx sont explicitement déclarés comme programmes externes sur disque |
| [Résolveur d'entrées](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/infra/runtime-process-dependency-url.ts) | Résolution d'un sidecar standalone ou de npm/package.json depuis le paquet appelant |
| [Installation gérée](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/plugins/install-managed-npm.ts) | Installation via resolveNpmCommand, options sécurisées, lock et vérifications des métadonnées et peers |
| [Métadonnées et pack](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/infra/install-source-utils.ts) | npm view, npm pack et lecture d'archive via resolveNpmCommand |
| [Désinstallation](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/plugins/uninstall-managed-npm.ts) | Nettoyage des peers par npm |
| [Résolution Windows](https://github.com/openclaw/openclaw/blob/6a27c358fd6ccffdaa274b0760eb99085835b588/src/process/windows-command.ts) | Chemin npm/npx associé au runtime Windows ; hors cible Fedora, à conserver upstream |

Le dépôt ClawFedora utilise Node 24.18.0 et
[la fermeture npm](../../../scripts/linux/18_npm_closure.sh) appelle
npm du PATH pour npm ci et npm ls. Le plugin Parallel est déjà épinglé
dans le lock et [lié localement](../../../scripts/linux/03_configure_openclaw.sh),
plutôt que téléchargé lors de cette configuration. Le job native-openclaw
installe néanmoins la fermeture entière puis ajoute node_modules/.bin au PATH.
Il faut donc contrôler la résolution **effective** de npm et npx, pas seulement
leur présence dans le système.

## Décision d'architecture proposée

Pour la distribution **Node.js sous Fedora**, externaliser npm
est une piste préférable à une réécriture du moteur d'archives.
Le code source inspecté utilise déjà une interface CLI compatible npm.
Cela ne prouve pas que le paquet publié soit indépendant de npm :
d'autres entrées, exports SDK, chemins de réparation ou extensions
peuvent encore résoudre le paquet directement. Les modes Bun et
standalone ont un contrat distinct et restent hors périmètre.

La solution durable privilégiée est une variante Node officielle,
sans dépendance npm embarquée, avec une CLI externe supportée et
contrôlée. Une demande upstream peut présenter ces éléments et demander
la matrice de compatibilité et le contrat exact. Ne pas publier de
ticket ni faire de fork sans décision explicite. Le ticket
[OpenClaw #196396](https://github.com/openclaw/openclaw/issues/196396)
documente un problème analogue de dépendances embarquées, mais concerne
undici et une version antérieure : ce n'est pas un correctif tar.

L'usage de pnpm, Yarn, GNU Tar ou libarchive ne suffit pas à lui seul :
il faudrait adapter les contrats d'installation, lockfiles, métadonnées,
peers, vérification des intégrités et chemins de récupération.
Une substitution de CLI par un alias trompeur est exclue.

## Expérience de faisabilité — isolée, pas de déploiement

1. Vérifier les métadonnées, intégrités et contenus des archives
   officielles OpenClaw, Parallel et de la CLI npm candidate.
   Inspecter aussi les dépendances embarquées de npm du système :
   déplacer une copie vulnérable hors du lock n'est pas une correction.
2. Recenser dans les artefacts compilés et les extensions les imports
   npm/npx, résolveurs de paquets, chemins de lancement et fonctions
   d'installation, réparation, mise à jour et désinstallation.
   Comparer aux points d'entrée source ci-dessus. Consigner ce qui
   ne peut être vérifié.
3. En runner jetable sans secrets ni accès au poste cible, préparer
   deux arbres : témoin officiel et candidat Node construit à partir
   d'une source traçable et d'un manifeste adapté. Ne pas supprimer
   manuellement npm d'un arbre installé. Générer un nouveau lock
   cohérent, préserver le paquet original, la licence, la provenance,
   le diff et les empreintes des artefacts. Aucun paquet interne
   ne doit être publié sur le registre public.
4. Si et seulement si une CLI externe est auditée et compatible,
   fixer son chemin, version, intégrité, environnement et politique
   de scripts. Contrôler que npm/npx ne sont pas masqués par le
   PATH des binaires locaux. Refuser absence ou substitution.
5. Exécuter npm ci, npm ls --all et audit strict sur la fermeture
   candidate ; vérifier aussi la CLI externe et sa propre fermeture.
   Contrôler les copies de tar et autres avis, pas seulement le lock.
6. Rejouer les tests Node 24.18.0 : version, schéma, toolkit, limites
   de prompt, lancement Gateway en environnement jetable, installation
   locale de Parallel, lecture de métadonnées, pack, installation,
   réparation, update et désinstallation d'un plugin fictif sans
   scripts ni accès à des services réels. Vérifier les refus négatifs
   (CLI absente, mauvais hash, chemin divergent, paquet non approuvé).
7. Comparer les résultats au témoin et consigner les limites.
   Valider Fedora 45 conteneur puis audit indépendant avant toute
   proposition de modification du chemin de déploiement.
   C11/C12 et autorisation restent séparées.

Le témoin vulnérable ne doit pas servir à traiter des archives
non fiables. L'expérience ne lève pas les gardes actuelles.
Si aucun npm externe sûr n'est disponible ou si le candidat ne
satisfait pas le contrat, verdict BLOCKED. L'autre piste reste un
npm officiel corrigé ou un rebuild npm reproductible et strictement
audité ; aucune de ces solutions n'est actuellement qualifiée.

## État final de cette inspection

- Utilisation de npm du PATH sur les parcours Node inspectés : confirmée.
- Suppression du npm embarqué sans régression : non démontrée.
- CLI externe non vulnérable et compatible : non démontrée.
- Modification de la fermeture officielle : aucune.
- Quarantaine, audit strict et conditions C11/C12 : inchangés.

Voir le [diagnostic de sécurité](README.md) et
[l'incident npm #10062](https://github.com/npm/cli/issues/10062).

## Vérification des archives officielles — expérience 1

Le workflow dédié `npm Archive Evidence` compare les archives npm
12.2.1 et 12.2.3, figées par leurs intégrités SHA-512 (lock du projet
et [métadonnées officielles 12.2.3](https://registry.npmjs.org/npm/12.2.3)).
Le script inspecte les manifestes de toutes les copies tar présentes
sans installation ni extraction sur disque et avec des budgets bornés.
Un rapport `BLOCKED_TAR_VERSION` est une observation valide et non
un échec du contrôle d'intégrité. Un candidat au seuil 8.0.5 ou supérieur
reste à auditer et à tester. Ce contrôle n'évalue pas toutes les autres
dépendances, la CLI externe réellement choisie, ni la compatibilité
OpenClaw. Il ne modifie aucun verrou ni garde de déploiement.
Les résultats sont à lire dans les artefacts du workflow : aucune
observation des archives n'est revendiquée avant son exécution.

### Résultat de l'expérience 1

La [PR #401](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/401)
est fusionnée. Le [workflow d'inspection](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47176230274)
a effectivement vérifié les deux archives : npm 12.2.1 (1942 membres)
et npm 12.2.3 (1943 membres) contiennent chacune une copie de tar 7.5.22.
Les deux rapports concluent `BLOCKED_TAR_VERSION` ; aucun audit strict
ni test de compatibilité n'a été exécuté. La mise à niveau vers
npm 12.2.3 seule ne résout donc pas le blocage.

## Inventaire des paquets publiés — expérience 2

Le workflow `Published Package Inventory` examine les archives OpenClaw
et Parallel issues du verrou, après contrôle SHA-512. Il recense leurs
déclarations npm/npx/tar, les manifestes npm/tar présents dans les
archives et les occurrences lexicales npm/npx dans les fichiers texte
sélectionnés, y compris les références à npm/package.json et aux CLI.
Le rapport JSON conserve les chemins des fichiers concernés et ceux
non analysés, avec des limites de taille et de décompression.

Cet inventaire sert à cibler une revue manuelle des chemins d'exécution.
Il ne constitue ni une analyse sémantique exhaustive des imports,
ni une qualification de la fermeture transitive, des binaires natifs,
des références générées dynamiquement ou de la compatibilité.
Aucun fichier des archives n'est extrait sur disque, aucun paquet
n'est installé ou exécuté. Aucun changement de verrou, de quarantaine
ou de déploiement n'est autorisé par le résultat
`INVENTORY_ONLY_REQUIRES_REVIEW`. Les preuves réelles doivent être
lues dans les journaux et artefacts du workflow après exécution.

### Résultat de l'expérience 2

Le [workflow de la PR #402](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47179170599)
a inspecté 20 934 entrées OpenClaw et 14 entrées Parallel. Les rapports
identifient respectivement 440 et 1 fichiers contenant des occurrences
npm/npx, avec 3 370 et 3 entrées non analysées. Aucun manifeste de npm
ou tar embarqué n'a été détecté dans ces deux archives.
OpenClaw déclare npm 12.2.1 en dépendance directe et tar 7.5.22 en
dépendance de développement ; Parallel ne déclare ni npm ni tar.
Ce constat ne couvre pas les dépendances transitives installées.

## CLI externe Fedora — expérience 3

Le workflow `Fedora External npm Evidence` utilise le conteneur Fedora 45
et la même liste de paquets Node/npm que l'installateur. Il conserve les
versions RPM et les propriétaires des chemins npm/npx, sans appeler
ces CLI. La sonde Node résout tar depuis les entrées réelles de npm/npx
avec createRequire.resolve, sans importer les modules. Elle inventorie
aussi les manifestes npm/tar enregistrés par RPM.

Une copie sous le seuil 8.0.5 impose `BLOCKED_TAR_VERSION` selon la
politique du projet, indépendamment d'éventuels backports non vérifiés.
Une résolution manquante ou ambiguë reste `INCONCLUSIVE`.
Le verdict `CANDIDATE_REQUIRES_AUDIT` ne prouve ni l'absence de copies
non recensées, ni la sécurité de la fermeture transitive, ni la
compatibilité avec OpenClaw. Les chemins effectifs dans les processus
OpenClaw et les résolutions depuis les consommateurs transitifs restent
à qualifier. Aucun audit strict, aucune exécution des paquets npm/tar,
aucune modification de la quarantaine ou du verrou de production.
Les résultats réels restent à relever dans les preuves du workflow.

### Résultat de l'expérience 3

Le [workflow de la PR #403](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47181642512)
confirme cinq tests réussis et les versions Node 24.22.3, npm 11.19.1
et tar 7.5.22 dans Fedora 45. npm et npx résolvent le même manifeste
tar dans /usr/lib/node_modules_24/npm/node_modules/tar.
Le verdict est BLOCKED_TAR_VERSION, sans erreur de résolution.
Aucun backport de sécurité n'a été démontré. Le nouvel environnement
Node devra être pris en compte lors de la qualification de la CI.

## Reconstruction npm — préflight (expérience 4)

Le verrou de npm 12.2.3, au
[commit officiel cfd0379](https://github.com/npm/cli/tree/cfd03796843cc9ae26c7034ab99bae6c002a4ba4),
contient quatre déclarations tar incompatibles avec une version majeure 8 :

| Consommateur verrouillé | Contrainte |
| --- | --- |
| npm 12.2.3 | ^7.5.22 |
| node-gyp 13.0.0 | ^7.5.4 |
| pacote 22.0.1 | ^7.4.3 |
| libnpmdiff 9.0.5 | ^7.5.1 |

Le [code de libnpmpack](https://github.com/npm/cli/blob/cfd03796843cc9ae26c7034ab99bae6c002a4ba4/workspaces/libnpmpack/lib/index.js)
refuse les overrides affectant les dépendances embarquées du paquet
racine. Un changement du seul verrou ou un override global ne constitue
donc pas une stratégie de distribution valide.

Le workflow npm Rebuild Preflight vérifie l'identité Git du verrou
officiel, recense ses déclarations tar et compare avec les métadonnées
courantes du registre pour npm, pacote, node-gyp et libnpmdiff.
Les versions latest observées ne sont pas des pins de déploiement.
L'analyse ne traite que les plages exactes et caret stables ; les
autres plages nécessitent une revue. Une déclaration compatible ne
garantit pas la compatibilité des API, de la fermeture ou de Node.

Une reconstruction doit soit utiliser des versions amont compatibles,
soit migrer explicitement les consommateurs concernés dans des sources
traçables, régénérer leurs manifestes et verrous, tester les API et
l'intégration npm, puis auditer le paquet complet. Ne pas publier de
fork ni remplacer des fichiers dans l'arbre de production.
Aucune reconstruction n'a encore été effectuée. Le workflow de
préflight n'installe ni n'exécute aucun paquet et ne lève pas la
quarantaine.

### Résultat de l'expérience 4

Le [préflight de la PR #404](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47184866334)
confirme quatre contraintes bloquantes dans le verrou source. Les
versions observées de npm (12.2.3), pacote (22.0.2), node-gyp (13.1.0)
et libnpmdiff (9.0.5) déclarent toujours tar 7. Le candidat tar 8.1.1
impose une migration explicite des sources.

## Prototype fonctionnel hors réseau — expérience 5

Le workflow npm Tar8 Offline Prototype compare deux arbres jetables
issus de l'archive npm 12.2.3 vérifiée : témoin tar 7.5.22 et prototype
tar 8.1.1. La version candidate est fixe ; son intégrité SHA-512 est
relevée dans les métadonnées officielles pendant l'expérience, et
non épinglée indépendamment pour une distribution de production.
L'extraction Python refuse les chemins non canoniques, doublons,
liens, fichiers spéciaux et dépassements de budgets.

Les essais s'exécutent en utilisateur non privilégié dans un espace
réseau isolé, sans environnement hérité ni scripts d'installation.
Ils contrôlent la résolution tar depuis npm et ses trois consommateurs,
puis npm version, pack, install local, ls, ci et les octets installés.
Seules des fixtures locales générées par le test sont traitées par
les deux CLI. Les rapports distinguent régression, témoin non valide
et succès partiel du prototype.

Ce remplacement dans un arbre expérimental n'est pas une reconstruction
reproductible ni une migration des manifestes et du verrou. Il ne doit
jamais être reproduit dans l'arbre de production. Même un succès ne
qualifie ni les API de node-gyp et libnpmdiff non exercées, ni les
flux OpenClaw, ni l'audit strict. Aucun artefact modifié n'est publié.
La quarantaine reste active ; les résultats CI sont à examiner.

### Premier résultat de l'expérience 5 et correction du témoin

Le [workflow de la PR #405](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47188967305)
confirme les quatre résolutions attendues dans chacun des arbres.
Cependant, npm refuse de charger le même fichier .npmrc comme
configuration globale et utilisateur. Les commandes version et pack
échouent dans les deux arbres avant tout test fonctionnel pertinent.
Verdict INCONCLUSIVE_BASELINE : aucune incompatibilité de tar 8
n'est démontrée par cette exécution.

Le harnais crée désormais deux fichiers distincts par arbre, sans
réutilisation, et un test Node vérifie leurs chemins canoniques.
Les essais A/B doivent être rejoués avant toute reconstruction.
La quarantaine reste intégralement active.

### Deuxième résultat de l'expérience 5

Le [workflow de la PR #406](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47190506150)
confirme 11/11 contrôles réussis avec tar 7.5.22. Le prototype tar
8.1.1 réussit les quatre résolutions et npm version, mais npm pack
échoue avec source.once is not a function. Les essais suivants
n'ont pas été atteints. Verdict PROTOTYPE_REGRESSION.

## Adaptation expérimentale de pacote — expérience 6

Le [code de pacote](https://github.com/npm/cli/blob/cfd03796843cc9ae26c7034ab99bae6c002a4ba4/node_modules/pacote/lib/dir.js)
attend un flux Node/Minipass lors de la création d'archives. Le
[guide tar 8](https://github.com/isaacs/node-tar/blob/v8.1.1/README.md#migration-from-version-7)
documente le passage aux Web Streams et à extract({ input, ... }).

Le troisième arbre jetable, distinct du témoin et du prototype
non adapté, convertit le flux de création avec Readable.fromWeb
et remplace le pipe vers l'extracteur par l'appel asynchrone tar.extract.
Les options d'extraction existantes restent passées à tar ; leur
équivalence sémantique et leurs propriétés de sécurité restent à
tester séparément. La branche de création d'archives avec
patchedDependencies est explicitement refusée dans ce prototype :
l'ancien hook modifie des champs qui n'ont plus le même contrat.

La préparation refuse les versions et ancres de code inattendues,
et produit les empreintes des fichiers avant et après adaptation.
Cinq tests synthétiques contrôlent les transformations et les refus.
Le même harnais hors réseau compare les trois arbres sur les onze
contrôles précédents. Un éventuel succès n'est ni une migration
complète de pacote, ni une qualification de node-gyp, libnpmdiff ou
OpenClaw, ni une preuve de sécurité de l'extraction. Aucun paquet
n'est publié, aucun verrou de production modifié. La quarantaine
reste active jusqu'à qualification complète et audit strict.

### Résultat de l'expérience 6

Le [workflow de la PR #407](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47192136717)
confirme le témoin à 11/11. L'arbre non adapté reproduit
source.once is not a function ; l'arbre adapté ne reproduit plus
cette erreur, mais npm pack reste en échec. Aucun journal debug
détaillé n'avait été conservé. Verdict PACOTE_ADAPTED_REGRESSION.

## Diagnostic et adaptation du pont de flux — expérience 7

Le prototype remplace le pont Readable.fromWeb / pipe par une
itération asynchrone explicite sur le flux tar 8, écriture de Buffer
dans Minipass, attente de drain si nécessaire, terminaison explicite
et nettoyage. Il s'agit d'une hypothèse de correction à qualifier,
pas d'une cause racine déjà démontrée.

Les journaux npm sont capturés dans les caches isolés (16 KiB
maximum par commande en échec) avec statut de sortie et signal.
Le rapport conserve les traces détaillées ; la sortie CI en
présente la fin. Les deux archives sont désormais épinglées
par SHA-512, le hash tar étant celui observé dans la PR #405.

Une archive de fixture indépendante de npm pack permet de
tester l'installation même si la création d'archive échoue :
contenu, mode exécutable du bin, absence de conservation de
l'UID de l'archive, exclusion du lien symbolique et conversion
de .gitignore. Chaque arbre vise 17 contrôles (11 précédents
et 6 supplémentaires). Le témoin doit rester valide.

Ces contrôles ne constituent pas une qualification exhaustive
de l'extraction (notamment courses, limites et autres types
d'entrées), ni une preuve de sécurité de toute la fermeture.
Aucun code de production, verrou, garde ou exception de
quarantaine n'est modifié. Les résultats restent à examiner.

### Résultat de l'expérience 7

Le [workflow de la PR #408](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47219311838)
confirme le témoin à 17/17 et le prototype adapté à 11/17.
L'installation de l'archive indépendante et les cinq contrôles
d'extraction réussissent. npm pack échoue encore sans stack
explicite dans les journaux de l'arbre adapté.
Verdict PACOTE_ADAPTED_REGRESSION.

## Inspection des métadonnées npm — expérience 8

Le [code de npm 12.2.3](https://github.com/npm/cli/blob/cfd03796843cc9ae26c7034ab99bae6c002a4ba4/lib/utils/tar.js)
montre une seconde incompatibilité : getContents utilise tar.t
comme un flux Node et appelle end(tarball). L'API tar 8 attend
list({ input, onEntry }) et renvoie une promesse.
L'adaptation expérimentale attend désormais cette promesse,
en mode strict, avant les calculs des métadonnées et empreintes.
Les ancres de code restent contrôlées ; le témoin est inchangé.

Deux sondes indépendantes distinguent la création via pacote
et la lecture des métadonnées npm sur une archive locale connue.
Un watchdog borne les promesses non résolues et rapporte les
exceptions. Chaque arbre vise désormais 19 contrôles.
La migration de cette seconde interface est justifiée par
le code source ; sa capacité à résoudre le blocage reste à
confirmer par les résultats. Les limitations précédentes
restent valables, notamment patchedDependencies et les autres
consommateurs. Aucun changement de production ni levée de
quarantaine.

### Résultat de l'expérience 8

Le [workflow de la PR #409](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47220489285)
confirme 19/19 pour le témoin et 19/19 pour l'arbre adapté.
Le prototype non adapté réussit 5/19.
Verdict PACOTE_ADAPTED_SMOKE_PASS_REQUIRES_AUDIT.

## Qualification des consommateurs directs — expérience 9

Les usages de tar dans node-gyp 13.0.0 et libnpmdiff 9.0.5
sont adaptés dans l'arbre expérimental. Le pipeline node-gyp
conserve le transform SHA-256 et utilise une destination
asynchrone tar.extract avec les options existantes.
Le lecteur libnpmdiff attend les entrées, lit leurs octets et
préserve les filtres ; la création depuis node_modules collecte
les chunks du Web Stream.

Quatre sondes hors réseau couvrent le diff de répertoires,
le diff d'un package installé, l'installation locale de headers
synthétiques et le pipeline de téléchargement simulé avec
checksum correct puis incorrect et rollback. Le téléchargement
est simulé dans le processus de test ; aucune requête réseau
réelle n'est nécessaire. Les 23 contrôles visés par arbre
restent à confirmer en CI.

La compatibilité de ces scénarios ne suffira pas à valider
l'ensemble des consommateurs ni les options de sécurité.
patchedDependencies, reconstruction cohérente des sources et
manifestes, régénération du verrou, audit strict et qualification
OpenClaw/Parallel restent ouverts. Aucun changement de production,
publication ou levée de quarantaine.

### Résultat de l'expérience 9

Le [workflow de la PR #410](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47226768112)
confirme 23/23 contrôles pour le témoin et 23/23 pour le prototype
adapté. Le prototype non adapté réussit 6/13 contrôles exécutés.
Verdict PACOTE_ADAPTED_SMOKE_PASS_REQUIRES_AUDIT ; reconstruction
non effectuée, audit strict NOT_RUN et déploiement non approuvé.

## Migration du manifeste lors du packing — expérience 10

Le [contrat WriteEntry de tar 8.1.1](https://github.com/isaacs/node-tar/blob/v8.1.1/README.md#writeentry)
permet de construire une entrée à partir de métadonnées et d'un
corps en mémoire. Le prototype remplace exclusivement l'entrée
package.json de premier niveau par une copie sérialisée sans
patchedDependencies, conserve le mode et les options de création,
et refuse une entrée absente, dupliquée ou non régulière. Le
manifeste source n'est pas modifié. La nouvelle sonde vérifie le
contenu exact du manifeste original, le manifeste empaqueté,
les autres fichiers et un manifeste imbriqué non modifié.
Le témoin et le prototype adapté visent 24/24 contrôles.

Cette expérience couvre la suppression des métadonnées lors du
packing, pas l'intégralité des mécanismes de patch ou des API.
La reconstruction des sources et verrous, l'audit strict et la
qualification OpenClaw/Parallel restent obligatoires. Aucun
changement de production, publication ou levée de quarantaine.

### Résultat de l'expérience 10

Le [workflow de la PR #411](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47230013710)
confirme 24/24 pour le témoin et 24/24 pour le prototype adapté.
Le prototype non adapté réussit 6/14 contrôles exécutés.
Verdict PACOTE_ADAPTED_SMOKE_PASS_REQUIRES_AUDIT.

## Migration des sources amont — expérience 11

Le workflow npm Tar8 Source Migration récupère le commit npm
cfd03796843cc9ae26c7034ab99bae6c002a4ba4 et vérifie le verrou
Git d'origine. Les six adaptations fonctionnelles sont appliquées
aux sources suivies, dont les deux fichiers du workspace libnpmdiff.
Les quatre manifestes déclarent explicitement tar 8.1.1 ; aucune
règle d'override ne masque une incompatibilité. La CI vérifie la
liste exacte des fichiers modifiés et produit un patch de sources
ainsi que les empreintes avant/après, hors réseau.

Le verrou amont est préservé à ce stade. Les copies modifiées de
pacote et node-gyp devront être traitées comme des sources dérivées,
et non comme les artefacts intacts du registre : leur intégrité et
leur provenance doivent être régénérées. La résolution du graphe,
la génération du verrou, le packaging, les essais de la distribution
et l'audit strict restent ouverts. Le rapport interdit toute
assimilation de cette étape à un rebuild terminé. Aucun changement
au verrou de production, publication ou levée de quarantaine.

### Résultat de l'expérience 11

Le [workflow de la PR #412](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47231547171)
confirme les six migrations de code et les quatre manifestes.
Le verrou Git d'origine reste intact. Verdict
SOURCE_MIGRATED_LOCK_REGENERATION_REQUIRED. Les cinq workflows
sont réussis ; la PR est fusionnée dans main.

## Régénération du verrou expérimental — expérience 12

Les archives complètes de pacote 22.0.1 et node-gyp 13.0.0 sont
vérifiées contre les intégrités du verrou amont. Les fichiers à
modifier doivent correspondre octet pour octet aux préimages
revues de l'expérience 11. Les archives dérivées sont créées avec
métadonnées déterministes et une nouvelle intégrité SHA-512.
Le manifeste racine expérimental utilise des références file:
vers ces deux archives locales, sans override global.

Un bootstrap npm 12.2.3 épinglé est utilisé uniquement en CI pour
résoudre le verrou, avec les scripts désactivés et sans secrets
hérités. Cette résolution nécessite le registre ; la préparation
des sources reste hors réseau. Le contrôle final refuse les
intégrités d'origine réutilisées, les copies imbriquées des deux
consommateurs et les résolutions tar différentes de 8.1.1.
Le rapport recense les modifications du graphe et les empreintes.

Les références locales ne constituent pas encore un manifeste
portable de distribution. Le verrou doit être qualifié par
installation reproductible, packaging et vérification de la
fermeture réelle avant toute décision de déploiement. Aucun paquet
dérivé publié, aucun verrou de production modifié. Quarantaine
maintenue. Les résultats effectifs de cette expérience restent
à confirmer en CI.

### Résultat de l'expérience 12

Le [workflow de la PR #413](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47234907806)
confirme EXPERIMENTAL_LOCK_REGENERATED_REQUIRES_BUILD.
Aucun ajout au graphe, cinq entrées modifiées et trois supprimées :
@isaacs/fs-minipass, chownr et yallist. Les archives dérivées ont
une intégrité distincte de celle des archives amont. Le verrou
expérimental est désormais épinglé par SHA-512. Les cinq workflows
sont réussis et la PR est fusionnée dans main.

## Reconstruction du runtime npm — expérience 13

Le workflow npm Tar8 Distribution Rebuild reproduit la préparation
et la résolution précédentes et refuse toute dérive du verrou
épinglé ou des intégrités locales. L'installation du graphe de
production utilise le bootstrap tar 8 adapté, sans scripts de
cycle de vie ni secrets hérités. L'installation nécessite le
registre ; le packaging et la recette sont isolés du réseau.
Le bootstrap amont n'est employé que pour la résolution du verrou.

Le runtime reconstruit doit conserver les six empreintes de code
migré, les deux CLI npm/npx et l'unique tar 8.1.1. Le packaging
expérimental utilise npm pack et inclut les archives d'entrée
locales afin de ne pas perdre leur provenance. L'archive est
inspectée, extraite sans liens ni chemins non canoniques, puis
soumise aux 24 scénarios fonctionnels, avec échec bloquant en cas
de régression. Seules les preuves sont conservées par la CI.

Il ne s'agit pas encore d'une distribution approuvée pour le
registre ou Fedora : documentation générée, portabilité des
références locales, reproductibilité binaire, audit de la
fermeture et intégration OpenClaw/Parallel restent à qualifier.
Aucun changement du verrou de production, aucun paquet publié
et aucune levée de quarantaine. Résultats à confirmer en CI.

### Résultat de l'expérience 13

Le [workflow de la PR #414](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47236343958)
confirme la reconstruction d'une archive de 5 095 869 octets,
avec un unique tar 8.1.1 et 24/24 scénarios réussis sur le runtime
extrait. Verdict REBUILT_RUNTIME_SMOKE_PASS_REQUIRES_AUDIT.
Six workflows réussis, PR fusionnée dans main.

## Audit strict du runtime reconstruit — expérience 14

Deux empaquetages du même arbre doivent être identiques octet
pour octet. Ce contrôle ne démontre pas encore la reproductibilité
entre deux environnements ou reconstructions indépendantes.
L'inventaire des manifestes de l'archive extraite est rapproché du
verrou expérimental, y compris les liens de workspaces. Les noms
et versions exactes, dédupliqués, sont transmis à l'API Bulk
Advisory publique du registre npm par HTTPS. Les références file:
locales des consommateurs adaptés ne les excluent pas de l'audit :
leurs identités et versions amont sont conservées et interrogées.
L'identité npm elle-même est incluse ; aucun avis n'est supprimé
au motif d'une adaptation locale.

Un rapport invalide, une erreur réseau, une identité divergente,
une sévérité inconnue ou un avis high/critical bloque le workflow.
Aucune exception n'est appliquée. Les avis moins sévères restent
visibles pour revue. Inventaire, requête, réponse, empreinte de
l'archive et verdict sont conservés comme preuves de CI. L'audit
mesure les vulnérabilités connues du registre à la date du test,
non l'absence de défaut inédit dans les modifications locales.
La qualification OpenClaw/Parallel, l'audit de la fermeture
applicative, Fedora et la portabilité restent distincts. Aucune
publication ou modification du verrou de production, quarantaine
maintenue. Résultats à confirmer par la CI.

### Résultat de l'expérience 14

Le [workflow de la PR #415](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/47242383576)
confirme STRICT_ARCHIVE_AUDIT_PASS : 145 occurrences, 141 noms,
142 identités/version, zéro avis high/critical et zéro exception.
Quatre avis moderate restent à examiner : glob 13.0.6
(GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c), minimatch 10.2.5
(GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4).
Les 24 scénarios réussissent et deux empaquetages du même arbre
sont identiques. La PR a été fusionnée avec cinq workflows verts.

## Qualification de la fermeture OpenClaw/Parallel — expérience 15

Le verrou de production conserve npm 12.2.1 ; OpenClaw 2026.12.1
le déclare directement. L'expérience utilise un manifeste temporaire
avec npm 12.2.3 dérivé, référencé par un fichier local dont l'intégrité
est épinglée sur l'archive auditée de la PR #415, et un override npm
référençant cette dépendance racine. Elle conserve les versions
OpenClaw et Parallel et refuse toute dérive des entrées hors bundle
npm. Les autres overrides restent inchangés. Cette résolution est
une hypothèse à vérifier, pas une compatibilité déjà démontrée.

Le npm reconstruit résout le verrou et installe via npm ci, sans
scripts de cycle de vie, avec vérification stricte des moteurs.
Le bundle installé doit être identique octet pour octet à l'arbre
extrait audité (contenu des fichiers). Les manifestes installés sont
rapprochés du verrou ; toutes les identités verrouillées, y compris
les variantes optionnelles de plateforme, sont soumises à l'audit
strict sans exception avant exécution d'OpenClaw.
La recette hors réseau utilise un HOME et un état temporaires :
version CLI, setup baseline, validation config, lien local de
Parallel, activation et inspection runtime loaded/enabled.
Aucun service réel, accès Ollama, appel de modèle, qualification
Fedora ou installation native complète ne sont prétendus validés.
La portabilité et la reproductibilité entre builds indépendants
restent distinctes. Les résultats effectifs dépendent de la CI.
Le verrou de production et la quarantaine restent inchangés.
