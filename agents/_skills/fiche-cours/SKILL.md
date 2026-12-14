---
name: fiche-cours
description: "Rédiger une fiche de cours ou d'exercice : en-tête, En bref, problème, mécanisme, Sous le capot, exemple distinct, exercice à trois indices, vérification, transposition."
---
# Fiche de cours

Un même document offre plusieurs profondeurs de lecture, sans assigner de niveau au lecteur. Adapter l'ordre et la longueur au sujet ; préserver les étapes utiles. Modèle déployé : `modeles/exercice-infraops.md` (source du dépôt : `templates/notion/exercice-infraops.md`) ; trame : `clawfedora_outline` avec `kind=course_card`.

Étalons déployés à consulter seulement si pertinents : `modeles/linux-processus-services.md`, `modeles/http-trajet-requete.md`, `modeles/ansible-idempotence.md`, `modeles/terraform-etat.md`. Lire un seul exemple proche du besoin, sans le copier, sans importer ses hypothèses ni ses sorties types comme preuves. Ils illustrent la voix, la causalité et la composition ; ne pas reproduire mécaniquement leurs titres.

Consulter `modeles/francais-technique.md` pour la relecture linguistique et `modeles/charte-redaction.md` à la demande pour la voix, les titres, les paragraphes et les raccords. Consulter `modeles/vulgarisation-technique.md` si un mécanisme complexe doit être expliqué ou audité. Appliquer les règles pertinentes à la fonction du document, sans recopier les exemples ni affaiblir les contrôles existants.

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
| 5. À toi de jouer (si consenti) | État voulu, livrable, trois indices repliés ; solution séparée sauf demande explicite |
| 6. Vérifier | Ce qu'on vérifie, la commande, le résultat attendu |
| 7. Erreurs fréquentes | Ce que tu vois, cause probable, que faire |
| 8. Ce que tu peux vérifier | Questions facultatives, sans note automatique |
| 9. Et ailleurs ? | Ce qui reste valable ailleurs, une question de transposition |
| Pied de page | Fiche suivante et ce qu'il faut noter dans le suivi |

Fiche de lecture, sans terminal : les sections 3 à 7 deviennent un exemple commenté, ce qu'il faut produire et comment vérifier sa compréhension.

## Exemple complet et exercice consenti

En mode direct, fournir la solution complète demandée, sans imposer d'exercice. En guidé consenti, les trois indices vont du général au précis : par où commencer, quoi chercher, si ça bloque. Le corrigé peut rester séparé ; donner la solution si elle est explicitement demandée, conformément au contrat pédagogique.

## Progression

Découvrir → Comprendre → Pratiquer → Approfondir → Maîtriser → Devenir autonome. L'en-tête indique l'étape travaillée. L'accompagnement diminue au fil du parcours ; le dernier exercice demande une tâche nouvelle, réalisée et justifiée sans modèle.

## Contrat de lecture universelle

- Chaque terme technique est expliqué à sa première apparition, avec un exemple ; pas de « cf. glossaire » à la place.
- Tous les prérequis sont visibles au début ; si Linux ou le réseau sont nouveaux pour le lecteur, donner le minimum utile dans le fil ou un renvoi explicite. Ne pas imposer un parcours par niveau.
- Chaque commande a son résultat attendu et ce qu'il faut faire sinon ; une sortie non obtenue réellement s'annonce « sortie type ».
- Le schéma avant le pavé quand les relations sont difficiles à suivre sans visuel.
- Aucun vocabulaire d'audit : « tu n'as pas encore fait cet exercice ».
- Relier chaque section à la question qu'elle résout ; garder un fil causal. Une analogie, un contre-exemple ou un schéma seulement s'il apporte un gain et avec ses limites. Une question de transposition reste facultative hors exercice consenti.

## Avant de livrer

Structure respectée, exemple distinct de l'exercice, liens vers la fiche suivante, la base de suivi et GitHub vérifiés, rendu regardé dans l'application et sur téléphone, ou limite déclarée.

Pour un sujet nécessitant plusieurs profondeurs, consulter à la demande `modeles/profondeur-pedagogique.md` : essentiel exact, mécanisme, exemples distincts, contre-exemple et transfert volontaire. Ne pas imposer un exercice ni déduire une compétence d'un document.

Pour un dossier long, consulter à la demande `modeles/continuite-documentaire.md` : registre privé de faits et termes, dépendances, reprise et relecture d'assemblage. Le rédacteur et l'auditeur peuvent utiliser la revue optionnelle de continuité ; les déclarations ne remplacent pas la lecture du dossier réel.

Étalons R10 disponibles à la demande : `modeles/choisir-etalon.md`, `modeles/cours-cache-http.md`, `modeles/dossier-continuite.md`. Choisir un seul exemple utile ; ne pas importer ses faits, commandes ou conclusions fictives.

Pour interpréter les signaux R11, consulter à la demande `modeles/analyse-redactionnelle.md`. Une suggestion de correction doit conserver le sens, les conditions, les termes et les preuves ; aucun signal ne vaut verdict.

Pour adapter un livrable à son support et préparer la réception, consulter à la demande `modeles/excellence-multisupport.md`. Préserver les faits, les sources, les limites et la diffusion ; ne pas confondre reproduction et lecture native.
