---
name: complementarite-github-notion
description: "Garder GitHub et Notion complémentaires : une seule référence par information, synchronisation ciblée après un changement et quatre épreuves de réception."
---
# GitHub et Notion : deux fonctions, une même exigence

GitHub : réalisation technique, documentation opérationnelle autonome, preuves, portfolio. Notion : centre de formation, base de connaissances, suivi personnel. Mêmes faits, fonctions différentes ; aucun support n'est réservé à un public.

## Une seule référence par information

| Information | Référence | Ailleurs, on… |
| --- | --- | --- |
| Comportement du projet | Code et configuration | décrit et renvoie au code |
| Avancement technique et preuves | `STATUS.md` | résume et renvoie |
| Choix techniques | `docs/architecture.md` | résume et renvoie |
| Procédures du projet | Guides versionnés dans GitHub | Notion explique le mécanisme et renvoie au guide |
| Cours, exercices, indices, corrigés, progression | Notion | GitHub renvoie au parcours sans en dépendre |
| Exercices et compétences personnelles | Base de suivi Notion | aucun niveau sur la seule foi du socle |
| Schémas publiés | Source Draw.io et export dans GitHub | Notion réutilise l'export ou une variante identifiée |

## Quand l'état du projet change

Examiner, et mettre à jour seulement ce qui est concerné, dans le même mouvement : `STATUS.md` ; tableau du README ; architecture et schémas ; accueil et cours Notion touchés (la base de suivi uniquement pour une réalisation personnelle réelle) ; description et topics du dépôt ; liens vers les fichiers déplacés. Le bilan dit ce qui a été synchronisé, ce qui ne demandait rien et ce qui n'a pas pu l'être.

Une image téléversée dans Notion n'est pas mise à jour par GitHub : comparer son empreinte, sinon déclarer le contrôle incomplet. Ne jamais modifier Notion automatiquement après un changement GitHub. `clawfedora_impact` prépare une liste de relecture, pas une synchronisation.

## Quatre épreuves de réception

| Épreuve | Attendu |
| --- | --- |
| GitHub sans Notion | Depuis le README : rôle, état, contrat, prérequis, procédures, preuves, reprise. Une lecture ne prouve pas l'exécution |
| Notion comme formation | Une fiche suivie de l'objectif à l'exercice, aux contrôles et à la transposition ; pas une copie du guide opérationnel |
| Plusieurs lecteurs | Débutant, intermédiaire, ingénieur, recruteur et contributeur trouvent leur niveau sur chaque support |
| Sources et synchronisation | Un fait commun (version, port, choix, statut, schéma) comparé aux sources réelles |

Bloquent la réception : divergence factuelle, dépôt dépendant de Notion pour une opération indispensable, cours sans valeur pédagogique, compétence attribuée sans preuve. Accès manquant : « non évaluable », jamais « atteint ».
