# Runbook fictif — Adressage statique d'un serveur Rocky Linux

Ce document **fictif** sert d'échantillon de référence pour le rendu PDF, DOCX
et ODT. Il décrit une procédure *réaliste* sur un laboratoire imaginaire
(`lab.exemple`). Voir aussi la [documentation NetworkManager](https://networkmanager.dev/docs/).

## Contexte et prérequis

Le serveur `srv-web-01` doit passer d'un adressage DHCP à une adresse statique
dans le VLAN 20 (Services). Le flux attendu est : client → pare-feu → serveur.

- Accès console ou SSH avec un compte `sudo`.
- Fenêtre de maintenance validée ✓ ; retour arrière préparé ✓.
- Adresse réservée dans l'IPAM : `192.168.20.15/24`, passerelle `192.168.20.1`.

## Procédure

1. Relever la configuration actuelle.
   - Nom de la connexion active.
   - Adresse, passerelle et DNS en cours.

   ```bash
   nmcli -t -f NAME,DEVICE connection show --active
   ip -br address show
   ```

2. Appliquer l'adressage statique **en une seule commande** :

   ```bash
   sudo nmcli connection modify "Wired connection 1" ipv4.method manual ipv4.addresses 192.168.20.15/24 ipv4.gateway 192.168.20.1 ipv4.dns "192.168.20.53 192.168.20.54" ipv4.dns-search lab.exemple
   ```

3. Réactiver la connexion, puis vérifier.
   1. `sudo nmcli connection up "Wired connection 1"`
   2. `ping -c 3 192.168.20.1`
4. Consigner le résultat dans le ticket de changement.

> Attention : réactiver la connexion coupe une session SSH ouverte sur cette
> interface. Utiliser la console si aucun accès hors bande n'est disponible.

## Vérifications

| Contrôle | Commande | Résultat attendu | État |
| --- | --- | --- | --- |
| Adresse | `ip -br a` | 192.168.20.15/24 sur ens192 | Vérifié |
| Passerelle | `ip route` | default via 192.168.20.1 | Vérifié |
| DNS | `resolvectl status` | 192.168.20.53 en premier | Non vérifié |
| Service web | `curl -sI http://srv-web-01` | HTTP/1.1 200 | Échec constaté |

### Arborescence des fichiers modifiés

```text
/etc/NetworkManager/
├── system-connections/
│   └── Wired connection 1.nmconnection
└── conf.d/
    └── 90-dns.conf
```

#### Points d'attention

Les valeurs ≤ 1500 octets pour la MTU sont conservées ; aucune valeur ≥ 9000
(jumbo frames) n'est appliquée. Température de la salle : 21 °C ± 1.

## Retour arrière

1. Restaurer la méthode DHCP : `sudo nmcli connection modify "Wired connection 1" ipv4.method auto`.
2. Effacer les champs statiques puis réactiver la connexion.
3. Contrôler l'adresse obtenue ✗ si l'étape échoue, escalader.

## Glossaire

- **DHCP** : *Dynamic Host Configuration Protocol*, attribution automatique d'adresses.
- **IPAM** : *IP Address Management*, référentiel des adresses.
- **MTU** : *Maximum Transmission Unit*, taille maximale d'une trame.
