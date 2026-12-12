---
name: schemas-drawio
description: "Concevoir ou recetter un schéma Draw.io/SVG : famille, diffusion publique ou privée, composition, grammaire, lisibilité à la largeur réelle et recette en cinq volets."
---
# Schémas Draw.io et SVG

Un schéma répond à une question précise et montre ce qu'une phrase ne montre pas : une structure, un trajet, un enchaînement, une décision. Sinon, un tableau fait mieux. Un schéma ne prouve rien.

## Trois familles

| Famille | Question | Où | Ce qu'il évite |
| --- | --- | --- | --- |
| Présentation | C'est quoi, pour qui, où en est-on ? | Haut du README, accueil Notion | Ports, versions, configuration |
| Architecture technique | Qu'est-ce qui s'exécute où, qui parle à qui ? | README (vue globale), page d'architecture | L'exhaustivité illisible : plusieurs vues |
| Pédagogique | Comment ça marche ? | Fiche de cours | L'inventaire : il montre entrée, traitement, sortie, échec |

## Trois niveaux de diffusion

| Vue | Diffusion | Contenu |
| --- | --- | --- |
| Présentation | Publique | Phases ou fonctions, technologies, état global |
| Vue globale | Publique (GitHub) | Hôte, réseau, machines, composants, familles de flux ; aucune adresse privée, aucun compte, aucune valeur « à confirmer » |
| Vue détaillée | Privée (Notion personnel, document bureautique) | Adresses, ports, ressources, espaces de noms, valeurs « à confirmer », note de source datée |

La vue détaillée, ses générateurs et les informations réseau privées ne vont jamais sur GitHub. Produire des paires distinctes : un SVG public n'autorise pas la publication du Draw.io multipage qui contient une vue privée. Le moteur refuse ce mélange lorsqu'une vue est déclarée publique.

## Composition d'après le sujet

| À faire comprendre | Composition | Avec `clawfedora_diagram` |
| --- | --- | --- |
| Présenter des fonctions et bénéfices | Cartes numérotées, phases | `layout=cards` ; 1 ou 2 colonnes |
| Où tourne chaque composant | Vue par zones | `layout=zones` et `boundaries` |
| Où s’emboîtent les périmètres réels | Frontières imbriquées | `layout=nested` et `boundary_paths` |
| Une chaîne d'étapes | Processus progressif | `flow` ou `timeline` |
| Un service central et ses dépendances | Composition centralisée | `hub` |
| Échanges dans le temps, diagnostic, états | Séquence, arbre de décision, machine à états | Directement dans Draw.io |

Ne pas reprendre mécaniquement la disposition d'un autre schéma : la cohérence vient du langage, la diversité du sujet. Présentation : privilégier les fonctions et leurs bénéfices avant les noms d'outils ; distinguer un parcours de lecture d'une dépendance ou d'un flux réseau. Vue globale : organiser par responsabilités et frontières réelles. Vue détaillée : compléter la vue globale, sans la contredire ; scinder par flux quand la densité gêne la lecture. Ne pas étiqueter les lecteurs.

## Grammaire

- Un cadre est une vraie frontière : hôte, réseau, machine, zone de confiance. Un regroupement de lecture n'a qu'un fond, sans trait.
- Chaque composant est placé là où il s'exécute. Forme = fonction : carte (composant), cylindre (base), document (fichier), losange (décision), bandeau (machine).
- Chaque flux a une origine, une destination et un sens nets ; les flux importants portent un libellé (`HTTPS 443`, `SSH 22`, `/metrics 9100`). Couleur = nature du flux. Aucune flèche ne traverse un composant.
- Un schéma validé montre l'architecture retenue, en traits pleins : on ne dessine pas de schéma provisoire. L'état global se dit par un badge en haut à droite (« conception validée · non déployée ») ; l'avancement détaillé vit dans `STATUS.md`.
- Légende limitée aux conventions utilisées ; jamais la couleur seule ; deux familles de flux n'ont pas des teintes voisines.

## Familles de couleurs

Palette V3 corrigée : l'allure des schémas OpsDesk V3, avec des contrastes mesurés.

| Famille | Trait et texte | Fond |
| --- | --- | --- |
| Accès et interface, flux applicatif | `#2469FB` | `#E5EEFE` |
| Traitement (API, services) | `#7B34F0` | `#EFE6FE` |
| Données | `#15803D` | `#E7F6EC` |
| Administration et automatisation | `#0B7D73` | `#E2F5F1` |
| Observabilité | trait `#DD2F7F`, texte `#C51B67` | `#FDE4EF` |
| Sauvegarde et résilience | trait `#C2410C`, texte `#B45309` | `#FFF0E1` |
| Sécurité | `#B42318` | `#FEF1EF` |
| Infrastructure | `#4F5D7E`, titres `#1D2950` | `#E5EDF6` |

Quatre familles de flux : applicatif, administration, observabilité, sauvegarde. Texte à 4,5:1 au moins, mesuré. Police : Inter, puis Segoe UI, Noto Sans, Helvetica, Arial, jamais intégrée au fichier. Dégradés et ombres restent possibles dans Draw.io ; l'outil de l'atelier n'applique que les couleurs.

## Lisibilité à la largeur réelle

README ≈ 950 px, Notion 760/700 px, téléphone 375 px. Taille affichée = taille dans le SVG × largeur affichée ÷ largeur du `viewBox` ; aucun texte sous 11 px à la largeur prévue. Une vue large ne s'intègre pas en ligne : la page montre la vue globale, un résumé de deux phrases et un lien « Voir le schéma en grand ».

## Démarche et recette

Fiche du schéma (`clawfedora_outline` avec `kind=diagram_sheet`, modèle `modeles/fiche-schema.md`) → chaque élément vérifié à sa source → deux compositions comparées pour un schéma structurant → réalisation → examen à la taille réelle.

Recette en cinq volets, chacun vérifié ou déclaré non vérifié : technique, graphique, pédagogique, éditorial et accessibilité, fichiers. Défauts bloquants : erreur technique, élément inventé, frontière trompeuse, cible présentée comme réelle, texte essentiel illisible, chevauchement, contradiction avec les sources, export différent de la source, adresse privée dans une vue publique.

Pour une architecture étroite, utiliser `nested_orientation=vertical` avec `layout=nested`, `visual_profile=refined` et `target_support=telephone`. Conserver la paire large et le même graphe ; revoir les flux, la hauteur et la lisibilité réelle. Ce choix n'autorise ni suppression de détail ni changement de diffusion.

Pour enrichir une vue technique, `technical_pictograms=true` ajoute des formes natives aux seuls types déclarés par `node_types`. Ne pas déduire une technologie d'un pictogramme. Les libellés et la signification des liens restent indispensables ; revoir les formes et leur lisibilité dans Draw.io.

Pour hiérarchiser les frontières réelles, `boundary_style=banded` avec `layout=nested` et `visual_profile=refined` ajoute des en-têtes natifs et différencie visuellement les profondeurs. Le bandeau indique le nom déclaré, pas un type de machine déduit du texte. Préserver les périmètres, ne pas déduire une isolation des couleurs, et contrôler les titres et les traits dans Draw.io.

## Catalogue technologique local

L'outil `clawfedora_drawio_catalog` est réservé à l'architecte. Utiliser operation=search et query pour rechercher un candidat explicite, puis operation=select avec id, catalog_sha256, node_index (0 à 7) et node_type déclaré. Aucun chemin, style, URL ni contenu graphique n'est accepté. La sélection est une proposition, pas une autorisation de dessin. Si le catalogue n'est pas préparé ou si l'activation n'est pas autorisée, conserver la forme générique de la fonction déclarée avec `clawfedora_diagram`. Ne pas prétendre avoir inséré le logo. Ne jamais modifier nœuds, frontières, liens ou libellés pour l'adapter à une forme.

Pour préparer une sélection liée à un dessin, fournir catalog_selections au niveau principal de `clawfedora_diagram` : id, catalog_sha256, view_index, node_index et node_type. Déclarer audience et node_types sur la vue. Seuls les stencils compilés sont admissibles au premier contrat. Le plan et son accord éventuel ne changent ni le Draw.io ni le SVG génériques ; attendre le moteur natif qualifié avant de revendiquer une forme technologique. Si la sélection est refusée, refaire le schéma sans sélection en conservant exactement le graphe.

## Étalons fictifs à consulter à la demande

Choisir uniquement la fiche pertinente parmi les ressources installées, sans les charger toutes :
- `modeles/presentation.md`
- `modeles/architecture-globale.md`
- `modeles/architecture-detaillee.md`
- `modeles/pipeline-cicd.md`
- `modeles/segmentation-reseau.md`
- `modeles/securite.md`
- `modeles/observabilite.md`
- `modeles/sauvegarde-restauration.md`
- `modeles/pedagogie-http.md`
- `modeles/diagnostic.md`

Chaque fiche contient une question, un choix de composition, un objet JSON reproductible et des points de revue. Les exemples Atlas ne constituent ni une architecture imposée ni une preuve. La vue détaillée est fictive ; ne jamais publier une vue privée réelle. Le diagnostic à embranchements ne remplace pas un organigramme complet.

## Fabriquer

Paire `.drawio` et `.svg` sous le même nom dans `docs/diagrams/`, avec une ligne dans `docs/diagrams/README.md` (question, date, commande de régénération, source des faits). Export natif : `drawio --export --format svg --theme light --embed-svg-fonts false --border 0 --output x.svg x.drawio`. Jamais de Mermaid ni de dessin ASCII dans une page publique.

## Avec `clawfedora_diagram` (architecte)

8 nœuds et 12 liens par vue ; au-delà, plusieurs vues. En `layout=cards`, fournir un objet `cards` par titre : description concrète (120 caractères), phase facultative (contiguë), jusqu'à deux outils (20 caractères chacun). Les types de nœuds donnent les repères géométriques. Les numéros représentent un ordre de lecture, non des dépendances ; ne fournir aucun lien ni frontière. Choisir `card_columns=1` pour la lecture étroite, 2 pour une présentation plus compacte. Contrôler les signaux de taille réelle.

Pour `layout=nested`, renseigner un chemin par nœud, de la frontière externe à la plus interne (quatre maximum ; `[]` hors des cadres). Exemple : `["Hôte", "Réseau", "VM application", "Runtime"]`. Aucun cadre déduit des technologies ; répéter les préfixes communs, ne pas utiliser `boundaries` en même temps. Le routage `avoid` est le défaut dans ce profil. Examiner les signaux de débordement, chevauchement de cadres et traversée de titre, puis le rendu natif. Séparer les vues publique et privée et ne pas réduire un grand schéma pour tout montrer en ligne.

Paramètres utiles :

| Paramètre | Effet |
| --- | --- |
| `node_types` | Famille du composant : `person`, `access`, `service`, `database`, `storage`, `pipeline`, `monitoring`, `backup`, `security`, `host`, `component` |
| `edge_types` | Nature du flux : `application`, `administration`, `monitoring`, `backup` |
| `routing` | `avoid` recherche un corridor orthogonal sans traversée de composant ; `smart` privilégie aussi l’évitement des titres de cadres et pénalise les croisements. `legacy` conserve le comportement historique. Si aucun corridor n’est trouvé, répartir la vue. |
| `edge_label_mode` | `inline` cherche une place libre sur le flux pour son libellé ; à défaut, renvoi numéroté explicite. `numbered` garde le rendu historique. Ne pas supprimer un protocole pour faire tenir le texte. |
| `audience` | `public` refuse adresses privées, domaines internes et courriels ; `private` pour la vue détaillée |
| `theme`, `visual_profile` | `dark` pour un SVG à palette sombre explicite (source Draw.io claire) ; `refined` empile titre, sous-titre et badge sur les vues techniques, sans modifier la géométrie des flux. |
| `alt_description`, `target_support` | Résumé du message et des relations en 360 caractères ; support prévu : github_readme, notion, notion_narrow, telephone ou full_size. Vérifier aussi l'alternative dans la page hôte. |
| `subtitle`, `status_badge`, `footnote` | Ce que montre le schéma, l'état global (« conception validée · non déployée »), la source datée |

Avec `smart` ou `inline`, examiner aussi les croisements, segments partagés, conflits et libellés reportés en légende. Une intersection n’est pas une jonction réseau. Les signaux reposent sur la géométrie et une estimation de largeur typographique, pas une recette native.

Si le rapport du support choisi recommande une scission ou une ouverture en grand, ne pas annoncer un visuel lisible en ligne. Fournir un résumé textuel des relations, indépendant de la couleur, et contrôler le rendu à la largeur prévue dans les deux thèmes de la page. La variante sombre est un export explicite, non un changement automatique du thème du lecteur.

Le résultat donne, par vue, la diffusion, les informations privées repérées et la plus petite taille de texte à 950, 760 et 375 px : un signal, pas une recette visuelle. L'auditeur applique la recette sans modifier le schéma ; pour un SVG existant, l'opérateur lance `python -m clawfedora.svg_review fichier.svg --audience public`.

Pour les scénarios technologiques D06, consulter à la demande `modeles/galerie-technologique.md` : requêtes de catalogue explicites, choix humain des stencils, variantes et distinction entre aperçu générique et rendu natif.
