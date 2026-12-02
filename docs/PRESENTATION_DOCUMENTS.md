# Présentations PowerPoint Premium — D1 et D2a

Le moteur D1 produit des fichiers PPTX natifs et éditables, localement.
Il réutilise le contrat documentaire V1, son identité graphique et sa
classification. Le moteur ne publie rien et ne transforme pas les notes
en preuves. Les notes orateur font partie du document et de son périmètre
de confidentialité.

## Contrat et compositions

La source JSON contient schema_version, document (contrat V1) et slides.
Chaque diapositive possède id, layout, title, blocks (identifiants de
blocs source) et notes. De deux à vingt diapositives ; la première est
une couverture, puis des compositions content ou comparison. Tous les
blocs source doivent être affectés exactement une fois. D1 accepte les
titres, paragraphes et listes. D2a ajoute les compositions table, chart et image,
avec un seul bloc source par composition. Les autres types restent refusés.
Les budgets de densité ne remplacent pas une mesure de débordement réelle.

Les textes, formes et notes restent éditables ; format 16:9, palette,
en-tête graphique et pied de page avec classification et numéro.

## Export opérateur

~~~bash
python -m clawfedora.document_bundle --deck docs/editorial-demo/atlas-deck.json \
  --output-dir /chemin/prive/exports --name atlas
~~~

Ajouter --apply pour enregistrer le JSON canonique, le PPTX et le manifeste.
Aucun écrasement. L'exemple Atlas est entièrement fictif.

## Dépendances

python-pptx 1.0.2 et XlsxWriter 3.3.5 sont épinglés dans les contraintes et
verrous SHA-256 des wheels universels publiés sur PyPI :
[python-pptx](https://pypi.org/project/python-pptx/1.0.2/) et
[XlsxWriter](https://pypi.org/project/XlsxWriter/3.3.5/).
Les hashes vérifient les octets, pas l'absence de vulnérabilité ; la
qualification de l'installation verrouillée passe par la CI.

D2a ajoute les tableaux natifs (4 colonnes, 6 lignes de données maximum),
les graphiques en colonnes éditables (2 à 8 catégories, nombres décimaux
non négatifs, classeur incorporé sans formule saisie par le modèle) et
les images locales avec légende et texte alternatif. Fournir --media-dir
pour les images ; les originaux sont conservés dans le ZIP du bundle.
D2b traitera la conversion PDF et les contrôles de rendu.
G et C12 qualifieront le rendu natif, les débordements, la pagination
et l'ouverture dans la suite bureautique. Aucune note graphique automatique.
