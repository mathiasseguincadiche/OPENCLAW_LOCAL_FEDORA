# Atlas I — Campagne documentaire de non-régression

Scénario synthétique, sans réseau ni modèle : un rédacteur produit avec
les véritables générateurs et le collecteur, puis le contrôle H2e/H2f
relit les reçus de cinq tâches couvrant sept supports :
GitHub Markdown, studio Notion privé, DOCX, PDF, ODT, PPTX et XLSX.

## Exécution

~~~bash
python -m pytest -q tests/test_atlas_documentary_campaign.py
~~~

La campagne vérifie :

- Sources JSON conservées, dérivés reproduits et empreintes des reçus.
- Wiki à cinq espaces, installation et parcours conservés, séparation
  d'une valeur privée synthétique et refus d'une source privée en Markdown public.
- Modification d'un export après collecte détectée, restauration exacte.
- Nouvelle version imprimée correctement collectée mais divergente du
  guide GitHub, puis retour à la cohérence sans modification distante.
- Refus d'un dérivé sans référence de source du même appel outil.

Le job quality de CI produit un reçu JSON lié à GITHUB_SHA, vérifie
sa propre empreinte et publie atlas-documentary-i-synthetic pour sept jours.
Il ne contient ni texte privé, ni chemin de livrable ni fichier utilisateur.
Le reçu n'est émis qu'après les assertions de la campagne.
Il ne s'agit pas d'une signature cryptographique de provenance.

## Frontières

Le scénario exerce les moteurs, le collecteur et le rapport de cohérence ;
il ne lance pas un worker avec les modèles réels. Les tests H2f séparés
exercent le verrou d'audit et la transition. Les tests unitaires des formats,
des médias et des refus restent obligatoires ; G2 reste le contrôle
LibreOffice synthétique opt-in. Une divergence de contenu détectée est
exacte, pas un jugement sémantique.

Le rendu Notion distant, GitHub natif, le recalcul réel, la qualité
graphique et pédagogique, le poste Fedora et l'approbation humaine
restent à qualifier au lot J (C11/C12). Ne pas utiliser OpsDesk réel.
