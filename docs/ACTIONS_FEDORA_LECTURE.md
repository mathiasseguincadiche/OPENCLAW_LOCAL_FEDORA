# Actions Fedora en lecture seule

Premier volet du lot 3 du [ticket #235](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/issues/235) :
l'opérateur peut lire l'état du poste Fedora sans ouvrir de terminal libre aux
agents. Rien n'est modifié sur le système.

**État : non qualifié sur le vrai Fedora 45.** Les tests simulent les commandes.
La réception sur le poste reste à faire (C12).

## Les quatre lectures autorisées

| Action | Ce qui est lu | Commande |
| --- | --- | --- |
| `resources` | Mémoire, échange, charge, place sur `/` et `/data` | Aucune : lecture de `/proc` et `statvfs` |
| `user-services` | Services et minuteurs de la session | `systemctl --user list-units` |
| `network` | Interfaces, type, état, connexion, **sans adresses** | `nmcli -t … device status` |
| `journal` | Dernières lignes d'un service de l'atelier (1 à 200) | `journalctl --user -u <unité> -n <lignes>` |

Le journal n'accepte que les unités utilisateur installées par l'atelier :
`openclaw-gateway`, `clawfedora-dashboard`, `clawfedora-webui`,
`clawfedora-webui-bridge`, `clawfedora-speech`, `clawfedora-cloud-gateway` et
`clawfedora-night-watch` (service et minuteur). Ollama tourne comme service
système : son journal n'est pas une lecture de session.

## Préparer, approuver, lire le reçu

```bash
clawfedora fedora-read plan --action journal --unit openclaw-gateway.service --lines 50
# affiche la commande exacte, sa portée et plan_sha256
clawfedora fedora-read run --plan-sha256 <empreinte affichée>
```

1. **Plan** : la commande exacte et sa portée sont affichées avant tout. Le plan
   est enregistré dans `state/fedora-actions/`, rien n'est exécuté.
2. **Approbation** : `run` exige l'empreinte du plan. Un plan modifié sur le
   disque, ou sorti de la liste actuelle, est refusé.
3. **Usage unique** : l'approbation est consommée avant l'exécution, même en cas
   d'échec ou d'arrêt brutal. Un second `run` avec la même empreinte est refusé.
   Pour relire, préparer un nouveau plan : chaque plan porte un aléa, donc une
   nouvelle empreinte à approuver.
4. **Reçu** : `state/fedora-actions/<empreinte>.receipt.json`, avec l'état
   `DONE` ou `FAILED` et la sortie expurgée.

## Garde-fous

- Pas de shell, pas de `sudo`, arguments typés, commande fixe par action.
- Environnement réduit (`PATH=/usr/bin:/bin`), délai de 10 s, sortie bornée à 64 Ko.
- Sortie expurgée : adresses privées, noms internes (`.lan`…), courriels,
  jetons et `clé=valeur` sensibles, nom d'utilisateur dans `/home`.
- Les agents n'y ont pas accès : `exec` reste refusé aux sept rôles dans
  `config/core/tool_policy.yaml`, et un test le vérifie.

## Hors de ce volet

Les actions qui modifient le système (second volet du lot 3 : plans d'actions,
prévisualisation, vérification et retour arrière), l'affichage dans l'Atelier
et les gestes sur les applications GNOME (lot 4) ne sont pas livrés ici.
