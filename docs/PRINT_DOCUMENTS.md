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
  d'emoji, que les polices d'impression ne garantissent pas.
- États colorés : une cellule qui contient exactement un état Avancement
  (Prévu, En cours, Réalisé, Abandonné) ou Contrôle (Non vérifié, Vérifié,
  Échec constaté) prend sa couleur, en gras. Le mot reste toujours écrit.
- Listes par groupe, tableaux à en-têtes répétés, code littéral.
- Les références restent dans la source ; l'imprimé les liste une seule
  fois, en fin de document, sans mention « Réf. déclarées » sous chaque bloc.
- Signature en fin de texte : « Rédigé par … · rôle · 9 décembre 2026 ».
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

## Pagination éditoriale des sections

La revue Atlas post-502 a observé un avertissement de restauration séparé du début de sa section par une rupture de page naturelle. Le contrat V1 permet maintenant un saut explicite `print_page_break_before: true` sur un titre de niveau 1 intermédiaire. PDF utilise un saut ReportLab ; DOCX porte le saut sur le paragraphe de titre natif et ODT utilise un style dérivé de H1 avec break-before page. Les ancres et le texte sont conservés. Le guide Atlas révisé commence ainsi sa section de reprise sur une nouvelle page. Ne pas imposer un saut à chaque titre : examiner les contenus avant et après, les pages trop creuses, les tableaux et les avertissements. Le saut est un choix éditorial facultatif, non une optimisation automatique ni une promesse de pagination identique. Un moteur peut déplacer du contenu selon les polices et dimensions disponibles. Les sources sans champ conservent leur chemin de rendu historique.
