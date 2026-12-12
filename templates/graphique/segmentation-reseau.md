# Segmentation réseau — étalon fictif Atlas

## Question à résoudre

Quels périmètres contiennent les composants, et quels échanges sont retenus ?

## Choix de composition

Zones pour séparer les deux VM et le client. Les cadres désignent ici des périmètres d'exécution, pas des règles de pare-feu.

## Source reproductible

```json
{
  "title": "Atlas — Segmentation réseau",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "zones",
  "nodes": [
    "Utilisateur",
    "Proxy",
    "API",
    "Base",
    "Automatisation"
  ],
  "boundaries": [
    "",
    "VM application",
    "VM application",
    "VM application",
    "VM administration"
  ],
  "node_types": [
    "person",
    "access",
    "service",
    "database",
    "pipeline"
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
    ],
    [
      4,
      2
    ]
  ],
  "edge_types": [
    "application",
    "application",
    "application",
    "administration"
  ],
  "edge_labels": [
    "Requête",
    "Relais",
    "Données",
    "Configuration"
  ],
  "alt_description": "Le client est extérieur aux deux VM. Proxy, API et base appartiennent à la VM application ; l'automatisation appartient à la VM administration.",
  "target_support": "full_size"
}
```

## Points de revue

Ne pas déduire une interdiction réseau de l'absence de flèche. Les zones ne certifient pas un cloisonnement.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
