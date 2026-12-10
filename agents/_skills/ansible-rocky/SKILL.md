---
name: ansible-rocky
description: "Préparer, relire ou diagnostiquer un rôle Ansible pour Rocky Linux : modules déclaratifs, lint, essai sur VM de test, second passage changed=0, état réel contrôlé."
---
# Ansible sur Rocky Linux

## Méthode

1. **Cadrer** : cible (VM de test, jamais la VM applicative d'abord), utilisateur, inventaire, version d'Ansible.
2. **Décrire un état**, pas une suite d'actions : modules dédiés (`ansible.builtin.dnf`, `template`, `systemd_service`, `ansible.posix.firewalld`, `seboolean`) plutôt que `command` ou `shell`.
3. **Changement explicite** pour toute tâche `command` ou `shell` : `creates`, `removes` ou `changed_when`.
4. **Contrôles statiques** : `ansible-lint`, puis `ansible-playbook --syntax-check`, puis `--list-hosts` pour confirmer la cible.
5. **Simulation** : `--check --diff` sur la VM de test ; certains modules ne simulent pas tout et les différences peuvent exposer des données.
6. **Premier passage réel** sur la VM de test, après accord.
7. **Second passage** sans modification : `changed=0` et `failed=0`.
8. **État réel** : vérifier sur la cible (`systemctl is-active`, `getenforce` répond `Enforcing`, `firewall-cmd --list-all`).

## Ce que le résultat prouve

`changed=0` indique qu'aucune tâche n'a signalé de changement, sur cette cible et cette configuration. Il ne prouve pas que le service marche. Idempotence et conformité métier se vérifient séparément.

## Interdits

- Désactiver SELinux, firewalld ou la vérification de clé SSH pour faire passer un passage.
- Un secret en clair : Ansible Vault ou variable d'environnement.
- Falsifier un compteur pour cacher un changement réel.
- Annoncer « idempotent » sans la sortie du second passage.

Essai isolé : `clawfedora_sandbox_iterate` avec `ansible-lint`.
