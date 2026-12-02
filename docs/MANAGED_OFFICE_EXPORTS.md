# Exports Office gérés — H1

L'outil existant clawfedora_artifact accepte désormais deux sources JSON
structurées, en plus de Markdown. Le contrat de chaque moteur reste
celui de la documentation [PPTX](PRESENTATION_DOCUMENTS.md) et
[XLSX](SPREADSHEET_DOCUMENTS.md).

| Format outil | Source | exports |
| --- | --- | --- |
| presentation | deck V1, .json | ["pptx"] |
| workbook | classeur V1, .json | ["xlsx"] |

La limite outil reste 12 000 octets UTF-8 pour la source et 2 Mo par
fichier généré. Les deux exports sont accessibles aux rôles déjà
autorisés à produire des documents, sans élargir les collect_scopes.

Pour une mission, prévoir deux chemins attendus de même nom, par exemple
deliverables/office/atlas.json et deliverables/office/atlas.pptx.
Retourner les deux références du même appel outil dans files. Le
collecteur exige un reçu du tour courant et du rôle attendu, recompose
le fichier à partir de la source, compare les octets et conserve les
empreintes dans context/document-sources. Un texte simplement renommé
PPTX/XLSX est refusé. Les liens personnels utilisent les reçus existants.

Aucun accès à un média du disque n'est fourni à l'agent par cette voie.
Une présentation qui exige un média local doit passer par le bundle
opérateur et son répertoire média explicite. Aucun LibreOffice lancé,
aucun téléchargement ni publication GitHub/Notion. La mise en page et
le recalcul Office réel restent des contrôles distincts ; le reçu ne
constitue pas une validation métier ou une qualification native.

H2 étendra la chaîne aux documents imprimés structurés et préparera
la cohérence entre les supports, sans supprimer les approbations.
