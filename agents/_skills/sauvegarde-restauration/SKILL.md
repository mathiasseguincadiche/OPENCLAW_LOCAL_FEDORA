---
name: sauvegarde-restauration
description: "Préparer ou auditer une sauvegarde et sa restauration isolée : objectifs RPO/RTO, empreinte, base vide jetable, témoin métier, mesures réelles."
---
# Sauvegarde et restauration

Une sauvegarde n'existe qu'une fois restaurée.

## Avant l'essai

- Fixer les **objectifs** : RPO (perte de données maximale admise) et RTO (durée maximale d'interruption). Ce sont des objectifs, pas des mesures.
- Base PostgreSQL : `pg_dump -Fc` vers un fichier horodaté, avec son empreinte SHA-256 de confiance.
- Fichiers : archive BorgBackup chiffrée hors de la VM.
- Créer un enregistrement témoin avant la sauvegarde.

## Restaurer sans risque

1. Lecture seule : empreinte comparée, `pg_restore --list` lisible, identité de la cible vérifiée (base, compte, adresse) : une base vide, jetable, isolée.
2. Écriture, après accord : `pg_restore --exit-on-error --single-transaction --no-owner` vers le profil de test. Jamais vers la base en service, jamais `--clean`.
3. Lire le témoin via l'application isolée. Le code 0 de `pg_restore` ne suffit pas.
4. Mesurer la fenêtre de perte et la durée réelle ; les comparer aux objectifs.

Une empreinte vérifie l'intégrité du fichier, pas la cohérence métier. Un échec n'autorise pas à supprimer des tables pour relancer : garder les journaux, diagnostiquer, prendre une nouvelle cible vide.

## Distinctions

Un volume persistant n'est pas une sauvegarde. Revenir à une image antérieure ne restaure pas les écritures.

## Pour l'auditeur

Un « Vérifié » exige la restauration observée avec témoin, datée, sur une cible nommée. La présence d'un fichier de sauvegarde ne suffit jamais.
