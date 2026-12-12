# Trajet pédagogique d'une requête — étalon fictif Atlas

## Question à résoudre

Que se passe-t-il entre une requête et la réponse ?

## Choix de composition

Composition en colonne pour privilégier la lecture successive ; les flèches décrivent l'aller de la requête et de la consultation, pas toute la séquence HTTP.

## Source reproductible

```json
{
  "title": "Atlas — Trajet pédagogique d'une requête",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "column",
  "nodes": [
    "Client",
    "Proxy",
    "API",
    "Base"
  ],
  "node_types": [
    "person",
    "access",
    "service",
    "database"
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
    "application",
    "application",
    "application"
  ],
  "edge_labels": [
    "Requête",
    "Relais",
    "Consultation"
  ],
  "alt_description": "Une requête passe du client au proxy puis à l'API, qui consulte la base. La réponse revient en sens inverse ; seul l'aller est dessiné.",
  "target_support": "notion"
}
```

## Points de revue

Expliquer le retour de la réponse dans le texte : la base répond à l'API, le proxy renvoie la réponse au client. Un timeout n'indique pas à lui seul la cause.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
