
[← Guide](GUIDE.md) · [Architecture G11](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Résultats G11-2](validation/G11_2_RESULTATS.md) · [Résultats G11-3](validation/G11_3_RESULTATS.md) · [Résultats G11-4A](validation/G11_4A_RESULTATS.md) · [Résultats G11-4B](validation/G11_4B_RESULTATS.md)

# Suivre les conséquences d’un changement

Le dossier de changement conserve ce qui doit être relu après une modification technique, les décisions prises et les preuves de leur contexte. Une **mission de mise à jour**, que toi seul lances, prépare les nouvelles versions à côté des documents actuels. Rien n’est remplacé ni publié à ta place.

**État du lot :** G11-2, G11-3, G11-4A (destinations suivies, publications une par une) et G11-4B (un seul code pour plusieurs destinations) sont fusionnés. La [qualification logicielle G11-5A](validation/G11_5A_RESULTATS.md) est jouée, sauf le jeu réservé. La réception sur Fedora et les essais avec les vrais comptes restent `NOT_RUN`.

## Où sont les données ?

Dans le projet de référence, jamais dans une base externe :

| Fichier | Contenu |
| --- | --- |
| `context/changes/chg-….json` | Dossiers lisibles, décisions, historique et clôture |
| `context/documentary-map.json` | Carte documentaire privée et correspondance des livrables |
| `context/change-state.json` | Dernière référence réellement analysée, reprise et fraîcheur connue |
| `context/change-snapshots/` | Instantanés locaux nécessaires aux livraisons analysées |
| `context/notion-textes/` | Anciens textes des blocs Notion, en accès privé (`0600`). Jamais exportés ni envoyés |

Le schéma est celui de la [section 10 de l’architecture](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#10-modèle-de-données). Les écritures utilisent un fichier temporaire privatif, synchronisé puis renommé atomiquement. Pour synchroniser le répertoire, le temporaire normalisé doit rester sous le parent visé et son parent résolu doit être exactement celui-ci ; le descripteur est ouvert avant la promotion et fermé dans tous les cas. Un verrou local sérialise les décisions. Les limites sont 100 dossiers par projet et 200 conséquences par dossier ; au-delà, l’opération est refusée sans coupe silencieuse.

Un seul dossier reste ouvert par projet et par dépôt. Les références suivantes l’alimentent. Après clôture, le fichier devient une preuve en lecture seule ; une évolution ultérieure ouvre un nouveau dossier dont la base est l’arrivée précédente.

## Ce qui déclenche une analyse

- une livraison seulement après le passage effectif du projet à `COMPLETE`, et seulement avec les fichiers préparés (voir plus bas) ;
- une actualisation GitHub approuvée, par `/depot actualiser` dans OpenClaw ou `clawfedora-github-refresh` dans un terminal ;
- `/changement analyser` pour une demande manuelle ;
- `/projet`, `/reprise` ou `/changement reprendre` pour détecter et rattraper une analyse manquante.

Une simple édition de fichier ne déclenche rien. Il n’y a ni surveillance permanente, ni planificateur, ni nouveau service. L’analyse est du Python déterministe local : elle ne demande ni modèle, ni GPU, ni Ollama, ni worker, ni réseau.

Une livraison réussie reste réussie si son analyse échoue. L’erreur et la référence à reprendre restent visibles. Le repère n’avance qu’après l’écriture complète du dossier et de l’état. Une interruption avant cette écriture est rattrapée sans doublon. Une livraison suivie d’un commit au contenu identique complète la même référence au lieu d’ouvrir un second dossier.

Un doublon exige la même référence de départ, la même arrivée, le même contenu et les mêmes entrées documentaires. Les règles normalisées et la correspondance locale des livrables entrent dans cette comparaison : modifier la carte à commit Git identique déclenche donc une nouvelle analyse locale, sans publication distante. Un vrai doublon ne réécrit ni le dossier ni l’état. Une règle modifiée ne rouvre que les décisions dont le contexte dépend d’elle. Une règle ajoutée est aussi appliquée aux changements déjà présents dans le dossier ouvert.

**Si une livraison est remplacée avant son analyse.** Le message dit : « la livraison sur le disque n'est plus celle qui a été préparée ». Rien n'est enregistré et la clôture est refusée. Deux solutions :

- remets les fichiers de la livraison préparée, puis lance `/changement reprendre` ;
- ou rouvre le projet par une révision approuvée, puis valide la nouvelle livraison.

**Si une livraison a été refusée.** Répare la cause, puis lance `/changement reprendre`.

- **Les fichiers sont ceux que tu as approuvés :** l'analyse reprend, sans nouvelle approbation. Le logiciel les compare à ceux que les deux audits ont scellés.
- **Les fichiers ne sont plus les mêmes, ou la preuve manque :** la reprise est refusée. Le message dit « aucune approbation connue ne porte sur la livraison présente sur le disque ». Un manifeste juste montre quels fichiers sont là, pas que tu les as validés.

Pour débloquer, remets les fichiers approuvés et relance `/changement reprendre`, ou rouvre le projet par une révision approuvée et valide la nouvelle livraison. En attendant, rien n'est perdu : les analyses précédentes restent, et la clôture est refusée.

**Après une erreur du projet.** Répare d'abord sa cause, puis lance `/changement reprendre`. Le logiciel revérifie lui-même cette cause précise : carte documentaire, ligne d'un dépôt, ou dossier nommé dans l'erreur. Si tout est juste, l'erreur part et la clôture redevient possible selon les règles habituelles. Une carte supprimée n'est pas une carte réparée : remets une carte valide. Deux erreurs sans rapport sont gardées séparément et partent chacune de son côté. Une erreur que le logiciel ne sait pas revérifier reste affichée : il faut remettre une sauvegarde cohérente. Aucune commande n'efface une erreur sur demande. Une livraison refusée reste signalée jusqu'à sa propre analyse : ni un commit, ni un recalcul, ni une autre erreur ne la font oublier. Si la même erreur revient pendant la reprise, elle reste affichée : relance `/changement reprendre`.

Si une analyse échoue, la suivante repart de la dernière référence vraiment analysée : aucun changement n’est sauté.

Les projets antérieurs à G11-2 reçoivent une base locale, sans analyse rétroactive inventée. Un livrable sans emplacement connu produit une ligne `NON_VERIFIABLE` « emplacement à préciser » ; aucun chemin n’est deviné. Les modifications non commitées sont exclues et comptées lorsqu’un clone est déclaré.

## États et décisions

Les états de conséquence sont :

`A_EXAMINER`, `A_ACTUALISER`, `PROPOSE`, `VERIFIE`, `SANS_OBJET`, `DIFFERENCE_VOULUE`, `REPORTE`, `NON_VERIFIABLE` et `ACCEPTE_NON_VERIFIE`.

Une justification écrite est exigée pour `SANS_OBJET`, `DIFFERENCE_VOULUE`, `NON_VERIFIABLE`, `ACCEPTE_NON_VERIFIE` et `REPORTE`. Un report exige aussi une date et reste visible ; il ne redevient examinable qu’à son échéance. Le retour de `NON_VERIFIABLE` à `A_EXAMINER` doit être constaté par une source redevenue lisible.

`VERIFIE` est refusé pour un document absent ou illisible. L’échéance d’un report doit être future.

Plusieurs lignes peuvent recevoir ensemble la même décision, avec une raison : `decider ID i-01,i-02 SANS_OBJET raison`. C’est réservé aux indices calculés et aux décisions identiques à reconduire, 20 lignes au plus, jamais pour un changement structurant. Si une ligne est refusée, aucune n’est modifiée.

`PROPOSE` ne se tape pas : seule une mission livrée, avec un verdict favorable de l’Auditeur, l’enregistre. De là, tu peux demander une correction (`A_ACTUALISER`) ou refuser (`A_EXAMINER`), toujours avec une raison. `PROPOSE → VERIFIE` demande que [chaque destination](#publier-et-vérifier) ait été relue et contienne exactement la proposition. C’est alors automatique si tu avais approuvé l’envoi.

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

Pour un changement structurant ou une clôture exceptionnelle, la preuve exigée est `evidence/review_report.json`, produit par le mécanisme d’audit existant. Le contrôle refuse un fichier absent, vide, illisible, non `PASS` ou dont le reviewer n’est pas `auditeur-qualite`. Le champ additif `change_dossier` doit lier le projet, le dossier, le dépôt, la référence cible et le contenu canonique des conséquences et analyses. L’inventaire scellé et les empreintes de preuves doivent encore correspondre aux fichiers actuels. Une ancienne référence, un autre projet ou une modification postérieure à l’audit est donc refusé. À défaut de ce lien, la clôture reste refusée.

Lors d’un import, une ancienne vérification d’audit est conservée dans l’historique mais devient `PORTED_NOT_RECHECKED_AFTER_IMPORT` : le rapport d’audit n’est pas implicitement reconfirmé dans le nouvel emplacement.

**Comment obtenir cet audit.** Quand toutes les lignes sont traitées, `/changement audit ID` prépare une mission de contrôle. Elle ne modifie aucun document. L’Auditeur y relit chaque décision au commit examiné. Ensuite : `/changement clore ID --proof MISSION/evidence/review_report.json raison`. Une décision ou une analyse ajoutée après ce contrôle le rend inutilisable : il faut le refaire.

**Niveau proposé.** Si un changement touche une ADR, l’architecture, la sécurité, un schéma de données ou une exigence stricte de ta carte, l’écran propose le niveau `structurant` et dit pourquoi. Rien n’est appliqué ni bloqué. Dès que tu as choisi un niveau, la proposition disparaît.

Une simple correction typographique sans changement de valeur, lien, titre ou commande peut être classée `mineur` et close automatiquement si aucune conséquence n’est repérée. Une modification de valeur ne bénéficie jamais de ce traitement.

## Commandes

La commande unique est `/changement`. La consultation demande le scope de lecture ; les analyses, décisions, clôtures, abandons, exports et imports exigent le scope d’écriture de l’utilisateur. L’outil Mentor reste en lecture seule et ne peut pas approuver à ta place.

| Commande | Effet |
| --- | --- |
| `/changement` ou `/changement etat` | État calculé, compteurs, prochaine action et fraîcheur connue |
| `/changement analyser [propriétaire/dépôt]` | Analyse manuelle locale |
| `/changement reprendre` | Rattrapage puis état ; lève une erreur du projet dont la cause est réparée |
| `/changement liste [page]` | 20 conséquences par page, chacune préfixée par `ID_DOSSIER / ID_CONSÉQUENCE` |
| `/changement detail ID ITEM` | Changement, motifs, sources, preuves, limites et vérification |
| `/changement motifs ID ITEM` | Raisons et niveau de certitude |
| `/changement non-lus ID` | Documents non lus et raisons |
| `/changement reserves ID` | Réserves acceptées |
| `/changement cloture ID` | Conditions de clôture calculées, sans clore |
| `/changement decider ID ITEM[,ITEM…] ETAT [--until DATE] [--proof CHEMIN] raison` | Décision humaine traçable |
| `/changement niveau ID mineur\|normal\|structurant [raison]` | Relever le niveau ; l’abaisser exige une raison |
| `/changement mission ID` | Lignes à actualiser, rôles et découpage proposé |
| `/changement mission ID ITEM[,ITEM…] [avec CHEMIN[,CHEMIN…]] [livraison]` | Aperçu complet d’une mission, puis code |
| `/changement detacher ID ITEM CHEMIN raison` | Ne plus suivre une source jointe qui ne sert plus à ce document |
| `/changement missions [ID]` | Missions du projet et leur état |
| `/changement proposition ID ITEM` | Différences, origine, limites et verdict d’une proposition |
| `/changement abandonner-mission ID MISSION raison` | Abandon ; fichiers et preuves gardés |
| `/changement audit ID` | Mission de contrôle d’un dossier entier |
| `/changement destinations ID [ITEM]` | Où en est chaque destination ; avec une ligne : versions, dates, reçu, preuve, historique |
| `/changement divergence ID ITEM` | Les deux côtés et la dernière version commune connue |
| `/changement trancher ID ITEM CHOIX [--until DATE] raison` | Ta décision sur une divergence |
| `/changement destination ID ITEM N refuser\|conforme raison` | Refuser une destination, ou juger juste un bloc Notion suivi |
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

## Préparer les nouvelles versions

### Le parcours

1. Dans la conversation du projet, classe les lignes utiles : `/changement decider ID i-01,i-02 A_ACTUALISER raison`. Les lignes déclarées par ta carte se classent une par une.
2. `/changement mission ID` montre les lignes, les rôles et un découpage. **Une mission prépare quatre documents au plus** : douze documents font trois missions.
3. `/changement mission ID i-01,i-03` montre l’aperçu. Rien n’est encore créé. Le code affiché vaut 15 minutes, une seule fois, et meurt si le dossier change.
4. Après `/approuver mission CODE`, ouvre une **nouvelle conversation** et tape `/projet maj-…`.
5. Suis le parcours habituel : `/analyser`, `/planifier`, `/valider`, `/lancer`, `/auditer`, `/relire`, `/livrer`. Tu peux corriger ou arrêter à chaque étape.
6. Le résultat revient seul dans le dossier d’origine. Consulte-le avec `/changement proposition ID i-01`.

Accepter une mission n’autorise aucune publication. Une mission n’ouvre jamais de dossier et n’en lance jamais une autre.

### Quelle version les agents lisent

La mission reçoit les fichiers de la référence d’arrivée du dossier, contrôlés un par un : les documents choisis, les fichiers qui justifient la mise à jour, et ceux ajoutés avec `avec`. Les autres fichiers du dépôt sont comptés comme non joints. Aucun accès au réseau.

| Situation | Ce qui se passe |
| --- | --- |
| Un commit plus récent est connu avant le démarrage | La mission refuse de commencer et dit comment reprendre |
| Une source nécessaire manque | La mission est refusée et le fichier est nommé |
| La livraison n’est pas encore dans GitHub | Attends le commit exact. Sinon, `livraison` joint les fichiers livrés dans un dossier séparé |
| Une version arrive pendant la mission | La mission finit sur sa référence, puis les contextes sont comparés |
| Rien n’a changé pour cette ligne | La proposition reste utilisable |
| Un fichier ajouté avec `avec` a changé, disparu ou bougé | Toutes les lignes de cette mission sont à réexaminer : ClawFedora ne sait pas laquelle s’en servait. Pour limiter cet effet, prépare une mission par document |
| Ce fichier change **après la publication** | La ligne revient à examiner et la publication devient `OBSOLETE`. La preuve de la PR est gardée. Rien n’est réécrit |
| La ligne dépend de ce qui a changé | Le résultat est **obsolète** : gardé, jamais publiable, ligne à examiner |

Le verdict de l’Auditeur vaut pour un commit précis. Il ne dit jamais que tout le projet est à jour.

### Ce qui arrive à chaque document

| Document actuel | Résultat de la mission |
| --- | --- |
| Texte, Markdown, configuration jusqu’à 12 000 octets | Nouvelle version complète, à côté, avec les différences |
| Texte plus long | Liste des passages à changer : une réponse locale risquerait d’être coupée |
| Fichier Office ou PDF | Voir le tableau suivant |
| Schéma Draw.io **et** SVG produits ici et inchangés | Refaits ensemble, même si tu n’as choisi que l’un des deux ; l’aperçu le dit |
| L’un des deux est retouché, personnel ou absent | Liste des éléments à changer. Aucun des deux n’est refait |
| Bloc Mermaid | Gardé à l’identique et signalé ; une réponse qui le modifie est refusée |
| Texte finalement inchangé | Éditions actuelles gardées ; la mission conserve ses propres copies pour l’audit |
| Ligne non choisie | Aucun fichier touché |

### Fichiers Office et PDF : ce qui est possible

| Situation | Refaire | Réutiliser | Version à côté | Lister les passages | Ce que tu fais |
| --- | --- | --- | --- | --- | --- |
| Produit par ClawFedora, avec sa source, inchangé (PDF compris) | Oui, si la source change | Oui, si elle ne change pas | Oui | — | Relire la nouvelle édition |
| Produit ici, puis retouché | Non | Gardé tel quel | Non pour ce fichier ; sa source, oui | Écarts de texte pour Word et ODT seulement | Reporter les changements dans ton fichier |
| Fichier du dépôt, sa source texte est aussi dans le dépôt | Non | — | Pour le texte source seulement | Pour le texte source seulement | Refaire toi-même le fichier depuis la source |
| Word, PowerPoint, Excel ou PDF du dépôt, sans source | Non | — | Non | Non | Comparer à l’œil, puis `ACCEPTE_NON_VERIFIE` avec une raison |
| Fichier texte absent de l’import | Non | — | Non | Non | Importer une copie qui le contient |
| Autre fichier non lisible | Non | — | Non | Non | Comparer à l’œil |

« Produit ici » veut dire : livré par ce projet, avec une empreinte connue, et un seul dépôt lié. Avec plusieurs dépôts, l’origine n’est plus prouvée et le fichier est traité comme personnel.

### Remplacer un document

Une mission ne remplace jamais rien. Chaque proposition dit ce que tu devras faire :

| Mention | Sens |
| --- | --- |
| `POSSIBLE` | Document produit ici et inchangé : la nouvelle version peut prendre sa place après ton accord |
| `A_RELIRE` | Document personnel ou retouché : une PR brouillon en remplacerait le texte. L’aperçu et la PR te le signalent |
| `REPORT_HUMAIN` | Liste de changements : tu les reportes toi-même |

C’est une information, pas un verrou. La protection, c’est ton code d’approbation, puis ta décision de fusionner.

### Arrêts

Une tâche a deux essais, puis s’arrête. Une coupure garde les tâches finies. Un audit défavorable ne propose rien : `/modifier` dans la mission, ou abandon. Une mission inachevée n’apparaît jamais comme prête.

### Un dépôt de plus de 240 fichiers texte

`/depot lire propriétaire/dépôt SHA docs/,VERSION.txt` importe seulement cette partie : fichiers exacts, ou dossiers terminés par `/`, 100 chemins au plus. Le résultat nomme les chemins absents ou non lus et compte ceux hors périmètre. Les actualisations suivantes gardent le même périmètre. Les limites de taille ne changent pas. Une règle de ta carte qui vise un fichier hors périmètre ne peut pas être contrôlée.

### Vers une PR brouillon

`/depot livrables`, dans la conversation de la mission, compare la proposition au bon commit et refuse un autre dépôt, une autre base ou une proposition obsolète ou refusée. C’est la seule commande acceptée : `/depot travail`, `!github` et le tableau de bord refusent une mission. Le script `github_pr` lancé dans un terminal refuse lui aussi les fichiers d’une mission. La suite est dans [Publier et vérifier](#publier-et-vérifier).

## Publier et vérifier

Une conséquence peut avoir plusieurs destinations : un fichier GitHub, un bloc Notion. **Chacune a son état, son code et sa preuve.** Une réussite sur GitHub ne dit rien de Notion.

| État | Sens | Que faire |
| --- | --- | --- |
| `PREPAREE` | Aperçu montré, rien d’envoyé | Taper le code du **dernier** aperçu sous 15 minutes, ou refaire l’aperçu. Un ancien code est refusé, sans annuler le nouveau |
| `APPROUVEE` | Code accepté | Attendre ; après une coupure, relire |
| `TENTEE` | Envoi fait ou en cours. Une PR créée reste ici | Relire la PR, la fusionner ou la fermer, puis vérifier |
| `INCERTAINE` | On ne sait pas si l’envoi est arrivé | Vérifier. Rien n’est renvoyé avant |
| `VERIFIEE` | Relue, identique au contenu approuvé | Rien |
| `ECHEC` | Certain : la destination n’a pas changé | Nouvel aperçu, nouveau code |
| `OBSOLETE` | Le contenu, le commit ou le contexte a changé | Nouvel aperçu, nouveau code |
| `REFUSEE` | Tu as dit non, avec une raison | Classer la ligne |

### Actualiser un dépôt

```text
/projet mon-projet
/depot actualiser propriétaire/dépôt
```

L’écran montre la dernière référence gardée et sa date, le dossier ouvert et les limites. Rien n’est lu avant ton code. Ensuite : nouveau commit, fichiers ajoutés, modifiés et supprimés, fichiers non lus, puis l’analyse. Sans SHA, c’est le dernier commit de `main`. Une mission garde sa référence : actualise le projet de référence. En cas de panne, rien n’est enregistré : refais la commande.

### Publier sur GitHub, dans la conversation de la mission

1. `/depot livrables propriétaire/dépôt SHA atelier/branche deliverables/maj-i-03`. Pour un schéma : `diagrams/NOM_DE_LA_TACHE`.
2. Relis l’aperçu : dépôt, commit, fichiers, lignes ajoutées et retirées, documents personnels, fichiers **non envoyés**, limites.
3. Tape le code. Une PR **brouillon** est créée. `main` ne change pas.
4. Relis la PR sur GitHub, puis fusionne-la ou ferme-la toi-même.
5. Dans le projet de référence : `/depot verifier ID ITEM`, puis `/depot actualiser propriétaire/dépôt`.

**PR créée n’est pas publié.** La ligne devient `VERIFIE` seulement quand GitHub dit que **cette PR est fusionnée** et que le fichier relu sur `main` est exactement celui que tu as approuvé. Le même texte arrivé autrement ne suffit pas : si ta PR est encore ouverte, elle reste en attente ; si elle est fermée sans fusion, la destination passe en « déposé à la main » et c’est toi qui classes la ligne. Si tu modifies le texte avant la fusion, c’est une divergence : la ligne revient vers toi. Quand ta propre publication revient, aucun nouveau dossier ne s’ouvre.

**Texte Notion privé.** Si un fichier reprend un texte Notion gardé sur ton PC, la PR est **refusée** avant tout code. Le refus nomme le fichier, sans citer le texte. Deux choix :

1. retirer le passage du fichier (le plus sûr) ;
2. le rendre public, si tu le veux vraiment : `/depot passages` suivi de la même commande montre les passages et donne un mot `rendre-public:…` à ajouter à la fin. L’aperçu les montre encore, puis demande le code habituel. Ce mot ne vaut que pour ces passages, ces fichiers et ce commit.

Un passage déjà présent dans la copie du dépôt n’est pas bloqué. Une reformulation ou une traduction n’est **pas** reconnue : relis l’aperçu.

**Fichiers mélangés.** Une PR ne porte que du texte. Si le dossier contient aussi un PDF, un Word ou une image, la commande nomme ces fichiers et te donne la liste des autres. Ajoute cette liste à la fin : `… deliverables/lot guide.md,schema.drawio,schema.svg`. Les fichiers écartés restent affichés, à placer à la main. Un schéma Draw.io et son SVG partent ensemble ; un écart entre leurs valeurs est signalé.

### Publier ou suivre un bloc Notion

| Commande | Effet |
| --- | --- |
| `/page suivre LIEN ID ITEM` | Lit le bloc et garde son texte pour comparer plus tard |
| `/page modifier LIEN pour ID ITEM`, puis le texte à la ligne | Compare, sans écrire |
| `/page relire` | Montre l’ancien et le nouveau texte, puis donne le code qui écrit |
| `/page verifier ID ITEM` ou `/page verifier LIEN` | Relit, sans écrire |
| `/page retour`, puis `/page retour N` | Liste les anciens textes ; prépare le retour du N |

Le `LIEN` est celui du **bloc** : dans Notion, « Copier le lien du bloc ». Un bloc riche, une image ou un bloc avec des sous-blocs reste refusé.

**Limite à connaître.** Notion ne permet pas d’écrire « seulement si le texte n’a pas changé ». Un changement vu avant l’envoi l’arrête. Un mot tapé pendant la seconde de l’envoi serait écrasé, sans détection garantie. L’ancien texte relu est gardé sur ton PC avant chaque envoi. Ne modifie pas la page pendant ce temps.

**Revenir en arrière.** Sur Notion : `/page retour N`, aperçu, code. Sur GitHub : une nouvelle PR. Un retour est une publication comme une autre.

### Plusieurs destinations avec un seul code

Dans la conversation du **projet de référence** :

1. Prépare chaque texte Notion avec `/page modifier LIEN pour ID ITEM`. Les PR n’ont rien à préparer de plus.
2. `/depot ensemble ID` liste ce qui est prêt, et ce qui reste à part, avec la raison.
3. `/depot ensemble ID I-03,I-05:page` montre tout en entier, puis donne **un** code. `I-03` prend tout ce qui est prêt pour la ligne ; `:depot` ou `:page` n’en prend qu’un côté.
4. Tape le code. Les envois partent l’un après l’autre : les PR brouillons, puis Notion.

| Règle | Détail |
| --- | --- |
| Cinq destinations au plus | Un fichier d’une PR compte pour une destination |
| Liste exacte | Ajouter ou retirer une ligne donne un nouveau code ; l’ancien meurt |
| Une seule fois | Le code n’autorise rien pour la suite |
| Tout ou rien **avant** le départ | Si un texte, un commit ou une décision a changé, rien ne part |
| Chacun pour soi **après** le départ | Chaque envoi est contrôlé encore une fois. Un échec n’annule pas les autres et rien n’est relancé |

**Ce qui garde son propre code :**

- un document écrit ou retouché à la main ;
- un bloc Notion jamais envoyé d’ici, ou retouché depuis notre dernier envoi ;
- un passage privé que tu veux rendre public.

L’écran le dit : « Non compris dans cet accord ». Aujourd’hui, ClawFedora considère un document comme personnel s’il ne peut pas prouver l’avoir écrit. La plupart de tes documents existants auront donc leur propre code pour GitHub. Pour un bloc Notion, seul le premier envoi est à part : ensuite, ClawFedora reconnaît son texte tant que personne ne l’a retouché.

**Reprendre.** Refais `/depot ensemble ID …` : ce qui est vérifié ou déjà en PR n’est pas renvoyé. Un envoi incertain doit d’abord être relu. Un bloc Notion en échec demande un nouveau `/page modifier`, comme un texte préparé avant un changement des sources.

**Attention.** La page Notion change tout de suite. La PR, elle, attend ta fusion. Pour changer Notion seulement après la fusion, envoie d’abord `I-03:depot`, puis `I-03:page`.

### Quand les deux côtés ne disent pas la même chose

`/changement divergence ID ITEM` montre l’attendu, l’observé et la dernière version commune. Sans elle, l’écran dit « aucune base fiable ». Rien n’est fusionné. Tu choisis avec `/changement trancher ID ITEM CHOIX raison` :

| Choix | Effet |
| --- | --- |
| `reference` | Le document est à actualiser |
| `besoin` | Le document exprime un nouveau besoin : demande notée, rien n’est modifié |
| `technique` | Changement technique à préparer dans un projet séparé, avec son plan |
| `garder` | Différence voulue, avec sa raison |
| `reporter` | Plus tard, avec `--until AAAA-MM-JJ` |

Une page Notion ne modifie jamais du code.

**Combien de temps une source jointe est-elle suivie ?** Tant que le texte écrit avec elle est en place, même dans un nouveau dossier. Le suivi s’arrête dans deux cas : un nouveau texte publié la remplace par ses propres sources, ou tu écris `/changement detacher ID ITEM CHEMIN raison`. `/changement detail ID ITEM` montre les sources suivies. Si une nouvelle mission en oublie une, l’aperçu le dit.

**Une nouvelle version arrive.** Un texte approuvé pour l’ancienne devient `OBSOLETE`, sur GitHub comme sur Notion, même s’il n’a pas bougé. Une PR encore ouverte est signalée : ferme-la. Prépare un nouveau texte ; ou, s’il reste juste, `/depot verifier ID ITEM` ou `/page verifier ID ITEM`, puis `/changement destination ID ITEM N conforme raison`.

### Publication partielle, coupure, résultat incertain

- **Partielle :** `/changement destinations ID` montre ce qui est vérifié et ce qui manque. Refais seulement ce qui manque. La clôture reste refusée.
- **Coupure :** rouvre le projet. ClawFedora lit ses reçus et dit ce qu’il sait. Rien n’est relancé.
- **Incertaine :** `/depot verifier` ou `/page verifier`. Une PR déjà créée est reconnue, jamais refaite. Si le bloc contient un troisième texte, l’état reste incertain : regarde l’historique de la page dans Notion, puis décide.
- **Service injoignable :** l’état ne devient jamais conforme. Une ancienne preuve est marquée « à relire ».
- **Vérifier toi-même :** ouvre la PR ou le bloc, et compare avec le texte de l’aperçu.

### Où sont les preuves

`/changement destinations ID ITEM` donne la version attendue, la version observée, les dates, le reçu et l’historique. Les reçus sont dans le projet qui a envoyé. Les codes n’y sont jamais.

## Sauvegarde, restauration, export et import

Les sauvegardes existantes incluent déjà tout `projects/`, donc la carte, les dossiers, les décisions, l’historique et les instantanés. Après restauration, les destinations passent à `NOT_CHECKED_AFTER_RESTORE` et le contexte des dossiers ouverts est à recalculer. Chaque destination relue ensuite (`/depot verifier`, `/page verifier`) retrouve sa date de relecture. Les autres restent nommées « pas encore relue(s) depuis la restauration » dans `/changement`, dans `/reprise` et pour le Mentor : en relire une ne dit rien des autres. Après un import, c’est pareil. « Relue » ne veut pas dire « conforme » : chaque ligne garde son propre état. Le dossier clos n’est pas réécrit. Si l’état d’un projet est abîmé, il est signalé et ne bloque pas la restauration des autres. Une restauration locale ne confirme jamais l’état actuel de GitHub ou Notion et ne déclenche aucune publication. Dans un dossier ouvert, chaque destination est à relire avant tout nouvel envoi, et aucun ancien code ne sert.

L’export volontaire est un JSON privé en mode `0600`, avec empreinte du payload. L’import refuse un format incompatible ou plus récent, une empreinte invalide, un chemin personnel propre à une machine (`/home/…`, `/tmp/…`), un autre dépôt ou un contexte de changement déjà occupé. Les dossiers clos importés sont en `0400`. Les dossiers ouverts sont recalculés au prochain rattrapage.

L’export contient la carte, les dossiers et l’état de suivi, pas une copie complète du dépôt ni une reconfirmation des rapports d’audit ou des destinations. Le projet cible doit déjà posséder les références locales compatibles. Une référence absente produit une erreur visible à reprendre ; elle n’est jamais remplacée par une validation fictive. Une preuve d’audit déjà vérifiée dans le projet source est marquée `PORTED_NOT_RECHECKED_AFTER_IMPORT` dans le dossier clos importé.

## Limites actuelles

- Une suggestion `LATER` n’est pas une obligation démontrée ; son absence ne prouve pas l’absence de conséquence.
- Un document non lu n’est jamais considéré comme conforme. Notion n’est pas contrôlé par l’analyse locale.
- Un code groupé couvre un seul dossier et n’a jamais été joué avec de vrais comptes. Rien n’est surveillé en direct : un état distant date de ta dernière lecture demandée.
- Les résultats du moteur G11-1B restent ceux publiés, avec une généralisation réelle encore limitée sur OpsDesk.
- Les tests logiciels et le harnais Node ne valent pas, à eux seuls, trajet OpenClaw réel `C`. Le workflow natif utilise l’archive OpenClaw `2026.12.21` vérifiée et Node 24 ; ses contrôles de chargement, d’enregistrement des 33 commandes, de lecture et d’autorisation sont distingués des exécutions locales dans [le rapport G11-2](validation/G11_2_RESULTATS.md). La réception Fedora/B580/comptes réels `P` reste `NOT_RUN`.
