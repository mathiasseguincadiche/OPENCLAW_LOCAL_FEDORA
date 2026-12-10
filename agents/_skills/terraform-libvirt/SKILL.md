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

## Lire « must be replaced »

- Dans le plan, `-/+` ou `must be replaced` annonce une destruction puis une recréation ; l'attribut marqué `# forces replacement` dit pourquoi (image de base, nom, réseau, disque…).
- Une VM recréée perd ce qui n'est pas sur un volume conservé et peut changer d'adresse : arrêter et décider avant `apply`, jamais après.
- Pour éviter un remplacement voulu par personne : corriger le code pour qu'il décrive la ressource existante, ou `lifecycle { ignore_changes = [...] }` sur l'attribut précis, avec la raison en commentaire.
- `lifecycle { prevent_destroy = true }` sur les VM et volumes de données : un plan qui voudrait les détruire échoue au lieu de passer inaperçu.
- Recréation voulue : `terraform apply -replace=<adresse>` explicite, après sauvegarde et sur accord.

## Reprendre une VM existante

- Une VM créée à la main n'est pas gérée : la décrire d'abord dans le code, puis un bloc `import { to = <adresse> id = "<uuid libvirt>" }` (ou `terraform import`).
- Le plan qui suit doit annoncer `0 to add, 0 to change, 0 to destroy`, ou seulement des changements compris ; un remplacement à ce stade signifie que le code ne décrit pas encore la VM réelle.
- Noter l'UUID (`virsh domuuid <nom>`) et sauvegarder l'état juste après l'import.

## Règles

- L'état (`terraform.tfstate`) n'est ni modifié à la main, ni versionné en clair ; il se protège et se sauvegarde.
- `terraform force-unlock` seulement après avoir prouvé qu'aucun autre processus ne tient le verrou, et sur accord.
- Essai isolé : `clawfedora_sandbox_iterate` ou `clawfedora_sandbox_validate` avec `terraform-fmt` et `terraform-validate`, image approuvée.
