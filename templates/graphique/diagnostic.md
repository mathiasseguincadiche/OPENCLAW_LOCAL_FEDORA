# Parcours de diagnostic à embranchements — étalon fictif Atlas

## Question à résoudre

Quelle vérification engager après un contrôle de disponibilité ?

## Choix de composition

Graphe de décision minimal : deux liens conditionnels partent du contrôle. Le moteur actuel ne possède pas de losange décisionnel natif ; ne pas présenter cette vue comme un organigramme complet.

## Source reproductible

```json
{
  "title": "Atlas — Parcours de diagnostic à embranchements",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "hub",
  "nodes": [
    "Contrôle HTTP",
    "Examiner les journaux",
    "Vérifier le parcours métier"
  ],
  "node_types": [
    "component",
    "monitoring",
    "service"
  ],
  "edges": [
    [
      0,
      1
    ],
    [
      0,
      2
    ]
  ],
  "edge_labels": [
    "Échec",
    "Succès"
  ],
  "edge_types": [
    "monitoring",
    "application"
  ],
  "alt_description": "Si le contrôle HTTP échoue, examiner les journaux ; s'il réussit, vérifier le parcours métier. Aucun résultat n'est simulé comme une preuve.",
  "target_support": "full_size"
}
```

## Points de revue

Expliquer ce qui est contrôlé : succès HTTP ne garantit pas la disponibilité métier. En cas d'échec, consulter les journaux sans supposer la cause.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
