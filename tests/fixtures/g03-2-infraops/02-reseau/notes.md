## Réseau

Le cœur du réseau tient en deux commutateurs et un pare-feu fictifs.

| Équipement | Rôle | Adresse |
|---|---|---|
| `sw-a` | accès | 192.0.2.10 |
| `sw-b` | accès | 192.0.2.11 |
| `fw-1` | filtrage `a \| b` | 192.0.2.1 |

### Vérification

Les espaces de l'extrait sont significatifs :

```text
interface  sw-a
    vlan   10
    vlan   20
```

La suite est au chapitre [Stockage](#stockage).

Fin du chapitre réseau.
