# Segmentation réseau — variante fictive Atlas

## Question à résoudre

Comment une passerelle filtre-t-elle le trajet d'une requête entre deux segments réseau ?

## Choix de composition

Cette variante pédagogique est distincte de l'architecture globale Atlas : deux segments réseau explicitement définis, reliés par une passerelle filtrante. Les cadres désignent les segments, pas les machines. La passerelle est représentée hors des cadres pour matérialiser son rôle d'interconnexion. L'absence de flèche ne constitue pas une règle de pare-feu.

## Source reproductible

```json
{
  "title": "Atlas — variante de segmentation",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
  "visual_profile": "refined",
  "theme": "light",
  "routing": "smart",
  "edge_label_mode": "inline",
  "layout": "zones",
  "nodes": [
    "Client",
    "Passerelle filtrante",
    "API",
    "Base"
  ],
  "boundaries": [
    "Segment accès",
    "",
    "Segment applicatif",
    "Segment applicatif"
  ],
  "node_types": [
    "person",
    "security",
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
    "Demande",
    "Si autorisé",
    "Consultation"
  ],
  "alt_description": "Le client du segment accès transmet une demande à la passerelle. Si elle est autorisée, la passerelle la relaie vers l'API du segment applicatif, qui consulte la base.",
  "target_support": "full_size"
}
```

## Points de revue

Le scénario propose un passage filtré entre segments. Il ne prouve ni isolation effective ni absence de chemin alternatif. Dans une vue réseau avancée, documenter les interfaces, les politiques et les tests autorisés dans le support privé. Ne pas confondre cette variante avec l'architecture globale de référence.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
