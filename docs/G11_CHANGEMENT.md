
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

Le schéma est celui de la [section 10 de l’architecture](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#10-modèle-de-données). Les écritures utilisent un fichier temporaire privatif, synchronisé puis renommé atomiquement. Un verrou local sérialise les décisions. Les limites sont 100 dossiers par projet et 200 conséquences par dossier ; au-delà, l’opération est refusée sans coupe silencieuse.

Un seul dossier reste ouvert par projet et par dépôt. Les références suivantes l’alimentent. Après clôture, le fichier devient une preuve en lecture seule ; une évolution ultérieure ouvre un nouveau dossier dont la base est l’arrivée précédente.

## Ce qui déclenche une analyse

- une livraison seulement après le passage effectif du projet à `COMPLETE` ;
- une actualisation GitHub approuvé puis enregistrée par `github_refresh` ;
- `/changement analyser` pour une demande manuelle ;
- `/projet`, `/reprise` ou `/changement reprendre` pour détecter et rattraper une analyse manquante.

Une simple édition de fichier ne déclenche rien. Il n’y a ni surveillance permanente, ni planificateur, ni nouveau service. L’analyse est du Python déterministe local : elle ne demande ni modèle, ni GPU, ni Ollama, ni worker, ni réseau.

Une livraison réussie reste réussie si son analyse échoue. L’erreur et la référence à reprendre restent visibles. Le repère n’avance qu’après l’écriture complète du dossier et de l’état. Une interruption avant cette écriture est rattrapée sans doublon. Une livraison suivie d’un commit au contenu identique complète la même référence au lieu d’ouvrir un second dossier.

Les projets antérieurs à G11-2 reçoivent une base locale, sans analyse rétroactive inventée. Un livrable sans emplacement connu produit une ligne `NON_VERIFIABLE` « emplacement à préciser » ; aucun chemin n’est deviné. Les modifications non commitées sont exclues et comptées lorsqu’un clone est déclaré.

## États et décisions

Les états de conséquence sont :

`A_EXAMINER`, `A_ACTUALISER`, `PROPOSE`, `VERIFIE`, `SANS_OBJET`, `DIFFERENCE_VOULUE`, `REPORTE`, `NON_VERIFIABLE` et `ACCEPTE_NON_VERIFIE`.

Une justification écrite est exigée pour `SANS_OBJET`, `DIFFERENCE_VOULUE`, `NON_VERIFIABLE`, `ACCEPTE_NON_VERIFIE` et `REPORTE`. Un report exige aussi une date et reste visible ; il ne redevient examinable qu’à son échéance. Le retour de `NON_VERIFIABLE` à `A_EXAMINER` doit être constaté par une source redevenue lisible.

`PROPOSE` est refusé dans G11-2 : il exige les missions et l’audit indépendant de G11-3. Les publications et leurs approbations appartiennent à G11-4.

### Quand une décision redevient périmée

À chaque analyse, le contexte observé est comparé à celui enregistré avec la dernière décision : empreinte du document, sources et valeurs utilisées, empreintes des règles, motifs et disponibilité. Le SHA global du dépôt n’entre pas dans cette comparaison.

Une modification du document, d’une source, d’une valeur, d’une règle ou d’un motif rouvre la ligne à `A_EXAMINER` et conserve l’ancienne décision dans l’historique. Un changement entièrement indépendant la préserve. Un déplacement certain suit la décision si aucun lien déclaré ne casse. Le retour d’une source indisponible rouvre aussi une réserve acceptée. `ACCEPTE_NON_VERIFIE` n’est jamais reconduit automatiquement comme décision dans un autre dossier.

Une destination modifiée est invalidée séparément : les autres destinations gardent leur résultat. Une proposition concernée redevient obsolète et la clôture est bloquée. En G11-2, aucune lecture distante nouvelle n’est affirmée sans information fournie.

## Clôture

La clôture ordinaire exige que chaque conséquence soit `VERIFIE`, `SANS_OBJET` ou `DIFFERENCE_VOULUE`, que les destinations soient vérifiées lorsqu’elles existent, et que l’analyse obligatoire soit complète.

Sont notamment refusés : ligne à examiner ou à actualiser, proposition non vérifiée, report, source non vérifiable non acceptée, décision périmée, exigence stricte non satisfaite, analyse incomplète et publication partielle.

`ACCEPTE_NON_VERIFIE` permet seulement `CLOS_AVEC_RESERVES`, jamais « intégralement vérifié ». Une exception motivée, autorisée et accompagnée d’une preuve peut concerner uniquement des sources `NON_VERIFIABLE` ; elle ne masque ni report, ni décision périmée, ni exigence stricte, ni analyse incomplète, ni destination non vérifiée.

Une simple correction typographique sans changement de valeur, lien, titre ou commande peut être classée `mineur` et close automatiquement si aucune conséquence n’est repérée. Une modification de valeur ne bénéficie jamais de ce traitement.

## Commandes

La commande unique est `/changement`. La consultation demande le scope de lecture ; les analyses, décisions, clôtures, abandons, exports et imports exigent le scope d’écriture de l’utilisateur. L’outil Mentor reste en lecture seule et ne peut pas approuver à ta place.

| Commande | Effet |
| --- | --- |
| `/changement` ou `/changement etat` | État calculé, compteurs, prochaine action et fraîcheur connue |
| `/changement analyser [propriétaire/dépôt]` | Analyse manuelle locale |
| `/changement reprendre` | Rattrapage puis état |
| `/changement liste [page]` | 20 conséquences par page |
| `/changement detail ID ITEM` | Changement, motifs, sources, preuves, limites et vérification |
| `/changement motifs ID ITEM` | Raisons et niveau de certitude |
| `/changement non-lus ID` | Documents non lus et raisons |
| `/changement reserves ID` | Réserves acceptées |
| `/changement cloture ID` | Conditions de clôture calculées, sans clore |
| `/changement decider ID ITEM ETAT [--until DATE] [--proof CHEMIN] raison` | Décision humaine traçable |
| `/changement clore ID [avec-reserves] [--exception] [--proof CHEMIN] raison` | Demande de clôture après contrôle |
| `/changement abandonner ID raison` | Abandon motivé, propositions conservées |
| `/changement exporter FICHIER` | Export JSON privé, relu et vérifié par empreinte |
| `/changement importer FICHIER` | Import contrôlé dans un contexte compatible et encore vide |

Exemple :

```text
/changement liste
/changement detail chg-2026-12-27-abc123 i-03
/changement decider chg-2026-12-27-abc123 i-03 VERIFIE Relu sur le commit exact
/changement cloture chg-2026-12-27-abc123
/changement clore chg-2026-12-27-abc123 Toutes les lignes sont relues
```

## Sauvegarde, restauration, export et import

Les sauvegardes existantes incluent déjà tout `projects/`, donc la carte, les dossiers, les décisions, l’historique et les instantanés. Après restauration, les destinations passent à `NOT_CHECKED_AFTER_RESTORE` et le contexte des dossiers ouverts est à recalculer. Le dossier clos n’est pas réécrit. Une restauration locale ne confirme jamais l’état actuel de GitHub ou Notion et ne déclenche aucune publication.

L’export volontaire est un JSON privé en mode `0600`, avec empreinte du payload. L’import refuse un format incompatible ou plus récent, une empreinte invalide, un chemin absolu propre à une machine, un autre dépôt ou un contexte de changement déjà occupé. Les dossiers clos importés sont en `0400`. Les dossiers ouverts sont recalculés au prochain rattrapage.

L’export contient la carte, les dossiers et l’état de suivi, pas une copie complète du dépôt. Le projet cible doit déjà posséder les références locales compatibles. Une référence absente produit une erreur visible à reprendre ; elle n’est jamais remplacée par une validation fictive.

## Limites actuelles

- Une suggestion `LATER` n’est pas une obligation démontrée ; son absence ne prouve pas l’absence de conséquence.
- Un document non lu n’est jamais considéré comme conforme. Notion n’est pas contrôlé par l’analyse locale.
- Les missions de mise à jour, les publications coordonnées, les approbations groupées et la vérification distante en direct sont des lots futurs.
- Les résultats du moteur G11-1B restent ceux publiés, avec une généralisation réelle encore limitée sur OpsDesk.
- Les tests logiciels ne valent ni trajet OpenClaw réel `C`, ni réception Fedora/B580/comptes réels `P`. Les parties non exécutées restent `NOT_RUN` dans [le rapport G11-2](validation/G11_2_RESULTATS.md).
