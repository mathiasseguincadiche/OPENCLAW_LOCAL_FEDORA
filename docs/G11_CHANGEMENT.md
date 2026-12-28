
[← Guide](GUIDE.md) · [Architecture G11](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Résultats G11-2](validation/G11_2_RESULTATS.md)

# Suivre les conséquences d’un changement

Le dossier de changement conserve ce qui doit être relu après une modification technique, les décisions prises et les preuves de leur contexte. Il ne met à jour aucun document et ne publie rien à ta place.

**État du lot :** G11-2 est soumis à contre-audit dans sa pull request. G11-3 (missions de mise à jour) et G11-4 (publications) ne sont pas implémentés. La réception sur Fedora et les essais avec les vrais comptes restent `NOT_RUN`.

## Où sont les données ?

Dans le projet de référence, jamais dans une base externe :

| Fichier | Contenu |
| --- | --- |
| `context/changes/chg-….json` | Dossiers lisibles, décisions, historique et clôture |
| `context/documentary-map.json` | Carte documentaire privée et correspondance des livrables |
| `context/change-state.json` | Dernière référence réellement analysée, reprise et fraîcheur connue |
| `context/change-snapshots/` | Instantanés locaux nécessaires aux livraisons analysées |

Le schéma est celui de la [section 10 de l’architecture](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#10-modèle-de-données). Les écritures utilisent un fichier temporaire privatif, synchronisé puis renommé atomiquement. Pour synchroniser le répertoire, le temporaire normalisé doit rester sous le parent visé et son parent résolu doit être exactement celui-ci ; le descripteur est ouvert avant la promotion et fermé dans tous les cas. Un verrou local sérialise les décisions. Les limites sont 100 dossiers par projet et 200 conséquences par dossier ; au-delà, l’opération est refusée sans coupe silencieuse.

Un seul dossier reste ouvert par projet et par dépôt. Les références suivantes l’alimentent. Après clôture, le fichier devient une preuve en lecture seule ; une évolution ultérieure ouvre un nouveau dossier dont la base est l’arrivée précédente.

## Ce qui déclenche une analyse

- une livraison seulement après le passage effectif du projet à `COMPLETE` ;
- une actualisation GitHub approuvée puis enregistrée par `clawfedora-github-refresh`, dans un terminal : cette étape n'a pas encore de commande OpenClaw ;
- `/changement analyser` pour une demande manuelle ;
- `/projet`, `/reprise` ou `/changement reprendre` pour détecter et rattraper une analyse manquante.

Une simple édition de fichier ne déclenche rien. Il n’y a ni surveillance permanente, ni planificateur, ni nouveau service. L’analyse est du Python déterministe local : elle ne demande ni modèle, ni GPU, ni Ollama, ni worker, ni réseau.

Une livraison réussie reste réussie si son analyse échoue. L’erreur et la référence à reprendre restent visibles. Le repère n’avance qu’après l’écriture complète du dossier et de l’état. Une interruption avant cette écriture est rattrapée sans doublon. Une livraison suivie d’un commit au contenu identique complète la même référence au lieu d’ouvrir un second dossier.

Un doublon exige la même référence de départ, la même arrivée, le même contenu et les mêmes entrées documentaires. Les règles normalisées et la correspondance locale des livrables entrent dans cette comparaison : modifier la carte à commit Git identique déclenche donc une nouvelle analyse locale, sans publication distante. Un vrai doublon ne réécrit ni le dossier ni l’état. Une règle modifiée ne rouvre que les décisions dont le contexte dépend d’elle. Une règle ajoutée est aussi appliquée aux changements déjà présents dans le dossier ouvert.

Si une analyse échoue, la suivante repart de la dernière référence vraiment analysée : aucun changement n’est sauté.

Les projets antérieurs à G11-2 reçoivent une base locale, sans analyse rétroactive inventée. Un livrable sans emplacement connu produit une ligne `NON_VERIFIABLE` « emplacement à préciser » ; aucun chemin n’est deviné. Les modifications non commitées sont exclues et comptées lorsqu’un clone est déclaré.

## États et décisions

Les états de conséquence sont :

`A_EXAMINER`, `A_ACTUALISER`, `PROPOSE`, `VERIFIE`, `SANS_OBJET`, `DIFFERENCE_VOULUE`, `REPORTE`, `NON_VERIFIABLE` et `ACCEPTE_NON_VERIFIE`.

Une justification écrite est exigée pour `SANS_OBJET`, `DIFFERENCE_VOULUE`, `NON_VERIFIABLE`, `ACCEPTE_NON_VERIFIE` et `REPORTE`. Un report exige aussi une date et reste visible ; il ne redevient examinable qu’à son échéance. Le retour de `NON_VERIFIABLE` à `A_EXAMINER` doit être constaté par une source redevenue lisible.

`VERIFIE` est refusé pour un document absent ou illisible. L’échéance d’un report doit être future.

Plusieurs lignes peuvent recevoir ensemble la même décision, avec une raison : `decider ID i-01,i-02 SANS_OBJET raison`. C’est réservé aux indices calculés et aux décisions identiques à reconduire, 20 lignes au plus, jamais pour un changement structurant. Si une ligne est refusée, aucune n’est modifiée.

`PROPOSE` est refusé dans G11-2 : il exige les missions et l’audit indépendant de G11-3. La transition importée `PROPOSE → VERIFIE` est également refusée tant que les missions, l’audit et les preuves de destination de G11-3/G11-4 ne sont pas disponibles. Les publications et leurs approbations appartiennent à G11-4.

### Quand une décision redevient périmée

À chaque analyse, le contexte observé est comparé à celui enregistré avec la dernière décision : empreinte du document, sources et valeurs utilisées, empreintes des règles, motifs et disponibilité. Le SHA global du dépôt n’entre pas dans cette comparaison.

Par défaut, une ligne suit le contenu entier de ses sources. Dans une règle de version, `"depends_on": "value"` demande de ne suivre que la valeur : un autre changement du fichier ne rouvre alors plus ce document.

Une modification du document, d’une source, d’une valeur, d’une règle ou d’un motif rouvre la ligne à `A_EXAMINER` et conserve l’ancienne décision dans l’historique. Un changement entièrement indépendant la préserve. Un déplacement certain suit la décision si aucun lien déclaré ne casse. Le retour d’une source indisponible rouvre aussi une réserve acceptée. `ACCEPTE_NON_VERIFIE` n’est jamais reconduit automatiquement comme décision dans un autre dossier.

Une destination modifiée est invalidée séparément : les autres destinations gardent leur résultat. Une proposition concernée redevient obsolète et la clôture est bloquée. En G11-2, aucune lecture distante nouvelle n’est affirmée sans information fournie.

## Clôture

La clôture ordinaire exige que chaque conséquence soit `VERIFIE`, `SANS_OBJET` ou `DIFFERENCE_VOULUE`, que les destinations soient vérifiées lorsqu’elles existent, et que l’analyse obligatoire soit complète. Elle refuse aussi toute analyse en attente, en erreur ou tout contexte à recalculer pour le même dépôt. Une analyse en attente sur un dépôt indépendant ne bloque pas le dossier. La vérification et l’écriture de clôture ont lieu sous le même verrou que l’enregistrement des références.

La clôture compare aussi la carte actuelle et le dernier commit connu à ceux de la dernière analyse. Si l’un a changé, elle est refusée, avec la raison. Lance `/changement analyser`, relis les lignes rouvertes, puis recommence. Les décisions sans rapport restent valables.

Sont notamment refusés : ligne à examiner ou à actualiser, proposition non vérifiée, report, source non vérifiable non acceptée, décision périmée, exigence stricte non satisfaite, analyse incomplète et publication partielle.

Un dossier ouvert reste affiché `OUVERT`, même lorsque tous ses éléments sont traités. Le champ `closure_possible` vaut alors `CLOS` ou `CLOS_AVEC_RESERVES` et `closable` vaut `true` (`can_close` a le même sens, et vaut `false` pour un dossier déjà clos ou abandonné) : cela annonce une possibilité, pas une clôture humaine. Les états `CLOS`, `CLOS_AVEC_RESERVES` et `ABANDONNE` ne sont affichés qu’après l’enregistrement effectif du champ `closed`. La clôture automatique d’un changement mineur reste l’exception prévue.

**Lever une réserve.** Seule une ligne `VERIFIE`, dans un dossier clos plus récent, lève la réserve qu’elle rappelle. `SANS_OBJET`, `DIFFERENCE_VOULUE`, un abandon ou un dossier encore ouvert la laissent comptée. Accepter de nouveau le même manque remplace l’ancienne réserve par la nouvelle. Chaque nouveau dossier du dépôt rappelle les réserves restantes, même si le document a été déplacé. Une réserve seule n’ouvre pas de dossier : elle attend le prochain changement utile. Si la dernière décision est une différence voulue inchangée, la ligne ne se rouvre qu’avec un changement du document ou de sa source.

`ACCEPTE_NON_VERIFIE` permet seulement `CLOS_AVEC_RESERVES`, jamais « intégralement vérifié ». Les réserves restent visibles dans l’état global, `/projet`, `/reprise`, la vue Mentor et les exports ; un dossier abandonné empêche également le verdict global « intégralement vérifié ». Une exception motivée, autorisée et accompagnée d’une preuve peut concerner uniquement des sources `NON_VERIFIABLE` ; elle ne masque ni report, ni décision périmée, ni exigence stricte, ni analyse incomplète, ni destination non vérifiée, ni analyse du projet à reprendre.

### Nature des preuves

Pour une décision ordinaire, `--proof` enregistre une **pièce justificative déclarée** : sa présence textuelle ne certifie pas son contenu et n’est pas présentée comme un audit technique. La justification humaine et les motifs de repérage restent distincts.

Pour un changement structurant ou une clôture exceptionnelle, la preuve exigée est `evidence/review_report.json`, produit par le mécanisme d’audit existant. Le contrôle refuse un fichier absent, vide, illisible, non `PASS` ou dont le reviewer n’est pas `auditeur-qualite`. Le champ additif `change_dossier` doit lier le projet, le dossier, le dépôt, la référence cible et le contenu canonique des conséquences et analyses. L’inventaire scellé et les empreintes de preuves doivent encore correspondre aux fichiers actuels. Une ancienne référence, un autre projet ou une modification postérieure à l’audit est donc refusé. À défaut de ce lien, la clôture dépendante reste refusée et la limitation est explicite ; aucun faux auditeur G11-3 n’est simulé.

Lors d’un import, une ancienne vérification d’audit est conservée dans l’historique mais devient `PORTED_NOT_RECHECKED_AFTER_IMPORT` : le rapport d’audit n’est pas implicitement reconfirmé dans le nouvel emplacement.

**Aujourd’hui, une clôture structurante ou exceptionnelle est donc toujours refusée** : rien ne produit encore cet audit lié. Il viendra avec G11-3. Les clôtures mineure, normale et avec réserves, ainsi que l’abandon, fonctionnent.

Une simple correction typographique sans changement de valeur, lien, titre ou commande peut être classée `mineur` et close automatiquement si aucune conséquence n’est repérée. Une modification de valeur ne bénéficie jamais de ce traitement.

## Commandes

La commande unique est `/changement`. La consultation demande le scope de lecture ; les analyses, décisions, clôtures, abandons, exports et imports exigent le scope d’écriture de l’utilisateur. L’outil Mentor reste en lecture seule et ne peut pas approuver à ta place.

| Commande | Effet |
| --- | --- |
| `/changement` ou `/changement etat` | État calculé, compteurs, prochaine action et fraîcheur connue |
| `/changement analyser [propriétaire/dépôt]` | Analyse manuelle locale |
| `/changement reprendre` | Rattrapage puis état |
| `/changement liste [page]` | 20 conséquences par page, chacune préfixée par `ID_DOSSIER / ID_CONSÉQUENCE` |
| `/changement detail ID ITEM` | Changement, motifs, sources, preuves, limites et vérification |
| `/changement motifs ID ITEM` | Raisons et niveau de certitude |
| `/changement non-lus ID` | Documents non lus et raisons |
| `/changement reserves ID` | Réserves acceptées |
| `/changement cloture ID` | Conditions de clôture calculées, sans clore |
| `/changement decider ID ITEM[,ITEM…] ETAT [--until DATE] [--proof CHEMIN] raison` | Décision humaine traçable |
| `/changement niveau ID mineur\|normal\|structurant [raison]` | Relever le niveau ; l’abaisser exige une raison |
| `/changement clore ID [avec-reserves] [--exception] [--proof CHEMIN] raison` | Demande de clôture après contrôle |
| `/changement abandonner ID raison` | Abandon motivé, propositions conservées |
| `/changement exporter FICHIER` | Export JSON privé, relu et vérifié par empreinte |
| `/changement importer FICHIER` | Import contrôlé dans un contexte compatible et encore vide |

Les états s’écrivent aussi avec accents et en minuscules : `vérifié`. Les apostrophes sont acceptées dans la raison. Pour un export ou un import, donne le chemin complet du fichier.

L’état global suit cet ordre : `ANALYSE_DUE`, `OUVERT`, `INCONNU` (projet jamais analysé), `CLOS_AVEC_RESERVES`, `PARTIEL` (dossier abandonné, ou source connue non lue, par exemple une image), sinon `CLOS` avec le commit.

Exemple :

```text
/changement liste
/changement detail chg-2026-12-27-abc123 i-03
/changement decider chg-2026-12-27-abc123 i-03 VERIFIE Relu sur le commit exact
/changement cloture chg-2026-12-27-abc123
/changement clore chg-2026-12-27-abc123 Toutes les lignes sont relues
```

## Sauvegarde, restauration, export et import

Les sauvegardes existantes incluent déjà tout `projects/`, donc la carte, les dossiers, les décisions, l’historique et les instantanés. Après restauration, les destinations passent à `NOT_CHECKED_AFTER_RESTORE` et le contexte des dossiers ouverts est à recalculer. Le dossier clos n’est pas réécrit. Si l’état d’un projet est abîmé, il est signalé et ne bloque pas la restauration des autres. Une restauration locale ne confirme jamais l’état actuel de GitHub ou Notion et ne déclenche aucune publication.

L’export volontaire est un JSON privé en mode `0600`, avec empreinte du payload. L’import refuse un format incompatible ou plus récent, une empreinte invalide, un chemin personnel propre à une machine (`/home/…`, `/tmp/…`), un autre dépôt ou un contexte de changement déjà occupé. Les dossiers clos importés sont en `0400`. Les dossiers ouverts sont recalculés au prochain rattrapage.

L’export contient la carte, les dossiers et l’état de suivi, pas une copie complète du dépôt ni une reconfirmation des rapports d’audit ou des destinations. Le projet cible doit déjà posséder les références locales compatibles. Une référence absente produit une erreur visible à reprendre ; elle n’est jamais remplacée par une validation fictive. Une preuve d’audit déjà vérifiée dans le projet source est marquée `PORTED_NOT_RECHECKED_AFTER_IMPORT` dans le dossier clos importé.

## Limites actuelles

- Une suggestion `LATER` n’est pas une obligation démontrée ; son absence ne prouve pas l’absence de conséquence.
- Un document non lu n’est jamais considéré comme conforme. Notion n’est pas contrôlé par l’analyse locale.
- Les missions de mise à jour, les publications coordonnées, les approbations groupées et la vérification distante en direct sont des lots futurs.
- Les résultats du moteur G11-1B restent ceux publiés, avec une généralisation réelle encore limitée sur OpsDesk.
- Les tests logiciels et le harnais Node ne valent pas, à eux seuls, trajet OpenClaw réel `C`. Le workflow natif utilise l’archive OpenClaw `2026.12.21` vérifiée et Node 24 ; ses contrôles de chargement, d’enregistrement des 33 commandes, de lecture et d’autorisation sont distingués des exécutions locales dans [le rapport G11-2](validation/G11_2_RESULTATS.md). La réception Fedora/B580/comptes réels `P` reste `NOT_RUN`.
