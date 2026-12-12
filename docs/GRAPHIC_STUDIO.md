# Studio graphique avancé

[Galerie reproductible](editorial-demo/advanced/README.md) · [Standard Premium](EDITORIAL_PREMIUM_V2.md)

## Direction artistique

Le format `identity` accepte les six champs historiques et le champ
optionnel `composition`. Les sources existantes restent compatibles.

| Composition | Intention |
| --- | --- |
| split | Présentation classique, image et texte |
| editorial | Panneau visuel et hiérarchie éditoriale |
| orbit | Composition centrée sur le motif et anneaux |
| blueprint | Cadre technique et séparation des zones |

Sept motifs : network, pipeline, observability, platform, storage, security,
automation. Cinq palettes et trois couleurs personnalisables. Les compositions
sont déterministes ; les illustrations ne sont pas générées par un modèle
de diffusion. Les couvertures ne contiennent pas de texte critique.
Les logos et couvertures réutilisent certains motifs : le catalogue
n'est pas une identité de marque dessinée à la main.

## Schémas Draw.io

Toujours conserver la source éditable et le SVG. Pas de Mermaid.

| Layout | Usage |
| --- | --- |
| column | Chaîne verticale, compatibilité |
| flow | Parcours en grille |
| zones | Frontières et composants |
| timeline | Séquence horizontale |
| hub | Premier nœud explicitement central |
| cards | Présentation éditoriale en cartes numérotées, sans liens techniques |

Les liens et composants restent ceux fournis. Les compositions timeline
et hub refusent les groupes : utiliser zones pour les frontières.
Limiter le nombre de nœuds et préférer plusieurs vues si nécessaire.
Une chaîne longue doit être contrôlée sur mobile ; ne pas supposer
qu'une réduction de taille préserve la lisibilité.

Le résultat `geometry_review` signale chevauchements des nœuds,
segments orthogonaux traversant un autre composant et liens non orthogonaux.
Ces signaux sont issus des coordonnées Draw.io ; ni test d'intersection
général, ni contrôle complet des labels, ni routage optimal, ni verdict
visuel. L'agent doit reprendre les flux signalés ou choisir une autre
composition, sans inventer de liens. Réception visuelle native obligatoire.

## Cartes de présentation G02

Le profil `layout=cards` conserve une source Draw.io éditable : titres, descriptions, étiquettes, phases, pictogrammes géométriques et bandeaux sont des cellules natives. Le SVG est calculé à partir des mêmes cellules. Aucun logo externe, aucun HTML libre. Les numéros indiquent l'ordre de lecture ; il ne s'agit pas d'une architecture réseau. Les cartes refusent liens et frontières. Pour une architecture, employer un layout technique séparé.

Exemple fictif, reproductible à partir de [la source de démonstration](editorial-demo/atlas-cards.json) : transmettre cet objet à `clawfedora_diagram` (architecte) ou appeler `clawfedora.agent_tools.diagram` dans une session Python de l'atelier. Une description courte par titre, au plus quatre phases contiguës, deux étiquettes par carte. Les types sémantiques déterminent la couleur et un repère géométrique. `card_columns=1` privilégie les écrans étroits ; 2 (défaut) privilégie une vue de présentation compacte. Les champs existants de titre, sous-titre, état, note et diffusion sont conservés. Une carte trop dense ou des cellules superposées sont refusées à l'export ; une recette native de typographie reste nécessaire.

## Routage et séparation des publications

Le paramètre opt-in `routing=avoid` est disponible par vue dans le même outil. Il explore des ports et des corridors orthogonaux bornés, évite l'intérieur des composants et pénalise les segments superposés aux liens précédents. Le choix reste déterministe ; si aucun corridor n'est trouvé, la requête est refusée plutôt que de traverser une carte. Les boucles sur un même nœud ne sont pas prises en charge dans ce mode. Le routage historique reste le défaut. Les croisements, les labels, la qualité de la composition et les frontières restent à relire dans le rendu natif.

Un document Draw.io contenant une vue explicitement publique ne peut pas contenir une vue privée ou des marqueurs privés détectés sur une autre page. La publication d'une vue publique exige sa propre source expurgée ; les vues privées restent dans une paire distincte. Ce contrôle ne remplace pas la revue de confidentialité.

Le [programme d'excellence graphique](EXCELLENCE_GRAPHIQUE.md) distingue les capacités disponibles et les lots à venir.

## Qualification

Tests de déterminisme, XML, compatibilité et géométrie. Galerie de référence
avec comparaison des octets en CI. La qualité typographique, le recadrage,
les thèmes et le rendu natif exigent une recette séparée.

La [boucle éditoriale](EDITORIAL_CYCLE.md) peut reprendre une paire graphique
issue du même outil, en mode direct approuvé, jusqu'à deux corrections.
