# Atlas — Simulation comparative après D08

La version de référence reprend les trois sources historiques Atlas ; la version révisée est une démonstration originale écrite pour illustrer R01–R13. Les deux utilisent **les mêmes moteurs actuels**. Ce n'est ni une mesure causale de l'amélioration des modèles ni une exécution de R14. Les exemples sont fictifs. Aucun service, installation, test, donnée personnelle ni résultat réel n'est revendiqué.

| Support | Référence | Proposition révisée |
| --- | --- | --- |
| GitHub, PDF, DOCX, ODT | Guide historique | [Guide étoffé](guide.json) : contexte, mécanisme, prérequis, contrôles, limites et transfert |
| XLSX | Classeur historique | [Trois feuilles](workbook.json) : hypothèses numériques explicites, inventaire et preuves attendues |
| PPTX | Trois diapositives historiques | [Cinq diapositives](deck.json) : décision, mécanisme et réception |
| Notion | Ancienne maquette Markdown | [Wiki V1 privé](wiki.json) : six pages et deux modules, sans publication |
| Draw.io | Galerie G06 existante | D06 : 27 variantes génériques, sources éditables, SVG et PNG Chromium |

Le script scripts/validation/capture_editorial_comparison.py emploie export_structured et le moteur D06 du dépôt, pas une reproduction indépendante des rendus. Il produit les fichiers éditables, les sources et empreintes, les maquettes HTML/PNG locales GitHub et Notion et les schémas génériques SVG/PNG. Les pages PDF sont rasterisées si pdftoppm est disponible ; sinon le rapport l'indique. Les aperçus HTML sont des compositions de lecture locale, pas des captures des services. Aucune ouverture native Office ou Draw.io Desktop n'est revendiquée.

Dans le workflow CI, job workbench-browser, consulter l'artefact atlas-editorial-comparison-synthetic de l'exécution correspondant à la révision évaluée (rétention de sept jours). Examiner report.json, les dossiers reference, revised et diagrams. Aucun résultat n'est présumé avant la réussite du job. Les sources sont également consultables directement. Pour une qualification R14, suivre le protocole de comparaison des productions réelles, avec briefs inédits, paramètres maîtrisés, preuves, lecteurs et revue native. Aucune note automatique.

## Première revue des exports effectivement produits

Voir [le relevé de revue post-PR 500](REVIEW-500.md) : observations, défauts concrets, correctifs proposés et limites. Les fichiers de simulation ne remplacent pas les preuves de qualification.

La revue de la PR 501 a confirmé les empreintes des 144 fichiers et le format des libellés XLSX (colonne A élargie, retour à la ligne et hauteur, formules inchangées). Les diagnostics D06 signalent encore 18 pastilles sans position sûre dans dix vues et cinq contacts avec une frontière. La correction suivante réserve des corridors aux libellés de flux entre voisins de la grille, sans modifier la topologie. Elle ajoute aussi des titres explicites éditables au comparatif PPTX et expose les modules réels du curriculum dans la maquette Notion. Les nouvelles captures sont à vérifier ; la pagination et la recette native restent ouvertes.

### Revue après la PR 502

Artefact 16637758825 (CI 49023860132) : 144 empreintes comparées aux octets sans divergence, 145 fichiers. Les signaux géométriques D06 passent de 18 à 2 repères sans position sûre (les deux vues horizontales réseau), cinq contacts de frontière persistent ; aucune collision de libellés inline ou traversée de nœud signalée. L'accueil HTML Notion affiche les deux modules et leurs activités. Le PDF révisé a été rasterisé dans l'environnement de revue (pdftoppm absent dans CI) : deux pages, la première presque pleine, la seconde commence par l'avertissement de restauration séparé de son titre et de son explication, avec beaucoup d'espace libre. Le correctif propose une coupure explicite au début de la section de reprise, sans supprimer de texte. Les nouveaux rendus et la pagination Office restent à vérifier.

La diapositive comparative révisée a également été ouverte par conversion Impress dans l'environnement de revue distinct de Fedora : les deux panneaux titrés et leurs listes sont visibles sans chevauchement sur cette page. Cela ne vaut pas réception native de l'ensemble de la présentation.
