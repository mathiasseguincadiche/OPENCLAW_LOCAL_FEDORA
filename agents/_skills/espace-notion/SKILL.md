---
name: espace-notion
description: "Structurer un espace Notion de formation : accueil, cinq destinations, blocs à sens fixe, base de suivi unique, pièges du connecteur et recette native."
---
# Espace Notion

Centre de formation et base de connaissances : on y découvre, comprend, pratique, approfondit et devient autonome. Ni copie du dépôt, ni journal de tâches. Espace privé.

## Organisation

Une page d'accueil courte, puis cinq destinations : **Comprendre**, **Préparer**, **Pratiquer**, **Suivre**, **Ressources**. Un seul parcours actif : identifiant stable, ordre selon les dépendances, liens précédent/suivant vérifiés. La préparation des outils n'est jamais supprimée lors d'une refonte.

## Accueil

Dans l'ordre : encadré d'accueil (ce qu'on apprend, ce qu'on saura faire) ; « Commencer ici » ; les cinq destinations ; le parcours en un coup d'œil ; le schéma de présentation et le lien vers `STATUS.md`. L'état réel est visible dès le premier écran. Modèle : `modeles/accueil-wiki.md`.

## Blocs à sens fixe

| Bloc | Usage | Couleur |
| --- | --- | --- |
| Objectif 🎯 | En-tête de fiche : compétence, durée, progression, prérequis | Bleu |
| En bref, À retenir ✅ | Points clés, règle essentielle | Vert |
| Image ou analogie 💡 | Comparaison qui aide, avec sa limite | Gris |
| Attention ⚠️ | Piège fréquent, règle à respecter | Jaune |
| Irréversible 🛑 | Suppression, perte de données, point de non-retour | Rouge |
| Prouve / ne prouve pas 🔍 | Garantie d'un résultat et sa limite | Violet |
| Bloc replié | Indices, approfondissements, corrigés | — |

Jamais un prérequis ou une consigne de sécurité dans un bloc replié. Trois encadrés à la suite au plus. Un encadré se déclare par son ton (`objectif`, `en_bref`, `analogie`, `attention`, `irreversible`, `preuve`) : l'outil pose l'icône et la couleur V26. Colonnes seulement si elles restent lisibles sur téléphone. `#` pour le titre de page, `##` pour les sections.

## Pièges du connecteur

- Une mention affiche le titre réel de la page : garder des titres cohérents (« Exercice 05 — Configurer avec Ansible »).
- Un lien vers une vue (`?v=…`) devient une mention de la base entière : nommer la vue dans le texte.
- Remplacer tout le contenu d'une page qui a des sous-pages ou des bases peut réordonner les blocs : modifier par passages ciblés.
- Un nom qui ressemble à une adresse (`Draw.io`, `main.tf`) devient un lien : l'écrire en code ou pointer le vrai site.
- Relire la page entière après chaque écriture : aucune balise ne doit apparaître en texte brut.

## Base de suivi unique

Propriétés : Exercice, Fiche, Avancement, Contrôle, Preuve, Aide reçue (A0–A3), Date, Cible/version/méthode, Niveau L0–L3 (après vérification seulement), Critères d'acceptation. Rien n'est prérempli. Inventorier propriétés, vues et relations avant de modifier une base ; ne rien renommer sans accord.

## Refaire un espace

Inventaire (pages, sous-pages, bases, vues, liens entrants) → brouillon à côté de l'officiel → validation d'une fiche pilote → généralisation fiche par fiche → bascule sur accord, sans perte.

## Recette

Lecture API, empreinte des pièces jointes, rendu navigateur et rendu natif sont quatre contrôles distincts ; le rendu natif se regarde sur ordinateur et téléphone. Outils : `clawfedora_artifact` au format `notion-wiki` contrôlé par `clawfedora_notion_studio_check`, puis `clawfedora_notion_audit` sur la capture réelle.

Pour adapter un livrable à son support et préparer la réception, consulter à la demande `modeles/excellence-multisupport.md`. Préserver les faits, les sources, les limites et la diffusion ; ne pas confondre reproduction et lecture native.
