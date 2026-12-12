# Architecture globale — étalon fictif Atlas

## Question à résoudre

Où s'exécutent les composants et qui communique avec qui ?

## Choix de composition

Frontières imbriquées pour montrer les périmètres, et non une liste de logos. Limiter la vue aux liens essentiels. Pour une consultation à 375 px, conserver cet objet et ajouter `nested_orientation=vertical` avec `target_support=telephone` ; générer une paire séparée et contrôler les renvois, la hauteur et le lien vers la pleine taille.

## Source reproductible

```json
{
  "title": "Atlas — Architecture globale",
  "status_badge": "Exemple fictif · non déployé",
  "audience": "public",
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
    "Requête Web",
    "Relais",
    "Accès aux données",
    "Configuration"
  ],
  "alt_description": "Le client contacte le proxy, qui relaie vers l'API. L'API consulte la base ; l'automatisation configure l'API depuis une autre VM.",
  "target_support": "full_size"
}
```

## Points de revue

Vérifier les parents et le sens des flèches. Une frontière dessinée ne prouve pas une isolation. Le texte en grand doit rester accessible.

Référence de conception fictive, sans capture ni preuve de déploiement. Adapter les faits, le vocabulaire, la diffusion et la composition au projet réel. Ne pas copier le scénario ni ses valeurs.
