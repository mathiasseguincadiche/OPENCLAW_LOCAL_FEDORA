# Excellence graphique universelle — programme de consolidation

[Studio graphique](GRAPHIC_STUDIO.md) · [Standard éditorial](EXCELLENCE_EDITORIALE.md) · [Pédagogie universelle](PEDAGOGIE_UNIVERSELLE.md)

Le but est de standardiser la qualité, non de reproduire une apparence. Un schéma est d'abord une réponse à une question. Les références OpsDesk V3 ont inspiré des principes de composition ; leurs fichiers et informations de topologie ne sont pas repris ici. Les étalons à publier seront fictifs ou génériques.

| Vue | Question et contenu | Support |
| --- | --- | --- |
| Présentation | Pourquoi le projet existe ; fonctions, bénéfices, phases, outils utiles | README / accueil |
| Globale | Où s'exécutent les composants ; responsabilités, frontières, flux essentiels | GitHub, source publique expurgée |
| Avancée | Comment exploiter ou diagnostiquer ; flux, protocoles, dépendances, limites et données autorisées | Privé, en grand ou vues complémentaires |
| Pédagogique | Comment fonctionne un mécanisme ; entrée, traitement, sortie, cas d'échec | Cours ou wiki |

Chaque vue possède un objectif et des sources. Le parcours de lecture n'est pas un flux applicatif ; une flèche technique précise son sens (initiative, collecte, transfert ou autre convention explicitée). Un regroupement éditorial n'est pas une frontière de confiance. Les détails d'une vue ne doivent pas contredire l'autre. Aucun niveau n'est assigné au lecteur.

Le [programme D01–D08](DRAWIO_CATALOGUE_LOCAL.md) prépare l'utilisation des catalogues et du rendu natifs Draw.io en complément du moteur géré. Il ne remplace pas la réception G08.

## Lots et réception

| Lot | Périmètre | État des lots |
| --- | --- | --- |
| G01 | Chartes, fiches, consignes, séparation des sources privées | Renforcé |
| G02 | Cartes fonctionnelles riches, phases, pictogrammes bornés et composition | Profil cards : 1/2 colonnes, cellules natives, exemple reproductible ; réception native à réaliser |
| G03 | Hiérarchie de frontières imbriquées et coordonnées locales | Profil nested : 4 niveaux, coordonnées récursives, signaux géométriques ; réception native à réaliser |
| G04 | Ports, corridors, labels, croisements et flux parallèles | Routage avoid/smart, libellés inline ou renvoi numéroté, signaux de croisements et conflits ; réception native à réaliser |
| G05 | Lisibilité à largeur réelle, titres, contraste, alternative, thème sombre | En-tête adaptatif SVG, palette sombre, alternative et cible de lecture ; recette native à réaliser |
| G06 | Étalons fictifs reproductibles, sources éditables et exports | 10 fiches, 13 paires générables et galerie CI ; réception native à réaliser |
| G07 | Revue des familles de vues et preuves | Critères enrichis, audit local des paires et comparaison littérale des vues ; recette humaine à réaliser |
| G08 | Recette de paires, non-régression, Draw.io/GitHub/Notion natifs | Reçu synthétique des 13 paires, captures Chromium et protocole natif ; exécution native à réaliser |

Conserver le format Draw.io/SVG, les cinq layouts historiques, le plafond de nœuds/liens et les permissions. Les évolutions de rendu sont optionnelles et testées séparément avant généralisation. Pas de nouveau modèle ni de génération distante. En cas de densité excessive, répartir la vue plutôt que réduire mécaniquement le texte.

## Retour sur les captures G08

La CI de la PR #478 a produit 13 paires et 15 captures Chromium. Les empreintes des fichiers récupérés concordent. Les variantes mobiles de présentation sont utiles, mais l'architecture complète est trop petite à 375 px (minimum nominal 5,7 px) et 25 des 34 libellés sont reportés en légende (variantes incluses). La correction ciblée post-G08 réserve des corridors aux libellés adjacents des chaînes horizontales et réduit les espaces vides des cartes raffinées. La CI de la PR #479 confirme 15 replis sur 34 (contre 25 auparavant), aucun dans les quatre chaînes horizontales. La correction suivante réserve des corridors aux feuilles liées dans les cadres et aux échanges entre zones, sans modifier les relations. La PR #480 confirme 8 replis sur 34 et 17 captures. La prochaine correction déplace les repères à distance des ports et coudes, préfère les cartouches hors des traits de frontières et signale les contacts restants. La PR #481 conserve huit replis, avec positions de repères trouvées et contacts résiduels signalés. Une variante verticale de l'architecture globale (clair et sombre) est ajoutée pour contrôler la lecture nominale à 375 px sans supprimer de relation. La CI de la PR #482 confirme les 15 paires et 19 captures, et le seuil nominal de 11 px à 375 px pour les deux variantes verticales. La correction suivante enrichit les formes techniques par des pictogrammes natifs selon les types déclarés, sans modifier la topologie. La CI de la PR #483 confirme les 15 paires et 19 captures. Les pictogrammes sont présents dans la vue globale ; les frontières restent peu différenciées. Le profil facultatif à bandeaux hiérarchise les profondeurs des cadres sans changer le graphe ni les coordonnées. Les nouveaux rendus et la recette native restent à vérifier.

## Épreuve comparative

Pour la même architecture fictive, produire une présentation, une vue globale publique et une vue détaillée privée (fichiers séparés). Comparer les sources : composants et relations, frontière réelle, statut et vocabulaire. Vérifier la concordance des sources et exports, la géométrie, le sens des liens, les libellés et la confidentialité de chaque page. Contrôler la lisibilité à 950, 760 et 375 px : si le texte essentiel devient illisible, prévoir une vue simplifiée et un accès en grand. Examiner clair/sombre et navigation au clavier selon le support. Les seuils de texte sont des signaux, pas une mesure de compréhension ni une qualification d'accessibilité.

Enregistrer le SHA, le scénario, les exports réellement examinés, les anomalies, corrections et limites. Aucun PASS visuel ne découle du seul XML valide ou de l'absence de signal. La qualification native sur le PC Fedora reste distincte. Suivre la [recette G08](validation/GRAPHIC_ACCEPTANCE_G08.md), intégrée au journal Atlas existant. La fin du chantier de conception ne clôt pas la qualification du poste ou des modèles.
