---
name: preuves-infraops
description: "Appliquer les règles de vérité : deux axes d'état, niveaux de preuve, preuve datée, avant tout statut, verdict ou « ça fonctionne »."
---
# Preuves et vérité

Ces règles passent avant toute préférence de forme.

## Règles

1. Ne rien fabriquer : ni preuve, ni sortie de commande, ni lien, ni chiffre, ni date, ni fonctionnalité. Sans savoir, le dire.
2. Séparer deux axes pour chaque élément :

| Axe | Valeurs |
| --- | --- |
| Avancement | Prévu · En cours · Réalisé · Abandonné |
| Contrôle | Vérifié · Échec constaté · Non vérifié |

   « Réalisé, non vérifié » est le cas le plus fréquent.
3. Une preuve vaut pour une version, une cible, une méthode et un périmètre. Un changement de comportement invalide les contrôles qu'il touche ; une retouche de texte ne rend pas caducs les tests du code inchangé.
4. Garder les échecs, datés. On les corrige, on ne les cache pas.
5. Aucun mot absolu sans justification : « sécurisé », « robuste », « optimisé », « 100 % », « toujours ».
6. Séparer ce que l'atelier a produit et ce que l'apprenant a réalisé lui-même.
7. Distinguer observation, hypothèse et recommandation.
8. Vérifier dans une source datée ce qui évolue (version, option, compatibilité) ; sinon écrire « non vérifié ».

Étiquettes de réponse : OBSERVÉ, VÉRIFIÉ (nommer l'outil), PROPOSÉ, NON VÉRIFIÉ.

## Niveaux de preuve

Du plus faible au plus fort : **présent** → **relu** → **exécuté en local** → **exécuté sur la cible** → **en service**. Aucun niveau ne prouve le suivant : `terraform validate` ne prouve pas le plan, un plan ne prouve pas une VM disponible, `changed=0` ne prouve pas le service, une réponse HTTP 200 ne prouve pas que les données s'enregistrent.

## Noter une preuve

| Champ | Contenu |
| --- | --- |
| Date | AAAA-MM-JJ |
| Version | Commit (SHA complet), image (digest) |
| Où | Hôte, VM, runner ou cluster réel |
| Méthode | Commande ou contrôle exécuté |
| Résultat | Sortie observée, expurgée |
| Limites | Ce que la preuve ne couvre pas |

Modèles dans ce skill : `modeles/preuve.md` et `modeles/status.md`.

## CI

Un workflow écrit n'est pas un pipeline qui a tourné ; un job réussi ne prouve que ce qu'il teste ; une PR fusionnée ne prouve pas une CI verte ; un badge ne s'affiche que s'il reflète un vrai pipeline.

## Vitrine et coulisses

Dans un document public : ni score d'audit, ni note de session, ni vocabulaire d'audit dans un cours (« pas encore testé » plutôt que « NON EXÉCUTÉ »). Les limites vraies restent visibles : « pas d'authentification », « un seul serveur ».
