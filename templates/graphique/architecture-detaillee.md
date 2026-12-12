# Architecture détaillée — étalon fictif Atlas

## Question à résoudre

Quels protocoles sont retenus dans le scénario de conception ?

## Choix de composition

Même topologie que la vue globale, libellés de flux plus précis. La diffusion privée est simulée : aucun nom réel ni adresse privée dans cette référence publique.

## Source reproductible

```json
{
  "title": "Atlas — Architecture détaillée",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "private",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "nested",
  "technical_pictograms": true,
  "boundary_style": "banded",
  "nodes": [
    "Utilisateur",
    "Proxy",
    "API",
    "Base",
    "Automatisation"
  ],
  "boundary_paths": [
    [],
    [
      "Hôte",
      "Réseau",
      "VM application"
    ],
    [
      "Hôte",
      "Réseau",
      "VM application",
      "Runtime"
    ],
    [
      "Hôte",
      "Réseau",
      "VM application",
      "Runtime"
    ],
    [
      "Hôte",
      "Réseau",
      "VM administration"
    ]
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
    "HTTPS 443",
    "HTTP 8080",
    "PostgreSQL 5432",
    "SSH 22"
  ],
  "alt_description": "La même architecture Atlas est détaillée par les protocoles fictifs HTTPS, HTTP, PostgreSQL et SSH. Ce dessin ne constate aucune ouverture de port.",
  "target_support": "full_size"
}
```

## Points de revue

Comparer les composants et les extrémités avec la vue globale. Les ports sont des choix fictifs explicites, jamais des mesures.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
