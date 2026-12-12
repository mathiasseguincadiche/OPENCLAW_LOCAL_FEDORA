# Contrôle d'accès — étalon fictif Atlas

## Question à résoudre

Où le scénario prévoit-il un contrôle d'accès et quel flux est autorisé ?

## Choix de composition

Vue fonctionnelle séparée, sans faire d'un contrôle une preuve d'efficacité. Le proxy applique le contrôle avant le relais.

## Source reproductible

```json
{
  "title": "Atlas — Contrôle d'accès",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "timeline",
  "nodes": [
    "Utilisateur",
    "Proxy : contrôle d'accès",
    "API"
  ],
  "node_types": [
    "person",
    "security",
    "service"
  ],
  "edges": [
    [
      0,
      1
    ],
    [
      1,
      2
    ]
  ],
  "edge_types": [
    "application",
    "application"
  ],
  "edge_labels": [
    "Demande",
    "Si autorisé"
  ],
  "alt_description": "Le proxy reçoit une demande et ne la relaie vers l'API que si le contrôle d'accès l'autorise. En cas de refus, aucun relais.",
  "target_support": "full_size"
}
```

## Points de revue

Vérifier la distinction entre décision et action. Le chemin de refus est décrit dans le texte : pas de relais en cas de refus.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
