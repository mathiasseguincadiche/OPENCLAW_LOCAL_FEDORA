---
name: diagnostic-incident
description: "Diagnostiquer une panne d'infrastructure couche par couche : premier signal, hypothèse, contrôle sans risque, correctif minimal approuvé, nouvelle vérification."
---
# Diagnostic d'incident

## Le fil, toujours le même

1. **Premier signal** : symptôme, impact, date, version, cible ; le premier message significatif. Un premier message n'est pas forcément la cause.
2. **Hypothèse** : la cause la plus probable, formulée comme une hypothèse.
3. **Contrôle ciblé** : une vérification qui confirme ou écarte l'hypothèse, sans rien modifier.
4. **Correction** : la plus petite modification qui traite la cause, sur accord, retour arrière prêt.
5. **Nouvelle vérification** : rejouer le contrôle qui avait échoué, puis un contrôle utile (un enregistrement témoin relu).

## Observer sans risque

Couche par couche : réseau, VM, système, conteneur, application, base. Exemples : `systemctl status <service>`, `journalctl -u <service> --since -1h`, `ss -tlnp`, `df -h`, `ausearch -m AVC -ts recent` pour SELinux, `docker compose ps`.

Un code 502 ou 504 dépend du proxy, de l'accès et du délai : diagnostiquer, ne pas déduire une cause unique.

## Interdits

- Supprimer ou réinstaller au hasard « pour voir » : on perd la cause et parfois les données.
- Désactiver SELinux ou firewalld pour faire passer le service.
- Présenter une hypothèse comme une cause prouvée.
- Perturber la cible de référence pour fabriquer une preuve.

## Compte rendu

Chronologie, cause, correction, prévention, sans blâme. Trame DevOps : `clawfedora_outline` avec `kind=incident`.
