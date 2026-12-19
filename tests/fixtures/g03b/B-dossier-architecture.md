# Dossier d'architecture — Plateforme InfraOps fictive

Ce dossier **fictif** décrit l'architecture cible d'un laboratoire imaginaire
(`lab.exemple`). Les adresses appartiennent à des plages privées de
documentation. Les décisions sont résumées dans
[la synthèse des décisions](#synthèse-des-décisions).

## Introduction

### Objectifs

- Disposer d'un socle **reproductible** pour les services internes.
- Séparer clairement les zones *réseau*, *stockage* et *sécurité*.
- Documenter chaque procédure de façon exécutable.

### Périmètre

Le périmètre couvre trois hyperviseurs, un stockage partagé et un pare-feu.
La supervision est traitée dans [l'exploitation](#exploitation).

## Architecture

### Réseau

| VLAN | Nom | Plage | Usage |
|---|---|---|---|
| 10 | Administration | 10.10.10.0/24 | Accès des administrateurs |
| 20 | Services | 10.10.20.0/24 | Applications internes |
| 30 | Stockage | 10.10.30.0/24 | Trafic iSCSI et NFS, **isolé** |

Le routage inter-VLAN passe uniquement par le pare-feu (voir
[Sécurité](#sécurité)).

### Stockage

Le stockage repose sur deux nœuds en miroir. Chaque volume est exporté en
NFS v4.2 vers le VLAN 30 uniquement.

```bash
sudo exportfs -ra
showmount -e 10.10.30.5
```

### Sécurité

1. Filtrage par défaut : **tout refuser**, puis autoriser explicitement.
2. Accès d'administration :
   1. par bastion uniquement ;
   2. avec clé SSH et second facteur.
3. Journalisation centralisée, conservée 90 jours.

```bash
sudo firewall-cmd --permanent --zone=internal --add-service=ssh
sudo firewall-cmd --reload
```

## Déploiement

### Prérequis

- Un compte disposant de `sudo` sur chaque nœud.
- La [matrice réseau](#réseau) validée par l'équipe.
- Une sauvegarde vérifiée (voir [Restauration](#restauration)).

### Installation

1. Installer les paquets de base :

   ```bash
   sudo dnf install -y podman firewalld chrony
   ```

2. Activer la synchronisation horaire :

   ```bash
   sudo systemctl enable --now chronyd
   chronyc tracking
   ```

3. Déployer la pile applicative avec le fichier `compose.yaml` versionné.

## Exploitation

### Supervision

Les sondes vérifient toutes les minutes la disponibilité des services. Une
alerte non acquittée après **15 minutes** est escaladée.

### Restauration

La restauration suit une procédure testée chaque trimestre :

```bash
restic -r /srv/backup snapshots
restic -r /srv/backup restore latest --target /srv/restore --include /etc
```

Après restauration, revenir à [l'installation](#installation) pour
réappliquer la configuration.

## Annexes

### Synthèse des décisions

| Décision | Choix | Raison |
|---|---|---|
| D1 | NFS v4.2 | Simplicité, support natif |
| D2 | Bastion unique | Surface d'attaque réduite |
| D3 | Restic | Sauvegardes chiffrées et dédupliquées |
