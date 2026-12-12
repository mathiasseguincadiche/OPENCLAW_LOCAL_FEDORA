---
name: depot-github
description: "Créer ou refondre un dépôt GitHub : README dans l'ordre du visiteur, STATUS unique, index par besoin, mise en forme GitHub, branches et PR, test d'autonomie."
---
# Dépôt GitHub

Trois fonctions indissociables : espace de réalisation technique, référence opérationnelle versionnée, portfolio démontrable. Avec les prérequis annoncés, le dépôt se comprend, se reproduit et se reprend sans Notion.

## README, dans l'ordre des questions du visiteur

| Partie | Question du lecteur |
| --- | --- |
| Titre et accroche | C'est quoi ? |
| Accès rapides | Où aller : découvrir, essayer, apprendre, évaluer, approfondir ? |
| Mon rôle | Qu'a fait l'auteur, où en est-il ? (avant tout grand visuel) |
| Aperçu | À quoi ça ressemble ? Capture réelle, datée, avec sa version |
| Ce que montre ce projet | État, réalisation ou objectif, où l'examiner |
| Architecture | Vue globale publique, résumé en deux phrases, lien vers le détail |
| Pourquoi ces choix | Choix, raison, limite assumée (trois à cinq lignes) |
| Démarrer | Prérequis, commandes minimales vérifiées, accès et arrêt |
| Documentation | Liens vers `docs/`, classés par besoin |
| Contribuer, licence et provenance | Reprendre, réutiliser, origine des composants |

Modèle : `modeles/readme-projet.md` ; trame : `clawfedora_outline` avec `kind=github_readme`.

Consulter `modeles/francais-technique.md` pour la relecture linguistique et `modeles/charte-redaction.md` à la demande pour la voix, les titres, les paragraphes et les raccords. Consulter `modeles/vulgarisation-technique.md` si un mécanisme complexe doit être expliqué ou audité. Appliquer les règles pertinentes à la fonction du document, sans recopier les exemples ni affaiblir les contrôles existants.

## Règles de la vitrine

- Le premier écran suffit à comprendre le projet et ce que l'auteur y a fait. Une bannière éventuelle reste compacte.
- Chaque ligne « Réalisé » pointe vers une réalisation ; chaque « Vérifié » vers un résultat daté et sa portée. Un objectif reste « Prévu ».
- Une capture forte vaut mieux que cinq moyennes ; une maquette est annoncée comme telle.
- Badges seulement pour des états réels et cliquables ; pas de mur de logos.
- « Démarrer » marche vraiment depuis un clone neuf ; sinon, proposer une première lecture. Aucune promesse de temps sans mesure ; « production » jamais pour un laboratoire.
- Les limites importantes restent visibles, avant l'action qu'elles concernent.

## Mise en forme GitHub

Un seul `#`, puis des `##` réguliers. Tableaux de trois colonnes au plus, **colonne la plus importante en premier** (le téléphone masque la dernière). Liens relatifs. Texte alternatif qui décrit l'image. `<picture>` pour le clair et le sombre. `> [!NOTE]` et `> [!WARNING]` avec parcimonie. Pas de HTML décoratif.

## Autres fichiers

`STATUS.md` : seule source de l'avancement, échecs datés compris (modèle `modeles/status.md`). `docs/README.md` : index par besoin (comprendre, installer, utiliser, exploiter, diagnostiquer). `docs/architecture.md` : décisions, choix actuels d'abord. Colonne « About » : une phrase vraie, topics réellement utilisés.

## Git, même seul

Une branche par sujet (`docs/…`, `feat/…`, `fix/…`), un commit qui dit ce qu'il fait puis pourquoi, une PR par changement cohérent (résumé, testé, non testé). Pousser, fusionner ou supprimer seulement sur accord.

## Avant de livrer

Liens et ancres vérifiés (`clawfedora_doc_links`), structure relue (`clawfedora_doc_review` avec `kind=readme`), rendu GitHub en clair, sombre et sur téléphone, commandes rejouées ou signalées non vérifiées, aucun secret. Test d'autonomie : sans ouvrir Notion, retrouver version, prérequis, procédure, contrôle, dépannage et reprise.

Pour un dossier long, consulter à la demande `modeles/continuite-documentaire.md` : registre privé de faits et termes, dépendances, reprise et relecture d'assemblage. Le rédacteur et l'auditeur peuvent utiliser la revue optionnelle de continuité ; les déclarations ne remplacent pas la lecture du dossier réel.

Étalons R10 disponibles à la demande : `modeles/choisir-etalon.md`, `modeles/readme-relais.md`, `modeles/dossier-continuite.md`. Choisir un seul exemple utile ; ne pas importer ses faits, commandes ou conclusions fictives.

Pour interpréter les signaux R11, consulter à la demande `modeles/analyse-redactionnelle.md`. Une suggestion de correction doit conserver le sens, les conditions, les termes et les preuves ; aucun signal ne vaut verdict.

Pour adapter un livrable à son support et préparer la réception, consulter à la demande `modeles/excellence-multisupport.md`. Préserver les faits, les sources, les limites et la diffusion ; ne pas confondre reproduction et lecture native.
