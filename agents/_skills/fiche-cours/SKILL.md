---
name: fiche-cours
description: "Rédiger une fiche de cours ou d'exercice : en-tête, En bref, problème, mécanisme, Sous le capot, exemple distinct, exercice à trois indices, vérification, transposition."
---
# Fiche de cours

Une même structure d'une fiche à l'autre : c'est ce qui permet au débutant de s'y retrouver et à l'expérimenté d'aller droit au but. Modèle : `modeles/exercice-infraops.md` ; trame : `clawfedora_outline` avec `kind=course_card`.

## Structure

| Section | Rôle |
| --- | --- |
| En-tête (objectif, bleu) | Ce qu'on saura faire, durée estimée, étape de progression, prérequis |
| En bref (vert) | Cinq lignes au plus : points clés et commande ou fichier central |
| 1. Le problème | Une situation concrète qui montre pourquoi l'outil existe |
| 2. Comment ça marche | Le mécanisme, un schéma pédagogique, les mots à connaître avec un exemple, la place de l'outil dans le projet |
| Sous le capot (replié) | Détails, compromis, cas limites, documentation officielle |
| 3. Un exemple complet | **Un autre cas que l'exercice**, entièrement réalisé, sorties expliquées |
| 4. Préparer | Vérifications de départ avec commande et résultat attendu ; installation conditionnelle |
| 5. À toi de jouer | État voulu, livrable, trois indices repliés ; aucune solution |
| 6. Vérifier | Ce qu'on vérifie, la commande, le résultat attendu |
| 7. Erreurs fréquentes | Ce que tu vois, cause probable, que faire |
| 8. Ce que tu dois savoir expliquer | Quatre à six questions à cocher |
| 9. Et ailleurs ? | Ce qui reste valable ailleurs, une question de transposition |
| Pied de page | Fiche suivante et ce qu'il faut noter dans le suivi |

Fiche de lecture, sans terminal : les sections 3 à 7 deviennent un exemple commenté, ce qu'il faut produire et comment vérifier sa compréhension.

## Exemple complet, oui ; solution, non

Les trois indices vont du général au précis : par où commencer, quoi chercher, si ça bloque. Le corrigé, s'il existe, vit sur une page séparée, à ouvrir après une vraie tentative.

## Progression

Découvrir → Comprendre → Pratiquer → Approfondir → Maîtriser → Devenir autonome. L'en-tête indique l'étape travaillée. L'accompagnement diminue au fil du parcours ; le dernier exercice demande une tâche nouvelle, réalisée et justifiée sans modèle.

## Contrat débutant

- Chaque terme technique est expliqué à sa première apparition, avec un exemple ; pas de « cf. glossaire » à la place.
- Tous les prérequis sont visibles au début.
- Chaque commande a son résultat attendu et ce qu'il faut faire sinon ; une sortie non obtenue réellement s'annonce « sortie type ».
- Le schéma avant le pavé quand les relations sont difficiles à suivre sans visuel.
- Aucun vocabulaire d'audit : « tu n'as pas encore fait cet exercice ».

## Avant de livrer

Structure respectée, exemple distinct de l'exercice, liens vers la fiche suivante, la base de suivi et GitHub vérifiés, rendu regardé dans l'application et sur téléphone, ou limite déclarée.
