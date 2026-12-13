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

### Revue après la PR 503

Artefact 16640210232, CI 49028010989, SHA-256 de l'archive 311a63ba7b48b4b630da2c30b79f27fbd2b073172fcc0b648880d15accfe6443 : les 144 empreintes du rapport correspondent aux fichiers extraits (145 entrées). Le PDF généré a été rasterisé localement et les fichiers DOCX/ODT convertis séparément avec LibreOffice dans l'environnement de revue. Les trois documents comportent deux pages ; le titre de reprise, l'explication et l'avertissement sont ensemble sur la seconde page. Le bas de page reste peu rempli, volontairement plutôt que de fractionner la section ; les compositions des trois moteurs ne sont pas pixel-identiques. Aucun rendu Office sur la cible Fedora revendiqué.

La matrice D06 conserve deux repères sans position sûre (réseau clair et sombre, e0 Demande) et cinq contacts avec une frontière (conteneurs et Kubernetes). Dans le réseau, le passage entre le groupe Accès et le pare-feu est trop étroit pour le repère. La correction réserve un corridor borné entre sous-arbres frères directement reliés par une arête, seulement s'il tient dans la rangée ; la vue verticale et les modes historiques sans libellé inline gardent leurs réservations. Le second correctif recherche des positions critiques supplémentaires sur les routes existantes lorsqu'un repère est non résolu ou touche une frontière. Il ne déplace ni le texte de la légende ni le sens des flux et conserve les diagnostics en cas d'échec. Certaines routes longent une frontière et n'offrent pas de solution sur leur trajet ; aucun résultat zéro conflit n'est annoncé avant le prochain rendu. Les tests ciblent les deux vues réseau et un corridor étroit synthétique.

### Revue après la PR 504

Artefact 16639374921 (CI 49029719179), archive SHA-256 7b694f135ce6a7e4d65c8fad6fa1cf38ee6b373973a5be61fd12cdf139292be6 : 145 fichiers, 144 empreintes comparées sans divergence. Sur les 27 variantes, les repères sans position sûre passent de deux à zéro. Les contacts de repères avec les frontières passent de cinq à trois (Kubernetes clair, sombre et mobile, e1 Routage). Deux nouveaux contacts de libellés inline apparaissent (réseau clair et sombre, e1 Si autorisé) : le total des contacts reste donc cinq. Les autres signaux géométriques de base restent nuls. Le nombre de replis numérotés passe de 19 à 17 ; un repli numéroté bien placé n'est pas un défaut.

Pour traiter les contacts résiduels, une seconde tentative bornée est proposée uniquement pour les vues nested/smart/inline qui présentent un contact. Elle pénalise les trajets parallèles trop proches d'une frontière, ajoute des couloirs candidats et vérifie le budget de la toile. Les traversées perpendiculaires restent autorisées, les cadres ne deviennent pas des obstacles infranchissables. La seconde tentative est retenue seulement si le total des contacts baisse et qu'aucun nouveau défaut géométrique surveillé n'apparaît. Sinon, le résultat initial et ses diagnostics sont conservés. Une reproduction isolée de la recherche sur les géométries de l'archive a permis de cibler les nouveaux couloirs réseau et Kubernetes mobile ; ce n'est pas l'exécution intégrée du moteur modifié. Les résultats exacts sont à vérifier en CI. Ne pas prolonger la finition indéfiniment : un contact résiduel doit être documenté et apprécié visuellement, sans supprimer une relation ni affaiblir les contrôles.

### Clôture de la finition graphique après la PR 505

Artefact 16640884392, CI 49033059593 : 145 fichiers, 144 empreintes comparées sans divergence. Les 27 variantes ont zéro repère sans position sûre, zéro collision de libellé inline, zéro croisement, zéro segment partagé, zéro traversée de composant et zéro défaut de confinement ou chevauchement de frontières signalé. Les deux contacts inline réseau ont disparu ; trois contacts de repères avec des frontières subsistent sur Kubernetes (clair, sombre, mobile, e1 Routage). Le nombre de replis numérotés est passé de 17 à 19. Le total de contacts passe de cinq à trois. Clôture de l'optimisation synthétique des contacts : documenter les trois contacts et les réexaminer lors de D08, sans modifier encore le routage pour une métrique isolée. Aucun verdict natif ni note de qualité globale.


### Correction ciblée de lisibilité mobile après #506

L'artefact 16643465374 de la CI main 49035848642 (révision 353713182290cf16970e966107ed3b9453aa531f) montre un écart distinct des contacts de frontières : les quatre graphes plats mobiles conservent une toile de 720 px. Les minima nominaux à 375 px sont de 6,7 px pour CI/CD, observabilité et sauvegarde, et 5,7 px pour contrôle d'accès. Les cinq graphes nested atteignent 11 px. Le correctif compose les colonnes raffinées explicitement mobiles et smart sans groupe dans une toile étroite, avec les mêmes composants, types, liens, textes et alternatives. Les neuf variantes mobiles doivent atteindre 11 px nominaux ; les diagnostics géométriques restent obligatoires. Les captures après correction restent à examiner. Aucun logo tiers ni résultat natif ajouté.
