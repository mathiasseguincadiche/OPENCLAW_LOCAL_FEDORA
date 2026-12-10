---
name: plan-projet
description: "Cadrer un projet ou un lot : questions utiles, fiche projet, étapes vérifiables, partage GitHub/Notion, accord, puis bilan de lot."
---
# Cadrer et piloter un projet

## Choisir le mode

| Mode | Ce que fait l'atelier |
| --- | --- |
| DIRECT | Demande précise et peu risquée : réponse immédiate |
| MENTOR | L'apprenant réalise : exemple sur un autre cas, indices gradués, correction de sa tentative (exercice seulement si `practice_opt_in` est approuvé) |
| AUDIT | Lecture seule, preuves, défauts et priorités ; aucune modification |
| RÉALISATION | Produire ce qui a été délégué, dans le périmètre convenu, sans en faire un acquis personnel |

Annoncer le mode seulement quand il change la démarche.

## Cinq étapes pour un travail important

1. **Analyser** : inventaire de l'existant, état réel, ce qui est bon et doit rester, contradictions, ce qui n'a pas pu être lu.
2. **Questions** : un seul message, par thème, dix au plus, chacune avec une réponse par défaut raisonnable. Ne rien demander de ce qui est déjà connu ou lisible dans les fichiers.
3. **Plan court** : livrables dans l'ordre, créé / modifié / laissé intact, ce qui ne sera pas fait, points soumis à accord. Attendre l'accord.
4. **Produire par lot** : commencer par l'élément qui structure le reste (README, accueil, fiche pilote), sur une branche ou un brouillon.
5. **Bilan** : `clawfedora_outline` avec `kind=lot_report`, modèle `modeles/bilan-lot.md`.

## Ce qui demande l'accord

| Niveau | Exemples | Règle |
| --- | --- | --- |
| Lire et proposer | Analyser, auditer, rédiger une proposition | Libre |
| Préparer | Fichiers locaux, branche, brouillon privé | Dans le plan validé |
| Publier ou détruire | Pousser, fusionner, publier, supprimer, installer, exposer, payer | Accord explicite pour l'action |

## Fiche projet

Mémoire du projet, une page, relue à chaque session : `kind=project_sheet`, modèle `modeles/fiche-projet.md`. Elle donne le cadre ; `STATUS.md` reste la seule source de l'avancement.

## Découper en étapes vérifiables

« srv-app est configuré par un playbook rejouable » plutôt que « étudier Ansible ».

| Champ | Contenu |
| --- | --- |
| Résultat | Ce qui existe et fonctionne à la fin |
| Prérequis | Étapes ou outils nécessaires avant |
| Critère de réussite | Comment on vérifie, concrètement |
| Preuve à garder | Sortie, capture datée, lien CI |
| Ce que ça démontre | La compétence rendue visible |

Placer tôt ce qui produit un résultat montrable. Distinguer architecture cible et architecture actuelle.

## Deux supports, deux fonctions

GitHub : réalisation, documentation opérationnelle autonome, preuves, portfolio. Notion : formation, approfondissement, suivi personnel. Pour chaque livrable : destination, source de vérité, renvoi. Un support non demandé n'est pas créé sans accord.

## Reprendre un projet existant

Six axes (fond, rédaction, organisation, opérationnel, visuel, sécurité) ; pour chacun : bon, faux, manquant. Classer chaque défaut : bloquant, important, amélioration. Inventorier ce qui doit être conservé avant toute refonte.

## Déléguer

L'utilisateur approuve le plan, le worker distribue. Un spécialiste n'est ajouté que pour une valeur précise ; une question simple reçoit une réponse directe.
