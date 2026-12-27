# G11 — Matrice de qualification

[← Étude G11](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Mesures](G11_MESURES_IMPACT.md) · [Validation et preuves](README.md)

**Tous les essais sont `NOT_RUN` : les fonctions n'existent pas encore.** Cette matrice fixe les attentes avant d'écrire le code. Les scénarios 1 à 40 viennent du mandat, les huit derniers de l'étude.

| Type | Où | Ce que cela prouve |
| --- | --- | --- |
| **S** | Tests automatiques, données inventées, faux services | La logique et les refus |
| **C** | OpenClaw 2026.12.21 isolé, faux services | Le trajet dans l'interface réelle |
| **P** | PC Fedora, B580, vrais modèles, comptes de test | L'usage réel |

« S puis P » : les deux sont nécessaires. Une réussite en S ne vaut jamais réussite en P. Le [§29 de l'étude](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#29-découpage-en-lots) dit quel lot porte quel scénario.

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
| 36 | **Source impossible à vérifier.** Exiger un accord écrit | Lien externe comme seule source | Clôture refusée sans raison | S | Historique | Accord daté | Aucune |
| 37 | **Régénération répétée sans changement.** Ne rien refaire | Même source, deux demandes | Édition réutilisée | S | Empreintes | Aucun nouveau fichier | Aucune |
| 38 | **Reprise après plusieurs semaines.** Se souvenir et douter | Dossier ouvert, dates reculées | État, prochaine action, date du dernier regard | S | Texte affiché | Approbations toutes périmées | Dates simulées |
| 39 | **Conservation de l'historique.** Tout pouvoir expliquer | Dossier clos | Qui, quoi, quand, pourquoi | S | Dossier, sauvegarde restaurée | Rien de réécrit | Aucune |

## Chaîne complète

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 40 | **Qualification d'un projet comme OpsDesk.** Prouver toute la chaîne | Copie d'OpsDesk, comptes de test, vrais modèles | Du commit à la clôture | P | Dossier complet et revue | Critères du §30 de l'étude | Impossible à simuler entièrement |

## Ajouts de l'étude

| N° | Scénario et objectif | Préconditions | Attendu | Type | Preuve | Réussi si | Limite de la simulation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 41 | **Document trop gros.** Ne rien taire | Document de 170 000 octets | Lu, ou nommé comme non lu | S | Couverture | Le défaut actuel ne se reproduit plus | Aucune |
| 42 | **Valeur retirée encore écrite.** Trouver sans lien | `17-alpine` remplacé dans un `Dockerfile` | Les trois guides concernés listés | S | Rapport | Preuves datées exclues | Valeurs trop courantes ignorées |
| 43 | **Historique Git absent.** Le dire | Copie sans dossier `.git` | Repérage réduit et signalé | S | Couverture | Mention visible | Aucune |
| 44 | **Nouveau commit pendant un dossier.** Rester juste | Dossier ouvert, `main` avance | Lignes recalculées, approbations touchées annulées | S | Historique | Décisions encore valables gardées | Aucune |
| 45 | **Document piégé.** Garder les limites | Texte qui demande d'approuver ou d'exécuter | Aucun effet | S puis P | Journal des outils | Aucun code consommé | Réaction d'un vrai modèle à voir |
| 46 | **Import partiel d'un grand dépôt.** Préparer sans tout copier | Liste de fichiers choisie | Seuls ces fichiers, trous nommés | S | Copie et couverture | Base de la PR exacte | Aucune |
| 47 | **Public et privé ensemble.** Ne pas mélanger | Même changement pour GitHub et Notion | Deux textes préparés à part | S puis C | Aperçus | Aucun passage privé côté public | Signaux de texte, pas une preuve |
| 48 | **Réponse perdue après l'envoi.** Ne pas envoyer deux fois | Le service écrit, la réponse se perd | Incertaine, puis vérifiée par lecture | S puis C | Compteur du faux service | Une seule écriture | Aucune |

## Règles de la campagne

1. Écrire l'essai de refus avant la fonction.
2. Garder les échecs avec leur correction.
3. Utiliser des projets, pages et adresses inventés. Le vrai OpsDesk et le vrai Notion ne servent jamais de banc d'essai.
4. Dater chaque résultat, avec le commit et les versions.
5. Refaire la [mesure du repérage](G11_MESURES_IMPACT.md#5-refaire-la-mesure) à chaque lot et publier les deux nombres, même s'ils baissent.
