# Observabilité — étalon fictif Atlas

## Question à résoudre

Comment les signaux d'exploitation deviennent-ils une information utile ?

## Choix de composition

Vue de flux de données : les flèches représentent le transfert des journaux, pas l'initiative d'une connexion réseau.

## Source reproductible

```json
{
  "title": "Atlas — Observabilité",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "timeline",
  "nodes": [
    "API : journaux",
    "Collecteur",
    "Analyse des signaux"
  ],
  "node_types": [
    "service",
    "monitoring",
    "monitoring"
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
    "monitoring",
    "monitoring"
  ],
  "edge_labels": [
    "Journaux",
    "Signaux"
  ],
  "alt_description": "Les journaux de l'API sont transmis au collecteur puis à une analyse des signaux ; l'analyse aide au diagnostic sans prouver une cause.",
  "target_support": "full_size"
}
```

## Points de revue

Une alerte signale un événement à examiner ; elle ne prouve pas la cause. Les mécanismes de collecte restent à qualifier.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
