# Revue des livrables Atlas — PR 500

## Périmètre vérifié

CI 49020329895, artefact 16635324572, commit de fusion de test cfcff06edc0fab897ae1f874f9ac7c44c07b600c (parents e09045cb873a02536c87649c4d5c94f5eb4cb998 et 20837916ca5882b6f2d2018fd9cb8cecdaa7c00d). Archive SHA-256 c0be731ff6468ea207c347fb338d45d75a70807ac809863fc98976a013cef4ce. Les 144 empreintes du manifeste ont été recomparées aux octets de l'archive, sans divergence. Les 145 entrées incluent le rapport. L'artefact expire le 19 décembre 2026.

Examen des captures Chromium GitHub et Notion, neuf schémas clairs, dimensions des neuf captures mobiles, rendu local du PDF historique (1 page) et révisé (2 pages), conversion du DOCX et de l'ODT révisés (2 pages chacun) et du PPTX révisé (5 pages) via LibreOffice dans un environnement de revue distinct de Fedora cible. Lecture du XLSX révisé et aperçu par un moteur de tableur de revue, non Calc/Excel. Les deux formules sérialisées B9/B10 sont SUM(B5:B7) et AVERAGE(B5:B7), valeurs 36,75 et 12,25 pour des durées explicitement fictives. Aucun recalcul Calc/Excel attesté.

## Constats

| Priorité | Observation | Suite |
| --- | --- | --- |
| P1 | Des pastilles de flux se touchent ou se superposent dans les vues CI/CD, conteneurs, contrôle d'accès et sauvegarde ; la géométrie n'est pas une preuve de lisibilité. | Utiliser le placement inline avec repli numéroté contrôlé pour D06 ; rendre les conflits résiduels explicites et revoir les captures. |
| P1 | Les libellés de synthèse SUM/AVERAGE du classeur sont tronqués à la limite de la première colonne dans l'aperçu. | Dimensionner la première colonne selon les agrégats, retour à la ligne et hauteur dédiée ; conserver les formules et vérifier le rendu. |
| P2 | Le guide révisé est plus explicatif, mais la deuxième page est peu occupée ; pagination différente selon format, avertissement au début de la deuxième page PDF/ODT et en fin de première page DOCX. | Revoir la composition des blocs et la pagination, sans supprimer les conditions d'arrêt pour gagner de la place. |
| P2 | Les cinq diapositives sont lisibles dans le rendu observé, mais essentiellement textuelles ; les deux colonnes de comparaison ne sont pas explicitement titrées. | Améliorer la narration visuelle et tester des figures utiles, sans décor gratuit. |
| P2 | Le wiki local comporte six pages courtes, mais la maquette ne montre ni les modules de curriculum ni toutes les interactions Notion. | Réception native dans un espace de test approuvé ; compléter les aperçus si nécessaire. |
| P2 | Le PDF de la CI a été généré mais pas rasterisé : pdftoppm absent ; les aperçus de revue ont été produits séparément. | Distinguer systématiquement fichier généré, aperçu et réception. |
| P1 | Les schémas restent génériques, sans logos technologiques authentifiés ; seules les formes compilées disposent de l'adaptateur candidat. | Recette D08 et revue des droits ; ne pas prétendre que le catalogue entier est activable. |

La révision est plus développée que la source de référence, notamment par ses mécanismes, ses limites, ses critères d'arrêt et l'exercice de transfert. La comparaison porte sur des sources rédigées pour la simulation, et non sur des réponses autonomes des modèles. Les deux utilisent les moteurs actuels ; la référence Notion n'est pas comparable à une source V1 historique. Les résultats restent insuffisants pour attribuer une note ou conclure à l'excellence.

## Correctifs proposés dans cette PR

Le rendu du classeur ajuste les colonnes et la hauteur des libellés d'agrégat sans changer les cellules de formule. La galerie D06 choisit le placement de libellés inline existant avec repli numéroté et signaux de conflits ; les tests exigent la présence des diagnostics, pas leur absence. L'amélioration réelle des captures est à vérifier après exécution CI. Les graphes changent d'empreinte, les approbations antérieures ne sont pas réutilisables. Aucun changement de droits, modèles, agents ou protections.

## Limites de clôture

Cette revue n'est pas un audit exhaustif de l'atelier. D08 (Fedora, catalogue, rendu natif) et R14 (productions réelles et lecteurs) restent NOT_RUN. Ne pas installer sur la machine principale uniquement sur la base de cette archive. Les contrôles C11/C12 et Atlas demeurent applicables.
