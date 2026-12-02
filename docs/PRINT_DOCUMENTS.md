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

- Titre et sous-titre éditables, hiérarchie, palette propre au projet.
- En-tête, pied de page avec classification, numéros de page.
- Listes par groupe, tableaux à en-têtes répétés, code littéral et
  références déclarées.
- DOCX natif, ODT natif et PDF ReportLab, avec source conservée.

Le manifeste ne certifie ni la vérité des références ni la qualité visuelle.
Les références de l'exemple sont fictives. Les documents privés sont
destinés au stockage local ; aucun transfert automatique. Les moteurs
PDF et Office sont distincts et ne garantissent pas la même pagination.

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
