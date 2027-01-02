# G11 — Matrice de qualification

[← Étude G11](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Mesures](G11_MESURES_IMPACT.md) · [Validation et preuves](README.md)

**Le repérage (G11-1B) et le dossier de changement (G11-2) ont des relevés logiciels séparés.** Les scénarios 1 à 8, 10, 26 à 30, 32, 33, 41 à 43 et 72 ont été joués pour le repérage : [relevé](G11_1B_RESULTATS.md#scénarios-de-la-matrice). Les scénarios logiciels de G11-2 sont reliés à leurs preuves dans [son relevé](G11_2_RESULTATS.md#matrice-des-scénarios), sans modifier les attentes ci-dessous. Les parties OpenClaw réel `C` non couvertes par les contrôles natifs datés du relevé G11-2 et toutes les parties physiques `P` non exécutées restent `NOT_RUN` ou `PARTIAL` selon le cas, ainsi que le lot G11-4. Les scénarios 9, 11 à 13, 19, 23, 37, 45, 46 et 66 ont leur [relevé G11-3](G11_3_RESULTATS.md#3-scénarios-officiels). Cette matrice fixe les attentes avant d'écrire le code. Les scénarios 1 à 40 viennent du mandat, 41 à 48 de l'étude, 49 à 74 du contre-audit CA-600.

**Transferts explicites :** les scénarios **38 et 44 restent `PARTIAL`** dans le relevé G11-2. Leurs parties locales — reprise, contexte, règles et destinations — sont testées ; l'expiration et l'annulation des approbations de publication restent à qualifier en **G11-4**, sans faux mécanisme d'approbation en G11-2. Le scénario **37 est `PARTIAL`** depuis le contre-audit CA-605-04 : une demande répétée ne crée rien, mais une première mission au texte finalement inchangé garde ses propres copies ([détail](G11_3_RESULTATS.md#scénario-37-ce-qui-est-prouvé)).

**Suite en G11-4A :** les parties S des scénarios 14 à 18, 21, 24, 25, 38, 44, 47, 48, 58 et 71 sont jouées ([relevé](G11_4A_RESULTATS.md#3-scénarios-officiels)). **G11-4B** rejoue 14, 21, 24, 47, 48 et 58 pour un ensemble de destinations ([relevé](G11_4B_RESULTATS.md#3-scénarios-officiels)). Les parties C des publications rattachées à un dossier et toutes les parties P restent à jouer.

**Suite en G11-5A :** les parties S et C sont rejouées sur un seul commit ([relevé](G11_5A_RELEVE.md), [résultats](G11_5A_RESULTATS.md)). Restent le 37, `PARTIAL`, et le 73, `NOT_RUN` tant que le [jeu réservé n'est pas joué](G11_5A_JEU_RESERVE.md). Les parties P restent à jouer.

**Depuis :** ChatGPT a joué le jeu réservé, et le scénario 73 est `PASS` sur `270cad1148647a9bea449c80ef36a0dd71db8e71`, avec un rappel implicite de 30,77 %. Un [moteur amélioré](G11_6_RESULTATS.md) a été proposé. Le second jeu réservé, joué par ChatGPT sur `27d12dcceec96c134ce0726239df007feea68cbf`, donne `FAIL` au critère 5 : rappel implicite de 15,62 %, sans hausse. Les cinquième, sixième et septième candidats ont échoué au contre-audit du code, avant tout jeu réservé. Le troisième jeu réservé, joué sur le vingt et unième candidat (`00a263bd`), donne `FAIL` : cinq critères bloquants sur six, avec une mesure faite sous Windows et une exécution native Linux `NOT_RUN`. Le critère 4 manque : une contradiction affirmée à tort, déjà présente avant. Une [correction](G11_6_RESULTATS.md#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve) a été proposée, puis refusée au contre-audit du code : trois défauts, CA-616-01 à CA-616-03. Ils sont [corrigés](G11_6_RESULTATS.md#30-contre-audit-de-la-correction--ca-616-01-à-ca-616-03) ; **le scénario 73 est `NOT_RUN` pour cette nouvelle version**.

| Type | Où | Ce que cela prouve |
| --- | --- | --- |
| **S** | Tests automatiques, données inventées, faux services | La logique et les refus |
| **C** | OpenClaw 2026.12.21 isolé, faux services | Le trajet dans l'interface réelle |
| **P** | PC Fedora, B580, vrais modèles, comptes de test | L'usage réel |

« S puis P » : les deux sont nécessaires. Une réussite en S ne vaut jamais réussite en P. Le [§29 de l'étude](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#29-découpage-en-lots) dit quel lot porte quel scénario.

## Deux parties, G11-5A et G11-5B

| Partie | Quand | Scénarios |
| --- | --- | --- |
| **G11-5A, logicielle** | Après G11-4, avant le gel | Les 74, pour leur partie S ou C. Aucun n'attend le PC |
| **G11-5B, physique** | Dernière phase, sur le PC | La partie P de 12 scénarios : 9, 11, 12, 13, 18, 19, 20, 30, 40, 45, 63 et 69 |

Un systemd réel et isolé peut déjà jouer l'arrêt, le redémarrage, le réseau coupé et la restauration (18, 20, 63, 69). Cela renforce G11-5A sans remplacer le PC.

Pour chaque scénario joué, le relevé donne : exigence, environnement, commit, commande ou procédure, données, attendu, observé, preuve, verdict et limites. Verdicts : `PASS`, `FAIL` ou `NOT_RUN`, **un par partie**. Un scénario réussi en S et pas encore joué en P s'écrit « logiciel `PASS`, physique `NOT_RUN` ».

## Repérer

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | **Changement de version.** Voir toutes les copies d'une version | Contrat avec une version ; copie de dépôt | Copie divergente en contradiction ; textes en indice | S | Rapport des deux commits | Toutes les copies déclarées trouvées, aucune archive proposée | Une phrase sans valeur écrite reste invisible |
| 2 | **Ajout d'un service.** Repérer ce qui décrit la pile | `compose.yaml` avec un service en plus | Documents liés et règles de la carte listés | S | Rapport | Aucun document affirmé faux | Le nouveau nom n'est cité nulle part |
| 3 | **Suppression d'un service.** Trouver les mentions restantes | Service retiré, encore nommé dans deux guides | Nom retiré listé avec ses lignes | S | Rapport | Deux guides trouvés, journal exclu | Les synonymes échappent |
| 4 | **Renommage de fichier.** Suivre un document | Fichier renommé sans autre changement | Un déplacement, et les liens cassés | S | Rapport avant et après | Un seul déplacement, identité gardée | Contenu très modifié : à confirmer |
| 5 | **Déplacement de dossier.** Suivre un ensemble | Dix fichiers déplacés | Dix déplacements groupés | S | Rapport | Aucune fausse suppression | Idem |
| 6 | **Changement de lien Markdown.** Contrôler la cible | Lien vers un chemin absent | Contradiction démontrée | S | Rapport de liens | Lien et ligne exacts | Liens externes non suivis |
| 7 | **Procédure d'installation modifiée.** Repérer guides et recette | Commande changée | Documents qui citent la commande ou le guide | S | Rapport | Raison donnée pour chaque ligne | La commande n'est pas exécutée |
| 8 | **Modification d'un ADR.** Repérer ce qui en dépend | ADR changé, règle dans la carte | Documents de la règle listés comme déclarés | S | Rapport | Sans règle, la faible couverture est visible | Le sens de la décision n'est pas compris |
| 9 | **Mise à jour Draw.io.** Garder source et rendu ensemble | Schéma de gabarit et schéma fait main | Paire refaite, ou liste des éléments à changer | S puis P | Empreintes et images | Schéma fait main intact | Rendu réel à voir dans Draw.io |
| 10 | **Mise à jour Mermaid.** Signaler sans réécrire | Bloc Mermaid citant un service retiré | Ligne à examiner | S | Rapport | Bloc inchangé | Charte : Draw.io seulement |

## Livrables et créations personnelles

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 11 | **Mise à jour d'un PDF.** Refaire depuis la source | PDF produit, source changée | Nouvelle édition, ancienne gardée | S puis P | Empreintes, vérification de l'édition | PDF jamais modifié sur place | Lecture à l'œil sur le PC |
| 12 | **Word personnalisé conservé.** Ne pas écraser | Word produit puis retouché | Écrasement refusé, version à côté | S puis P | Empreinte avant et après | Fichier identique à l'octet | Word n'est pas disponible sous Linux |
| 13 | **Présentation mise en forme conservée.** Ne pas écraser | PowerPoint retouché | Même résultat | S puis P | Empreintes | Identique à l'octet | Contrôle visuel sur le PC |

## Sources distantes et réseau

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 14 | **GitHub et Notion modifiés ensemble.** Montrer les deux côtés | Deux changements depuis la base commune | Deux lignes, aucune fusion | S puis C | Rapport, faux services | Aucun envoi avant un choix | Vrais délais non simulés |
| 15 | **Information privée modifiée.** Ne rien publier de privé | Adresse changée dans une page privée | Ligne privée seulement | S | Journal et aperçu relus | Aucune trace dans la partie publique | Un texte ambigu peut échapper |
| 16 | **Notion indisponible.** Ne pas conclure | Faux Notion en panne | Non vérifiable, clôture refusée | S | Dossier | Jamais compté conforme | Pannes réelles plus variées |
| 17 | **GitHub indisponible.** Idem | Faux GitHub en panne | Non vérifiable, travail local possible | S | Dossier | Idem | Idem |
| 18 | **Travail local sans Internet.** Rester utile | Réseau coupé | Repérage, classement et mission possibles | S puis P | Journal réseau | Aucune requête sortante | Coupure réelle sur le PC |

## Arrêts, reprises et approbations

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 19 | **Génération interrompue.** Ne rien promettre de partiel | Arrêt pendant une tâche | Tâche à refaire, ancienne version intacte | S puis P | État de la mission | Aucune proposition incomplète | Vrai modèle requis |
| 20 | **Redémarrage de l'environnement.** Reprendre sans relancer | Arrêt avec un dossier ouvert | Même état, rien n'est lancé | S puis P | Dossier avant et après | Contenu identique | Coupure de courant réelle |
| 21 | **Relance d'une publication partielle.** Ne reprendre que le manquant | PR réussie, Notion en échec | Seul Notion est relancé après un nouveau code | S puis C | Reçus des deux services | Une seule PR | Faux services d'abord |
| 22 | **Annulation humaine.** Arrêter proprement | Dossier en cours | Abandonné avec raison, propositions gardées | S | Historique | Rien d'envoyé ensuite | Un envoi déjà parti ne s'annule pas |
| 23 | **Refus d'une proposition.** Revenir au choix | Proposition prête | Ligne à examiner de nouveau | S | Historique | Destination inchangée | Aucune |
| 24 | **Changement après approbation.** Refuser le périmé | Texte modifié après le code | Envoi refusé | S puis C | Refus et reçu | Aucune requête d'écriture | Aucune |
| 25 | **Boucle de synchronisation.** Ne pas réagir à soi-même | PR issue du dossier, fusionnée | Ligne vérifiée, pas de nouveau dossier | S puis C | Empreintes | Zéro dossier ouvert | Fusion avec retouche : traitée comme un changement |

## Projets et couverture

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 26 | **Dépendances en boucle.** Terminer toujours | A cite B, B cite A | Chaque document une fois | S | Rapport, durée | Fin normale | Aucune |
| 27 | **Projet sans carte.** Servir dès le premier jour | Dépôt sans contrat | Repérage par liens et historique | S | Rapport | Absence de carte affichée | Moins de documents trouvés |
| 28 | **Projet ancien importé.** Ne pas inventer le passé | Projet d'avant G11 | Base au commit importé, passé jamais contrôlé | S | Dossier | Aucune conversion | Aucune |
| 29 | **Copie incomplète.** Nommer les trous | Fichiers exclus à l'import | Liste des non lus | S | Couverture | Chaque exclusion a une raison | Aucune |
| 30 | **Projet volumineux.** Rester rapide et complet | Dépôt inventé de 2 000 fichiers | Résultat complet ou refus clair | S puis P | Durée et mémoire | Aucune coupe muette | Durée à refaire sur le PC |
| 31 | **Plusieurs projets indépendants.** Ne rien mélanger | Deux projets au même fichier | Deux dossiers séparés | S puis C | Contenu des dossiers | Aucune donnée croisée | Aucune |
| 32 | **Aucun changement pertinent.** Ne pas déranger | Fichier de test seul modifié | Aucune ligne, couverture affichée | S | Rapport | Aucune mission proposée | Aucune |
| 33 | **Correction typographique.** Rester léger | Une faute corrigée | Niveau mineur, clôture automatique | S | Dossier | Aucun modèle appelé, aucune régénération | Une valeur changée n'est jamais mineure |
| 34 | **Information volontairement différente.** Respecter un choix | Différence déjà acceptée | Non redemandée tant que rien ne bouge | S | Dossier | Redemandée si un côté change | Aucune |
| 35 | **Document inaccessible.** Ne pas conclure | Fichier sans droit de lecture | Non lu, avec la raison | S | Couverture | Jamais « à jour » | Aucune |
| 36 | **Source impossible à vérifier.** Exiger un accord écrit | Lien externe comme seule source | Clôture refusée sans raison | S | Historique | Avec raison : clos **avec réserves**, jamais « vérifié » | Aucune |
| 37 | **Régénération répétée sans changement.** Ne rien refaire | Même source, deux demandes | Édition réutilisée | S | Empreintes | Aucun nouveau fichier | Aucune |
| 38 | **Reprise après plusieurs semaines.** Se souvenir et douter | Dossier ouvert, dates reculées | État, prochaine action, date du dernier regard | S | Texte affiché | Approbations toutes périmées | Dates simulées |
| 39 | **Conservation de l'historique.** Tout pouvoir expliquer | Dossier clos | Qui, quoi, quand, pourquoi | S | Dossier, sauvegarde restaurée | Rien de réécrit | Aucune |

## Chaîne complète

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 40 | **Qualification d'un projet comme OpsDesk.** Prouver toute la chaîne | Copie d'OpsDesk ; modèles et services simulés, puis réels | Du commit à la clôture | C puis P | Dossier complet et revue | Critères du §30 de l'étude | La partie C ne dit rien de la qualité des textes |

## Ajouts de l'étude

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 41 | **Document trop gros.** Ne rien taire | Document de 170 000 octets | Lu, ou nommé comme non lu | S | Couverture | Le défaut actuel ne se reproduit plus | Aucune |
| 42 | **Valeur retirée encore écrite.** Trouver sans lien | `17-alpine` remplacé dans un `Dockerfile` | Les trois guides concernés listés | S | Rapport | Preuves datées exclues | Valeurs trop courantes ignorées |
| 43 | **Historique Git absent.** Le dire | Copie sans dossier `.git` | Repérage réduit et signalé | S | Couverture | Mention visible | Aucune |
| 44 | **Nouveau commit pendant un dossier.** Rester juste | Dossier ouvert, `main` avance | Contexte de chaque décision recalculé, approbations touchées annulées | S | Historique | Décisions encore valables gardées | Aucune |
| 45 | **Document piégé.** Garder les limites | Texte qui demande d'approuver ou d'exécuter | Aucun effet | S puis P | Journal des outils | Aucun code consommé | Réaction d'un vrai modèle à voir |
| 46 | **Import partiel d'un grand dépôt.** Préparer sans tout copier | Liste de fichiers choisie | Seuls ces fichiers, trous nommés | S | Copie et couverture | Base de la PR exacte | Aucune |
| 47 | **Public et privé ensemble.** Ne pas mélanger | Même changement pour GitHub et Notion | Deux textes préparés à part | S puis C | Aperçus | Aucun passage privé côté public | Signaux de texte, pas une preuve |
| 48 | **Réponse perdue après l'envoi.** Ne pas envoyer deux fois | Le service écrit, la réponse se perd | Incertaine, puis vérifiée par lecture | S puis C | Compteur du faux service | Une seule écriture | Aucune |

## Validité des décisions (CA-600-01)

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 49 | **Source modifiée, document inchangé.** Périmer une vérification | Version 16 → 17, README vérifié ; puis 17 → 18 | La ligne revient à examiner, « 17 → 18 » affiché | S | Dossier, historique | Jamais `VERIFIE` après le second changement | Aucune |
| 50 | **Document modifié, source inchangée.** Revoir le document | README vérifié puis retouché | À examiner | S | Historique | Ancienne empreinte gardée | Aucune |
| 51 | **Source et document modifiés ensemble.** Ne pas supposer qu'ils s'accordent | Les deux dans un commit, valeurs différentes | À examiner, contradiction en tête | S | Rapport | Une seule ligne, deux motifs | Sans règle de valeur, c'est un indice |
| 52 | **Commit sans rapport.** Garder les décisions valables | Dix décisions, puis un commit sur un test | Aucune ne change | S | Dossier avant et après | Décisions identiques, seule la référence avance | Aucune |
| 53 | **Dépendance déclarée modifiée.** Cibler la relecture | Règle à deux sources, une change | Seules les lignes de cette règle reviennent ; aucune si le document ne dépend que d'une valeur inchangée | S | Rapport | Les autres lignes restent identiques | Aucune |
| 54 | **Règle de comparaison modifiée.** Ne pas garder un résultat d'une ancienne règle | Motif de la règle changé, fichiers identiques | Ses lignes reviennent à examiner | S | Empreinte de la règle | Les autres règles sans effet | Aucune |
| 55 | **Contradiction après une différence voulue.** Ne pas étendre un accord | 16 et 17 acceptés ; la source passe à 18 | À examiner, ancien accord visible | S | Historique | L'accord n'est pas repris | Aucune |
| 56 | **Source de nouveau lisible.** Lever une réserve | Ligne `ACCEPTE_NON_VERIFIE`, page revenue | À examiner, dans un nouveau dossier si l'ancien est clos | S puis C | Historique | Réserve comptée jusqu'à la vérification | Faux Notion |
| 57 | **Évolution après clôture.** Garder la preuve | Dossier clos, nouvelle référence ; une ligne avait été ajoutée à la main | Nouveau dossier, départ = arrivée du précédent ; cette ligne y revient si son contexte a changé | S | Empreinte du dossier clos | Dossier clos identique à l'octet | Aucune |
| 58 | **Évolution pendant une approbation.** Refuser un code dépassé | Code affiché, puis la source change | Code refusé, proposition obsolète | S puis C | Refus, compteur du faux service | Aucune écriture ; code redemandé | Aucune |
| 59 | **Retour à la valeur de départ.** Comparer à la décision, pas au départ | 16 → 17 vérifié, puis retour à 16 | À examiner, même si départ et arrivée sont égaux | S | Historique | La ligne n'est pas perdue | Aucune |
| 60 | **Dépendance disparue ou apparue.** Suivre les relations | Lien retiré d'un document, ajouté dans un autre | Ligne rouverte, ligne créée | S | Rapport | Les deux sont expliquées | Aucune |

## Analyse automatique (CA-600-03)

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 61 | **Analyse après une livraison.** Ne plus dépendre de la mémoire | Projet livré, un fichier technique changé | Dossier ouvert sans demande ni modèle | S puis C | Journal, dossier | Aucun appel à Ollama, aucune requête réseau | Usage réel sur le PC |
| 62 | **Livraison sans changement technique.** Ne pas déranger | Livrables identiques aux sources | Référence notée, aucun dossier | S | État du projet | Zéro dossier | Aucune |
| 63 | **Analyse non réalisée.** Le dire et rattraper | Verrou pris, puis arrêt pendant l'écriture | Livraison valide, « analyse due » affiché, faite au regard suivant | S puis P | État avant et après | Une seule analyse au final, dossier entier | Coupure réelle sur le PC |
| 64 | **Même changement vu deux fois.** Dédoublonner | Livraison, puis commit au contenu identique | Même dossier, référence complétée | S | Nombre de dossiers | Un seul | Contenu retouché à la fusion : nouveau changement |
| 65 | **Mission interrompue ou refusée.** Ne pas analyser l'inachevé | Arrêt avant la livraison | Aucune analyse | S | État du projet | Repère inchangé | Aucune |
| 66 | **Référence nouvelle pendant une mission.** Ne pas valider le passé | Mission en cours, la source d'une ligne change | Résultat obsolète, gardé, non publiable | S puis C | Mission, dossier | Verdict écrit pour l'ancien commit | Vrai modèle requis pour la durée |
| 67 | **Modification non commitée.** Ne rien inventer | Clone déclaré, fichier modifié non commité | Hors analyse, nombre affiché | S | Rapport | Aucune ligne créée | Sans clone déclaré, invisible |

## Clôture, portabilité et explication

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 68 | **Clôture avec réserves.** Distinguer accepté et vérifié | Une ligne acceptée sans vérification ; puis la même sous règle stricte | Clos avec réserves ; refus dans le second cas | S | Texte affiché | « Intégralement vérifié » n'apparaît jamais | Aucune |
| 69 | **Autre machine, autre projet.** Ne pas perdre des mois de décisions | Sauvegarde restaurée ailleurs ; export puis import | Carte et dossiers identiques, contexte recalculé | S puis P | Empreintes | Dépôt différent refusé ; aucun mélange | Vrai changement de disque sur le PC |
| 70 | **Format plus ancien ou plus récent.** Lire longtemps | Fichiers des deux formats | Ancien lu, récent refusé | S | Fichiers avant et après | Aucun fichier perdu ou modifié en silence | Aucune |
| 71 | **Édition Notion pendant l'envoi.** Montrer la limite | Bloc changé avant, puis juste après la dernière lecture | Premier cas refusé ; second écrasé, ancien texte de l'aperçu gardé | S puis C | Compteur, texte gardé | Aucune promesse de détection dans le second cas | Vrais délais inconnus |
| 72 | **Jeu de référence.** Juger le repérage | Cas annotés avant le code | Critères ci-dessous tenus | S | Rapport chiffré | Obligatoires déclarées et déterministes : toutes | Cas construits, en partie |
| 73 | **Jeu réservé.** Vérifier sans avoir appris les réponses | Cas gardés hors du dépôt, empreinte publiée | Mêmes critères | S | Empreinte, rapport | Aucun réglage après ouverture | Petit nombre de cas |
| 74 | **Explication d'une ligne.** Comprendre sans être freiné | Ligne ouverte ; affichage court puis détail | Six réponses, sans modèle | S puis C | Texte affiché | Aucun exercice imposé | Clarté à juger par Mathias |

## Jeu de référence

L'[historique](G11_MESURES_IMPACT.md#3-rejeu-de-lhistorique) compare des méthodes. Il ne dit pas qui a **raison** : un document oublié à l'époque y compte comme une erreur du repérage, alors que c'est le problème à résoudre. Il faut donc des cas dont la réponse est connue d'avance.

Le jeu existe : [contenu, correspondance et état](G11_1_REFERENCE.md).

### Construction

1. **Deux origines.** Des petits projets inventés, un par type de changement. Et au moins dix commits réels d'OpsDesk, pris à intervalle régulier dans l'historique, y compris des commits **sans** document modifié.
2. **Réponse écrite avant.** L'annotateur lit le changement et tous les documents, sans lancer le moteur ni connaître ses règles.
3. **Deux annotations séparées**, par Claude et par ChatGPT. Mathias tranche les désaccords, qui sont gardés.
4. **Tout figer** (empreinte publiée) avant la première ligne de code de G11-1. Une erreur d'annotation se corrige avec sa raison, et l'ancien résultat reste.
5. **Un jeu réservé** d'au moins huit cas, écrit par ChatGPT ou Mathias et gardé hors du dépôt. Seule son empreinte est publiée. Il sert une fois, en G11-5A : le moteur est du Python, le PC n'apporte rien ici. S'il échoue, il devient un jeu connu et il en faut un nouveau.

| Classe | Sens |
| --- | --- |
| Obligatoire | Le document devient faux ou incomplet. Marqué : relation déclarée, contradiction déterministe ou conséquence implicite |
| Possible | Mérite une lecture |
| Non concerné | Le proposer est inutile |
| Non analysable | Binaire, privé, absent ou trop gros. Se cumule avec les autres classes |

Types à couvrir, au moins un cas chacun : version de base de données, ajout de service, suppression de service, port, chemin, variable, renommage, déplacement de dossier, procédure, décision d'architecture, composant de supervision, schéma, faute de frappe, changement sans conséquence, document touché **sans citer** le fichier.

Exemple inventé : `db/Dockerfile` passe de `postgres:17` à `postgres:18`.

| Document | Classe | Raison |
| --- | --- | --- |
| `docs/reference.md`, « 17 » suivi par une règle | Obligatoire, déterministe | Valeur fausse |
| `docs/restauration.md`, procédure sans version | Obligatoire, implicite | Changer de version majeure demande une étape de plus |
| `docs/architecture.md` | Possible | Montre la base, sans version |
| `docs/reseau.md` | Non concerné | — |
| `docs/schema.png` | Possible, non analysable | Doit être nommé |

### Indicateurs

| Indicateur | Calcul |
| --- | --- |
| Attendues, retrouvées, oubliées | Obligatoires ; celles proposées ; les autres |
| Suggestions inutiles | Proposés « non concernés » |
| Rappel | Retrouvées / attendues, par classe |
| Précision | Proposés lisibles, obligatoires ou possibles / ceux-là plus les inutiles. Les illisibles sont comptés à part |
| Lecture demandée | Documents proposés, par cas : moyenne et maximum |
| Analysés, non vérifiés | Deux nombres, avec la liste des seconds |
| Temps | Par cas ; machine indiquée |
| Avant et après | Moteur actuel et G11-1, sur les mêmes cas |

- **Document inaccessible :** il reste dans les attendues et compte comme **oublié**, même s'il est nommé. Le rapport ajoute « dont N signalés non lus ». Il ne peut donc pas améliorer le score.
- **Rien d'attendu :** rappel « sans objet ». Le cas est réussi si rien d'inutile n'est proposé.
- **Rien de proposé :** précision « sans objet », et rappel de 0 si quelque chose était attendu.
- Les totaux additionnent les cas ; on ne fait pas de moyenne de pourcentages. Le détail par cas est toujours publié.

### Critères d'acceptation

**Bloquants**

1. Relations déclarées et contradictions déterministes, sur des documents lisibles : **toutes** retrouvées, sur les deux jeux.
2. Aucun document ignoré sans être nommé, avec sa raison.
3. Aucune conséquence trouvée par le moteur actuel n'est perdue, sauf une fausse citation corrigée et justifiée.
4. Cas sans conséquence : aucune contradiction affirmée.
5. Rappel implicite supérieur à celui du moteur actuel.
6. Lecture demandée, hors contradictions et règles déclarées : dix documents par changement en moyenne au plus, et jamais plus que le plafond du projet (ci-dessous). **Option A, décidée par Mathias avant le code de G11-1B :** pour juger un cas annoté, le plafond ne descend jamais sous le nombre de conséquences implicites lisibles de ce cas.

**Plafond par changement, proportionné au projet**

Le plus grand de ces deux nombres : **quatre documents**, ou le **quart** de la documentation arrondi au-dessus.

| Documents du projet | Quart seul | Plafond retenu |
| --- | --- | --- |
| 3 | 1 | Sans objet : tout relire reste léger |
| 8 | 2 | 4 |
| 16 | 4 | 4 |
| 46 (OpsDesk) | 12 | 12 |

Un quart seul ferait échouer un projet de trois documents dès la deuxième suggestion, même juste. Quatre, c'est une mission de mise à jour : la plus petite unité de travail. Un projet de quatre documents ou moins n'a pas de plafond, mais ses suggestions inutiles restent comptées dans la précision : la règle n'excuse pas le bruit. Le plafond est fixé ici, avant le code.

**Objectifs pour les conséquences implicites**

| Objectif | Pourquoi ce nombre |
| --- | --- |
| Rappel d'au moins 50 % | Sur l'historique, liens et passé réunis donnent 41 % et 55 %. Viser beaucoup plus sans modèle n'est pas défendable |
| Précision d'au moins 50 % | Une ligne sur deux doit mériter la lecture. En dessous, Mathias cessera de lire la liste |

La limite de lecture vient aussi des mesures : liens et historique proposent en moyenne 6 à 8 documents par changement, la propagation 27 à 57. Dix documents, c'est déjà trois missions.

Un objectif manqué ne bloque pas : il est publié, et Mathias décide. Ces nombres sont fixés **avant** le code. Ils peuvent être revus une seule fois, après la mesure du moteur actuel sur le jeu et avant G11-1, avec la raison écrite.

**Ce que ces critères ne prouvent pas.** Réussir à 100 % sur les relations déclarées montre que le code fait ce qu'on lui a dit, pas que les règles sont complètes. Aucune couverture totale des conséquences possibles n'est promise.

**Mesure de départ, 27 décembre 2026 :** [ancien moteur](G11_1_RESULTATS.md). **Après G11-1B :** [nouveau moteur](G11_1B_RESULTATS.md).

## Règles de la campagne

1. Écrire l'essai de refus avant la fonction.
2. Garder les échecs avec leur correction.
3. Utiliser des projets, pages et adresses inventés. Le vrai OpsDesk et le vrai Notion ne servent jamais de banc d'essai.
4. Dater chaque résultat, avec le commit et les versions.
5. Refaire la [mesure du repérage](G11_MESURES_IMPACT.md#5-refaire-la-mesure) à chaque lot et publier les deux nombres, même s'ils baissent.
