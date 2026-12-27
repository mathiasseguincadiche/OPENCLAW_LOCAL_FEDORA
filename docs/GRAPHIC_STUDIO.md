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

Toujours conserver la source éditable et le SVG. Le studio ne produit pas
de Mermaid ; un bloc existant et utile peut rester.

| Layout | Usage |
| --- | --- |
| column | Chaîne verticale, compatibilité |
| flow | Parcours en grille |
| zones | Frontières et composants |
| nested | Périmètres réels imbriqués (quatre niveaux) |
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

## Frontières imbriquées G03

Le profil `layout=nested` reçoit `boundary_paths`, un tableau de chemins aligné sur `nodes`. Chaque chemin contient 0 à 4 noms, du périmètre extérieur au plus intérieur ; `[]` place un composant hors des cadres. Les préfixes identiques désignent la même frontière ; deux frontières de même nom sous des parents différents restent distinctes. Ne jamais associer `boundaries` à ce profil ni dessiner une frontière réseau à partir d’un simple regroupement éditorial.

Les cadres Draw.io sont des parents éditables, dont les enfants ont des coordonnées locales. Le placement dimensionne les cadres du contenu vers l’extérieur et répartit les éléments frères en lignes. L’export recalcule les positions absolues sur toute la chaîne de parents. Les rapports signalent débordements, recouvrements entre frères et traversées du bandeau de titre par un flux ; ces signaux sont transmis à la revue graphique. Le routage `avoid` est le défaut pour cette composition, sans garantie de placement optimal des flux ou de leurs libellés. Les frontières n’inventent ni réseau ni isolation.

[Exemple fictif Atlas](editorial-demo/atlas-nested.json) à transmettre au même outil. Les plafonds de huit nœuds, douze liens et 16 000 octets par SVG sont conservés ; scinder la vue si nécessaire. Examiner l’ouverture, le déplacement de cadres et l’export dans Draw.io natif avant de qualifier le rendu.

## Routage et séparation des publications

Le paramètre opt-in `routing=avoid` est disponible par vue dans le même outil. Il explore des ports et des corridors orthogonaux bornés, évite l'intérieur des composants et pénalise les segments superposés aux liens précédents. Le choix reste déterministe ; si aucun corridor n'est trouvé, la requête est refusée plutôt que de traverser une carte. Les boucles sur un même nœud ne sont pas prises en charge dans ce mode. Le routage historique reste le défaut. Les croisements, les labels, la qualité de la composition et les frontières restent à relire dans le rendu natif.

### Connecteurs avancés G04b

`routing=smart` est opt-in : le même espace de recherche borné privilégie les trajets qui traversent le moins de bandeaux de cadres, puis pénalise les croisements et segments partagés. Il ne garantit pas un routage global optimal ; les croisements restants sont signalés. Les paramètres historiques conservent leurs effets.

`edge_label_mode=inline` est également opt-in : le libellé reste la valeur de l’arête native ; sa position relative est écrite dans `mxGeometry`. Le SVG affiche un cartouche clair sur un segment suffisamment long, sans couvrir un autre flux, un composant, un titre ou un libellé déjà placé. La largeur du texte est estimée, non mesurée. Si aucune place n’est trouvée, le SVG conserve le libellé en légende numérotée et le rapport identifie l’arête. Dans Draw.io natif le libellé de repli reste le texte de l’arête. Revoir les positions après édition manuelle, les flèches et les replis sur le rendu final. La légende des familles de flux reste présente. Les modes historiques et le budget de 16 000 octets des nouveaux exports sont préservés.

Un document Draw.io contenant une vue explicitement publique ne peut pas contenir une vue privée ou des marqueurs privés détectés sur une autre page. La publication d'une vue publique exige sa propre source expurgée ; les vues privées restent dans une paire distincte. Ce contrôle ne remplace pas la revue de confidentialité.

Le [programme d'excellence graphique](EXCELLENCE_GRAPHIQUE.md) distingue les capacités disponibles et les lots à venir.

## Lisibilité et accessibilité G05

Les options sont indépendantes et conservées dans les métadonnées de la page Draw.io, sans changer les anciens exports par défaut :

- `visual_profile=refined` : titre, sous-titre et badge des vues techniques empilés et renvoyés à la ligne, pied de page ajusté à la largeur ; les cartes ont déjà leur propre composition. La taille des nœuds et le routage ne sont pas modifiés.
- `theme=dark` : palette sombre opaque, couleurs fonctionnelles et têtes de flèches cohérentes. C'est un choix d'export SVG ; la source Draw.io garde ses styles clairs éditables. Une seconde paire peut être générée avec le thème clair, sans changer le contenu.
- `alt_description` : alternative spécifique au schéma (360 caractères maximum), conservée dans la source, contrôlée contre les marqueurs privés et reprise dans `desc` et les références ARIA. Prévoir aussi le texte alternatif et le résumé des relations dans la page hôte.
- `target_support` : largeur choisie (GitHub 950 px, Notion 760 ou 700 px, téléphone 375 px, plein format). La recommandation de scinder ou d'ouvrir en grand est explicite si une taille nominale descend sous 11 px ; aucun score d'accessibilité n'est déduit.

Les mesures restent nominales ; ni mesure de glyphes ni test de lecteur d'écran, CSS hôte, zoom, contraste composite ou rendu natif. Vérifier les deux thèmes, la couleur non exclusive, les textes coupés et la compréhension réelle. Ne pas agrandir automatiquement la vue jusqu'à rendre le reste illisible.

## Bibliothèque G06

La [galerie reproductible de dix étalons](editorial-demo/diagrammes/README.md) fournit des fiches de référence à la compétence schemas-drawio. Le générateur hors ligne produit les paires et leurs signaux de revue, avec variantes mobile et sombre ; aucun export n'est présenté comme une recette native.

## Audit graphique G07

La revue éditoriale conserve ses sept critères et son mécanisme de correction borné. Les critères explicitent le sens des flux, les frontières, l'utilité pédagogique, les alternatives et la cohérence des vues. La diffusion déclarée est inscrite dans la source Draw.io ; la revue la recontrôle et signale les tailles nominales insuffisantes pour une cible déclarée. Les secrets connus sont refusés même dans une vue privée. Les anciennes sources sans diffusion restent utilisables, mais la diffusion n'y est pas présumée.

Commande locale en lecture seule :

```bash
python -m clawfedora.diagram_audit global.drawio global.svg \
  --family global --audience public \
  --detail-source detail.drawio --detail-svg detail.svg
```

Sans les arguments de détail, examiner une seule paire (familles : presentation, global, detail, pedagogical). Le rapport distingue blocages, signaux et contrôles non évalués, lie les fichiers par SHA-256 et ne restitue pas les valeurs privées. Il doit rester local. Code de sortie 1 pour un blocage de la paire, 2 pour une entrée illisible ou invalide ; 0 signifie seulement absence de blocage détecté, et non validation graphique. La comparaison littérale utilise les noms uniques, types, chemins de frontières et liens orientés avec multiplicité. Un détail peut ajouter des composants ou des flux. Un nom différent ou agrégé reste à résoudre manuellement ; une différence de frontière ou de lien nécessite une revue, et non une correction automatique. Les libellés, protocoles, statuts et sources doivent être confrontés aux faits par l'auditeur.

Les deux sources et exports restent distincts. Aucune publication, aucun nouveau droit pour l'auditeur. La revue native et la compréhension réelle ne sont pas exécutées par cette commande.

## Corrections issues des captures G08

La première galerie Chromium de la PR #478 a produit 15 captures, avec 25 replis numérotés sur 34 libellés de flux (variantes incluses). Les quatre chaînes horizontales Atlas (livraison, sécurité, observabilité, restauration) concentraient dix replis. Le mode `timeline` avec `edge_label_mode=inline` réserve désormais l'espace des libellés entre composants adjacents, dans une limite de 240 px par intervalle ; les libellés longs conservent leur renvoi numéroté. Les composants peuvent être plus étroits pour limiter l'élargissement ; le support de lecture demeure à vérifier. Les anciens modes numérotés ne changent pas.

Les cartes avec `visual_profile=refined` ajustent la hauteur de chaque rangée au texte et aux étiquettes, avec titres à 22 px et descriptions à 18 px. Le profil historique conserve ses dimensions fixes. La régénération des anciennes sources reste fondée sur leurs cellules existantes. Ces corrections visent des défauts observés, mais les captures de la nouvelle révision restent à examiner ; ni le routage optimal ni une qualification native ne sont revendiqués.

La CI de la PR #479 confirme la disparition des dix replis des chaînes horizontales : 15 replis restent sur 34 libellés, dont 12 dans les variantes d'architecture imbriquée et trois dans la segmentation. Les captures montrent encore des repères rapprochés des flèches. Pour les compositions `nested` et `zones` en mode inline, une réservation bornée (240 px) espace désormais les feuilles adjacentes réellement reliées et les colonnes de zones reliées. Dans une zone, les composants adjacents reliés bénéficient d'un intervalle vertical de 50 px. Les composants libres sont alignés avec les premières cartes des zones voisines lorsqu'un corridor est réservé. Les modes numérotés restent inchangés. Cette correction peut élargir les vues : comparer les nouveaux exports et conserver une consultation en grand lorsque nécessaire. Aucun objectif de zéro repli n'est garanti ; les chemins entre cadres et les repères restants doivent encore être revus.

La PR #480 a réduit les replis de 15 à 8 sur 34 : la segmentation ne comporte plus aucun renvoi et chaque variante d'architecture imbriquée en conserve deux. La galerie contient 17 captures (contre 15), car la vue globale mesure désormais 914 px. À 375 px, son plus petit texte nominal descend à 4,5 px : ne pas confondre l'amélioration du placement avec une amélioration mobile.

Les nouvelles sources en mode inline indiquent `clawfedoraMarkerPlacement=safe`. Le moteur choisit les repères numérotés à l'intérieur d'un segment, à distance des ports et des coudes, en évitant les composants, titres, autres flux et cartouches. Il préfère les emplacements hors des traits de frontières, comme pour les libellés inline. Si aucun repère dégagé n'existe, le renvoi historique est conservé et le conflit signalé. Les contacts inévitables avec les frontières sont signalés séparément. Les positions des repères sont recalculées depuis les cellules, sans modifier la topologie. Les anciennes sources sans cet attribut conservent leur rendu numéroté. Les nouveaux rendus doivent confirmer ces corrections ; une frontière dessinée ne certifie toujours pas une isolation.

### Variante verticale pour écran étroit

La CI de la PR #481 a conservé huit renvois sur les 34 libellés de la galerie initiale, sans repère dépourvu de position dégagée selon le contrôle nominal. Les contacts avec les traits des cadres restent signalés. Pour ne pas réduire l'architecture large à une image illisible, `layout=nested`, `visual_profile=refined` et `nested_orientation=vertical` proposent un empilement centré des mêmes périmètres et composants. Choisir `target_support=telephone` pour contrôler la taille nominale à 375 px ; le moteur ne supprime aucun nœud, lien, libellé ou frontière. Les cadres peuvent devenir hauts, et certains flux demander un renvoi numéroté. Les sources antérieures conservent leur largeur historique. La variante en colonne compacte décrite ci-dessous est également explicite.

La galerie ajoute deux variantes de l'architecture globale (clair et sombre). Le reçu vérifie leur correspondance avec le graphe large, le seuil nominal de texte et la conservation des libellés. Proposer le schéma plein format à côté de la variante étroite ; si celle-ci est trop dense ou si un libellé ne tient pas, scinder explicitement les vues et décrire leurs relations. La lisibilité réelle, notamment la hauteur, le suivi des flèches et les frontières, reste à examiner sur les captures puis les supports natifs.

### Variante en colonne compacte pour écran étroit

L'archive Atlas de main après #506 montre quatre vues D06 à 720 px de largeur, réduites à 375 px sur téléphone : CI/CD, observabilité et sauvegarde atteignent seulement 6,7 px de texte minimal, contrôle d'accès 5,7 px. Les cinq vues nested mobiles atteignent déjà 11 px. La combinaison `layout=column`, `visual_profile=refined`, `target_support=telephone` et `routing=smart`, sans groupe, compose désormais les mêmes nœuds en colonne de cartes de 230 × 88 px, espacées verticalement de 56 px, dans une toile de 375 px. Les routes et libellés sont recalculés sans modifier les relations ni réduire la police. L'attribut source clawfedoraCompactColumn conserve cette largeur lors de la régénération ; les autres profils restent inchangés.

La galerie D06 exige désormais 11 px nominaux sur chacune de ses neuf variantes mobiles, sans affaiblir les contrôles de géométrie. Ce seuil est une condition de test, non un résultat avant la CI. Le rendu réellement lu, la hauteur, les renvois numérotés et le comportement de Draw.io natif restent à vérifier ; conserver une vue plein format.

### Pictogrammes techniques natifs

Les 15 paires de la PR #482 et leurs 19 captures ont été générées en CI. Les deux variantes verticales atteignent 11 px de taille minimale nominale à 375 px, sans changement du graphe ; leur hauteur et les contacts de libellés restent à examiner. Les vues techniques montrent encore des rectangles peu différenciés en dehors du cylindre de données.

L'option `technical_pictograms=true` ajoute des pictogrammes géométriques bornés, uniquement pour les types explicites de `node_types`. Ils sont des cellules natives enfants des composants, sans valeur textuelle, sans lien et sans image externe. Les libellés techniques sont mis en évidence ; le cylindre de données conserve son rôle avec un contour continu. Les paires globales et détaillées Atlas activent ce profil, y compris leurs variantes mobiles et sombres. Les anciennes sources et les cartes fonctionnelles restent inchangées. Le moteur contrôle le nombre de formes et leur emplacement dans le composant ; il ne valide pas leur compréhension ni le rendu de l'éditeur natif.

### Hiérarchie des périmètres

La PR #483 a produit 15 paires et 19 captures avec pictogrammes. Dans la vue globale, les cinq frontières ont encore le même trait fin et des titres centrés peu différenciés. Le profil facultatif `boundary_style=banded` exige `layout=nested` et `visual_profile=refined` : les cadres deviennent des swimlanes natives, avec bandeau de 44 px dans la réserve de 52 px, titre aligné à gauche à 15 px, fonds neutres gradués selon la profondeur et traits d'épaisseur décroissante. Aucun nouveau composant, aucune frontière inférée et aucune modification de coordonnées, de routes ou de parents. Les titres trop longs pour deux lignes nominales sont refusés plutôt que tronqués. Les anciennes sources conservent leur rendu ; la palette sombre couvre les nouveaux fonds. Le profil est activé dans les six architectures Atlas, y compris les variantes étroites. Le SVG géré reproduit les bandeaux ; la fidélité visuelle native des swimlanes reste à vérifier. Les contacts de libellés existants ne sont pas supprimés par ce profil.

## Qualification

Tests de déterminisme, XML, compatibilité et géométrie. Galerie de référence
avec comparaison des octets en CI. Le [protocole G08](validation/GRAPHIC_ACCEPTANCE_G08.md) ajoute un reçu par révision, la vérification des variantes et des captures Chromium synthétiques. La qualité typographique, le recadrage, les thèmes et le rendu natif exigent une recette séparée.

La [boucle éditoriale](EDITORIAL_CYCLE.md) peut reprendre une paire graphique
issue du même outil, en mode direct approuvé, jusqu'à deux corrections.
