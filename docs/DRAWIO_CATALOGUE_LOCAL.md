# Catalogue Draw.io local — programme D01 à D08

[Studio graphique](GRAPHIC_STUDIO.md) · [Excellence graphique](EXCELLENCE_GRAPHIQUE.md)

Le moteur géré compose les vues et vérifie leur graphe. Draw.io Desktop doit pouvoir restituer les formes natives et les bibliothèques technologiques sans dépendance au Web pendant le travail. Ne pas recréer les logos à la main ni déduire une technologie d'un nom de composant. Conserver les formes génériques et les paires historiques lorsque le catalogue est indisponible.

## D01 — Inventaire amont, pas installation

Le [manifeste d'inventaire](../config/drawio/catalog-inventory.json) référence les trois arbres Git amont non tronqués et leurs commits exacts. Il recense **1918 fichiers** sous img/lib du cœur, répartis en 10 familles de chemins, 73 fichiers de stencils et de définition de palettes selon les chemins retenus, et **103 fichiers XML** de bibliothèques complémentaires. Ce sont des comptes de fichiers, pas de logos uniques. Une bibliothèque peut contenir de nombreuses formes ou des doublons ; les formes paramétriques et les stencils compilés devront être inventoriés au niveau des entrées. Le sous-module Draw.io du Desktop pointe vers un autre commit que le cœur inventorié : ne pas les assimiler. Ces instantanés de recherche ne sont pas un verrou de distribution exécutable ni une affirmation de compatibilité Fedora.

| Origine | Contenu et limite |
| --- | --- |
| [Draw.io, cœur](https://github.com/jgraph/drawio/tree/9d42d1cbb3b3043971f8fbebf5b2e932db154897) | Images, stencils compilés, palettes et formes paramétriques ; code Apache-2.0, conditions d'utilisation des ressources distinctes |
| [Draw.io Libraries](https://github.com/jgraph/drawio-libs/tree/b763ca5bc74c1349b748ffb584f38e088702a604) | Bibliothèques personnalisées XML ; droits à vérifier pour chaque collection |
| [Draw.io Desktop](https://github.com/jgraph/drawio-desktop/tree/729a0ea81db9e5397c8aad95c6dd013fc758829a) | Application GPL-3.0 et moteur d'export ; version distribuée et sous-module réellement associés à qualifier |

Sources de format : [Shapes and Stencils](https://github.com/jgraph/drawio/wiki/Shapes-and-Stencils), [Desktop App](https://github.com/jgraph/drawio/wiki/Desktop-App), [File Format](https://github.com/jgraph/drawio/wiki/File-Format). Les stencils sont notamment fournis dans un bundle compilé ; ne pas supposer que tous sont des fichiers SVG indépendants.

### Séparer inventaire, droits et activation

Le README et la licence du cœur ne constituent pas une autorisation universelle de redistribution des assets de tiers. Les conditions particulières des stencils, les marques et les notices des bibliothèques doivent être examinées. Le README de drawio-libs signale notamment une collection DigitalOcean sans licence accordée par l'éditeur et des collections dont les licences diffèrent. Aucune entrée XML de l'inventaire n'est autorisée par défaut. Distinguer consultation locale, incorporation à un diagramme, redistribution d'un asset autonome et publication de l'export. Conserver les notices, l'attribution et les restrictions pertinentes. Ne pas étendre une permission de dessin à une permission de republier tout un catalogue.

Le registre de D02 devra relier chaque collection à sa source précise, aux droits documentés, au périmètre d'usage, au fichier et à son SHA-256. Les entrées non résolues restent désactivées. Les empreintes Git de D01 identifient les blobs ; elles ne remplacent pas la vérification d'intégrité des archives installées.

## D02a — Cache local vérifié, sans activation

Le module opérateur `python -m clawfedora.drawio_catalog_cache` prépare une copie locale versionnée des bibliothèques complémentaires recensées en D01. Il ne contacte aucun serveur, ne décompresse aucune archive, ne lance ni Draw.io ni contenu importé. Le stockage respecte le contrat existant : par défaut `/data/IA/Openclaw/runtime/drawio-catalog/<sha256-du-reçu>/`. Chaque révision est nouvelle ; aucun remplacement automatique. Les fichiers sont en lecture seule pour leur propriétaire (0400), dans des dossiers privés ; ce n'est pas une isolation contre un processus du même UID. Aucun accès d'agent n'est ajouté.

L'opérateur récupère les seuls fichiers qu'il a revus, depuis le commit exact de D01, dans un dossier de préparation local qui reproduit les chemins `libs/...`. Il vérifie les droits de consultation locale et les notices de chaque collection. Il établit une sélection JSON privée avec les champs suivants :

- `schema` : 1 ; `inventory_sha256` : SHA-256 des octets de config/drawio/catalog-inventory.json ; `commit` : commit exact de drawio-libs de cet inventaire.
- `libraries` : liste des collections examinées ; pour chacune `path`, `sha256` (du fichier local), `license`, `rights_reference`, `notice` et `scope` égal à `local_consultation`. Les droits sont déclarés par l'opérateur, non certifiés par le programme. Une sélection ne donne pas le droit de publier les logos.

Prévisualiser (sans écriture), puis répéter avec `--install` uniquement après examen du reçu :

~~~bash
python -m clawfedora.drawio_catalog_cache --source "$DOSSIER_PREPARE" \
  --selection "$SELECTION_PRIVEE"
~~~

Les deux variables désignent des chemins locaux explicitement choisis. Le mode installation refuse root, exige le runtime géré et le montage de données conforme. Chaque fichier doit correspondre à la taille et à l'empreinte Git du blob D01, ainsi qu'au SHA-256 déclaré ; les chemins liés et non canoniques, doublons et dépassements de budget sont refusés. Le reçu ne donne aucune autorisation d'activation. Une interruption brutale peut laisser un répertoire incomplet, qui ne constitue pas un cache reçu ; l'opérateur examine et retire uniquement ce répertoire incomplet. Les fichiers doivent rester inactifs jusqu'à l'analyse de leur contenu, à l'indexation et aux règles d'usage des lots suivants.

La version distribuée de Draw.io Desktop et ses bibliothèques intégrées doivent encore être verrouillées et qualifiées séparément (D02b). Le cache D02a ne les installe pas et ne certifie pas les droits ni la sûreté des XML.

## D02b — Version distribuée de Draw.io Desktop

Le [verrou de distribution](../config/drawio/desktop-release-lock.json) fixe la release officielle [v32.8.0](https://github.com/jgraph/drawio-desktop/releases/tag/v32.8.0), publiée le 3 décembre 2026, son tag, son commit et le sous-module de cœur associé. Pour la cible Ryzen x86_64 de l'atelier, le RPM officiel a une taille de 112 746 604 octets et un SHA-256 publié dans les métadonnées de l'asset GitHub. Le cœur embarqué (sous-module du Desktop) est distinct du snapshot de recherche du cœur D01. Ne pas mélanger les catalogues natifs de ces versions.

Le verrou fixe les octets attendus ; il n'atteste pas une signature éditeur ni la compatibilité effective avec Fedora 45. Aucun téléchargement automatique ni installation privilégiée par l'atelier.

Après récupération explicite du RPM officiel dans un dossier de préparation local, vérifier en lecture seule :

~~~bash
python -m clawfedora.drawio_desktop_release "$RPM_LOCAL"
~~~

La variable RPM_LOCAL désigne le fichier local au nom exact indiqué dans le verrou. Le contrôle vérifie type, taille et SHA-256 en lecture bornée, sans extraction ni exécution. Le résultat PINNED_RPM_BYTES_VERIFIED n'est pas une validation de sécurité ou d'installation. Le mode refuse les chemins liés. Conserver le reçu privé et vérifier à nouveau les octets juste avant toute installation ; la lecture ne verrouille pas le fichier pour une commande ultérieure.

Contrôler ensuite le nom, la version, l'architecture et les signatures du paquet avec les outils RPM de Fedora (`rpm -qpi`, `rpm -K` sur le fichier explicite). En cas de signature absente, inconnue, d'écart ou d'échec de la politique de confiance locale, suspendre l'installation et instruire la provenance ; ne pas désactiver de contrôles ni affaiblir SELinux. Après validation de la provenance et accord de l'opérateur, employer le gestionnaire de paquets Fedora pour une installation locale contrôlée, sans options contournant ses vérifications. Aucune commande d'installation n'est exécutée ici.

Après installation, consigner version réellement observée, provenance du paquet, bibliothèques visibles hors ligne et état des mises à jour. L'index D03 devra utiliser cette version effective et distinguer les formes natives des XML complémentaires, qui restent inactifs dans le cache D02a jusqu'à leurs contrôles. D05 traitera l'export isolé ; D08 qualifiera l'application et ses bibliothèques sur le poste réel. Un changement de version nécessite un nouveau verrou et une nouvelle recette.

## D03a — Recherche locale des bibliothèques complémentaires

L'indexeur opérateur `python -m clawfedora.drawio_catalog_index` reconstruit en mémoire un index de titres à partir d'une révision du cache D02a, après revérification de son reçu canonique, de son nom SHA-256, de l'inventaire D01 et des octets de chaque bibliothèque. Il reconnaît l'enveloppe mxlibrary avec liste JSON, telle qu'observée dans les bibliothèques Rubrik Cables, Fortinet Logos et Arista au commit D01. DTD et entités sont refusées. Il lit les titres et identifie la présence d'un champ xml ou data sans décompresser, décoder, afficher ni récupérer leur contenu. Les entrées non titrées ou de format non pris en charge sont comptées comme ignorées. L'identifiant dépend du commit, du chemin et de la position de l'entrée ; il est stable pour ce catalogue épinglé, pas entre révisions.

~~~bash
python -m clawfedora.drawio_catalog_index --revision "$REVISION_CACHE" --query "serveur"
~~~

REVISION_CACHE désigne le dossier de révision créé par D02a, non le dossier parent. La recherche locale ignore casse et accents, compare les mots complets des titres et chemins de collections, privilégie un titre exact et borne la réponse. Elle ne contient ni le contenu opaque ni une autorisation d'activation. NO_MATCH_IN_INDEX signifie seulement qu'aucune entrée indexée ne correspond, pas que la technologie n'existe pas dans Draw.io. Aucun alias technique déduit automatiquement, aucune requête réseau. Les droits restent déclaratifs et la sécurité des contenus n'est pas certifiée par l'analyse des métadonnées.

D03b commence par les métadonnées des palettes natives associées au sous-module du Desktop verrouillé. La recherche ne devient un outil d'agent qu'après validation du contrat D04. Aucun changement de permissions ni d'export.

## D03b — Métadonnées natives et alias, première couverture

Le [verrou des palettes](../config/drawio/native-palette-lock.json) identifie trois fichiers JavaScript du sous-module exact de D02b (Kubernetes, Network, Cisco19). L'opérateur prépare leurs octets non modifiés dans un dossier reproduisant les chemins du dépôt amont. Le module vérifie taille, blob Git, absence de liens et concordance du commit avec le verrou Desktop, sans exécuter JavaScript ni lire le RPM installé.

~~~bash
python -m clawfedora.drawio_native_index --source "$SOURCE_CORE" --query "k8s pod"
~~~

L'analyse statique reconnaît une syntaxe littérale limitée de createVertexTemplateEntry : titre et tags, pas de style ni de données graphiques renvoyées. Une inspection des trois sources épinglées a trouvé respectivement 78, 57 et 163 occurrences de cette syntaxe, sur 78, 58 et 196 marqueurs vertex. Les marqueurs edge et data sont recensés séparément. Ces chiffres ne sont pas un nombre de logos uniques. Les alias explicites k8s, réseau, parefeu, commutateur, routeur et serveur sont des aides de recherche, pas une identification automatique de technologie. Les identifiants sont stables pour ce commit et cette ligne source.

D03c élargit la couverture des sources ; la qualification de la distribution réellement installée reste distincte. Les deux recherches D03a et D03b restent séparées et réservées à l'opérateur. Aucun droit d'usage, aucune disponibilité native ni autorisation de rendu ne découle d'un résultat. Aucune exécution, activation ou récupération distante.

## D03c — Couverture des palettes du cœur et nouvelles syntaxes

Le verrou contient désormais les 69 fichiers Sidebar-* du répertoire diagramly/sidebar au commit exact de D02b (5411353 octets). Préparer tous ces fichiers pour la même commande D03b. Les dimensions symboliques simples, concaténations littérales, labels de secours et tags ajoutés à dt sont reconnus sans évaluation de JavaScript. Les marqueurs non reconnus restent visibles par famille. Les mots-clés de familles AWS, Azure, GCP et Cisco complètent la recherche sans modifier les identifiants historiques de ligne.

Douze sources ont été inspectées pour définir la grammaire, dont AWS4/AWS4b, Azure2, GCP2/GCP3/GCPIcons, WebIcons, Cloudflare et OpenStack. Aucun comptage de logos uniques ni couverture de toutes les expressions n'est revendiqué. Les résultats portent NOT_REVIEWED pour les droits. Le verrou distingue 1918 fichiers d'images (comptes par chemin), le bundle compilé stencils.min.js et sa notice, non indexés au niveau des formes. La [notice amont épinglée](https://github.com/jgraph/drawio/blob/87d742c0a2dd2b730fac6a19d1896434367b6dbd/src/main/webapp/stencils/LICENSE) comporte des restrictions propres aux assets destinés à l'écosystème Atlassian, distinctes des exports de diagrammes d'utilisateurs. Elle ne constitue pas une autorisation universelle des autres usages.

D03d traite les images, stencils compilés, certaines entrées data et l'unification des recherches. Aucun asset copié, aucune exécution ou activation. Les fichiers sources doivent rester locaux et vérifiés ; le verrou est un inventaire de provenance, pas une preuve d'installation.

## D03d — Recherche unifiée et provenance

Le manifeste `config/drawio/native-image-inventory.json` énumère 1918 chemins (1754 SVG, 164 PNG) du même commit que D02b, avec taille et blob Git. Les noms sont dérivés des fichiers, non de l'apparence. Les octets des images ne sont pas lus : disponibilité locale non vérifiée.

Le bundle stencils.min.js de 3914246 octets est contrôlé contre le verrou D03c avant lecture. Le [décodeur amont épinglé](https://github.com/jgraph/drawio/blob/87d742c0a2dd2b730fac6a19d1896434367b6dbd/src/main/webapp/js/stencils.min.js) utilise des affectations littérales base64, DEFLATE brut et cinq flux binaires (opcodes, trois flux numériques, chaînes). Ce n'est pas une archive XML. Le lecteur Python ne crée pas de nœud graphique, n'interprète pas les coordonnées ni le JavaScript. Il vérifie tailles, framing, indices et budgets avant de retenir les noms des enfants shape sous shapes. Une structure non reconnue ou un dépassement refuse la recherche. Les nombres ne sont vérifiés que pour le framing et leur compte global, non pour leur sens géométrique. Les entrées addDataEntry à titre et tags littéraux sont indexées sans décoder leur payload.

~~~bash
python -m clawfedora.drawio_unified_index --source "$SOURCE_CORE" --query "parefeu"
python -m clawfedora.drawio_unified_index --source "$SOURCE_CORE" --revision "$REVISION_CACHE" --query "serveur"
~~~

L'outil opérateur relit les 69 palettes et le bundle vérifiés, le manifeste des images et, si demandé, le cache complémentaire D02a revalidé. Il conserve les identifiants historiques, les origines, révisions et références des droits, et classe les correspondances par titre puis vocabulaire. Les résultats restent bornés, sans fusion de formes homonymes ni activation. Les droits natifs restent NOT_REVIEWED ; le cache complémentaire atteste uniquement une déclaration de consultation locale. La notice amont référencée ne vaut pas autorisation individuelle. Les chemins d'images ne sont pas des ressources vérifiées pour le rendu.

Un extrait de la collection amont pid/mixers.xml a été inspecté séparément : cinq longueurs cohérentes, 121 valeurs numériques et quatre noms de formes retrouvés par une lecture équivalente des opcodes. Le lecteur livré est testé sur des flux fictifs ; la compatibilité exhaustive avec les octets du bundle réel, les autres syntaxes de palettes, les droits et la présence réelle sous Desktop restent à qualifier. Les formes non reconnues, les alias manquants et les doublons restent possibles. D04 doit refuser toute sélection non autorisée ; D07/D08 devront vérifier la couverture et le rendu réels avant clôture de la réception D03.

## D04a — Recherche et sélection proposées par l'architecte

L'opérateur prépare un instantané de métadonnées avec les entrées revalidées de D03. La commande ne copie aucun asset ; le mode par défaut affiche seulement le nombre d'entrées et l'empreinte.

~~~bash
python -m clawfedora.drawio_agent_catalog --source "$SOURCE_CORE"
python -m clawfedora.drawio_agent_catalog --source "$SOURCE_CORE" --install
~~~

Ajouter --revision "$REVISION_CACHE" si une collection complémentaire a été revue et préparée selon D02a. L'installation explicite non root vérifie le contrat de stockage et le marqueur runtime. Le fichier fixe runtime/drawio-catalog/agent-index.json sous la racine de données est créé exclusivement en lecture seule ; pas de remplacement automatique. La rotation relève de l'opérateur. Ce fichier n'est pas une preuve d'approbation de droits ni une isolation contre un autre processus du même UID.

Le nouvel outil `clawfedora_drawio_catalog` est accessible uniquement à architecte-solutions (politique, Python, plugin et manifeste concordants). L'agent ne peut fournir aucun chemin, style, URL, payload, ni commande. Il peut rechercher (12 résultats au plus) ou proposer un identifiant exact lié à l'empreinte du catalogue et à un indice de nœud et type déclarés. Une révision divergente, un identifiant inconnu, un chemin lié ou un fichier modifiable sont refusés. Sans index, la réponse explicite CATALOG_NOT_PREPARED recommande la forme générique. Une proposition n'autorise jamais l'activation : graph_modified=false, aucun artefact créé, aucune modification du moteur de schéma existant.

D04b introduit le plan de sélection lié à la source et à la déclaration de droits de l'opérateur. La recherche D04a expose seulement des métadonnées de consultation, pas de style ou de source de dessin. D05 reste distinct : aucun aperçu géré ne doit prétendre rendre une forme non prise en charge.

## D04b — Sélection contrôlée, sans rendu anticipé

L'architecte peut joindre à `clawfedora_diagram` un tableau facultatif catalog_selections de 1 à 8 objets : catalog_sha256, id, view_index, node_index (indices à partir de zéro), node_type. Toutes les vues doivent déclarer la même diffusion, et chaque nœud sélectionné son type. Le premier périmètre admissible est celui des stencils compilés ; les images, palettes et données opaques restent consultables mais non admissibles. Aucun style ni URI n'est fourni par l'agent.

Le plan couvre l'empreinte de toute la source Draw.io produite, le catalogue, les vues, les nœuds, les types, les révisions et la diffusion. Modifier un lien, un libellé, une frontière ou une autre page invalide l'accord. Les sorties Draw.io et SVG restent strictement génériques et identiques à celles du moteur historique. Le plan est consigné dans le reçu existant, sans droits de publication supplémentaires.

L'opérateur conserve en privé la source générique et un JSON contenant la clé selections (tableau des demandes originales). Il peut inspecter le plan :

~~~bash
python -m clawfedora.drawio_selection_plan --drawio "$SOURCE" --requests "$REQUESTS"
~~~

Pour chaque couple id/diffusion, examiner les droits réels et établir un objet rights contenant id, audience, license, rights_reference, notice et decision=PERMITTED. Le document d'accord contient schema=1, plan_sha256 (empreinte retournée), decision=APPROVE_NATIVE_SELECTION_ONLY et rights (tableau). Ne pas approuver une forme en l'absence de droits démontrés. Puis, après revue explicite :

~~~bash
python -m clawfedora.drawio_selection_plan --drawio "$SOURCE" --requests "$REQUESTS" --approval "$APPROVAL"
~~~

L'accord est installé exclusivement sous runtime/drawio-catalog/approvals/<plan_sha256>.json, en lecture seule. La révocation relève de l'opérateur (retirer le fichier). Le système vérifie la déclaration, pas la validité juridique de son contenu. Aucun accord ne permet à lui seul un rendu ou une publication. Le statut SELECTION_APPROVED_NATIVE_RENDERER_REQUIRED indique seulement un accord de sélection ; activation reste NOT_AUTHORIZED. D05 devra retrouver la forme exacte dans le bundle vérifié, revalider l'accord, appliquer le style dans le moteur isolé et comparer les graphes avant/après. Une sortie générique n'est pas un export natif. Aucun asset réel n'est approuvé par cette livraison.

## D05a — Source native candidate avant export isolé

La commande opérateur `python -m clawfedora.drawio_native_candidate --source "$SOURCE_CORE" --graph "$GRAPH_JSON" --requests "$REQUESTS"` recrée le dessin générique depuis les paramètres structurés de clawfedora_diagram (sans catalog_selections), vérifie l'accord D04b exact, puis relit le bundle compilé verrouillé. Elle ne reçoit pas de XML arbitraire, de commande, de style ni d'URL. Le JSON de sortie contient une source candidate et les empreintes ; conserver le résultat dans le périmètre privé autorisé.

Le nom de registre est dérivé des noms bruts du bundle selon parseStencilSet de Graph.js au commit D02b : paquet en minuscules, espaces du nom remplacés par des underscores, nom en minuscules. Le premier adaptateur refuse les noms hors grammaire ASCII mxgraph.*, les collisions et les stencils absents. Seuls shape et aspect sont introduits dans le style des nœuds sélectionnés (rounded supprimé). Les cartes et vues à pictogrammes techniques sont refusées à ce stade. Une comparaison après annulation des seuls changements autorisés vérifie l'intégralité du graphe sérialisé (géométrie, textes, liens, frontières et pages inclus).

Le statut NATIVE_SOURCE_CANDIDATE_NOT_RENDERED n'autorise ni publication ni export générique. Le moteur SVG historique refuse les pages marquées candidates. Aucun processus Desktop n'est lancé. D05b devra établir le contrôle de l'installation RPM, l'isolation hors ligne, l'export borné et la preuve de rendu ; D06/D07 devront contrôler l'apparence réelle, les dimensions, libellés, ressources et fidélité. Le bundle réel complet reste à qualifier. Les autres origines de catalogue restent non admissibles.

## D05b — Premier export natif isolé (PNG)

Le module `clawfedora.drawio_native_export` est une commande opérateur explicite, non exposée aux agents. Le premier format est PNG, une page candidate par exécution. SVG et PDF demandent des contrôles de contenu propres et restent à réaliser (D05c).

Préparer séparément une image OCI Fedora 45 locale revue par l'opérateur, contenant le RPM exact D02b, rpm, cmp, Xvfb/xvfb-run, xauth, les dépendances graphiques de Draw.io et les polices nécessaires. L'image doit pouvoir lancer Electron non root avec ses protections normales. Aucune image n'est téléchargée ni construite par cet outil. Ne jamais contourner un refus en ajoutant --no-sandbox, des privilèges, un socket ou un montage du bureau. L'identifiant local sha256 de l'image n'est pas une attestation de sa provenance ; conserver les preuves de construction et de revue. Les dépendances de cette image optionnelle ne sont pas ajoutées au runtime de base.

~~~bash
python -m clawfedora.drawio_native_export --source "$SOURCE_CORE" \
  --graph "$GRAPH_JSON" --requests "$REQUESTS" --rpm "$RPM" \
  --image "$REVIEWED_IMAGE_ID" --page 1 --apply
~~~

La commande vérifie le stockage géré, le mode non root, Podman rootless et l'identité locale de l'image. Le RPM est vérifié contre le verrou puis copié dans un répertoire privé dédié et revérifié. Dans le conteneur, le programme fixe compare NEVRA et inventaire de fichiers RPM installé au RPM de référence et exécute rpm -V ; cela ne constitue pas une attestation indépendante de l'image ou de sa base. Le conteneur est en lecture seule, sans réseau, sans capacités, sans acquisition de privilèges, sans montage de session graphique ni du workspace, avec limites mémoire, CPU, PID, fichier et temps. Xvfb fournit un affichage interne. Seules l'entrée dédiée en lecture seule et la sortie temporaire sont montées ; nettoyage contrôlé même en cas d'échec. Pas d'export via le moteur générique.

Le résultat doit être l'unique fichier PNG attendu, borné et décodable. Le candidat et l'accord sont recalculés après exécution. La source, le PNG et le reçu sont conservés dans un nouveau dossier privé sous runtime/drawio-catalog/native-exports. Le reçu lie image, RPM, bundle, plan, accord, source, page et empreinte PNG. Il indique une production non qualifiée visuellement, sans droit de publication. Les tests de CI couvrent les arguments et la validation PNG, pas une exécution réelle de Desktop : la construction et qualification de l'image, le comportement Electron avec SELinux et Podman rootless, la fidélité des logos et les exports natifs restants sont ouverts.

## D05c — Exports vectoriels candidats

La même commande opérateur accepte --format png (défaut), svg ou pdf. Les arguments d'export sont fixes ; SVG désactive l'intégration de polices et fixe le thème clair, PDF sélectionne une plage d'une seule page selon la CLI amont épinglée. Les contrôles d'isolation, de RPM, de source et d'accord restent identiques. Les fichiers view.svg et view.pdf sont privés, bornés à 8 Mo, avec empreinte et résultat d'admission dans le reçu.

L'admission SVG n'est pas un nettoyeur : elle refuse notamment DTD, instructions XML, HTML, scripts, images, polices intégrées, références non locales et instances use non qualifiées. Le PDF est relu en mode strict avec pypdf, sans décoder le contenu des pages ; une seule page, dimensions bornées, pas de chiffrement, actions, annotations, formulaires, pièces jointes ni flux externes dans les objets accessibles. Ces contrôles ne prouvent ni l'innocuité intégrale d'un fichier ni sa fidélité. Ils peuvent refuser des exports légitimes du moteur ; ne pas contourner les refus ni ouvrir une sortie refusée. Le PNG reste le repli de consultation. Aucun fichier ne devient publiable par ce contrôle.

### Préparation reproductible des entrées OCI

Le Containerfile optionnel containers/drawio/Containerfile impose Fedora 45 x86_64 et installe uniquement la clôture de RPM locale avec dépôts désactivés. Préparer une base locale revue (ID sha256 complet, Fedora 45 avec dnf) et un dossier plat de RPM approuvés : Draw.io D02b exact, dépendances graphiques, Xvfb, xauth, cmp et polices appropriées. Examiner les licences, signatures et sources des RPM/base séparément avant la construction ; le manifeste lie les octets mais ne certifie pas ces droits ou signatures.

Le fichier manifest.json contient schema=1 et files, objet associant chaque nom de RPM à {bytes, sha256}. Aucun autre fichier ou lien ; maximum 400 RPM et 2,5 Go. Ne pas mettre de secret dans ce dossier. Le constructeur vérifie tous les octets puis les revérifie dans une copie privée sur le volume de données, sans téléchargement. Conserver le reçu et les références sources.

~~~bash
python -m clawfedora.drawio_renderer_image --base "$BASE_ID" --payload "$RPM_CLOSURE"
python -m clawfedora.drawio_renderer_image --base "$BASE_ID" --payload "$RPM_CLOSURE" --apply
~~~

La première commande prépare un plan sans construction ; la seconde exige Podman rootless local, base déjà présente, stockage géré et accord explicite. Le résultat BUILT_NOT_QUALIFIED identifie les entrées et l'image obtenue, sans approbation automatique ni promesse de reproductibilité bit à bit. Aucun RPM n'est installé sur l'hôte. La clôture réelle, la réussite de la construction, les droits et le fonctionnement d'Electron restent à éprouver ; les essais D06/D08 utilisent cette image seulement après revue.

## D06 — Galerie technologique de référence

La galerie D06 complète sans remplacer les quinze paires G06 historiques. Les neuf [scénarios](../config/drawio/technology-gallery.json) couvrent systèmes Linux, réseau, AWS, conteneurs Docker, Kubernetes, CI/CD, contrôle d'accès, observabilité et sauvegarde. Chaque scénario fixe une question, un graphe fictif, les types, les relations, une alternative textuelle et des requêtes par nœud. Trois variantes (light, dark, mobile) fournissent 27 références génériques préparables ; le mobile change la composition, pas les relations. Toutes restent privées et non qualifiées.

~~~bash
python -m clawfedora.drawio_technology_gallery --case kubernetes --variant light
python -m clawfedora.drawio_technology_gallery --case kubernetes --variant light --apply
~~~

Le plan par défaut n'écrit rien. --apply crée un nouveau dossier privé sous runtime/drawio-catalog/technology-gallery/<cas>-<variante>, sans écrasement : graph.json, generic.drawio, generic.svg, manifest.json. Les empreintes et signaux géométriques sont consignés ; ils ne prouvent pas la qualité visuelle. Consulter les requêtes du manifeste, rechercher les formes dans le catalogue local, sélectionner explicitement les identifiants admissibles et préparer un JSON requests avec selections selon D04b. Relancer la préparation avec --requests pour obtenir le plan exact (sans --apply si le dossier existe). L'accord est obtenu par D04b, jamais généré par la galerie. Utiliser graph.json et les demandes revues avec D05a/D05b/D05c ; conserver les reçus privés. Les dossiers existants ne sont pas remplacés.

Pour chaque cas et variante : contrôler la correspondance de la forme au composant, les droits, la topologie, les libellés, le contraste, les limites et l'alternative. Pour chaque export admis, ouvrir sur une cible de test isolée et comparer au Desktop ; ne pas confondre un aperçu générique avec un logo. Le SVG natif est forcé clair à ce stade ; les variantes sombres et mobiles demandent une vérification réelle. Si une requête ne trouve pas de stencil admissible, noter la couverture manquante, sans substituer un faux logo. La galerie ne contient aucun asset tiers ni résultat natif. D07/D08 traiteront les preuves de fidélité et la qualification hors ligne.

## D07 — Relecture des exports et fidélité

La commande opérateur en lecture seule `python -m clawfedora.drawio_native_review --run "$RUN_ID" --source "$SOURCE_CORE" --graph "$GRAPH_JSON" --requests "$REQUESTS"` relit un dossier privé D05 par son identifiant hexadécimal. Elle régénère le candidat depuis le graphe, le catalogue verrouillé et l'accord actuel, compare les octets et métadonnées du candidat et réapplique les contrôles d'admission du format. Elle vérifie les empreintes, dimensions, inventaire et déclarations du reçu. Un accord supprimé ou une source modifiée impose une nouvelle revue. Deux ou trois --run distincts comparent la même source, page et image déclarée, sans affirmer une équivalence visuelle.

Examiner les sept critères restés NOT_EVALUATED : identité de la forme et pertinence technologique, libellés et flux, frontières et géométrie, thème et lisibilité, alternative textuelle, ouverture native et droits/diffusion. Pour chaque constat conserver le reçu, la forme attendue, les observations et les captures privées dans la campagne de réception existante. Ne pas approuver une sortie sur la seule présence d'un fichier. Les reçus ne sont pas signés et ne démontrent pas à eux seuls une exécution réelle ou la provenance de l'image. Une personne disposant du même UID peut modifier les fichiers et leurs empreintes ; la commande n'est pas une attestation indépendante. Aucune publication ou activation n'est autorisée.

La CI conserve les quinze paires G06 et les 27 références D06 ; les essais D07 synthétiques vérifient l'altération de l'accord et du fichier de sortie et la comparaison de formats. La fidélité effective, les droits et la qualification hors ligne restent à observer sous Fedora 45.

## D08 — Précontrôle hors ligne et recette sur cible

La [recette D08](validation/DRAWIO_D08_OFFLINE.md) relie les entrées D01–D06, le précontrôle local et la relecture D07. La commande drawio_offline_acceptance plan prépare les 27 cas/variantes et trois formats sans exécution ; preflight vérifie Fedora 45 x86_64, SELinux, stockage, image rootless locale, RPM, ressources verrouillées et identité de l'index installé. Les 1918 fichiers d'image sont relus par empreinte, et les requêtes D06 sont comptées par origine et admissibilité technique du registre. case rejoue les contrôles des reçus et signale les nœuds sans sélection et formats absents. Aucune affirmation d'exécution ou de couverture native complète n'en découle.

Les nouveaux reçus D05 mesurent le temps du processus conteneur (non attesté), sans benchmark matériel automatique. Les constats et preuves restent dans Atlas et la recette globale. La qualification effective sur le poste, la provenance et les droits des ressources, les performances et la fidélité réelle restent NOT_RUN.

## F02a — Mesure des sources réelles et visibilité des candidats

La recherche architecte conserve son classement lexical et ses douze résultats habituels. Elle ajoute les comptes de correspondances par origine et jusqu'à quatre stencils compilés dans une liste distincte. Un résultat peut ainsi rester visible même lorsque de nombreuses images ou entrées de palette occupent la première page. Ces stencils sont des pistes à examiner : le registre unique, l'accord de sélection lié au graphe et les droits restent obligatoires. Aucun nouveau format de ressource n'est activé par ce lot.

Le sous-ordre en lecture seule ci-dessous relit le checkout public épinglé, sans RPM, sans index installé et sans moteur natif. Il utilise les lecteurs D08 existants et un répertoire temporaire vide. Le rapport distingue les correspondances à registre unique, les noms ambigus ou non admissibles, les métadonnées d'autres origines et les absences de résultat. Les comptes portent sur les requêtes des neuf scénarios D06, pas sur tous les logos utilisables.

~~~bash
python -m clawfedora.drawio_offline_acceptance source-coverage \
  --source "$SOURCE_CORE" --commit "$SHA_ATELIER"
~~~

Le workflow Draw.io source coverage récupère uniquement les chemins publics nécessaires au commit exact du verrou Desktop et vérifie leurs octets par les lecteurs du dépôt. Aucun JavaScript amont n'est exécuté ; aucun asset n'est redistribué dans le rapport. Le reçu JSON contient le SHA de l'atelier testé, les empreintes, les comptes et les limites de lecture. Il n'atteste ni une licence, ni un rendu, ni une installation hors ligne. Le workflow est déclenché par les changements pertinents du catalogue ou manuellement ; l'accès réseau en CI n'ajoute aucun accès aux agents sur Fedora. La première exécution réelle devra confirmer la compatibilité des lecteurs avec le bundle complet et les palettes. En cas de refus, corriger la lecture ou le verrou avec preuve, sans réduire les vérifications.

## Programme de réalisation

| Lot | Résultat et condition de sortie |
| --- | --- |
| D01 | Inventaire amont figé et distinction des droits ; revue individuelle encore ouverte |
| D02 | Installation opérateur explicite d'une version distribuée vérifiée et de collections autorisées ; cache local versionné, pas de téléchargement à la demande |
| D03 | Index local borné de formes et logos, identifiants stables, alias, notices et recherche ; absence de correspondance explicite |
| D04 | Sélection par identifiant explicite et type déclaré, sans style arbitraire fourni par le modèle ; contrôler que la topologie ne change pas |
| D05 | Adaptateur natif local et isolé, sans réseau ni droits d'écriture hors sortie autorisée, limites de temps et de taille ; exécution opérateur ou worker autorisé, pas de commande libre |
| D06 | Galerie technologique fictive claire/sombre/mobile ; formes natives, libellés, alternative et source éditable |
| D07 | Tests des droits, de l'intégrité, des entrées hostiles, de la fidélité des exports et de la non-régression des 15 paires historiques |
| D08 | Qualification réelle sur Fedora 45 avec Draw.io Desktop installé, essais hors ligne et comparaison des SVG/PNG/PDF réellement ouverts |

Le catalogue complet visé est le catalogue disponible et légalement utilisable dans la version qualifiée, pas une promesse de présence de tous les logos du marché. Installer les ressources dans un emplacement versionné sous le répertoire de données de l'atelier (à fixer après inspection du contrat d'installation), en lecture seule pour les agents. Les mises à jour sont préparées et approuvées séparément. N'activer ni un nouveau canal réseau ni un moteur d'exécution libre. Ne jamais charger les scripts, URL, images distantes ou plugins fournis par un modèle. Examiner le format mxlibrary, les données embarquées et les références externes avant import.

## Réception

Un dessin source avec une forme native inconnue du générateur SVG actuel ne doit jamais être accompagné d'un aperçu prétendant la restituer. Distinguer aperçu géré déterministe et export natif lié à la version et à l'empreinte du catalogue. Valider séparément cohérence du graphe, rendu, droits et confidentialité. Une vue privée reste privée quel que soit le format exporté.

Statut : D01 inventorié ; D02a cache hors ligne implémenté, D02b verrou de distribution et contrôle local implémentés ; D03a recherche des titres complémentaires implémentée ; installation réelle, D03b première recherche de palettes natives implémentée ; D03c couverture des sources de palettes élargie ; D03d recherche unifiée et lecteur de métadonnées implémentés, qualification de couverture réelle restante ; D04a outil de recherche et proposition implémenté ; D04b contrat de sélection et accord opérateur implémentés ; D05a préparation de source native candidate implémentée ; D05b export PNG isolé implémenté, D05c exports SVG/PDF candidats implémentés ; constructeur OCI à entrées vérifiées implémenté ; D06 neuf scénarios et 27 variantes génériques préparables implémentés ; D07 relecture des reçus et admission répétée implémentées ; D08 précontrôle et protocole de recette implémentés ; construction, rendu, fidélité, droits et qualification réelle D08 NOT_RUN. Aucune bibliothèque téléchargée ni activée sur le poste, aucune licence d'asset certifiée, aucun export natif effectué, aucune levée des gates C11/C12 ou de la quarantaine.

## F02b — Adaptateurs fixes Docker et Kubernetes Ingress

La [mesure F02a](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49149325293) a réellement lu 69 palettes, 1 918 images et 205 collections compilées. Le catalogue contient 20 725 entrées de métadonnées (9 279 palettes, 295 données, 9 233 stencils, 1 918 images), pas autant de logos uniques. Sur 23 requêtes D06, 17 ont un candidat de registre unique ; deux requêtes Docker n'ont que des métadonnées et quatre requêtes (GitHub Actions, Kubernetes Ingress, Keycloak, NGINX) n'ont aucun résultat.

Ce premier sous-lot ajoute deux recettes strictement fixes, liées au cœur verrouillé : l'entrée de palette Kubernetes ING de la ligne 34 (alias de recherche ingress limité à cette entrée), et l'image Docker mscae/Docker.svg (référence relative au paquet Desktop, forme label avec texte préservé). Les métadonnées sont reliées à l'identifiant, à la famille, à l'origine et au commit ; la préparation revérifie le verrou et les octets source. Le style n'est jamais fourni par le modèle, ni évalué depuis le JavaScript upstream. Aucun chemin arbitraire, URL externe ou import de SVG fourni par l'utilisateur. La procédure d'accord D04b, le refus de l'aperçu générique, la comparaison inverse du graphe et le rendu isolé D05 restent obligatoires. Les reçus d'adaptateur indiquent chemin source et SHA-256 ; les reçus de stencils restent inchangés.

La recherche expose une liste bornée de candidats fixes, et le contrôle de couverture distingue candidats de registre et adaptateurs fixes. Les trois requêtes visées doivent maintenant disposer d'un candidat technique ; le résultat est à confirmer dans la CI réelle. Les droits, présence effective de la ressource empaquetée dans Desktop, fidélité des icônes et lisibilité des labels restent à vérifier sur la cible. Le validateur SVG restrictif peut notamment refuser un export contenant une image ; ne pas l'assouplir automatiquement. Les autres images, styles de palette et bibliothèques XML ne sont pas activés. Aucun rendu natif ni autorisation de publication n'est revendiqué.

## F02c — Inventaire complémentaire vérifié avant toute activation

La [CI F02b](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49152086477) confirme les deux recettes fixes et 20 requêtes sur 23 avec au moins un candidat technique (17 de registre, trois via adaptateurs fixes). NGINX, Keycloak et GitHub Actions restent sans correspondance dans le cœur. Le dépôt complémentaire officiel verrouillé D01 contient 103 bibliothèques XML totalisant 135 868 077 octets ; son README distingue des ressources aux droits différents et signale notamment l'absence de licence donnée pour certaines icônes DigitalOcean. La licence du code ne vaut donc pas une permission globale sur les logos.

F02c ajoute une lecture CI de tous ces fichiers au commit épinglé, un à un, sous les budgets D02/D03. Elle vérifie taille et Git blob, utilise le même lecteur d'enveloppe mxlibrary que le cache approuvé, interdit DTD et entités, ne décompresse pas les données et ne suit aucune URL. Le rapport sépare nombre de fichiers vérifiés, enveloppes refusées, entrées examinées, titres indexés et requêtes sans résultat. Les huit meilleures correspondances par requête sont classées par titre exact, termes du titre puis famille ; une correspondance de famille n'est pas une identification du logo. Les identifiants sont compatibles avec D03a, mais aucun index agent ni accord D02a n'est créé. Les rapports ne contiennent aucun payload graphique. Les droits restent NOT_REVIEWED, les adaptateurs complémentaires NOT_IMPLEMENTED. Les résultats du premier passage réel restent à confirmer en CI.

Commande opérateur en lecture seule sur checkout préparé : `python -m clawfedora.drawio_complementary_coverage --source "$SOURCE_LIBS" --commit "$ATELIER_SHA"`. Pour une ressource pertinente, examiner ensuite sa provenance et sa licence, préparer la sélection D02a explicite, puis un adaptateur borné si le format le permet. Si aucun titre ne correspond, cela ne prouve pas l'absence mondiale de la marque ; conserver le composant générique et rechercher une source officielle distincte dans un autre lot. Aucun téléchargement automatique sur le PC ni modification de permissions.

## F02d — Premier adaptateur complémentaire PNG, à portée privée

[CI F02c](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49154060647), artefact 16693380978, SHA-256 b0941d3fc37009d1f38b6dedebc2f9f49b34cb2cfbc0503226ef45450c175a11 (archive et empreinte canonique du rapport vérifiées) : 103 bibliothèques et 135 868 077 octets vérifiés ; 102 enveloppes lues, font-awesome.xml refusée, 39 266 entrées examinées, 38 131 indexées, 1 135 ignorées. Total indicatif avec le cœur : 58 856 entrées de métadonnées, non dédupliquées, pas un catalogue installé. GitHub Actions apparaît uniquement dans digitalocean.xml (position 11), dont le README amont signale précisément l'absence de licence donnée par DigitalOcean. NGINX et Keycloak n'ont aucune correspondance dans les enveloppes lisibles. Ne pas traiter ces constats comme une autorisation d'utiliser un logo.

L'adaptateur F02d accepte exclusivement un PNG data URI d'une petite révision D02a déjà préparée par l'opérateur (8 Mo maximum de bibliothèques verrouillées). Le plan vérifie le reçu, les octets, l'identifiant et les métadonnées ; un seul identifiant PNG complémentaire distinct par plan, uniquement diffusion privée. Le PNG source est limité à 1 Mo et 512 × 512 pixels ; CRC vérifiés, animation et chunks critiques inconnus refusés, métadonnées retirées avant décodage, pixels réencodés à 64 px maximum et 9 Ko maximum. Aucune URL, aucun SVG ni XML opaque, aucun style fourni par le modèle. Le candidat ne contient que les pixels réencodés et la recette label fixe. Le contrat global XML de 60 Ko demeure. L'accord individuel de droits D04b reste obligatoire, puis les mêmes contrôles de topologie et reçus D05/D07. La recherche ne prétend pas rendre tous les titres complémentaires exploitables. La CI sonde également le PNG public identifié pour GitHub Actions, uniquement pour constater son admissibilité technique, sans créer de cache ni de déclaration de droits. La ressource reste non autorisée tant que ses droits ne sont pas établis. Les autres formats et la bibliothèque Font Awesome restent à examiner ; ne pas relâcher le parseur pour contourner son refus. Les exports SVG avec images peuvent rester refusés par le validateur existant. Rendu natif, fidélité des couleurs et lisibilité non qualifiés.

## Bilan F02d avant le chantier linguistique

La [CI #511](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49155691904) confirme les 103 empreintes de bibliothèques, 38 131 métadonnées complémentaires indexées, 1 135 entrées ignorées et une enveloppe Font Awesome refusée. Le total indicatif avec le cœur est 58 856 métadonnées non dédupliquées, non installées. Le PNG GitHub Actions de digitalocean.xml a été contrôlé et réencodé de 400 × 400 à 64 × 64, 4 691 octets, SHA-256 d611624432e8318e6c36e18c6d483a5f823f37b42dad35e6cb5a8b8b543e35d3. Cela établit uniquement la faisabilité technique du traitement PNG. L'avertissement de droits DigitalOcean demeure ; aucune autorisation de l'utiliser n'est déclarée. NGINX et Keycloak restent sans résultat dans les enveloppes lisibles. Conserver les formes génériques pour ces trois cas, ne pas inventer de logo ni assouplir les protections. Les sources distinctes et droits à établir, l'enveloppe Font Awesome et la réception native D08 restent ouverts ; poursuivre F03 en parallèle sans présenter F02 comme une qualification complète.
