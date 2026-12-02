# Sources Draw.io et SVG dans les bundles Office (lot F)

Un bloc `image` peut accompagner son aperçu PNG/JPEG des deux
originaux d'un schéma local, via le champ facultatif :

~~~json
"diagram": {"editable": "atlas-drawio", "vector": "atlas-svg"}
~~~

Les trois identifiants sont distincts et figurent dans `sources` du bloc.
Chaque source déclare son chemin, sa visibilité et son empreinte SHA-256.
Le Draw.io et le SVG partagent le même chemin sans l'extension et sont
vérifiés dans le dossier passé par `--media-dir`. Les documents déjà
compatibles sans champ `diagram` restent inchangés.

Le moteur régénère l'aperçu SVG local d'une vue Draw.io gérée à la fois
et exige l'égalité octet pour octet avec le SVG fourni. Les liens, le HTML,
les styles externes et les fichiers liés sont refusés. Aucun SVG externe
n'est interprété ou chargé dans Office. En cas d'échec, aucun export n'est
écrit. Le ZIP privé conserve les trois originaux avec leurs empreintes ;
l'aperçu raster, sa légende et son texte alternatif suivent le parcours
habituel dans DOCX, PDF, ODT et PPTX.

Cela vérifie la concordance de la paire Draw.io/SVG, pas la concordance
visuelle avec l'aperçu PNG/JPEG fourni. L'opérateur la contrôle pendant
la recette visuelle Atlas en G/C12, comme le rendu en suite bureautique.
Les dessins multivues restent gérés par l'outil de schémas ; fournir une
paire mono-vue par illustration de document.
