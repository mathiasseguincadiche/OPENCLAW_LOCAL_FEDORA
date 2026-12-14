# Audit du code source et de la maturité — 27 octobre 2026

[← Documentation](README.md) · [État](../STATUS.md) · [Essai Live USB](LIVE_USB_FEDORA45_PREQUALIFICATION.md)

**Périmètre historique :** cet audit décrit la révision du 27 octobre 2026, pas l'état actif de l'atelier. Les références à l'ancienne interface et à la route cloud sont conservées comme constats datés. Pour l'installation et les limites actuelles, consulter [STATUS](../STATUS.md), la [recette globale](RECETTE_GLOBALE.md) et les audits ultérieurs.

## Verdict

**Le socle est cohérent et suffisamment construit pour une campagne d'essais, mais la fiabilité quotidienne de l'atelier n'est pas encore démontrée.** Des défauts de maintenance, de gestion des erreurs et de consentement cloud restent à corriger avant une réception complète.

Le contrôle Live USB existant permet la **préqualification matérielle** de Fedora 45 / GNOME 51. Il n'installe et ne teste ni OpenClaw, ni Qwen, ni Open WebUI. Un résultat favorable de ce contrôle ne vaut pas réception de l'application.

## Référence et méthode

Audit de `main` au commit `9e6322b13a9af2d84baaf51b279e81919b73f94f` (fusion de la PR #155), inventaire de 337 fichiers suivis. Revue par domaines des modules Python, scripts Bash, plugin OpenClaw, fonctions WebUI, configuration, CI et documentation. Les fichiers générés de verrou sont contrôlés par leurs validateurs et inventaires ; il ne s'agit pas d'une vérification manuelle ligne par ligne de chaque dépendance tierce.

Les constats combinent lecture du code, vérification des flux entre composants et reproductions isolées sur données synthétiques. Aucun disque utilisateur n'a été monté ou formaté, aucune installation Fedora n'a été réalisée et aucun modèle ni fournisseur cloud n'a été sollicité.

La présente modification publie l'audit et remet la documentation en cohérence. **Elle ne corrige pas les défauts fonctionnels répertoriés ci-dessous.**

## Couverture de la revue

| Domaine | Fichiers de la référence | Points examinés |
| --- | --- | --- |
| Application `src/` | 81 | 78 modules Python et interface HTML/CSS/JS : projets, chat, outils, cloud, documents, maintenance |
| Scripts `scripts/` | 36 | Installation, précontrôles, services, stockage, versions, sauvegarde, reprise et désinstallation |
| Plugins `plugins/` | 5 | Outils OpenClaw et fonctions Open WebUI ; commandes et permissions |
| Configuration `config/` | 29 | Plateforme, modèles, versions, politiques, stockage et verrous de dépendances |
| Consignes `agents/` | 25 | Sept rôles, contrats communs et limites d'action |
| Tests `tests/` | 89 | Contrats, cas de régression et lacunes révélées par les reproductions |
| Documentation `docs/` | 51 | Parcours, commandes, versions, preuves et distinction Live/installation |
| GitHub `.github/` | 7 | CI, analyses, droits des workflows et présentation ; 14 autres fichiers à la racine |

La revue couvre l'ensemble des domaines du dépôt. Elle ne certifie pas l'absence de
bugs dans chaque ligne ou composant tiers ; elle recherche surtout les défauts qui
compromettent l'objectif d'un atelier personnel fiable sur cette machine.

## Ce qui est solide

- **Architecture adaptée à l'objectif.** Deux routes d'inférence, sept spécialités,
  un moteur de projet partagé par les interfaces et une génération à la fois.
  Le cloud n'est pas un repli caché du modèle local.
- **Installation encadrée.** Précontrôle autonome avant installation des paquets,
  Python IA isolé en 3.13, versions exactes, scripts npm désactivés et artefacts
  vérifiés. Les RPM Fedora et les extras de développement ont des limites distinctes.
- **Stockage commun.** Le contrat EXT4 impose un `/data` distinct du système,
  contrôle les chemins et les liens, et fournit les préconditions des services.
  Aucun partitionnement ni formatage automatique n'est demandé au programme.
- **Pouvoirs des agents limités.** Pas de terminal libre ni d'écriture native sur
  l'hôte. Le worker vérifie les sorties prévues et collecte les fichiers ; les
  entrées et snapshots sont gardés avant/après les appels.
- **Validation humaine.** Les commandes de contrôle sont interprétées hors modèle ;
  les projets ont des étapes, confirmations, audits distincts et approbation finale.
  Le lien entre les audits et les fichiers livrés doit toutefois être renforcé (A05).
- **Surfaces locales.** Bridge/cloud sur loopback avec Host et Bearer ; écritures
  du tableau protégées par Origin, téléchargements bornés et en-têtes de protection.
  Ce modèle vise un poste personnel, pas l'isolation entre plusieurs utilisateurs
  ou processus locaux hostiles.
- **Cloud contrôlé.** Clé fournisseur côté serveur, liste blanche des paramètres,
  pas de proxy/redirection arbitraire, scan récursif du contenu sortant et journal
  budgétaire synchronisé. Deux défauts de récupération restent ouverts (A10/A11).
- **Documents et sauvegardes.** Markdown canonique, exports PDF/DOCX/ODT sans
  ressource externe, ODT borné, provenance et empreintes. Sauvegarde SQLite via
  son API, manifeste d'intégrité et restauration vers un dossier vide ; la
  cohérence de l'ensemble sauvegardé reste à garantir pendant une activité (A04).

## Défauts et priorités

**P1** : traiter avant une installation complète considérée fiable ou avant
l'activation du parcours concerné. **P2** : défaut à corriger pour la réception
quotidienne et la récupération après incident. Ces priorités expriment l'impact
dans ce projet ; elles ne sont pas toutes des vulnérabilités exploitables à distance.

| ID | Priorité | Constat | État dans cette révision |
| --- | --- | --- | --- |
| A01 | P1 | Avis de sécurité dans le verrou npm actuel | **Traité** après l'audit : élevées 6 → 1 résiduelle ; [revue du 2 novembre](audits/2026-11-02/README.md) |
| A02 | P1 | Désinstallation sans état OpenClaw géré explicite ni arrêt confirmé | **Corrigé** après l'audit ; régression `tests/test_uninstall_gateway.py` |
| A03 | P1 | Accord cloud pouvant viser le projet précédent après réponse tardive | **Corrigé** après l'audit ; régression `tests/test_dashboard_cloud_race.py` |
| A04 | P2 | Sauvegarde/réparation sans exclusion du worker | **Corrigé** après l'audit ; régression `tests/test_maintenance_lock.py` |
| A05 | P2 | Fichiers modifiés après audit acceptés en livraison | **Corrigé** après l'audit ; régression `tests/test_project_engine.py` |
| A06 | P2 | CLI OpenClaw non trouvé par certaines commandes dans un terminal neuf | **Corrigé** après l'audit ; régression `tests/test_fresh_terminal_cli.py` |
| A07 | P2 | Purge partielle avant échec sur les droits des modèles | **Corrigé** après l'audit ; régression `tests/test_lifecycle.py` |
| A08 | P2 | Timeout non traité et traitement chat restant « en cours » | **Corrigé** après l'audit ; régression `tests/test_background_failures.py` |
| A09 | P2 | Fichier temporaire abandonné bloquant les reprises | **Corrigé** après l'audit ; régression `tests/test_daily_worker.py` |
| A10 | P2 | Liste privée illisible traitée comme liste vide | **Corrigé** après l'audit ; régression `tests/test_cloud_privacy.py` |
| A11 | P2 | Journal budgétaire tronqué non récupéré avant le prochain append | **Corrigé** après l'audit ; régression `tests/test_cloud_budget.py` |
| A12 | P2 | Lecteur Office des projets autorisant les entités XML internes | **Corrigé** après l'audit ; régression `tests/test_office_intake_xml.py` |
| A13 | P2 | Installation complète depuis Live non supportée, mais sans garde explicite | **Corrigé** le 10 décembre 2026 ; régressions `tests/test_live_install_guard.py` et `tests/test_storage.py` |

### A01 — Dépendances npm : les empreintes ne remplacent pas une revue de sécurité

Le contrôle `npm audit --package-lock-only --ignore-scripts --json` sur
[le verrou](../config/npm-runtime/package-lock.json) retourne **10 entrées :
7 élevées, 3 modérées, aucune critique**. Il comprend des dépendances indirectes
et une entrée d'effet agrégé sur OpenClaw ; ce ne sont pas dix failles distinctes.
Le résultat contient 26 identifiants d'avis distincts. [Résultat brut daté](audits/2026-10-27/npm-audit.json).

| Entrée | Versions présentes dans le verrou | Niveau agrégé |
| --- | --- | --- |
| `@modelcontextprotocol/sdk` | 1.31.0 | Élevé |
| `body-parser` | 2.3.0 | Élevé |
| `brace-expansion` | 5.0.9 et 5.0.12 | Élevé sur la version affectée |
| `fast-uri` | 3.1.8 | Modéré |
| `http-cache-semantics` | 4.2.0 | Élevé |
| `ip-address` | 10.5.0 et 10.7.4 | Modéré sur la version affectée |
| `openclaw` | 2026.10.4 | Élevé par dépendances |
| `postcss-selector-parser` | 7.1.4 | Modéré |
| `undici` | 6.28.0 et 8.11.2 | Élevé |
| `zod` | 4.6.5 | Élevé |

Exemples vérifiés dans la base publique : [isolation des tâches MCP](https://github.com/advisories/GHSA-22jm-h49p-29qw),
[épuisement mémoire Zod](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5) et
[erreur WebSocket Undici](https://github.com/advisories/GHSA-rfgv-xxqx-mfg5).
Les conditions d'exploitation de chaque dépendance doivent être rapprochées des
fonctions réellement activées. L'écoute locale et les outils désactivés réduisent
certaines expositions ; ils ne démontrent pas l'inaccessibilité de tous les chemins.

**À faire :** revoir les versions corrigées, régénérer les verrous et empreintes,
puis repasser les quatre contrôles OpenClaw natifs. npm propose notamment
OpenClaw 2026.10.8 ; cela reste une suggestion du registre, **pas une version
qualifiée pour cet atelier**. Aucun `npm audit fix` ni changement de version n'a
été appliqué. Ajouter un contrôle complet des dépendances existantes : Dependency
Review sur les changements d'une PR ne suffit pas pour un verrou ancien inchangé.

**Traitement postérieur à l'audit (2 novembre) :** un nouveau scan du même verrou relevait
41 entrées, dont 6 élevées. OpenClaw et Parallel passent à **2026.10.5**, avec trois
correctifs de même série imposés (`undici` 8.12.3, `zod` 4.6.7, `npm` 12.2.1). Ces
correctifs sont déclarés dans `runtime_versions.yaml` et contrôlés par le validateur de
verrous. Résultat : **1 alerte élevée résiduelle**, `undici` embarqué dans `npm`, sans
version corrigée publiée. Les 35 modérées viennent surtout des copies embarquées et de
`minimatch` 10 (correctif en version majeure, non qualifié). Les quatre contrôles natifs
OpenClaw et un `npm ci --engine-strict` avec le Node.js de Fedora 45 sont exécutés en
CI. Cette vérification a révélé un défaut d'installation antérieur : `00_bootstrap.sh`
installait Node 22, le `nodejs` par défaut de Fedora 45, refusé par OpenClaw. Le script
installe désormais `nodejs24`. OpenClaw reste en 2026.10.5, car les versions 2026.10.6 et
suivantes exigent Node ≥ 24.22.1, absent de Fedora 45. Détail et résidus :
[revue du 2 novembre](audits/2026-11-02/README.md). Le contrôle périodique de l'ensemble
des dépendances reste à ajouter.

### A02 — Désinstallation : arrêter la bonne instance avant tout effacement

Dans [10_uninstall.sh, ligne 37](../scripts/linux/10_uninstall.sh#L37), les appels
`gateway stop/uninstall` dépendent de `command -v openclaw`, n'initialisent pas
`OPENCLAW_STATE_DIR` et ignorent leurs erreurs. Le runtime est pourtant géré sous
`/data/IA/Openclaw/state/openclaw`. La suppression des workspaces et du Python
peut ensuite continuer sans arrêt confirmé du Gateway attendu.

**À faire :** utiliser le binaire et l'environnement gérés, vérifier l'arrêt du
service concerné, puis seulement nettoyer. Tester un PATH neuf, un état OpenClaw
par défaut distinct et un échec d'arrêt. Aucun autre service réel n'a été arrêté
pendant cet audit.

**Correction postérieure à l'audit :** `claw_uninstall_gateway` (bibliothèque
`scripts/linux/lib/runtime.sh`) utilise le CLI géré `~/.openclaw/bin/openclaw` avant le
PATH hérité, force `OPENCLAW_STATE_DIR` vers l'état géré et retire `OPENCLAW_CONFIG_PATH`.
Elle confirme l'arrêt (systemd inactif et port du Gateway muet) avant de retirer la
définition du service. Les services WebUI, bridge, voix et tableau de bord installés
doivent aussi s'arrêter. Tout échec interrompt la désinstallation avant la première
suppression. Les scénarios avec HOME temporaire et commandes simulées couvrent : PATH
neuf, état par défaut distinct, service encore actif, refus systemd, port occupé, échec
de retrait et absence d'installation. Aucun service réel n'est sollicité.

### A03 — Projet actif et autorisation cloud : rejeter les réponses périmées

[dashboard.js, ligne 618](../src/clawfedora/web/dashboard.js#L618) ne vérifie pas
la séquence d'ouverture après l'attente de `/api/cloud`. Ouvrir A puis B et
recevoir les réponses dans l'ordre B puis A fait apparaître un contrôle A dans
l'éditeur B. Son bouton envoie encore `project_id=A` pour autoriser ou révoquer.

Une première reproduction utilise le vrai corps `renderCloud`, deux promesses
contrôlées et un DOM minimal. Une seconde utilise le dashboard complet dans Edge :
l’éditeur affiche « Projet Beta », la case est cochée et le bouton cliqué, mais le
POST observé contient `project_id=alpha-project`. Les API sont simulées, aucun
appel cloud réel et aucune erreur JavaScript observée. Les gardes existants de `loadProject`
et de recherche ne couvrent pas ce sous-composant.

**À faire :** vérifier l'identité et la séquence après chaque attente et avant
chaque action, afficher le nom du projet dans l'accord et couvrir aussi révocation
et erreurs tardives par un test navigateur.

**Correction postérieure à l'audit :** `renderCloud` mémorise la séquence d'ouverture
et le projet ; une réponse ou une erreur tardive d'un autre projet n'est plus affichée,
et chaque clic (accord ou retrait) revérifie le projet ouvert avant tout envoi. Le
panneau et la case d'accord nomment le projet concerné. Le scénario
[dashboard_cloud_race.mjs](../tests/js/dashboard_cloud_race.mjs) exécute le vrai
`dashboard.js` sous Node avec un DOM minimal et des réponses simulées : ordre B puis A,
contrôle périmé cliqué, retrait périmé et erreur tardive. Il échoue sur la version
auditée (POST `project_id=alpha` depuis l'éditeur de Beta) et réussit après correction.

### A04 — Sauvegarde et réparation : garantir une vue cohérente

[create_backup, ligne 324](../src/clawfedora/lifecycle.py#L324),
[08_backup_restore.sh](../scripts/linux/08_backup_restore.sh) et
[09_repair.sh, ligne 29](../scripts/linux/09_repair.sh#L29) ne prennent pas le
verrou global du worker. Une archive est effectivement créée alors que le verrou
est déjà détenu sur des données temporaires. SQLite reste cohérent
individuellement ; projets, état et workspaces peuvent correspondre à des instants
différents. La réparation peut modifier la configuration pendant une génération.

**À faire :** garder le verrou pendant l'opération complète et réutiliser
correctement le descripteur hérité lors d'un upgrade. Tester le refus sans
mutation pendant chat, tâche et audit. L'ancienne affirmation documentaire que
toutes ces opérations refusent une génération a été corrigée dans cette PR.

**Correction postérieure à l'audit :** `maintenance_lock` impose le verrou du worker à la sauvegarde. Il réutilise le descripteur 9 d'un script parent qui détient déjà le verrou (`12_upgrade`, `09_repair`, `14_cloud`). `08_backup_restore.sh backup` et `09_repair.sh` prennent le verrou avant toute étape. Une sauvegarde demandée pendant un chat, une tâche ou un audit est refusée (`BACKUP_RESULT=REFUSED`).

### A05 — Livraison : relier les verdicts aux octets réellement livrés

[review_project, ligne 827](../src/clawfedora/project_worker.py#L827) conserve
`snapshot_files`, mais [package_project, ligne 751](../src/clawfedora/project_engine.py#L751)
ne compare pas cet inventaire aux fichiers actuels. Après deux vrais parcours
d'audit avec réponses simulées `PASS`, modifier un livrable en état `PACKAGING`
puis appeler `project_ui.complete` permet encore d'atteindre `COMPLETE`.

La confirmation humaine et le verrou restent présents : le défaut concerne une
modification antérieure à la livraison, notamment une édition manuelle sur disque,
pas un contournement démontré de toutes les confirmations.

**À faire :** sceller l'inventaire pertinent des livrables et du plan dans les
verdicts, le vérifier aux transitions et au packaging, et invalider les audits
périmés. Tester modification, ajout et suppression ; distinguer les fichiers de
suivi légitimement créés après audit.

**Correction postérieure à l'audit :** `store_verdict` scelle dans chaque verdict l'empreinte SHA-256 de `deliverables/`, `diagrams/` et du plan. Les transitions REVIEW, PACKAGING et COMPLETE, ainsi que l'emballage, refusent tout fichier modifié, ajouté ou supprimé depuis l'audit, et tout verdict sans inventaire scellé. Le message renvoie vers la reprise approuvée, qui refait les audits. Les fichiers de suivi (`evidence/`, `history/`, `project.json`, manifeste de package) restent hors du périmètre.

### A06 — Terminal neuf : retrouver le binaire installé

[06_install.sh, ligne 71](../scripts/linux/06_install.sh#L71) ajoute
`~/.openclaw/bin` au PATH de son propre processus. Aucun profil shell ne rend cet
ajout persistant. [collect_health, ligne 120](../src/clawfedora/lifecycle.py#L120)
cherche d'abord le CLI dans le PATH hérité et [09_repair.sh, ligne 39](../scripts/linux/09_repair.sh#L39)
fait de même. Une installation peut donc fonctionner via ses services mais échouer
au diagnostic ou à la réparation dans un nouveau terminal Fedora.

**À faire :** résoudre le chemin géré ou initialiser un environnement commun aux
commandes ; tester avec HOME temporaire et PATH minimal. Ne pas demander à
l'utilisateur de deviner un export permanent pour masquer le défaut.

**Correction postérieure à l'audit :** `core_config.openclaw_path` (côté Python) et `claw_openclaw_bin` (côté shell) cherchent d'abord `~/.openclaw/bin`, puis le PATH hérité. Le diagnostic, `09_repair.sh` et `03_configure_openclaw.sh` les utilisent. Aucun profil shell n'est modifié.

### A07 — Purge : vérifier les droits avant la première suppression

[11_daily_profile.sh, ligne 55](../scripts/linux/11_daily_profile.sh#L55) confie les
modèles à `ollama:ollama` en mode 0750. [cleanup_managed, ligne 431](../src/clawfedora/lifecycle.py#L431)
efface d'abord des données utilisateur avant de tenter `rmtree(models)` comme
utilisateur normal. Un refus d'accès simulé dans `/tmp` déclenche `PermissionError`
alors que projets et état ont déjà été supprimés.

**À faire :** contrôler toutes les permissions avant mutation, arrêter Ollama,
définir une suppression privilégiée strictement bornée et décrire exactement ce
qui reste. Les sources, sauvegardes et certaines données runtime ne sont pas une
purge totale du répertoire. La reproduction n'a pas créé de compte Ollama ni
modifié les droits du vrai disque.

**Correction postérieure à l'audit :** `cleanup_managed` vérifie les droits sur toutes les cibles avant la première suppression. `10_uninstall.sh --purge-data` procède en trois temps : vérification complète à blanc, arrêt prouvé d'Ollama puis suppression `sudo` limitée à `models/ollama`, et enfin purge utilisateur. Ce qui reste est affiché (`CLEANUP_KEEPS`) et décrit dans la fiche 09.

### A08 — Délais dépassés : terminer les traitements en erreur visible

[chat_run.py, ligne 117](../src/clawfedora/chat_run.py#L117) ne prend pas en charge
`subprocess.TimeoutExpired`, que le runner peut émettre. Injecter cette exception
termine le thread mais laisse `chat-jobs` à `running` et `!etat` annonce encore
« en cours », même avec verrou libre. Des traitements du dashboard et du bridge
présentent la même lacune ; le worker de tâches couvre déjà une partie des timeouts.

**À faire :** traiter explicitement les délais dépassés, enregistrer un état
terminal et reconnaître les travaux interrompus après redémarrage. Tester chat,
proposition, audit et reprise, en vérifiant l'arrêt effectif de l'inférence avant
de libérer un verrou ; ne pas confondre délai HTTP et arrêt réel du modèle.

**Correction postérieure à l'audit :** les traitements en arrière-plan du chat
(`chat_run`, brouillons `chat_flow`) et du tableau de bord (`_prepare`, `_run`)
enregistrent désormais un état terminal pour **toute** exception, y compris
`TimeoutExpired` et les erreurs inattendues, avec un message commun
(`failure_message`) qui nomme le délai dépassé. Un traitement chat resté `running`
sans fil actif (redémarrage, arrêt brutal) est affiché « interrompu » au lieu
d'« en cours ». Les réponses du bridge transforment un délai dépassé en 409 lisible
et libèrent le verrou. Limite connue : `subprocess.run` arrête le processus
`openclaw agent` à l'expiration, mais l'arrêt de la génération déjà transmise à
Ollama n'est pas démontré ; il reste à mesurer sur le PC avec le chantier du vrai
arrêt.

### A09 — Collecte interrompue : récupérer le staging

[_collect, ligne 414](../src/clawfedora/project_worker.py#L414) crée un nom fixe
`*.worker-tmp` avec ouverture exclusive. Après une coupure avant `replace`, ce
fichier peut subsister. Deux appels successifs du vrai collecteur avec un temporaire
partiel précréé échouent tous deux avec `FileExistsError`.

**À faire :** staging par tentative, nettoyage contrôlé et promotion récupérable ;
tester une coupure après création et entre deux fichiers. Préserver les anciennes
sorties et ne pas consommer des tentatives sans signaler la cause.

**Correction postérieure à l'audit :** chaque sortie est préparée sous un nom temporaire unique par tentative (`mkstemp`, `fsync`). Les temporaires laissés pour la même sortie, ancien nom fixe compris, sont retirés sous le verrou du worker. Toutes les sorties sont préparées avant la première promotion : un échec en cours de préparation laisse les anciennes sorties intactes.

### A10 — Confidentialité : ne pas perdre silencieusement une règle configurée

`PrivacyFilter._terms` (`cloud_privacy.py`, supprimé depuis avec le code cloud) transforme
un `OSError` en liste vide. Une liste contenant un nom interne synthétique le bloque ;
la remplacer par un répertoire supprime silencieusement cette protection au scan
suivant. Les détecteurs génériques de secrets continuent à fonctionner.

**À faire :** distinguer une liste optionnelle absente d'une liste configurée
illisible ou non régulière, refuser le cloud dans le second cas et tester la
relecture après remplacement/erreur. Aucun contenu n'a été envoyé au fournisseur.

**Correction postérieure à l'audit :** une liste absente reste facultative. Une liste présente mais illisible (fichier non régulier, droits, encodage) ou contenant un motif `re:` invalide produit le constat `denylist_unreadable` : la requête est refusée avant tout envoi, avec la correction à faire. Une fois la liste réparée, elle est relue normalement.

### A11 — Budget : réparer une écriture tronquée avant le prochain ajout

`cloud_budget.py` (supprimé depuis avec le code cloud) ignore
un dernier fragment JSON incomplet à la lecture, puis ajoute la réservation suivante
directement derrière. Le `summary()` suivant échoue `BudgetRefused` : un crash
peut laisser démarrer un appel de reprise avant de bloquer les suivants.

**À faire :** récupérer la fin de journal sous verrou avant tout append, conserver
les réservations complètes et tester plusieurs cycles après coupure. Le test
existant ne relit pas entre le nouvel ajout et une autre corruption. Ce constat
prouve un défaut de récupération ; il ne prouve pas une dépense illimitée.

**Correction postérieure à l'audit :** sous le verrou du journal, avant chaque ajout, un enregistrement complet qui a seulement perdu son retour à la ligne est conservé, pour que le pire cas reste compté. Un fragment incomplet est retiré et gardé dans `<journal>.recovered` (0600). Plusieurs coupures successives sont testées.

### A12 — Import Office : appliquer le même durcissement XML aux projets

[_office_extract, ligne 230](../src/clawfedora/project_intake.py#L230) utilise le
lecteur XML standard, alors que chat et ODT emploient `defusedxml`. Un document
DOCX synthétique avec une entité interne bénigne est accepté et son texte développé.
Le plafond de texte extrait intervient après le parsing.

**À faire :** réutiliser le lecteur défensif déjà présent, refuser DTD/entités et
borner les entrées XML. Conserver les limites ZIP. Expat possède déjà des protections
d'amplification : aucune exfiltration, lecture externe, macro ou exécution de code
n'a été démontrée par cette reproduction.

**Correction postérieure à l'audit :** `_office_extract` utilise `defusedxml` avec
`forbid_dtd`, `forbid_entities` et `forbid_external`, comme le chat et l'ODT. Un document
avec DTD ou entité est refusé et marqué `UNREADABLE` avec sa raison, sans aucun texte
développé. Deux plafonds de contrat, `office_max_xml_member_bytes` (32 Mio) et
`office_max_xml_total_bytes` (128 Mio), validés par `clawfedora validate`, sont vérifiés
sur les tailles déclarées **avant** décompression et parsing. Les limites ZIP existantes
sont conservées. Une partie XML mal formée n'est plus ignorée en silence : elle figure
dans `skipped_xml_members` de l'index.

### A13 — Live USB : refuser explicitement un parcours non supporté

Le [précontrôle d'installation](../scripts/validation/preinstall_host.py#L44)
contrôle la plateforme et `/data`, mais pas les marqueurs `rd.live.image` ou
`root=live:`. Une session Live finale satisfaisant les autres critères pourrait
donc écrire un runtime persistant sur `/data`, avec paquets, comptes et services
restant dans un système temporaire.

**À faire :** refuser ce mode dans l'installateur tant qu'un vrai parcours Live
persistant n'est pas conçu et qualifié. Le [script de préqualification Live](../scripts/linux/16_live_usb_preflight.sh)
reste adapté à l'observation sans installation. Aucun contournement du précontrôle
ni essai d'installation Live n'a été réalisé pendant cet audit.

**Corrigé le 10 décembre 2026.** `claw_is_live_session` (bibliothèque `runtime.sh`)
lit `/proc/cmdline` avec les mêmes marqueurs que la préqualification Live.
`00_bootstrap.sh --apply` refuse une session Live avant tout appel à `dnf` ou `sudo`,
et le précontrôle ajoute la ligne bloquante `not-live`. Contrôlé en CI sur des lignes
de démarrage simulées ; aucun essai sur une vraie session Live.

## Vérifications exécutées et limites des preuves

| Vérification | Résultat | Ce que cela ne prouve pas |
| --- | --- | --- |
| Suite locale Python 3.13.17, après adaptation documentaire | **1 105 réussis**, 37 avertissements, couverture **85,77 %** | Qualité des réponses ou réception Fedora |
| Ruff, mypy, validation des contrats, syntaxe Bash, ShellCheck | Réussis ; 78 modules contrôlés par mypy | Absence de défaut logique ou de risque tiers |
| Vérification des verrous | 23 paquets Python, 2 build, 21 voix ; 413 npm hachés et 150 embarqués | Innocuité des versions ainsi verrouillées |
| CI après fusion #155 | [Dix jobs réussis](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/40119337966), quality : 1 104 tests, 85,80 % | Couverture des nouveaux cas de panne découverts |
| CodeQL après fusion #155 | [Réussi](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/40119338118) | Certification de sécurité ou d'exploitation |
| Avis Python de production | [23 versions, aucun avis connu retourné](audits/2026-10-27/python-audit.json) via `pip-audit --disable-pip --no-deps` | Paquets voix/build, RPM, image WebUI ou absence de faille inconnue |
| Avis npm | [10 entrées signalées](audits/2026-10-27/npm-audit.json), 7 élevées/3 modérées | Exploitabilité démontrée dans cette configuration |
| README rendu en navigateur | Grand écran 1280 et mobile 390 px, sans débordement horizontal global | Rendu exact de GitHub ou fonctionnement de WebUI |

La première tentative locale de tests ne pouvait pas créer les sockets loopback
dans l'environnement restreint de l'audit. Elle n'a pas servi de résultat logiciel :
la suite complète a été relancée avec cet accès local et a réussi. Les avertissements
restants comprennent des connexions SQLite non fermées dans les tests ; les traiter
en maintenance sans les confondre avec un échec de réception sur le PC.

Les scans de dépendances sont des instantanés du **27 octobre 2026**. Aucun scan
de l'image WebUI effectivement tirée, des RPM du futur poste ou de toutes les
options d'OpenClaw n'a été effectué. Les mises à jour de versions doivent conserver
les essais natifs et les verrous ; un résultat vert antérieur n'est pas réutilisable
comme preuve de leur compatibilité après modification.

## Ce qui manque, ce qu'il faut ajouter, ce qu'il faut retirer

### Ajouter en priorité

1. Les corrections A01–A13 avec des régressions qui reproduisent les scénarios,
   particulièrement le changement rapide de projet, l'arrêt raté d'un service,
   les timeouts, les coupures d'écriture et la modification après audit.
2. Une réception de bout en bout sur une installation de test : chat local,
   fichiers réels, petit projet jusqu'à livraison, pause/reprise, redémarrage,
   sauvegarde puis restauration et reprise des services sur une copie.
3. Une revue périodique des avis sur l'ensemble des dépendances déjà présentes,
   et une qualification du fournisseur avant tout essai cloud : dossier public,
   accord explicite, limite de clé et facture/coût observés.
4. Une visibilité sur l'espace pris par les snapshots de tâches et d'audits, puis
   une politique de rétention explicite ; ne pas supprimer les preuves au hasard.

### Garder facultatif ou différer

- **Streaming et vrai arrêt :** utiles pour le confort d'un chat, mais le canary
  local Mentor n'établit pas l'arrêt du modèle. Le bouton Stop actuel coupe
  l'affichage ; la pause projet est coopérative. Réception séparée avant extension.
- **32K :** configuration prévue, capacité GPU à mesurer. Le contrôle court ne
  certifie pas le contexte proche de sa limite.
- **Voix, vision et file persistante :** les laisser derrière une réception
  volontaire ; ne pas multiplier services, agents ou modèles avant la stabilité.
- **Qualité pédagogique :** mesurer des conversations réelles, avec la grille
  existante, plutôt que déduire une qualité du nombre de tests.

### Retirer ou simplifier

- Les recettes d'installation dupliquées dans le README et le guide de découverte :
  leur déplacement vers le guide opérationnel a été fait dans cette PR.
- Les affirmations de refus automatique de toute maintenance et de purge complète :
  corrigées dans la documentation, sans prétendre corriger le code.
- Les anciennes versions et anciens chemins dans les pages actives : version SSE,
  métadonnées `/data` et référence de CI actualisées. Les archives gardent leurs URLs.
- Les petits libellés trompeurs du code, par exemple `6 managed` alors que sept (corrigé avec A06)
  workspaces sont vérifiés (`lifecycle.py:158`), restent à nettoyer dans un correctif.
  Ce point ne retire pas un agent et ne justifie pas à lui seul un blocage.
  `chat_flow.py:40–41` affiche aussi encore « le chat le pilotera plus tard » pour
  un plan approuvé, alors que `!lancer` existe ; ce texte atteint les prochaines
  étapes de l’interface et doit être actualisé.

Aucun motif trouvé pour supprimer ODT, les sept rôles, les contrôles humains ou
le stockage dédié. Le projet a déjà une offre fonctionnelle large ; la priorité
est sa fiabilité et sa qualification, pas l'ajout d'un troisième moteur.

## Campagne matérielle et décision de maturité

| Étape | Ce qu'elle établit | Verdict possible |
| --- | --- | --- |
| Live USB Fedora 45 / GNOME 51 | UEFI, B580/xe, bureau, affichage, réseau, audio et premier cycle veille | Matériel préqualifié, installation non autorisée par le script |
| Installation de test, après corrections | Paquets, droits, montage, services persistants, compte WebUI, réponse locale | Premier usage applicatif reçu |
| Projet et récupération | Livraison reliée aux audits, reprise après erreur, restauration cohérente | Candidat à l'usage quotidien |
| Cloud, si souhaité | Accord sur le bon projet, refus secrets, coût et limite fournisseur | Route hybride reçue sur un exemple borné |

**Situation de Fedora vérifiée le 27 octobre :** la publication finale a été
refusée le 22 octobre et la cible reportée au 3 novembre, sous réserve de décision
ultérieure. Le [compte rendu officiel](https://meetbot.fedoraproject.org/meeting_matrix_fedoraproject-org/2026-10-22/f45-final-go-no-go-meeting.2026-10-22-17.00.html)
fait foi ; ne pas prendre le seul numéro 45 dans `os-release` comme preuve d'une
ISO finale officiellement publiée.

**Décision :** accord pour préparer l'observation matérielle Live en respectant
le protocole ; pas encore de déclaration « prêt et fiable au quotidien » pour
l'atelier complet. Les corrections identifiées puis les preuves réelles décideront
de cette maturité. Pour essayer l'application avant de remplacer le système
actuel, une installation Fedora sur un support dédié serait une campagne distincte
à préparer ; aucune recette Live éphémère complète n'est actuellement qualifiée.
