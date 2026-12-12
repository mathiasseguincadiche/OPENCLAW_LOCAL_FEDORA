# Audit documentaire — vérifier les affirmations d'un guide de sauvegarde

Étalon fictif de rapport d'audit. Les extraits sont inventés pour illustrer le raisonnement, non tirés d'un projet réel.

## Périmètre et méthode

La revue porte sur trois affirmations fictives du guide, pas sur l'environnement d'exécution. La source et la preuve sont distinguées ; aucune conclusion de conformité réelle n'est attribuée.

## Synthèse

Le guide fictif décrit une sauvegarde mais confond la présence de l'archive et la capacité de restaurer. La réception opérationnelle doit rester ouverte tant que la restauration et son résultat ne sont pas démontrés.

## Constats

| Priorité | Extrait fictif | Constat | Vérification attendue |
| --- | --- | --- | --- |
| Nécessaire | « Archive présente, reprise garantie » | La preuve ne couvre pas la restauration | Essai sur cible autorisée et contrôle métier |
| Forte valeur | « Vérifier régulièrement » | Critère et fréquence indéfinis | Décision documentée et preuve datée |
| Facultative | Deux introductions équivalentes | Redondance possible | Relire après fusion, conserver les précautions |

## Proposition de correction

Remplacer la garantie de reprise par une description de ce qui a réellement été observé. Ajouter la procédure de recette, les préconditions, le résultat attendu et le traitement d'un écart. Ne pas convertir l'absence de preuve en échec technique constaté.

## Conclusion et limites

Verdict du scénario : prêt seulement après corrections nécessaires et nouvelle revue. Aucune note automatique, aucune preuve d'exécution et aucun jugement sur les personnes. Le rapport réel devra identifier chaque extrait par sa source et révision.

## Relecture du modèle

Avant : « La sauvegarde est mauvaise. »

Après : « Le guide ne démontre pas la restauration : il ne présente que la présence de l'archive. La capacité de reprise est non évaluée. »

La correction sépare un défaut documentaire démontrable d'un état opérationnel inconnu.
