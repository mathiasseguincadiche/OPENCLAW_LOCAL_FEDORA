# Exports structurés DOCX, PDF et ODT

Le moteur imprimé C1 exploite le [contrat documentaire V1](DOCUMENT_SPEC_V1.md).
Les exports Markdown historiques restent compatibles. La commande opérateur
produit une source JSON canonique, les trois formats et un manifeste SHA-256,
sans écrasement. Aucun agent, réseau ou service distant n'est appelé.

## Exemple synthétique

Depuis l'environnement Python de l'atelier, dans un dossier de destination
privé déjà créé :

~~~bash
python -m clawfedora.document_bundle \
  --spec docs/editorial-demo/atlas-document-spec.json \
  --output-dir /chemin/prive/exports --name atlas
~~~

Ajouter `--apply` pour écrire les cinq fichiers. Le mode par défaut
calcule les exports en mémoire, sans les publier.

## Composition

- Bandeau de titre en page 1 : titre, sous-titre et un seul filet d'accent.
  La page 1 n'a pas d'en-tête courant ; il commence en page 2 avec le titre
  (ou « projet · titre » si le titre ne nomme pas le projet). Un premier titre
  de section identique au titre du document n'est pas répété.
- Pied de page avec classification et numéro, dès la page 1.
- Auteur des métadonnées : le signataire déclaré, sinon le projet ; jamais
  l'outil qui produit le fichier.
- Encadrés V26 : libellé coloré sur fond clair avec filet à gauche ; pas
  d'emoji, que les polices d'impression ne garantissent pas (le PDF refuse
  un caractère que DejaVu ne dessine pas).
- États colorés : une cellule qui contient exactement un état Avancement
  (Prévu, En cours, Réalisé, Abandonné) ou Contrôle (Non vérifié, Vérifié,
  Échec constaté) prend sa couleur, en gras. Le mot reste toujours écrit.
- Listes natives (numérotation, départ, sous-niveaux), tableaux à en-têtes
  répétés, code littéral avec son langage.
- Les références restent dans la source ; l'imprimé les liste une seule
  fois, en fin de document, sans mention « Réf. déclarées » sous chaque bloc.
- Signature en fin de texte : « Rédigé par … · rôle · 9 décembre 2026 ».
- DOCX natif, ODT natif et PDF ReportLab, avec source conservée.

Le manifeste ne certifie ni la vérité des références ni la qualité visuelle.
Les références de l'exemple sont fictives. Les documents privés sont
destinés au stockage local ; aucun transfert automatique. Les moteurs
PDF et Office sont distincts et ne garantissent pas la même pagination.

## Fiabilité du rendu (G03-1a)

Un document accepté par la validation est rendu, ou refusé avant toute
publication avec un motif précis. Les règles valent pour le chemin Markdown et
pour le contrat V1.

- **Limites** : une seule déclaration, `clawfedora/document_limits.py`, par
  couche (génération, section, document, contrat, rendu, ingestion), avec
  l'unité dans le nom (`_BYTES` en octets UTF-8, `_CHARS` en caractères
  Unicode). Les valeurs sont celles d'avant G03-1a ; aucune n'est réglable
  par l'utilisateur. Les couches ne se déduisent pas l'une de l'autre :
  16 sections de 12 000 octets dépassent les 60 000 octets d'un document.
- **Motifs de refus** (`RenderRefused`, un `ValueError`) : `taille`,
  `pagination`, `lien`, `typographie`, `structure` ou `moteur`. Le message dit
  quoi corriger ; « réduire le document » n'est conseillé que pour la taille.
  Une erreur imprévue du moteur garde sa cause chaînée.
- **Formats indépendants** : la limite de 80 pages ne concerne que le PDF ;
  elle ne refuse jamais un DOCX ou un ODT demandé seul. Une livraison groupée
  par l'outil agent échoue entière : aucun format n'est publié si l'un échoue.
- **Polices PDF** : DejaVu 2.37 officielles, embarquées dans le paquet avec
  licence, provenance (`fonts/SOURCE.txt`) et SHA-256 vérifié au chargement ;
  jamais de police système ni de téléchargement. Le gras italique utilise sa
  propre police. Un caractère absent de la police (idéogramme, la plupart des
  emoji, sélecteur U+FE0F ou jointure U+200D dans un bloc de code) refuse le
  PDF avec son code Unicode, sa ligne et sa colonne. Aucun caractère n'est
  supprimé ni remplacé ; DOCX et ODT conservent la source telle quelle et
  laissent la suite bureautique choisir la police.
- **Code** : DejaVu Sans Mono, espaces conservés, tabulations alignées sur des
  arrêts de huit colonnes. Une ligne trop longue est repliée ; la suite porte
  un crochet ↪ dessiné en marge, qui n'ajoute aucun caractère au texte copié.
  Un bloc de huit lignes ou moins reste sur une page ; un bloc plus long
  se coupe entre les pages, sans ligne isolée.
- **Tableaux** : une ligne plus haute qu'une page se coupe entre les pages au
  lieu de faire échouer le PDF ; l'en-tête se répète, sauf s'il occupe plus
  d'un tiers de page (il est alors imprimé une fois). Aucune cellule n'est
  tronquée.
- **Liens internes** : un lien vers le premier titre fusionné avec le titre du
  document atteint le bandeau. Avant rendu, chaque lien doit viser un titre
  imprimé ; après rendu, chaque lien est résolu dans le fichier produit
  (destination PDF directe ou nommée, signet DOCX, signet ODT). Un lien PDF
  replié sur plusieurs lignes reste une seule annotation, dont le texte
  alternatif est le libellé. Chaque lien attendu doit être présent une fois
  et atteindre son titre : un lien mort, manquant, en trop ou mal dirigé
  refuse l'export.
- **Texte extrait** : copier, rechercher ou extraire le texte du PDF rend les
  caractères de la source, y compris au-delà de U+FFFF (par exemple 😀). La
  table ToUnicode de ReportLab 5.2.0 écrit ces caractères sur cinq chiffres
  hexadécimaux, ce qui est invalide ; l'atelier la remplace, uniquement quand
  ce défaut est détecté, par la forme UTF-16BE avec paires de substitution.
  Sans cette correction, ces caractères seraient refusés.

Limites connues : un repli de ligne reste un saut de ligne au copier-coller
depuis le PDF, et une tabulation y devient des espaces (la source Markdown
garde la commande exacte). DOCX et ODT n'embarquent pas les polices.
Signets de navigation et sommaire : voir G03-1b ci-dessous.

Mesure structurelle d'un exemple : `python scripts/validation/report_render_quality.py
tests/fixtures/g03/code-and-tables.md` (contrôle structurel, ni visuel ni humain).

## Navigation et fidélité éditoriale (G03-1b)

Un modèle commun (`clawfedora/document_model.py`) alimente les trois moteurs :
texte en segments marqués (gras, italique, code, lien interne), éléments de
liste à plat avec profondeur et numéro, code avec langage, entrées de sommaire.

### Identifiants de titres

Chaque titre reçoit un identifiant stable, compatible avec GitHub :
normalisation Unicode NFC, minuscules, lettres, chiffres, marques combinantes,
`_` et `-` conservés, chaque espace devient `-`, le reste est supprimé ; un
titre vide d'identifiant devient `section`. Un doublon reçoit `-1`, `-2`…,
en sautant les identifiants déjà pris (`Objectif`, `Objectif`, `Objectif-1`
donnent `objectif`, `objectif-1`, `objectif-1-1`). Exemples : « Été à Noël »
→ `été-à-noël`, « L'accès » → `laccès`. Les identifiants V1 déclarés (`id`
des blocs) sont conservés tels quels.

Un lien Markdown `[texte](#cible)` vise un identifiant exact (éventuellement
encodé en %). À défaut, une forme tolérante (accents retirés, `œ` → `oe`,
tirets regroupés) est acceptée si elle désigne un seul titre. Sinon l'export
est refusé avant rendu : « cible ambiguë » avec les titres concernés, ou
« aucun titre » avec les identifiants proches. Aucun lien mort n'est produit.
Un lien externe reste du texte lisible, « libellé (adresse) », sans
annotation active ; aucun réseau n'est consulté.

Dans les fichiers, la destination s'appelle `doc_<identifiant>` (PDF, ODT)
quand l'identifiant est en ASCII simple, sinon `doc_h<empreinte>` ; en DOCX,
`doc_<empreinte>` (limite Word de 40 caractères).

### Vérification de chaque lien

Après rendu, `clawfedora/print_links.py` relit le fichier produit. Pour chaque
lien attendu, dans l'ordre de lecture (sommaire compris) : le lien existe une
fois, rien d'autre n'est présent, il désigne la destination de *sa* cible, et
cette destination est l'endroit où son titre est imprimé (le texte qui y
commence est celui du titre). En PDF, chaque annotation porte son rang
(`/NM clawfedora-link-<rang>.<ligne>`) ; un lien replié sur plusieurs lignes
garde un rang. Sont refusés : deux destinations permutées, une autre
destination existante, une destination absente, un lien supprimé, deux liens
redirigés vers une même section, une destination déplacée sur un autre titre
de la même page. Destinations nommées, `GoTo` et tableaux directs équivalents
sont acceptés.

### Signets et sommaire

- **PDF** : signets natifs H1–H6 ; un niveau sauté (H1 puis H3) s'imbrique
  d'un seul cran, sans erreur. Le sommaire est cliquable, hiérarchique, avec
  points de conduite et numéros de page réels, sur plusieurs pages si besoin.
  Il est calculé en passes successives jusqu'à stabilité des pages (quatre au
  plus, `RENDER_PDF_PASSES`) ; si la pagination ne se stabilise pas, le PDF
  est refusé (motif `pagination`), jamais livré avec des numéros faux.
- **DOCX** : champ natif `TOC \o "n-n+2" \h \z \u`, styles TOC 1–3, entrées
  hyperliens déjà présentes à l'ouverture, **sans numéro de page** : aucun
  numéro n'est inventé. Word les calcule avec F9 (ou clic droit, « Mettre à
  jour le champ »), LibreOffice avec Outils › Mettre à jour › Tout mettre à jour.
- **ODT** : `text:table-of-content` natif, entrées liées sans numéro de page ;
  LibreOffice : clic droit sur l'index, « Mettre à jour l'index ».

Règle d'insertion (mode `auto`) : un sommaire est inséré avant la première
section si le document compte au moins 8 entrées (`TOC_AUTO_ENTRIES`) et
1 500 caractères de texte visible (`TOC_AUTO_CHARS`). Il liste trois niveaux à
partir du plus haut niveau de section. Le titre H1 unique qui ouvre un
document Markdown est son titre, pas une entrée. Le contrat V1.1 accepte
`toc` : `auto`, `always` ou `never`.

### Marques, listes et code

- Gras, italique, gras italique (police dédiée), code en ligne (chasse fixe),
  liens internes, y compris dans les listes, cellules de tableau, citations
  et encadrés. Un lien interne reste un lien dans un titre (qui garde son
  style, son ancre et son signet), dans une cellule d'en-tête répétée sur
  chaque page et dans une cellule d'état colorée ; il y prend la couleur du
  texte qui l'entoure, souligné, au lieu du bleu des liens courants.
- Code en ligne : chaque espace est conservée (espaces multiples,
  indentation, motifs). En PDF, le contenu de la page porte de vraies
  espaces U+0020, jamais d'espace insécable ; l'écart imprimé correspond au
  nombre d'espaces. Les extracteurs fondés sur la position des glyphes
  (Poppler : `pdftotext`, copier-coller d'Evince ou d'Okular) recalculent
  les espaces et en montrent une seule (mode brut) ou une approximation
  (`-layout`), comme pour un PDF produit par LibreOffice ; pypdf et les
  lecteurs qui lisent le texte de la page rendent le nombre exact. Repliée,
  une suite d'espaces perd au plus l'espace remplacée par le retour à la
  ligne. Aucun marqueur Markdown brut n'est imprimé, aucun texte n'est
  supprimé ; le texte est échappé pour XML et ReportLab.
- Un retour à la ligne simple de la source devient une espace (règle
  Markdown) ; deux espaces ou `\` en fin de ligne forcent le saut.
- Listes : numéro de départ (0 compris), continuation d'un élément,
  sous-listes mixtes, 4 niveaux au plus (`DOCUMENT_LIST_DEPTH`) ; au-delà,
  refus `structure`. Règle CommonMark : seule une liste qui commence à 1 peut
  interrompre un paragraphe ; une sous-liste « 0. » suit donc une ligne vide.
  Le retrait des numéros (0,95 cm par niveau en DOCX et ODT) laisse la place
  d'un numéro jusqu'à « 999. ».
  DOCX : numérotation native (`numPr`, `startOverride`) ; ODT : `text:list`
  imbriquées avec `text:start-value`.
- Code : langage affiché au-dessus du bloc, indentation et lignes vides
  conservées, chasse fixe.

### Identité

Un export Markdown est neutre : titre = premier H1 (sinon aucun titre),
pied de page « titre · page », ni langue supposée, ni auteur, ni organisation, ni date, ni
classification inventés. Un document V1 garde son identité, sa langue et sa
classification. Métadonnées : titre PDF, DOCX et ODT (`meta.xml`), langue
déclarée (V1) en PDF et ODT ; aucun nom d'utilisateur, de machine ni horodatage. Les sorties sont
reproductibles octet pour octet pour une même source.

### Limites et mesures

Les limites restent celles de G03-1a : 500 blocs par export (les ancres ne
comptent pas ; un élément de liste est un bloc), 60 000 octets de source.
Une phrase de 450 marques et 450 liens compte pour un bloc. Mesures locales
(`scripts/validation/measure_render_budget.py`, conteneur de CI, ni poste
Fedora ni B580) : document long de 13 pages et 49 entrées de sommaire en
0,8 s (PDF) ; 240 titres en 1,35 s ; 1 500 blocs hors limite en 0,46 s
(PDF), 0,77 s (DOCX), 0,05 s (ODT), mémoire de pointe de 70 Mio environ.
Aucune limite n'est relevée ; un recalibrage relève d'un arbitrage.

Rapport structurel : `python scripts/validation/report_document_navigation.py
fichier.pdf fichier.docx fichier.odt` (contrôle structurel, ni visuel ni humain).
Exemples synthétiques : `tests/fixtures/g03b/` (guide A, architecture B, audit
C, document long L, contrat V1.1 Atlas).

## Médias et navigation C2

Les blocs image référencent une source PNG/JPEG déclarée avec SHA-256,
une légende, un texte alternatif et un placement inline ou cover. Une
couverture illustrée doit être le premier bloc : elle suit le titre et
le sous-titre, sans page blanche imposée. Le dossier des médias est fourni
explicitement avec `--media-dir`. Aucun téléchargement. Maximum huit images,
2 Mo cumulés de sources et 2 Mo de PNG intégrés. Les images sont redimensionnées
et réencodées sans métadonnées. Le bundle conserve les originaux dans un ZIP
avec leurs chemins relatifs et empreintes. Le bloc link cible uniquement un
titre du même document ; aucun lien externe actif n’est créé.

Le [lot F](DOCUMENT_DIAGRAM_MEDIA.md) permet d'archiver la paire
Draw.io/SVG vérifiée comme source d'une illustration PNG/JPEG locale.

## Suite

Les outils de recette
visuelle vérifieront le rendu réel dans une suite bureautique.
Les tests actuels vérifient structure, texte, empreintes et déterminisme,
pas la mise en page finale ni l'accessibilité complète. La qualification
native Fedora reste indispensable.

## Pagination éditoriale des sections

La revue Atlas post-502 a observé un avertissement de restauration séparé du début de sa section par une rupture de page naturelle. Le contrat V1 permet maintenant un saut explicite `print_page_break_before: true` sur un titre de niveau 1 intermédiaire. PDF utilise un saut ReportLab ; DOCX porte le saut sur le paragraphe de titre natif et ODT utilise un style dérivé de H1 avec break-before page. Les ancres et le texte sont conservés. Le guide Atlas révisé commence ainsi sa section de reprise sur une nouvelle page. Ne pas imposer un saut à chaque titre : examiner les contenus avant et après, les pages trop creuses, les tableaux et les avertissements. Le saut est un choix éditorial facultatif, non une optimisation automatique ni une promesse de pagination identique. Un moteur peut déplacer du contenu selon les polices et dimensions disponibles. Les sources sans champ conservent leur chemin de rendu historique.
