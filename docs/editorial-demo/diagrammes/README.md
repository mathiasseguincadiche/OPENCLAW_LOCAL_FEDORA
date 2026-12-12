# Galerie de schémas étalons G06

Les références utilisent Atlas, un scénario **entièrement fictif et non déployé**. Elles enseignent la composition et non une architecture recommandée ou qualifiée. Les choix sont explicites : deux VM sous un même hôte et réseau ; proxy, API et base dans la VM application ; automatisation dans la VM administration ; runtime partagé par API et base. Le client est externe. Les quatre liens principaux et leurs orientations sont identiques dans les vues globale et détaillée. L'étalon réseau illustre séparément une variante de segmentation en deux segments reliés par une passerelle filtrante. Le détail retient à titre fictif HTTPS 443, HTTP 8080, PostgreSQL 5432 et SSH 22. Le contrôle d'accès au proxy, la collecte de journaux et la sauvegarde vers un environnement de test sont des mécanismes proposés, jamais observés.

| Étalon | Question | Source |
| --- | --- | --- |
| Présentation fonctionnelle | Quelles fonctions permettent de construire, exploiter et protéger Atlas ? | [Fiche et JSON](../../../templates/graphique/presentation.md) |
| Architecture globale | Où s'exécutent les composants et qui communique avec qui ? | [Fiche et JSON](../../../templates/graphique/architecture-globale.md) |
| Architecture détaillée | Quels protocoles sont retenus dans le scénario de conception ? | [Fiche et JSON](../../../templates/graphique/architecture-detaillee.md) |
| Chaîne de livraison CI/CD | Comment une modification devient-elle une version candidate ? | [Fiche et JSON](../../../templates/graphique/pipeline-cicd.md) |
| Segmentation réseau | Comment filtrer un échange entre deux segments ? | [Fiche et JSON](../../../templates/graphique/segmentation-reseau.md) |
| Contrôle d'accès | Où le scénario prévoit-il un contrôle d'accès et quel flux est autorisé ? | [Fiche et JSON](../../../templates/graphique/securite.md) |
| Observabilité | Comment les signaux d'exploitation deviennent-ils une information utile ? | [Fiche et JSON](../../../templates/graphique/observabilite.md) |
| Sauvegarde et restauration | Comment distinguer une copie conservée d'une restauration vérifiée ? | [Fiche et JSON](../../../templates/graphique/sauvegarde-restauration.md) |
| Trajet pédagogique d'une requête | Que se passe-t-il entre une requête et la réponse ? | [Fiche et JSON](../../../templates/graphique/pedagogie-http.md) |
| Parcours de diagnostic à embranchements | Quelle vérification engager après un contrôle de disponibilité ? | [Fiche et JSON](../../../templates/graphique/diagnostic.md) |

## Générer la galerie

Depuis la racine du dépôt, dans l'environnement Python installé de l'atelier :

```bash
python -m clawfedora.diagram_gallery --output /tmp/atlas-g06
```

Le répertoire doit être nouveau. Les dix sources canoniques sont les objets JSON des fiches ; aucun fichier SVG n'est modifié à la main. Le moteur produit quinze paires : dix exemples, une variante mobile de présentation, deux variantes sombres d'architecture et deux variantes verticales de l'architecture globale (claire et sombre). Le manifeste contient les empreintes des fichiers, la diffusion, la lisibilité et les signaux de géométrie. Les exports sont générés à la demande, pas stockés en double dans le dépôt. Les paires sont également générées par le job quality et disponibles dans son artefact `atlas-g06-gallery` après réussite de l'étape de génération.

La vue détaillée utilise la politique privée dans l'outil, mais uniquement des faits fictifs sans données privées ; elle est publiée ici à titre d'exemple de format. Dans un projet réel, elle reste locale. La génération n'écrit ni dans GitHub ni dans Notion.

## Utilisation pédagogique

Choisir une fiche selon la question, puis adapter la source au sujet et vérifier les relations. Les fichiers sont installés avec la compétence schemas-drawio, à lire à la demande. Pour un parcours de diagnostic complexe, le moteur ne fournit pas encore toute la grammaire des diagrammes de décision : l'étalon à embranchements ne remplace pas un organigramme complet.

Comparer la version claire et sombre, la vue mobile et la vue en grand. Les signaux de croisements, de repli des libellés et de lisibilité insuffisante ne sont pas effacés : ils guident la revue. Un SVG régénéré à l'identique n'est pas une preuve de qualité visuelle ou de vérité technique. La recette native Draw.io, GitHub et Notion reste à réaliser.

## Vérification

Les tests contrôlent la cohérence des vues, les paires éditables, l'absence de marqueurs privés, le déterminisme, les budgets et les défauts géométriques de base. Le manifeste ne contient aucun score humain ni résultat de déploiement. Le job workbench-browser produit en plus l'artefact atlas-g08-browser-synthetic, avec captures PNG des SVG générés, reçu et empreintes. Voir la [recette G08](../../validation/GRAPHIC_ACCEPTANCE_G08.md) pour les limites et la réception sur le poste.
