# Atlas G1 : recette documentaire hors runtime

Ce premier contrôle du lot G travaille dans un dossier temporaire privé
sur les trois exemples synthétiques du dépôt. Il ne lance ni OpenClaw,
ni Ollama, ni navigateur, ni aucun service distant. Il ne demande
aucun jeton et ne publie rien.

## Exécuter le contrôle

Depuis le dépôt, avec les dépendances Python de production verrouillées
déjà installées dans un environnement isolé :

~~~bash
python -m clawfedora.document_reception --commit "$(git rev-parse HEAD)"
~~~

Le JSON distingue les sources, les exports réellement générés et
les contrôles réalisés. La révision passée est **déclarée**, pas certifiée.
Lancer depuis une révision propre si le rapport doit identifier un commit.

- Les SHA-256 des fichiers générés doivent correspondre à leurs manifestes.
- Le guide PDF est relu, sa pagination est bornée et un titre attendu est
  contrôlé en PDF, DOCX et ODT ; le tableau DOCX doit être présent.
- La présentation PPTX est relue : nombre de diapositives, format 16:9,
  titres et notes orateur.
- Le XLSX est relu : feuilles attendues et nombre d'agrégats vérifiés
  dans le fichier, sans prétendre au recalcul dans un tableur Office.

Avec Poppler déjà installé sous `/usr/bin/pdftoppm`, ajouter
`--render-pdf` pour produire et vérifier effectivement les PNG du guide
PDF en local. L'outil rapporte le nombre de pages et les empreintes des
images, qui sont éphémères. Il n'installe rien. Sans Poppler, la rubrique
rendu indique `UNAVAILABLE` même si les contrôles structurels passent.
Un rendu en erreur, incomplet ou uniforme est refusé. Chaque image reçoit aussi
les [signaux consultatifs E05](EXCELLENCE_E05_VISUAL.md) : densité du corps,
encre au bord et alertes de relecture, sans verdict automatique de qualité.

## Ce qui reste à qualifier

La présence de pixels et un contrôle structurel ne mesurent ni équilibre
graphique ni mise en page fidèle. L'ouverture de DOCX/ODT/PPTX dans une
suite bureautique, l'export Impress et le recalcul réel du XLSX restent
à faire. La revue humaine et une éventuelle relecture Qwen locale
restent distinctes et ne sont jamais déclarées réussies par cette commande.
Tenir les preuves hors Git et utiliser Atelier Atlas, pas un projet réel.
