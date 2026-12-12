# Sauvegarde et restauration — étalon fictif Atlas

## Question à résoudre

Comment distinguer une copie conservée d'une restauration vérifiée ?

## Choix de composition

Chaîne de transfert vers un environnement isolé fictif. La vérification métier est un contrôle séparé.

## Source reproductible

```json
{
  "title": "Atlas — Sauvegarde et restauration",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "timeline",
  "nodes": [
    "Base source",
    "Archive",
    "Base de test",
    "Contrôle métier"
  ],
  "node_types": [
    "database",
    "backup",
    "database",
    "component"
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
    "backup",
    "backup",
    "backup"
  ],
  "edge_labels": [
    "Export",
    "Restaurer",
    "Comparer"
  ],
  "alt_description": "La base source est exportée vers une archive, restaurée dans une base de test puis comparée selon des contrôles métier. Aucun résultat n'est observé.",
  "target_support": "full_size"
}
```

## Points de revue

Ne jamais représenter une restauration de production ni un succès observé. La copie seule ne garantit pas la reprise.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
