# Contrat documentaire universel V1

Ce socle local complète le [standard Premium V2](EDITORIAL_PREMIUM_V2.md).
Il ne remplace pas encore le moteur Markdown ni les studios GitHub/Notion.
Le [moteur imprimé C1](PRINT_DOCUMENTS.md) consomme ce contrat pour DOCX/PDF/ODT.
Le contrat seul n'accorde aucune permission de publication.

## Source structurée

Un document JSON UTF-8 de 60 000 octets au maximum comprend exactement :

| Champ | Règle |
| --- | --- |
| schema_version | 1.0.0, ou 1.1.0 (extension compatible ci-dessous) |
| document_id | Identifiant stable |
| title, language | Titre, fr ou en |
| visibility | public ou private |
| identity | Contrat graphique existant, palette et contraste validés |
| sources | Registre de 0 à 40 références locales avec SHA-256 déclaré |
| blocks | 1 à 200 blocs identifiés, dans l'ordre de lecture |
| signature | Facultatif : `author`, `role` et `date` (AAAA-MM-JJ) déclarés |
| toc | Facultatif, 1.1.0 seulement : `auto`, `always` ou `never` |

Chaque bloc possède un identifiant unique, un type, une visibilité et
une liste de références au registre. Les types initiaux sont titre
hiérarchique, paragraphe, liste ordonnée ou non, tableau rectangulaire
et code littéral. C2 ajoute image (asset, caption, alt, placement) et
link (text, target : identifiant de titre interne). Le type callout porte un
ton V26 fixe (`objectif`, `en_bref`, `analogie`, `attention`, `irreversible`,
`preuve`), un texte et de une à cinq puces facultatives (`items`). Voir
[exports](PRINT_DOCUMENTS.md).

La signature est déclarée, jamais tirée de l'horloge : le rendu reste
déterministe. Sans signature, l'auteur des métadonnées est le projet.

Le module `clawfedora.document_spec` normalise les données et calcule une
empreinte SHA-256 du JSON canonique, commune aux sept supports. Le moteur
graphique existant normalise l'identité ; la composition reste propre à
chaque support. Exemple synthétique :
[Atlas](editorial-demo/atlas-document-spec.json), avec une référence et
une empreinte fictives destinées aux tests de structure uniquement.

## Extension V1.1

Un document `1.0.0` est normalisé et rendu comme avant : ses textes restent
littéraux (`**` s'imprime tel quel). Un document `1.1.0` ajoute, sans
nouveau champ obligatoire :

- marques Markdown en ligne dans les paragraphes, éléments de liste,
  cellules et puces d'encadré : `**gras**`, `*italique*`, `` `code` ``,
  `[texte](#id)` vers l'`id` d'un titre du document. Lien externe, image ou
  élément inconnu : refus ; cible absente, ou privée depuis un bloc public :
  refus avec l'identifiant en cause ;
- élément de liste imbriqué `{"text": …, "list": {"ordered", "items",
  "start"?}}`, quatre niveaux au plus, 30 éléments par niveau et 120 par
  bloc, niveaux compris ;
- `start` (0 à 9 999) sur une liste numérotée uniquement ;
- `toc` au niveau du document.

Les limites de champs sont celles de la V1.0. La forme canonique conserve le
texte tel qu'écrit. Consommateurs : PDF, DOCX, ODT et GitHub rendent la V1.1 ;
Notion, PPTX et XLSX refusent explicitement un document qui utilise ses
ajouts (aucune perte silencieuse) et acceptent un document `1.1.0` qui n'en
utilise aucun. Exemple : `tests/fixtures/g03b/atlas-v1.1.json`.

## Frontières et intégration

Un document public ne peut contenir de bloc ou référence classé privé.
Un bloc public ne référence pas une source privée. Un document privé est
refusé pour la destination GitHub. Ces contrôles portent sur les
classifications déclarées, pas sur la détection exhaustive de secrets.
Aucun fichier n'est lu, aucun lien externe n'est suivi, aucune formule
ni commande n'est exécutée, aucun contenu n'est publié. La vérification
des octets des sources, les approbations et la recette sont distinctes.

Les futurs moteurs C à E consommeront ce contrat et déclareront leurs
capacités propres. DOCX, PDF et ODT doivent préserver la structure ;
PowerPoint devra adapter la narration aux diapositives et Excel
utiliser des données typées et des formules contrôlées. GitHub et
Notion gardent leurs propres règles de publication. Les blocs de médias raster sont pris en charge par le moteur imprimé.
Le [contrat de présentation D1](PRESENTATION_DOCUMENTS.md) ajoute les notes orateur.
Les tableaux de données typées ne sont pas encore livrés. Une identité et une empreinte communes ne garantissent
pas un rendu identique ni la justesse technique.

L'inspection retourne `STRUCTURE_VALID`, jamais un PASS graphique ou
une autorisation. La qualification native reste C12.

### Comparaisons PPTX titrées

Une diapositive de layout `comparison` peut déclarer `column_titles` : deux titres distincts, explicites, de 1 à 28 caractères. Le moteur produit deux panneaux éditables et applique un budget réduit de six lignes nominales par colonne. Aucun titre n'est déduit des contenus. Sans ce champ, la composition historique reste inchangée. La réception visuelle native reste requise.

### Composition imprimée explicite

Un titre de niveau 1 peut déclarer `print_page_break_before: true` pour commencer une section sur une nouvelle page PDF, DOCX et ODT. Le champ est facultatif, réservé aux titres, absent du premier et dernier bloc, entouré de blocs de contenu non-titres, et limité à douze occurrences. Il appartient à la source canonique ; GitHub et Notion conservent le même contenu sans saut. Ce n'est pas une garantie de pagination identique entre moteurs.
