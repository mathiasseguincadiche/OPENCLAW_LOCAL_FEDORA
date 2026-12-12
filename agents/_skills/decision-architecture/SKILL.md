---
name: decision-architecture
description: "Rédiger une décision d'architecture proportionnée à l'enjeu : problème, choix, mécanisme, alternatives, compromis, risques, vérification et premier diagnostic."
---
# Décision d'architecture

Une bonne architecture est la plus simple qui réponde au besoin et aux buts. Une technologie n'est jamais retenue parce qu'elle est populaire ou impressionnante. Pour un projet d'apprentissage, un outil à découvrir est légitime s'il est annoncé et justifié par cet objectif.

## Rubriques

Longueur proportionnée : quelques lignes pour un détail, toutes les rubriques pour un choix qui engage l'architecture.

- **Problème** : ce qu'on cherche à résoudre.
- **Choix** : ce qui est retenu.
- **Pourquoi** : raisons liées au besoin ou aux buts.
- **Comment ça fonctionne** : le mécanisme en deux ou trois phrases.
- **Place dans l'architecture** : avec quels composants il interagit.
- **Alternatives écartées** : option — raison.
- **Compromis et limites** : ce que le choix ne permet pas, ce qu'il coûte.
- **Quand choisir autrement** : les circonstances de réexamen.
- **Risques** : ce qui peut mal tourner, et la protection.
- **Vérifier que ça marche** : le contrôle qui le prouve.
- **En cas de panne** : premier diagnostic ou lien vers la procédure.

Trame : `clawfedora_outline` avec `kind=adr` ; modèle `modeles/architecture-adr.md`.

## Règles

- Chaque composant a un rôle qui s'explique en une phrase ; sinon il n'a rien à faire là.
- Expliquer les responsabilités respectives des technologies et ce que chacune apporte aux autres, jamais une liste d'outils indépendants.
- Dimensionner pour le besoin réel : peu de dépendances, versions fixées, complexité maîtrisée.
- Distinguer architecture **cible** et architecture **actuelle**.
- Respecter une décision déjà actée ; ne la rouvrir que sur preuve d'un problème réel.
- Nommer flux, ports, secrets et frontières (hôte, VM, conteneur, copie d'essai). Écrire les incertitudes au lieu de les combler.
- Statut : Proposé, Accepté ou Remplacé, avec la date.

Étalons R10 disponibles à la demande : `modeles/choisir-etalon.md`, `modeles/architecture-file.md`. Choisir un seul exemple utile ; ne pas importer ses faits, commandes ou conclusions fictives.
