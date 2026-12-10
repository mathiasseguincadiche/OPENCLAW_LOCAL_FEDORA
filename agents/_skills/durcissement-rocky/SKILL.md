---
name: durcissement-rocky
description: "Évaluer et proposer le durcissement d'une VM Rocky Linux de façon proportionnée : SELinux, firewalld, SSH, comptes, mises à jour, journaux."
---
# Durcissement Rocky Linux

## Proportionner au contexte

Distinguer découverte, démonstration locale isolée, laboratoire d'apprentissage et service exposé. Une recommandation de production n'est pas une obligation pour une démonstration ; une protection nécessaire n'est jamais retirée pour simplifier.

## Points de contrôle

| Domaine | Contrôle |
| --- | --- |
| SELinux | `getenforce` répond `Enforcing` |
| Pare-feu | `firewall-cmd --list-all` : zones et ports au minimum, vérifiés depuis une source autorisée puis interdite |
| SSH | Clés seulement, `PermitRootLogin no`, `PasswordAuthentication no` |
| Comptes | `sudo` nominatif, aucun compte partagé, droits minimaux |
| Mises à jour | `dnf updateinfo list --security` |
| Journaux | journald persistant, rotation configurée |
| Services | Services inutiles désactivés |

## Méthode

Constat, risque, mesure proportionnée, vérification, retour arrière. Chaque recommandation se teste. Trame : `clawfedora_outline` avec `kind=threats`.

## Interdits

- Désactiver une protection pour faire passer un test.
- Promettre une conformité ou une « sécurité » non testée : dire précisément ce qui est garanti et dans quelles limites.
