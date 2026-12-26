# G05-T5d — GitHub et Notion depuis une conversation native

Lot T5d de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md) (U09, T-19), nécessaire avant T6 : sans lui, ces fonctions disparaîtraient avec l'Atelier.

Décision de Mathias du 26 décembre 2026 : un programme séparé lit le jeton, au moment d'une opération approuvée. Ni le Gateway ni les modèles ne le reçoivent.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `native_remote.py`, `remote_tokens.py`, deux traitements détachés dans `native_missions.py`, toolkit 0.13.0, `scripts/linux/27_remote_tokens.sh` |
| Testé automatiquement (CI) | `tests/test_native_remote.py`, avec un faux GitHub et un faux Notion en boucle locale |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux jetons : 44 verdicts en quatre parties, [rapports](evidence-g05-t5d/) |
| Vrais GitHub et Notion, TLS, vrais jetons | `NOT_RUN` |
| Poste physique | `NOT_RUN`. Verdict inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Usage

| Commande | Effet après le code |
| --- | --- |
| `/depot lire propriétaire/dépôt SHA` | Ajoute au projet les textes du dépôt, à ce commit exact |
| `/depot livrables … atelier/branche deliverables/dossier` | PR brouillon avec les livrables d'un projet terminé |
| `/depot travail … atelier/branche jalon chemins` | PR brouillon du jalon en cours |
| `/page lire <lien>` | Ajoute une page Notion aux sources du projet, réservée à ce PC |
| `/page modifier <lien du bloc>` + nouveau texte | Lit le bloc et prépare la comparaison |
| `/page relire` | Montre l'ancien et le nouveau texte ; le code remplace ce seul bloc |

`/depot` et `/page` seuls affichent l'aide, l'état des jetons et les opérations du projet.

Ces noms ne sont pas `/github` et `/notion` : OpenClaw a déjà des compétences ainsi nommées, qui répondaient à la place (mesuré sur le candidat).

## 3. Déroulement

1. **Préparer.** Une personne tape la commande. Rien ne part sur le réseau et aucun jeton n'est ouvert. La réponse montre la cible et le contenu entier, page par page.
2. **Approuver.** Le code vient après la dernière page. Il vaut 15 minutes, une fois, pour ce projet, cette cible et ce contenu.
3. **Exécuter.** Un processus détaché du Gateway reconstruit le contenu. À la moindre différence, il s'arrête sans rien envoyer. Sinon il ouvre le jeton utile, écrit un reçu, puis agit une seule fois.
4. **Constater.** `/projet` donne le résultat. Un échec ou un arrêt brutal est signalé, jamais relancé.

Les moteurs sont ceux de l'Atelier, avec leurs refus : PR brouillon sur une nouvelle branche, aucun workflow, aucun secret reconnu, base inchangée, un bloc Notion simple et non modifié depuis l'aperçu. Aucune fusion, aucune suppression.

## 4. Jetons

| Nom | Sert à | Droit à lui donner |
| --- | --- | --- |
| `github-lecture` | `/depot lire` d'un dépôt privé. Facultatif pour un petit dépôt public ; au-delà d'une cinquantaine de fichiers, GitHub limite les lectures sans jeton | Contenu, en lecture, sur les dépôts choisis |
| `github-ecriture` | `/depot livrables` et `/depot travail` | Contenu et pull requests, en écriture, sur les dépôts choisis |
| `notion-lecture` | Toutes les commandes `/page` | Intégration en lecture, pages choisies |
| `notion-ecriture` | Remplacer un bloc | Intégration en modification, pages choisies |

- `scripts/linux/27_remote_tokens.sh set NOM` demande le jeton dans un terminal, sans l'afficher. Jamais dans une conversation.
- Un fichier privé par jeton, dans `state/remote-tokens`, exclu des sauvegardes. Un fichier lié, partagé ou lisible par d'autres est refusé.
- Le jeton n'entre dans aucun environnement, argument, reçu ou message d'erreur.

**À confirmer par Mathias :** la décision parle d'une *écriture* approuvée. Or lire Notion exige aussi un jeton. J'ai appliqué la même règle aux lectures : un code avant chaque lecture, avec un jeton distinct qui ne sert qu'à lire. Modifier un bloc demande donc deux codes.

## 5. Résultats sur le candidat

| Sujet | Mesuré |
| --- | --- |
| Avant le code | Aucune requête, aucun modèle sollicité |
| Lecture d'un dépôt | Jeton de lecture seul, aucune écriture |
| Bloc Notion | Comparé avec le jeton de lecture, puis un seul `PATCH`. L'autre bloc est intact |
| PR brouillon | Créée une fois ; le code rejoué est refusé |
| Livrable modifié après la relecture | Rien n'est envoyé |
| Code tapé dans la conversation d'un autre projet, ou client en lecture seule | Refusé |
| Outil de modèle ou `POST /tools/invoke` | Aucune de ces commandes n'existe (404) |
| Modèle qui demande à lire le fichier du jeton | Le jeton ne lui parvient pas |
| Panne du service, qui répète le jeton dans son erreur | Échec annoncé, jeton absent partout, aucune relance |
| Processus tué en pleine publication | « Fin inconnue », contrôle à distance demandé, aucune relance |
| Recherche du jeton | Dans ses seuls fichiers : ni environnement, ni argument, ni journal, ni conversation |
| Réseau du Gateway | Aucun contact avec GitHub ou Notion |

## 6. Limites

1. **Même compte Unix.** Le jeton n'est pas transmis au Gateway, mais un programme malveillant lancé sous ton compte pourrait lire son fichier. Des jetons limités à quelques dépôts et pages réduisent ce risque.
2. Une publication interrompue peut laisser une branche sans PR. Rien n'est effacé automatiquement.
3. Au-delà d'environ 90 000 caractères affichés, l'approbation est refusée ici. La commande du terminal reste disponible.
4. `/depot livrables` montre le contenu entier, pas une comparaison : un fichier du même nom dans le dépôt serait remplacé dans la proposition. L'écran le dit, et GitHub montre la différence avant la fusion.
5. Restent hors conversation, en ligne de commande : créer un dépôt, régler ses protections, modifier plusieurs blocs, un texte mis en forme, un tableau ou une image Notion. À trancher avant T6.
6. Le contenu envoyé à GitHub peut reprendre des notes Notion personnelles présentes dans le projet. L'écran avertit ; la relecture décide.
7. Une PR envoie ses fichiers sans droit d'exécution. Un script qui l'avait le perd dans la proposition ; l'écran le dit. C'est aussi le cas depuis l'Atelier.
8. La copie du dépôt ignore certains fichiers (binaires, gros, sensibles, extensions inconnues). Un tel fichier proposé dans `/depot travail` est montré « absent de la copie », sans comparaison avec l'original.
9. R07 reste ouvert : ne pas utiliser le bouton « Connect My GitHub ».

## 7. Mutations et non-régression

Vingt-sept protections retirées une à une : toutes détectées. 

Contrôles précédents rejoués sur le candidat, tous réussis : admission 19, surfaces 32, projets 27, missions 27, dialogues 33, intégrations 27, identités 13, pièces jointes et compaction (cinq parties chacune), contrat de fin, schéma, outils natifs et taille des prompts. Missions et intégrations ont été rejouées après les corrections du §8, comme les 44 verdicts de ce lot.

Un essai n'a pas démarré du premier coup : le Gateway du témoin de compaction n'était pas prêt après 120 secondes, sans aucun verdict. Relancé seul, il a réussi en 45 secondes. Cause non établie ; la lenteur de la machine d'essai est l'hypothèse retenue.

## 8. Auto-audit

Fait par l'auteur du code, à la demande de Mathias. **Ce n'est pas un contre-audit indépendant.** Mathias a choisi de le retenir, sans attendre celui de ChatGPT. Chaque constat a été reproduit par un test rouge, puis corrigé.

| Constat | Gravité | Suite |
| --- | --- | --- |
| Un jeton Notion (ou `ghs_`, `ghr_`) présent dans un livrable n'était pas reconnu : il pouvait partir dans une PR. Défaut antérieur, commun à l'Atelier | P2 | Ces formats sont refusés partout où les secrets sont cherchés |
| `/depot travail` annonçait « Nouveau fichier » pour un fichier existant que la copie locale avait ignoré : le remplacement n'était pas dit | P2 | Écran corrigé (limite 8) |
| L'écran ne disait ni la branche de base, ni la perte du droit d'exécution, ni la visibilité d'un dépôt public | P2 | Ajouté |
| PR créée mais reçu impossible à écrire (disque plein) : « échec » sans l'adresse de la PR ni consigne de contrôle | P3 | Le message dit que l'opération est faite et donne son adresse |
| Jeton `github-lecture` refusé : découvert après avoir dépensé le code | P3 | Dit avant le code |
| Une simple lecture en échec demandait un contrôle à distance inutile | P3 | Réservé aux écritures |
| La documentation disait le jeton inutile pour tout dépôt public | P3 | Corrigé (§4) |

Vérifié sans défaut trouvé : code lié au contenu exact, usage unique, relecture avant envoi, isolement entre projets, droits et liens des fichiers de jeton, exclusion des sauvegardes, absence de repli sur les variables d'environnement, messages d'erreur sans jeton.
