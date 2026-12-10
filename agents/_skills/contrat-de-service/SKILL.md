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

## Trames

- Architecte : `clawfedora_outline` avec `kind=service_contract`.
- Mentor : `kind=handover` pour une passation d'exploitation.

Les critères de réception sont vérifiés par l'ingénieur DevOps sur la cible réelle, avec preuve datée.
