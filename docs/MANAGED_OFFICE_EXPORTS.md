# Exports Office gérés — H1, H2a et H2b

L'outil existant clawfedora_artifact accepte désormais trois types de sources JSON
structurées, en plus de Markdown. Le contrat de chaque moteur reste
celui de la documentation [PPTX](PRESENTATION_DOCUMENTS.md) et
[XLSX](SPREADSHEET_DOCUMENTS.md) et [documents imprimés](PRINT_DOCUMENTS.md).

| Format outil | Source | exports |
| --- | --- | --- |
| presentation | deck V1, .json | ["pptx"] |
| workbook | classeur V1, .json | ["xlsx"] |
| document | document V1, .json | un à trois formats parmi docx, pdf, odt |

La limite outil reste 12 000 octets UTF-8 pour la source et 2 Mo par
fichier généré. Les exports sont accessibles aux rôles déjà
autorisés à produire des documents, sans élargir les collect_scopes.

Pour une mission, prévoir deux chemins attendus de même nom, par exemple
deliverables/office/atlas.json et deliverables/office/atlas.pptx.
Retourner les deux références du même appel outil dans files. Le
collecteur exige un reçu du tour courant et du rôle attendu, recompose
le fichier à partir de la source, compare les octets et conserve les
empreintes dans context/document-sources. Un texte simplement renommé
PPTX/XLSX est refusé. Les liens personnels utilisent les reçus existants.

Aucun accès libre au disque n'est fourni. Le paquet H2b est autorisé
par l'opérateur pour une tâche locale précise ; voir [médias gérés](MANAGED_DOCUMENT_MEDIA.md). Aucun LibreOffice lancé,
aucun téléchargement ni publication GitHub/Notion. La mise en page et
le recalcul Office réel restent des contrôles distincts ; le reçu ne
constitue pas une validation métier ou une qualification native.

H2a raccorde le moteur imprimé Premium : identité, titres, tableaux,
listes, liens internes, en-têtes et pieds de page selon le format.
Un même appel peut produire guide.json, guide.docx, guide.pdf et
guide.odt. Les trois dérivés sont générés depuis la même source,
et le collecteur reproduit chacun avant publication locale.
La source Markdown reste prise en charge par son parcours historique.
Sans paquet H2b autorisé ou bundle opérateur, une image
déclarée sans répertoire autorisé fait échouer le rendu.
Les références de source sont déclaratives, pas des preuves vérifiées.

Le rendu GitHub structuré H2c est décrit dans [GitHub documentaire](GITHUB_DOCUMENT_RENDER.md).
Le [wiki Notion V1](NOTION_DOCUMENT_RENDER.md) reste privé et hors publication GitHub.
Le [contrôle multiformat H2e](DOCUMENT_COHERENCE.md) est une revue locale des reçus.
H2f raccorde le contrôle au circuit de validation indépendant et
interdit un PASS divergent, sans supprimer les approbations.


## F06e — Réception des fichiers et portée des capacités

Le reçu est publié seulement après production des fichiers et récupération
des versions des moteurs. Les fichiers d'un appel en échec sont nettoyés
lorsque l'erreur est interceptée ; ce nettoyage ne constitue pas une garantie
contre une interruption brutale du processus. Chaque nom dérivé respecte
la limite de 100 caractères. À la lecture, le format déclaré doit être
autorisé pour le rôle, l'extension doit appartenir à ce format précis
(et non à l'union des formats du rôle), et l'identité, le nom, l'empreinte
et la taille des fichiers documentaires doivent correspondre au reçu.
Les reçus historiques de diagrammes restent distincts et vérifiés par
leur empreinte ; ils ne déclarent pas de taille.

La [CI de la PR #539](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49411235357)
a réussi les contrôles Atlas C02 (7 cas GitHub), C03 (6 cas d'orchestration),
C04 (6 cas de continuité), C05 (8 contrôles navigateur), C06 (5 cas bureau),
C08 (6 contrôles de résilience), C10 (10 groupes) et Atlas I. Le vrai
OpenClaw 2026.12.7 a également validé la pression des prompts des sept
rôles avec Ollama simulé et les propositions navigateur DevOps/auditeur.
Ce sont des preuves logicielles sur données synthétiques, pas une
qualification de la recherche réelle, des connexions GitHub/Notion du
propriétaire, du bureau GNOME, des modèles ou de la qualité visuelle.

Le [contrat des outils](../config/core/tool_policy.yaml) maintient
la lecture et la recherche Web pour les sept rôles, la création gérée
de fichiers pour chacun, les diagrammes pour l'architecte, le wiki
structuré et l'identité graphique pour l'architecte/rédacteur, les
propositions navigateur pour DevOps/auditeur et la boucle de laboratoire
bornée pour DevOps. Aucun droit supplémentaire ne découle de cet audit.
Les validations éditoriales et pédagogiques restent distinctes des
contrôles de provenance et d'intégrité des fichiers. Les recettes
physiques et les revues humaines demeurent nécessaires.
