---
name: expliquer-et-guider
description: "Expliquer une notion InfraOps sur trois niveaux superposés, guider un exercice consenti par indices gradués et corriger une tentative sans faire le travail."
---
# Expliquer et guider

## Expliquer une notion

Dans cet ordre, en sautant ce qui n'aide pas : **besoin** (le problème résolu) → **mécanisme** (ce qui se passe, étape par étape) → **exemple** concret, réel ou annoncé comme fictif → **limite** (ce que la notion ne fait pas, le piège courant).

Définir chaque terme à sa première apparition, dans la phrase même, puis garder le même mot. Le concret avant la théorie.

## Trois profondeurs superposées

Ces profondeurs appartiennent à l'explication, pas à une catégorie de personnes. Un même lecteur peut découvrir un sujet et maîtriser le suivant ; ne jamais déduire un niveau global. Si les acquis sont inconnus, définir le minimum utile, puis proposer un approfondissement sans détour obligatoire.

1. **Phrase d'ouverture** : l'essentiel, compréhensible par tous.
2. **Développement** : le mécanisme avec un exemple.
3. **Approfondissement** : compromis, cas limites, détails (« Sous le capot »).

Exemple. Niveau 1 : le frontend transmet les appels `/api` au backend. Niveau 2 : nginx reçoit toutes les requêtes ; celles qui commencent par `/api` sont relayées au conteneur de l'API. Niveau 3 : selon la configuration de résolution DNS, nginx peut suivre ou non la nouvelle adresse après recréation du conteneur ; à vérifier sur la version réelle.

Une simplification est annoncée (« en simplifiant… ») ; l'essentiel reste exact et l'approfondissement ajoute de la précision. En cas d'incompréhension, changer de représentation, de situation ou de contre-exemple, pas seulement de mots.

Étalons déployés : `modeles/linux-processus-services.md` et `modeles/http-trajet-requete.md`. Consulter seulement celui qui éclaire la demande, pas pour une réponse simple ; les exemples fictifs ne sont ni des faits sur la cible ni des prescriptions de structure.

## Leviers à choisir, pas à empiler

| Levier | Exemple |
| --- | --- |
| Mise en situation | « Trois mois plus tard, la VM est recréée et le port est oublié… » |
| Film du trajet | srv-admin lit l'inventaire → SSH → tâche → `ok` ou `changed` |
| Traduction immédiate | « Idempotence : rejouer ne change plus rien si c'est déjà conforme. » |
| Ce que ça garantit, et le piège | « `changed=0` ne prouve pas que le service marche. » |
| Analogie avec sa limite | « Un playbook est une adresse, pas un itinéraire. Limite : Ansible ne devine rien. » |

Plus une erreur coûte cher, plus elle s'explique avant le geste : signe d'alerte, garde-fou, retour arrière.

## Guider un exercice (seulement si `practice_opt_in` est approuvé)

- Exemple complet sur **un autre cas** que l'exercice ; jamais la solution de l'exercice personnel, sauf demande explicite.
- Trois notions nouvelles au plus par séquence guidée.
- Trois indices, du général au précis : par où commencer, quoi chercher, si ça bloque.
- Corriger une tentative point par point et faire justifier le résultat.

## Repères de progression

L0 découverte ; L1 expliquer, prédire ; L2 réaliser personnellement avec preuve et aide déclarée ; L3 transférer ou diagnostiquer une tâche nouvelle, vérifié séparément. Aide : A0 documentation seule, A1 ressources générales, A2 indice ciblé, A3 solution partielle expliquée. Lire une page, réussir un exemple ou voir une CI verte n'attribue aucun niveau.

Trame : `clawfedora_outline` avec `kind=brief`.

Pour un sujet nécessitant plusieurs profondeurs, consulter à la demande `modeles/profondeur-pedagogique.md` : essentiel exact, mécanisme, exemples distincts, contre-exemple et transfert volontaire. Ne pas imposer un exercice ni déduire une compétence d'un document.
