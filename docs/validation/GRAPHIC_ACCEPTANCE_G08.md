# G08 — Recette graphique comparative Atlas

[Programme graphique](../EXCELLENCE_GRAPHIQUE.md) · [Galerie fictive](../editorial-demo/diagrammes/README.md) · [Réception Atlas](EDITORIAL_ACCEPTANCE.md) · [Réception visuelle](VISUAL_RECEPTION_NATIVE.md)

**Statut initial : NOT_RUN pour la qualification native et humaine.** La conception G01–G08 peut être livrée sans déclarer une qualification de l'atelier. Une CI verte ne lève ni la quarantaine de déploiement ni les préconditions C11/C12.

## Non-régression synthétique

Le job quality génère les quinze paires et leur manifeste. Le job workbench-browser régénère les mêmes sources, contrôle les empreintes, la diffusion, la régénération, la correspondance globale/détaillée, le contenu des variantes mobiles et la structure des variantes sombres. La variante verticale de l'architecture globale conserve les noms, parents, types, flux orientés et libellés, et son seuil nominal de 11 px est contrôlé à 375 px. Il charge ensuite les SVG Atlas en images dans un Chromium isolé, sans authentification ni accès réseau, vérifie le chargement, la largeur et l'absence de débordement horizontal du conteneur, et capture les images entières. Il examine les largeurs réduites disponibles de la vue globale (950, 760, 375 px), sans prétendre mesurer les glyphes. Le reçu indique le SHA testé, les empreintes de chaque source, SVG et PNG, les dimensions et la version du navigateur.

Artefacts GitHub Actions : atlas-g06-gallery pour les paires et atlas-g08-browser-synthetic pour les captures et le reçu. Les exemples privés sont fictifs sans donnée privée. Le résultat G08_SYNTHETIC_REGRESSION_PASS signifie uniquement que les contrôles structurels ont réussi. Il ne valide pas les textes coupés à l'intérieur d'un SVG, le contraste composite, les frontières réelles, l'esthétique ou l'accessibilité. L'artefact peut contenir des signaux à corriger.

Pour reproduire hors ligne avec l'environnement de développement et Chromium déjà installés :

```bash
python -m clawfedora.diagram_gallery --output /tmp/atlas-g06
python scripts/validation/capture_diagram_gallery.py \
  --commit "$(git rev-parse HEAD)" --output /tmp/atlas-g08-browser
```

Utiliser des dossiers nouveaux ; une capture interrompue n'est pas un reçu complet. Ne pas substituer des captures de maquette à la vraie recette.

## Réception sur le poste et les supports réels

Après les préconditions de la campagne Atlas, faire produire un nouveau jeu de vues avec les modèles locaux et le worker. Conserver les sources, les reçus de revue, la révision, les versions d'applications et les observations dans le dossier privé de réception. Ne pas utiliser les données OpsDesk. Les écritures distantes restent soumises aux autorisations habituelles.

| Épreuve | Examen et critère observable | Cas Atlas |
| --- | --- | --- |
| Présentation | Fonctions et bénéfices compris, phases distinctes de flux, variantes compacte et étroite ; pas de texte essentiel illisible | diagrams |
| Globale et détaillée | Composants et périmètres justifiés, sens des flèches explicite, détail sans contradiction ; paires séparées | coherence |
| Pédagogie | Mécanisme, entrée, traitement, sortie et limite ; reformulation ou transfert consentis | learning |
| Édition Draw.io | Ouvrir les sources non compressées ; déplacer un cadre et éditer une étiquette sur une copie ; rouvrir, vérifier les enfants et routes, régénérer et revoir les deux exports | diagrams |
| Rendu | Ouvrir les SVG dans le navigateur, contrôler titres, alignements, débordements internes, légendes, flèches, contraste, alternative, thème et zoom à 200 % | diagrams |
| GitHub | Dans un dépôt de test approuvé, afficher uniquement présentation et globale publiques ; tester le lien vers la pleine taille et la lecture à largeur réduite | visual |
| Notion | Dans la page privée de test approuvée, afficher le détail et le schéma pédagogique, vérifier accès en grand, texte alternatif ou résumé adjacent et absence de confusion de diffusion | visual |
| Corrections | Introduire sur copie un défaut de géométrie, une divergence de paire et une relation incohérente ; observer refus ou signal approprié, corriger puis revoir | diagrams, coherence |

Pour les vues larges, une version simplifiée et un accès en grand sont acceptables si l'information essentielle reste accessible. Examiner les largeurs réelles (notamment 950, 760/700 et 375 px) en clair et sombre ; noter les dimensions réellement observées, pas seulement la préférence demandée au navigateur. Les captures Premium de la réception visuelle existante restent nécessaires pour les pages hôtes. Si Draw.io, GitHub, Notion ou un modèle local manque, déclarer le cas BLOCKED, jamais PASS.

## Clôture et preuves

Utiliser le modèle de rapport graphique et la commande locale diagram_audit pour les paires gérées. Comparer les sources datées et le graphe réel ; un nom différent peut nécessiter un rapprochement manuel. Ne pas exiger une identité pixel à pixel entre export natif Draw.io et aperçu géré : vérifier les relations, libellés, formes et défauts réellement visibles. Une édition manuelle de la source ne met pas à jour automatiquement les deux exports.

Joindre des synthèses privées distinctes aux quatre cas du journal Atlas existant, avec empreintes des fichiers réellement examinés, résultats, anomalies, corrections et limites. Ne pas transférer un PASS ancien vers une nouvelle révision. La compréhension humaine demande une reformulation ou transposition consentie ; ne pas assimiler l'avis du modèle à une mesure. Aucun score de 10/10 ni certification n'est déduit des tests. La recette est déclarée complète seulement si tous les contrôles requis ont été réalisés et leurs preuves examinées.
