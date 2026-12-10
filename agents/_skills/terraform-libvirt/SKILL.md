---
name: terraform-libvirt
description: "Préparer ou relire du Terraform pour libvirt/KVM : contrôles statiques, plan relu, application sur accord, vérification, état protégé et retour arrière."
---
# Terraform avec libvirt

## Méthode

1. **Cadrer** : provider et version épinglés, hôte libvirt, réseau, pool de stockage, VM attendues.
2. **Écrire** : variables explicites, aucun secret dans le code, sorties utiles (adresses, noms).
3. **Contrôles statiques** : `terraform fmt -check`, puis `terraform validate`, qui ne vérifie que la cohérence interne.
4. **Plan** : `terraform plan -out=plan.tfplan`, relu par l'opérateur ; un plan inattendu ne s'applique pas.
5. **Application** : `terraform apply plan.tfplan`, par l'opérateur et sur accord.
6. **Vérifier** : `virsh list --all`, accès SSH, fin de cloud-init.
7. **Retour arrière** : destruction ciblée de l'environnement d'essai ou instantané.

## Ce que chaque résultat prouve

- `validate`, `plan` et `apply` sont trois niveaux distincts.
- Un plan sans changement constate l'absence d'écart géré détecté, pas la santé du service.
- Un remplacement de ressource peut effacer des données selon la gestion du stockage : le lire dans le plan avant d'agir.
- Idempotence et conformité métier se vérifient séparément.

## Règles

- L'état (`terraform.tfstate`) n'est ni modifié à la main, ni versionné en clair ; il se protège et se sauvegarde.
- `terraform force-unlock` seulement après avoir prouvé qu'aucun autre processus ne tient le verrou, et sur accord.
- Essai isolé : `clawfedora_sandbox_iterate` ou `clawfedora_sandbox_validate` avec `terraform-fmt` et `terraform-validate`, image approuvée.
