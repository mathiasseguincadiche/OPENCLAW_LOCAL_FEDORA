---
name: commandes-procedures
description: "Écrire une commande à copier ou une procédure sûre : cible, effet, résultat attendu, variables gardées, sortie type, point de non-retour, vérification et retour arrière."
---
# Commandes et procédures

## Mon exercice ou ton travail ?

Travail délégué ou mode direct : solution complète, avec contrôles réellement exécutés et ceux restant à faire. Exercice personnel en guidé consenti : exemple distinct, indices, correction de la tentative ; solution complète si explicitement demandée conformément au contrat pédagogique.

## Une commande que le lecteur va copier

| Question | Exemple |
| --- | --- |
| Quoi et pourquoi | « Vérifier que le serveur répond avant d'y déployer. » |
| Où | Sur `srv-admin`, dans `~/projet-infra`, avec l'utilisateur `admin` |
| Prérequis | Ansible installé, clé SSH copiée |
| Effet | Lecture seule, ou : modifie le pare-feu, redémarre un service |
| Résultat attendu | Ce qui doit s'afficher et comment le reconnaître |
| Si ça ne marche pas | La première chose à vérifier |

Une commande structurante se décompose dans un tableau élément → rôle, puis résultat attendu et vérification suivante.

## Règles de forme

- Bloc de code avec son langage ; pas de `$` ni de numéro de ligne.
- Jamais de valeur à remplacer cachée (`<hôte>`, `TON_IP`) : la définir en tête avec un garde-fou.

```bash
: "${SRV_APP_IP:?Renseigner l'adresse de la cible autorisée}"
ping -c 2 "$SRV_APP_IP"
```

- Séparer commande, sortie réelle et sortie d'exemple ; une sortie non obtenue s'annonce « sortie type, raccourcie ».
- Options vérifiées dans la documentation de la version utilisée, sinon « commande non vérifiée ».
- Jamais de suppression, d'installation ou de `sudo` chaînés à l'aveugle.

## Procédure

Titre en verbe (« Restaurer la base depuis une sauvegarde »). But ; avant de commencer (prérequis et pourquoi, vérifications de départ, état initial, sauvegarde exploitable) ; étapes, une action chacune, **arrêt si une vérification échoue** ; vérifier le résultat technique puis le résultat utile ; en cas de problème (symptôme, cause probable, que faire) ; revenir en arrière.

> ⚠️ **Point de non-retour** : annoncé avant l'étape, avec ce qui est perdu et la vérification préalable.

Modèle : `modeles/runbook.md`. Trame DevOps : `clawfedora_outline` avec `kind=runbook` ; rédacteur : `kind=guide`.

Consulter `modeles/francais-technique.md` pour la relecture linguistique et `modeles/charte-redaction.md` à la demande pour la voix, les titres, les paragraphes et les raccords. Consulter `modeles/vulgarisation-technique.md` si un mécanisme complexe doit être expliqué ou audité. Appliquer les règles pertinentes à la fonction du document, sans recopier les exemples ni affaiblir les contrôles existants.

## Code et configuration

La solution la plus simple qui marche ; commentaires qui expliquent le pourquoi (`# 0644 : lisible par tous, modifiable par root seulement`) ; aucun secret ; rejouable si pertinent, à prouver par un second passage réellement observé ; erreurs prévues avec un message qui dit quoi faire. Dire quels contrôles ont été lancés (`clawfedora_lint`, `clawfedora_check`, bac à sable) et leur résultat.

Pour un dossier long, consulter à la demande `modeles/continuite-documentaire.md` : registre privé de faits et termes, dépendances, reprise et relecture d'assemblage. Le rédacteur et l'auditeur peuvent utiliser la revue optionnelle de continuité ; les déclarations ne remplacent pas la lecture du dossier réel.

Étalons R10 disponibles à la demande : `modeles/choisir-etalon.md`, `modeles/procedure-restauration.md`. Choisir un seul exemple utile ; ne pas importer ses faits, commandes ou conclusions fictives.

Pour interpréter les signaux R11, consulter à la demande `modeles/analyse-redactionnelle.md`. Une suggestion de correction doit conserver le sens, les conditions, les termes et les preuves ; aucun signal ne vaut verdict.
