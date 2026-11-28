# Contrôle des liens et références Notion — lot 5

La capture réutilise le parcours natif de la [page racine autorisée](NOTION_NATIVE_INVENTORY.md).
Elle conserve les identifiants des sources, les destinations Notion reconnues,
les empreintes des URL externes ordinaires et l'échéance des fichiers
temporaires. Elle n'enregistre ni textes, ni URL, ni paramètres.
Le rapport se produit ensuite hors ligne, à partir de cette capture.

## Capturer puis contrôler

```bash
install -d -m 700 "$HOME/.local/state/clawfedora-notion"

# Lecture de la structure Notion avec la connexion opérateur existante.
python -m clawfedora.notion_references capture --page ID_WIKI \
  --output "$HOME/.local/state/clawfedora-notion/references.json"

# Contrôle privé hors ligne.
python -m clawfedora.notion_references audit --page ID_WIKI \
  --capture-file "$HOME/.local/state/clawfedora-notion/references.json" \
  --output "$HOME/.local/state/clawfedora-notion/controle-liens.json"
```

Utiliser le jeton de lecture déjà prévu par l'inventaire. La capture lit les
objets du wiki et ne suit aucune destination. Les sorties sont des fichiers
privés neufs en mode `0600` sur un système de fichiers POSIX, hors Git.
L'audit affiche son statut et ne modifie aucune page.

## Couverture

- Liens Notion vers les pages, les bases et les blocs par identifiant,
  mentions, blocs de liens et ancres de blocs. Un lien qui inclut une page
  et une ancre est contrôlé par rapport à la page qui contient le bloc.
- Références présentes dans le texte enrichi, par exemple celles des
  exercices, corrigés ou guides d'installation, légendes, cellules et
  propriétés accessibles des pages.
- Liens GitHub, preuves GitHub Actions, URL de documentation reconnues
  et autres destinations externes. Une réponse HTTP ne certifie pas le
  contenu de la page ni le résultat d'un workflow.
- Pièces jointes visibles dans les blocs, propriétés, couvertures et
  icônes. L'expiration est comparée à l'heure de l'audit à partir des
  métadonnées Notion. Les octets ne sont pas téléchargés.

Les lignes de bases non inventoriées, widgets, copies synchronisées,
ancres textuelles, HTML brut et références hors wiki restent hors
couverture. Les URL externes avec paramètres, fragments ou identifiants
de connexion sont masquées, y compris dans les preuves. Les captures des
lots précédents contiennent des empreintes de structure et doivent être
renouvelées pour contrôler les destinations.

## Vérifier automatiquement une sélection externe approuvée (F02, lot 2)

La commande complémentaire ne retrouve pas une URL à partir de son empreinte.
L'opérateur sélectionne les liens effectivement visibles dans son wiki et
prépare un JSON privé `selection.json` :

```json
{
  "schema": 1,
  "capture_sha256": "EMPREINTE_DE_LA_CAPTURE",
  "entries": [
    {
      "reference_id": "IDENTIFIANT_DE_LA_REFERENCE",
      "url": "https://docs.github.com/en/actions",
      "visibility": "public"
    }
  ]
}
```

Utiliser `unknown` lorsque la visibilité publique n'est pas établie,
notamment pour GitHub privé. Le fichier doit être en mode `0600`, hors
Git, dans un dossier privé. Chaque URL doit correspondre exactement à
l'empreinte capturée ; les URL avec paramètres, ancres, identifiants,
ports personnalisés ou non HTTPS sont exclues. Maximum 20 références
par sélection. Relire les URL et leur visibilité avant d'approuver.

```bash
python -m clawfedora.notion_link_check --page ID_WIKI \
  --capture-file "$DOSSIER_PRIVE/references.json" \
  --selection "$DOSSIER_PRIVE/selection.json"

# Après revue humaine de la sélection et de son empreinte :
python -m clawfedora.notion_link_check --page ID_WIKI \
  --capture-file "$DOSSIER_PRIVE/references.json" \
  --selection "$DOSSIER_PRIVE/selection.json" \
  --approve-sha256 EMPREINTE_APPROUVEE \
  --output "$DOSSIER_PRIVE/observations.json"
```

L'aperçu ne contacte aucune destination. L'exécution vérifie toutes les
entrées avant les appels réseau. Le contrôle utilise HEAD, une résolution
DNS dont toutes les adresses doivent être publiques, une connexion à
l'adresse numérique retenue et une vérification TLS du nom d'origine.
TLS 1.2 minimum est imposé explicitement ; les certificats restent vérifiés.
Les redirections ne sont jamais suivies, aucun proxy, cookie ou jeton
Notion/GitHub n'est transmis. Les URL, IP et messages d'erreur bruts ne
figurent pas dans les observations. Les opérations socket ont un timeout
de 4 secondes ; le délai de résolution DNS dépend du système.

Réutiliser `observations.json` avec la commande `audit --observations`
existante. Une réponse 404/410 ne confirme un lien cassé que si sa
visibilité publique a été établie par l'opérateur ; un 405, une
redirection, un échec réseau ou un accès restreint reste à vérifier.
Un HEAD réussi ne certifie ni le contenu ni un résultat CI/CD. Cette
commande est opérateur, en lecture seule, et non un accès réseau direct
des agents. Les tests simulent les destinations et la résolution DNS.

## Interpréter les résultats

| Signal | Interprétation |
| --- | --- |
| `present_in_inventory` | La destination apparaît dans le wiki observé. |
| `block_anchor_page_mismatch` | Le bloc apparaît sous une autre page que celle de l'ancre. |
| `outside_observed_inventory` | La destination est absente du périmètre inventorié. Elle peut exister dans une autre page ou nécessiter des droits différents. |
| `access_restricted` / `absence_unconfirmed` | Un code 401/403 indique un accès restreint. Un 404/410 de visibilité inconnue ne permet pas de confirmer l'absence. |
| `temporary_url_expired` | L'URL fournie au moment de la capture a expiré. Une nouvelle lecture peut émettre une autre URL pour la même pièce jointe. |
| `network_or_server_limited` | Échec réseau ou réponse telle que 429 ou 503. |
| `broken_confirmed_public` / `broken_confirmed_manual` | Un 404/410 a été observé sur une cible dont l'opérateur a établi la visibilité publique, ou l'absence a été confirmée par la revue. |
| `obsolete_confirmed` | L'opérateur a confirmé que la référence est obsolète. Un lien obsolète peut encore répondre. |

## Importer les observations opérateur

Ajouter `--observations /chemin/prive/observations.json` lors de l'audit.
Le JSON contient `schema` (valeur `1`), `capture_sha256` (recopié de la
capture) et `entries` (un objet par référence observée). Chaque objet porte
`reference_id`, `observed_at` en UTC et `result`.

- `http` ajoute `status_code` et `visibility` (`public` ou `unknown`).
  Utiliser `unknown` en cas de doute sur la visibilité, notamment pour
  les ressources GitHub privées.
- `network_error` indique une limitation réseau observée.
- `missing_confirmed` et `obsolete_confirmed` consignent une conclusion
  explicitement vérifiée par l'opérateur.

Les observations sont liées à la capture et datées entre la capture et
l'audit. Pour reproduire le résultat à une date fixe, fournir `--as-of`
au format UTC ISO 8601. Les empreintes vérifient la cohérence des fichiers.
Les observations restent des déclarations opérateur.

La recette Atlas synthétique est intégrée à la CI depuis la PR #307.
Les nouveaux contrôles de liens utilisent des réponses réseau simulées ;
les essais avec les comptes réels et le poste Fedora restent à réaliser.

[Rich text Notion](https://developers.notion.com/reference/rich-text) ·
[Fichiers Notion](https://developers.notion.com/reference/file-object) ·
[Codes d'accès GitHub](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api)
