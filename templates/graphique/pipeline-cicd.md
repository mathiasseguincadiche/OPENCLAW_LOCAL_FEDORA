# Chaîne de livraison CI/CD — étalon fictif Atlas

## Question à résoudre

Comment une modification devient-elle une version candidate ?

## Choix de composition

Timeline pour des étapes ordonnées et des transitions nommées. La dernière étape est un contrôle humain, pas un déploiement automatique.

## Source reproductible

```json
{
  "title": "Atlas — Chaîne de livraison CI/CD",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "timeline",
  "nodes": [
    "Commit Git",
    "Tests CI",
    "Version candidate",
    "Validation humaine"
  ],
  "node_types": [
    "pipeline",
    "pipeline",
    "storage",
    "person"
  ],
  "edges": [
    [
      0,
      1
    ],
    [
      1,
      2
    ],
    [
      2,
      3
    ]
  ],
  "edge_types": [
    "administration",
    "administration",
    "administration"
  ],
  "edge_labels": [
    "Déclenche",
    "Si tests réussis",
    "Soumettre"
  ],
  "alt_description": "Un commit déclenche les tests. S'ils réussissent, une version candidate est soumise à une validation humaine.",
  "target_support": "full_size"
}
```

## Points de revue

Vérifier que les flèches signifient passage conditionnel et que le dernier état ne prétend pas une livraison réelle.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
