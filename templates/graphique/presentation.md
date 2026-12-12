# Présentation fonctionnelle — étalon fictif Atlas

## Question à résoudre

Quelles fonctions permettent de construire, exploiter et protéger Atlas ?

## Choix de composition

Cartes à deux colonnes pour le README ; une version à une colonne pour le mobile. Les numéros guident la lecture, ils ne décrivent aucune dépendance.

## Source reproductible

```json
{
  "title": "Atlas — Présentation fonctionnelle",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "layout": "cards",
  "card_columns": 2,
  "nodes": [
    "Préparer les ressources",
    "Configurer les services",
    "Contrôler la livraison",
    "Surveiller et restaurer"
  ],
  "node_types": [
    "host",
    "pipeline",
    "service",
    "backup"
  ],
  "cards": [
    {
      "description": "Décrire les machines avant de les créer.",
      "phase": "Construire et automatiser",
      "tools": [
        "Terraform",
        "libvirt"
      ]
    },
    {
      "description": "Décrire l'état voulu et contrôler les écarts.",
      "phase": "Construire et automatiser",
      "tools": [
        "Ansible"
      ]
    },
    {
      "description": "Tester une version avant sa mise en service.",
      "phase": "Exploiter et protéger",
      "tools": [
        "Git",
        "CI"
      ]
    },
    {
      "description": "Observer les erreurs et vérifier la reprise.",
      "phase": "Exploiter et protéger",
      "tools": [
        "Journaux",
        "Sauvegarde"
      ]
    }
  ],
  "alt_description": "Quatre fonctions : préparer les ressources, configurer, contrôler la livraison, puis surveiller et restaurer. Les repères indiquent un ordre de lecture.",
  "target_support": "github_readme"
}
```

## Points de revue

Vérifier que chaque titre exprime une action et que chaque outil est expliqué par son rôle. Ne pas ajouter de flux techniques.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
