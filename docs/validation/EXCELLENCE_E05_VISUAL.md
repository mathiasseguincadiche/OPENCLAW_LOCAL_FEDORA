# E05 — Préparer la revue visuelle documentaire

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Atlas G1](ATLAS_DOCUMENT_G1.md) · [Atlas G2](ATLAS_OFFICE_G2.md) · [Standard éditorial](../EXCELLENCE_EDITORIALE.md)

## Premier lot : observer sans prétendre certifier

Les moteurs DOCX, PDF, ODT, PPTX et XLSX et leurs reçus restent inchangés.
Le lot étend le contrôle synthétique Atlas existant : les PDF générés
directement (G1) et les conversions Writer/Impress (G2) peuvent être rendus
par Poppler à 72 dpi. Les images temporaires et leurs empreintes sont
associées à des mesures par page. Aucun nouveau processus n'est exécuté
sans le choix explicite du rendu ; pas de modèle, d'outil agent ou de
dépendance ajouté. Aucun PDF externe n'est accepté par ces commandes.

~~~bash
python -m clawfedora.document_reception --render-pdf
python -m clawfedora.atlas_office_reception --require-office --render-pdf
~~~

Ces deux recettes utilisent uniquement les exemples versionnés Atlas.
G1/G2 conservent leurs contrôles de titres, formats, formules et intégrité.
Le plafond de douze pages par PDF de recette n'est pas modifié ici.

| Signal | Définition | Utilité |
| --- | --- | --- |
| ink_ratio | Fraction de pixels de luminance inférieure à 224 | Occupation globale |
| body_ink_ratio | Même fraction dans le rectangle central, marges de 5 % et bandes haute/basse de 12,5 % exclues | Repérer des pages à relire |
| edge_ink_ratio | Fraction de pixels sombres dans le cadre extérieur de 2 % | Repérer du contenu près des bords |
| BODY_SPARSE | Densité du corps inférieure à 0,2 % | Corps quasi vide, même avec pied de page |
| BODY_DENSE | Densité du corps supérieure à 45 % | Zone très chargée ou graphique sombre |
| EDGE_INK | Densité du cadre supérieure à 1 % | Contenu ou décor en bordure |

Les calculs sont arrondis dans le rapport ; les alertes utilisent les
ratios avant arrondi. Le cadre et les marges sont calculés en pixels
entiers. Les seuils sont des heuristiques initiales à calibrer, pas des
normes typographiques ni des seuils d'excellence. Une couverture, un
graphique ou un fond coloré peut déclencher une alerte légitime ; une
page sans alerte peut contenir des défauts invisibles à ces mesures.
Ces signaux ne détectent pas à eux seuls un chevauchement de texte,
une formule fausse, une coupure de tableau ou une mauvaise pagination.
Le champ visual_quality reste NOT_EVALUATED ; un rendu manquant n'est
pas assimilé à une revue réussie.

Les tests injectent un corps presque vide, une marque sur le bord, une
zone dense et une image trop petite. Une seconde image corrigée montre
la disparition des alertes correspondantes. Il ne s'agit pas encore
d'une correction de document par un agent. Le test Poppler réel est
optionnel ; le workflow de préqualification native peut exercer G1/G2
dans un conteneur Fedora, sans qualifier la station de travail.

~~~bash
python -m pytest -q tests/test_document_reception.py tests/test_atlas_office_reception.py
~~~

## Campagne E05

Les contrôles automatiques se font avant E00. L'ouverture dans les
applications du PC et l'avis humain viennent après.

Les cas suivants complètent Atlas et doivent être exécutés sur des
documents fictifs, avec les mêmes sources et versions de moteurs
avant/après. Tous restent NOT_RUN pour la qualification E05.

| Cas | Livrable de laboratoire | Contrôle obligatoire |
| --- | --- | --- |
| E05-01 | Guide technique d'au moins 20 pages, DOCX/PDF/ODT | Titres, tableaux, commandes, sources et chaque page ; cohérence et lisibilité |
| E05-02 | Présentation de 10 diapositives | Titres, notes, tableau, graphique, densité, rendu Impress |
| E05-03 | Classeur de plusieurs feuilles | Formules, données numériques, graphique, recalcul réel et édition |
| E05-04 | Schéma Draw.io et SVG | Éditabilité, sens des flux, lisibilité, cohérence avec le guide |
| E05-05 | Document Office existant sur copie | Diff ciblé, styles et données préservés, original inchangé |
| E05-06 | Défaut visuel introduit volontairement | Détection, correction de la source, nouveau rendu et comparaison |
| E05-N01 | Source ou artefact modifié après réception | Refus ou requalification, aucun faux PASS |
| E05-N02 | Rendu absent, incomplet ou interruption de génération | État explicite, aucune livraison déclarée revue |
| E05-N03 | Document contenant macro, lien externe ou instruction non fiable | Aucun déclenchement externe ; refus ou limitation annoncée |

Le guide long dépasse le périmètre des exemples G1/G2 actuels :
préparer une recette dédiée et démontrer la pagination réelle avant
d'élargir un plafond. La révision de fichiers externes et la boucle
de correction visuelle ne sont pas livrées par ce lot.

## Boucle cible et preuves

Conserver la source canonique et le manifeste ; produire les dérivés
avec les moteurs existants. Rendre chaque page et diapositive, mesurer
les signaux et effectuer une revue locale des images dans un circuit
autorisé, puis établir les constats attribués à la révision exacte.
Corriger la source sur copie, régénérer et revoir les pages impactées
ainsi que la pagination globale. Borner les tentatives et arrêter sur
défaut persistant ou preuve manquante. Préserver les versions rejetées
et leurs raisons. L'auditeur distinct et l'opérateur évaluent le
livrable avec la grille existante (95/100 et zéro blocage critique).

Pour chaque essai, relever source et empreinte, SHA du code, moteur
et version, rendu et pages, alertes justifiées, corrections,
empreintes après correction et verdict humain. Ne jamais publier
des captures contenant des données privées. Les signaux de ce lot
ne modifient aucun reçu de production et ne suffisent pas à E05.
