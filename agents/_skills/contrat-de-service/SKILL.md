---
name: contrat-de-service
description: "Recevoir un service fourni comme lors d'une passation Dev vers Ops : artefacts, dépendances, ports, secrets, sondes, sauvegarde, critères de réception."
---
# Contrat de service et passation

À utiliser quand une application est fournie et qu'il faut l'exploiter : comme une passation entre développement et exploitation.

## Ce qu'il faut identifier

| Domaine | Questions |
| --- | --- |
| Artefacts | Origine, version, digest, architecture CPU |
| Dépendances | Services, bibliothèques, versions compatibles |
| Paramètres | Variables, fichiers, valeurs par défaut sûres |
| Réseau | Ports, flux, DNS, ce qui est exposé et ce qui reste interne |
| Stockage | Volumes, données persistantes, migrations |
| Identités et secrets | Comptes, droits, emplacement des secrets |
| Ressources | CPU, mémoire, disque attendus |
| Observabilité | Sondes de vie et de disponibilité, journaux, métriques |
| Reprise | Sauvegarde, retour arrière, modes dégradés |
| Réception | Scénarios métier et critères mesurables |

Les questions non résolues vont à l'équipe qui fournit le service ; aucune garantie n'est inventée.

## Quatre axes de parcours

Construire et déployer ; industrialiser et faire évoluer ; exploiter et rétablir ; qualifier et démontrer. Ne pas confondre phases de présentation, dépendances d'exécution et niveaux de compétence.

## Distinctions à garder

Processus en cours ≠ service prêt ≠ disponibilité métier. Une sonde de vie ne prouve pas la disponibilité. Version ≠ digest. Un volume persistant n'est pas une sauvegarde.

## Migrations de base (Alembic) et retour arrière

Quand le service fourni utilise Alembic, le schéma de la base fait partie du contrat, au même titre que l'image.

- Révision attendue pour chaque version livrée : `alembic heads` doit rendre une seule tête ; deux têtes signalent des branches à fusionner par l'équipe qui fournit le service.
- Avant toute mise à jour : sauvegarde de la base vérifiée par une restauration d'essai, puis `alembic current` noté avec le digest de l'image en place.
- Relire le SQL produit hors ligne (`alembic upgrade <révision> --sql`) : une suppression de colonne ou de table se voit avant d'être appliquée.
- Appliquer par l'opérateur, une fois : `alembic upgrade head`, puis `alembic current` et le test métier témoin.
- Retour arrière prévu d'avance : chaque révision a un `downgrade()` réellement écrit et essayé sur une copie (`alembic downgrade -1`). Une migration qui détruit des données ne se « redescend » pas : le seul retour est la restauration de la sauvegarde.
- Ordre du retour : revenir au schéma compatible, puis seulement à l'ancien digest d'image ; l'inverse fait démarrer une ancienne application sur un schéma qu'elle ne connaît pas.
- Migration rendue compatible dans les deux sens quand c'est possible (ajouter d'abord, supprimer dans une version suivante) : l'ancienne et la nouvelle image tournent alors sur le même schéma.

Critère de réception : mise à jour, test métier, retour arrière, test métier, sur une copie de la base, avec les révisions et les dates notées.

## Trames

- Architecte : `clawfedora_outline` avec `kind=service_contract`.
- Mentor : `kind=handover` pour une passation d'exploitation.

Les critères de réception sont vérifiés par l'ingénieur DevOps sur la cible réelle, avec preuve datée.
