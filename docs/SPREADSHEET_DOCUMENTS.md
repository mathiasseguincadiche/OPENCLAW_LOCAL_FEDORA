# Classeur XLSX local : lot E

Le moteur produit un classeur modifiable à partir d'une source JSON relue.
Il reprend l'identité et la classification du contrat documentaire V1.
L'exemple Atlas est fictif. Aucune publication, connexion réseau ou lecture
d'un classeur Office externe n'est réalisée.

## Préparer la source

La source contient `schema_version`, `document` et `sheets`. Chaque bloc du
document doit être un tableau affecté à une seule feuille. Une source peut définir
jusqu'à huit feuilles, avec une à six colonnes et cent lignes par tableau.

| Champ d'une feuille | Valeur |
| --- | --- |
| `name` | Nom unique, de 1 à 31 caractères, sans ponctuation Excel réservée |
| `table` | Identifiant du bloc tableau |
| `numeric` | Indices des colonnes numériques (la première vaut 1) |
| `summary` | Liste de couples `column` et `operation` sur colonnes numériques |
| `chart` | `null` ou indices `categories` (texte) et `values` (nombre) |

Les nombres s'écrivent dans les données source avec un point décimal,
jusqu'à neuf chiffres avant le point et quatre après. Les colonnes non déclarées
numériques restent littérales, même si leur texte ressemble à une formule ou
à une URL. Les seuls agrégats sont `sum`, `average`, `min` et `max`. Aucun
texte de formule libre, lien externe ou macro n'est accepté comme commande.

## Export opérateur

~~~bash
python -m clawfedora.document_bundle --workbook docs/editorial-demo/atlas-workbook.json \
  --output-dir /chemin/prive/exports --name atlas
~~~

Ajouter `--apply` pour enregistrer le JSON canonique, le classeur et le manifeste.
Le dossier doit déjà exister. Aucun fichier existant n'est écrasé.
Les tableaux sont filtrables, les en-têtes restent visibles et les graphiques
sont éditables. XlsxWriter utilise la version déjà verrouillée pour le PPTX.

## Vérification et limites

Après l'écriture du XLSX, le générateur relit les cellules numériques et les
formules du fichier, recalcule les agrégats avec Decimal puis compare les
résultats au cache XLSX. Toute divergence empêche la sortie du bundle. Le
manifeste enregistre les empreintes des fichiers et le nombre d'agrégats vérifiés.

Ce contrôle n'est ni un recalcul par un tableur Office, ni une recette
graphique. Vérifier l'ouverture, le recalcul après modification et la lisibilité
du classeur avec la campagne Atlas en G/C12.

La [recette Atlas G2](validation/ATLAS_OFFICE_G2.md) vérifie séparément le recalcul réel dans Calc.
