# Présentations PowerPoint Premium — D1, D2a et D2b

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
Le [lot F](DOCUMENT_DIAGRAM_MEDIA.md) permet d'archiver la paire
Draw.io/SVG vérifiée comme source d'une illustration PNG/JPEG locale.

## Conversion PDF — D2b

L'option --pdf, réservée à --deck, convertit le PPTX réellement généré
avec LibreOffice Impress headless, s'il est déjà installé sous
/usr/bin/libreoffice. Dépendance système facultative ; aucune
installation automatique. Sous Fedora, le paquet libreoffice-impress
doit être qualifié par l'opérateur. Aucun document Office externe
n'est accepté par cette voie.

~~~bash
python -m clawfedora.document_bundle --deck docs/editorial-demo/atlas-deck.json \
  --output-dir /chemin/prive/exports --name atlas --pdf --apply
~~~

Profil et répertoire temporaires privés, arguments fixes sans shell,
environnement limité, délai maximum de 90 secondes pour la conversion.
Les notes ne sont pas demandées dans le PDF. Le convertisseur n'est pas
un sandbox réseau ou système ; il s'agit d'une opération locale
explicite sur le PPTX généré, réservée à l'opérateur. Le mode sans
--apply réalise aussi la conversion temporaire, mais ne publie aucun
fichier de destination. Sans --pdf, le bundle initial reste inchangé.

Le manifeste conserve la version du moteur, les SHA-256 du PPTX et
du PDF, le nombre de pages et le contrôle des titres et du format 16:9.
Échec de conversion ou contrôle structurel négatif : aucun bundle
publié. Le PDF natif peut varier entre versions de LibreOffice.

G et C12 qualifieront le rendu natif, l'absence de notes visibles,
les débordements, la pagination et l'ouverture dans la suite
bureautique. Aucune note graphique automatique. La présence d'un titre
dans le texte extrait ne prouve pas sa visibilité intégrale.

La [recette Atlas G2](validation/ATLAS_OFFICE_G2.md) contrôle séparément le rendu réel dans Impress.
