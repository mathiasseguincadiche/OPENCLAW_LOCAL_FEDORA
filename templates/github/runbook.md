# [Verbe + objet : Restaurer la base depuis une sauvegarde]

**Cible, version, risque et niveau d'autorisation :** […]

## But

[Ce que la procédure produit, sur quelle machine ; durée à mesurer, jamais promise.]

## Avant de commencer

- **Prérequis** : [outil, droit, accès] — [pourquoi il est nécessaire].
- **Vérifications de départ**, en lecture seule : [commande] → [résultat attendu].
- **État initial à noter** : [version en place, fichiers présents], pour pouvoir revenir en arrière.
- **Sauvegarde** : [laquelle] et comment vérifier qu'elle est exploitable.

Une valeur à renseigner se définit en tête, avec un garde-fou, jamais cachée dans la commande :

```bash
: "${CIBLE_IP:?Renseigner l'adresse de la cible autorisée}"
```

## Étapes

1. [Une action] — machine, utilisateur, dossier ; commande ; résultat attendu ; condition pour passer à la suite. **Si une vérification échoue, on s'arrête.**

> ⚠️ **Point de non-retour.** [Ce qui est irréversible, ce qui est perdu sans sauvegarde vérifiée, la vérification à faire avant.]

## Vérifier

| Contrôle | Attendu | Observé |
| --- | --- | --- |
| Résultat technique : [le service tourne] | […] | Non exécuté |
| Résultat utile : [un enregistrement témoin est relu] | […] | Non exécuté |

## En cas de problème

| Ce que tu vois | Cause probable | Que faire |
| --- | --- | --- |
| […] | […] | [Action sûre, sans suppression au hasard] |

## Revenir en arrière

[Opérations de retour et leur vérification ; commandes exactes si la cible, les données et la sécurité sont connues, sinon point d'arrêt et accord nécessaire.]

## Preuves

[Date, commit, cible, méthode, sortie expurgée, limites. Une sortie non obtenue réellement s'annonce « sortie type ».]
