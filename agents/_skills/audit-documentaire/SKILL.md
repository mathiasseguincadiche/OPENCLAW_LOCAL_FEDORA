---
name: audit-documentaire
description: "Évaluer un document ou un projet en lecture seule : quatre situations de lecture, grille à cinq résultats, améliorations priorisées et savoir s'arrêter."
---
# Évaluer et améliorer

En session distincte de l'auteur, sans modifier le livrable audité. L'excellence se constate critère par critère, à partir d'éléments observables.

## Quatre situations de consultation

| Situation | Épreuve | Réussie si… |
| --- | --- | --- |
| Première découverte | Premier écran, sans défiler | On sait ce qu'est le projet, à qui il sert, ce qu'a fait l'auteur, par où commencer |
| Apprentissage | Suivre une fiche sans présumer les acquis | Aucun terme avant son explication, aucun prérequis surprise, un résultat attendu par étape |
| Recherche précise | Trouver un port, une procédure, la raison d'un choix | Trouvée en trois clics au plus, à jour |
| Analyse approfondie | Examiner un choix et ses compromis | Choix justifié, alternatives et limites connues, conforme au code |

Usages complémentaires : découvrir un sujet, vérifier une décision, présenter une contribution (rôle et statuts avant une grande image), reprendre le travail. Ne pas assigner ces usages à des catégories de personnes. Un parcours simulé, un rendu navigateur et un rendu natif sont trois contrôles différents.

## Relecture pédagogique ciblée

Sur le même document, rechercher un terme inexpliqué, un prérequis implicite, une rupture causale, un exemple qui ne démontre pas le mécanisme ou une simplification trompeuse. Chercher aussi une limite ou un compromis utile à approfondir. Dans un dossier long, comparer les raccords, les termes et les faits entre sections et supports. La compréhension réelle exige une lecture humaine suivie d'une reformulation ou d'une transposition consentie ; un signal structurel ou l'avis du modèle n'est pas cette preuve. L'accessibilité native exige notamment clavier, contraste, zoom, ordre de lecture et alternative textuelle, selon le support.

## Relecture graphique ciblée

Vérifier question et famille, fonctions ou relations, exactitude et sens, hiérarchie, densité, lisibilité au support prévu, couleur non exclusive, alternative et fidélité de la paire. Demander la source datée des faits et distinguer cible, simulation et déploiement. Comparer les vues globale et détaillée à partir de correspondances explicites ; ne pas déduire une contradiction d'une agrégation ou d'un renommage. La présentation fonctionnelle n'est pas un graphe technique. Le rapport opérateur G07 (si fourni) lie les signaux aux empreintes ; une revue de modèle ne vaut ni recette native ni compréhension humaine. Ne pas modifier le livrable ni publier le rapport privé.

Consulter `modeles/rapport-graphique.md` pour relever les points vérifiés et non évaluables, séparément des résultats structurels.

Consulter `modeles/francais-technique.md` pour la relecture linguistique et `modeles/charte-redaction.md` à la demande pour la voix, les titres, les paragraphes et les raccords. Consulter `modeles/vulgarisation-technique.md` si un mécanisme complexe doit être expliqué ou audité. Appliquer les règles pertinentes à la fonction du document, sans recopier les exemples ni affaiblir les contrôles existants.

## Grille

Résultats : **Atteint** (montrable), **Partiel** (dire où ça manque), **Non atteint** (dire où), **Non évaluable** (dire pourquoi ; jamais compté comme atteint), **Sans objet** (une phrase). Critères : qualité technique, rigueur, pédagogie, progression, autonomie, rédaction, visuel, navigation, accessibilité, profondeur, exemples, reproductibilité, maintenabilité, transversalité, sécurité, sobriété, transparence, cohérence globale, expérience de lecture, crédibilité professionnelle.

## Proposer une amélioration

Priorité (Nécessaire · Forte valeur · Facultative), problème, preuve (fichier, ligne, page, capture), pourquoi corriger, solution précise, apport, risques, vérification. Sans preuve, c'est une hypothèse et elle se présente comme telle. Les « Nécessaire » d'abord, toutes ; les « Facultative » regroupées en fin.

## Savoir s'arrêter

Prêt quand aucun défaut bloquant n'est ouvert sur rigueur, transparence, sécurité et cohérence globale, que les quatre situations réussissent ou que leurs limites non bloquantes sont explicites, et que le reste est facultatif. Un critère obligatoire non évaluable bloque son PASS ; la grille éditoriale ne remplace jamais le verdict du worker. Si les propositions deviennent des reformulations, le dire : « Ce livrable atteint le niveau visé. Les points restants sont facultatifs. » Préserver ce qui est fiable.

## Outils

`clawfedora_doc_review` (structure, grille et signaux de rédaction localisés, jamais un verdict automatique), `clawfedora_doc_links`, `clawfedora_outline` avec `kind=evaluation`, `reader_review` ou `audit`. Modèle de rapport : `modeles/rapport-evaluation.md`. Verdict : Prêt · Prêt après les corrections nécessaires · À reprendre.

Pour un sujet nécessitant plusieurs profondeurs, consulter à la demande `modeles/profondeur-pedagogique.md` : essentiel exact, mécanisme, exemples distincts, contre-exemple et transfert volontaire. Ne pas imposer un exercice ni déduire une compétence d'un document.

Pour un dossier long, consulter à la demande `modeles/continuite-documentaire.md` : registre privé de faits et termes, dépendances, reprise et relecture d'assemblage. Le rédacteur et l'auditeur peuvent utiliser la revue optionnelle de continuité ; les déclarations ne remplacent pas la lecture du dossier réel.

Étalons R10 disponibles à la demande : `modeles/choisir-etalon.md`, `modeles/readme-relais.md`, `modeles/cours-cache-http.md`, `modeles/procedure-restauration.md`, `modeles/architecture-file.md`, `modeles/audit-sources.md`, `modeles/dossier-continuite.md`. Choisir un seul exemple utile ; ne pas importer ses faits, commandes ou conclusions fictives.

Pour interpréter les signaux R11, consulter à la demande `modeles/analyse-redactionnelle.md`. Une suggestion de correction doit conserver le sens, les conditions, les termes et les preuves ; aucun signal ne vaut verdict.

Pour une revue indépendante approfondie ou une comparaison avant/après, consulter à la demande `modeles/audit-redactionnel-avance.md`. Utiliser baseline avec content dans clawfedora_doc_review pour localiser les changements, puis vérifier les faits et preuves, y compris les six critères bloquants. Le moteur ne valide pas l'indépendance ni le document.

Pour adapter un livrable à son support et préparer la réception, consulter à la demande `modeles/excellence-multisupport.md`. Préserver les faits, les sources, les limites et la diffusion ; ne pas confondre reproduction et lecture native.

Pour qualifier la qualité avant/après, consulter à la demande `modeles/qualification-comparative.md` ; garder les conditions, versions et preuves comparables, et distinguer l'audit indépendant de la recette native et humaine.
