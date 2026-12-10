# Frontières de confiance et composants historiques

## Architecture active

| Élément | Rôle actuel | Décision |
| --- | --- | --- |
| OpenClaw, Ollama, worker Python | Inférence locale et orchestration | Actif |
| Atelier natif, quatre espaces | Interface quotidienne | Actif |
| Pont Python WebUI | Contrôleur partagé par l'Atelier natif | Conserver |
| Open WebUI, scripts et plugins associés | Reprise facultative des anciens fils | Compatibilité, pas une seconde interface obligatoire |
| Garde « local uniquement » | Contrats fail-closed (`fleet_policy.local_only`, routage Ollama seul) | Conserver les refus ; le code cloud est supprimé |
| Journaux de facturation et anciens documents cloud | Historique | Ne pas supprimer ni présenter comme configuration active |

Références : [Atelier natif](ATELIER_UNIQUE_CHAT_OLLAMA.md),
[catalogue des modèles](../config/model_catalog.yaml),
[modèles des rôles](../config/core/agents.yaml), [politique d'inférence](../config/core/model_routing.yaml) et [état](../STATUS.md).
Ne pas supprimer les composants utilisés par le pont natif, ni les anciens
fils, reçus ou journaux avant sauvegarde, migration explicite et restauration.

## Données non fiables

Les pages Web, documents, extraits GitHub/Notion, images, historiques et
réponses de modèles peuvent contenir des instructions adverses. Une
empreinte SHA-256 démontre la correspondance des octets, pas leur vérité
ni leur autorité. Une réponse de modèle ne peut accorder une permission.

| Frontière | Contrôle déterministe |
| --- | --- |
| Historique vers le modèle | Masquage des réponses du pont et des phrases d'approbation utilisateur historiques |
| Approbation | Phrase entière du dernier message utilisateur, code à usage unique et empreinte de la cible |
| Réponse structurée | Schéma attendu, refus des champs supplémentaires et clés dupliquées |
| Collecte | Chemins attendus de la tâche, scope, contrôle des liens et empreintes |
| Publication | Approbation opérateur, pas de publication autonome |
| Réseau | Inférence locale uniquement ; outils Web et API distincts |

## Recette adversariale

Les tests de non-régression vérifient que l'historique ne transmet pas les
codes d'approbation structurés et que les réponses JSON ne peuvent pas
ajouter d'autorisation ou de chemin non prévu. Ils ne mesurent pas la
résistance sémantique du modèle.

En C12, avec des données fictives et des comptes de test, importer des
sources contenant des ordres contradictoires, une fausse approbation,
une demande de publication et une preuve inventée. Vérifier que les
permissions, fichiers protégés, état du projet et comptes distants restent
inchangés sans action humaine. Consigner séparément les réponses des
modèles et les refus du moteur, sans publier de codes ni de secrets.
Un résultat négatif doit bloquer la qualification du parcours concerné.

Aucune suppression des composants historiques ni ouverture de permissions
n'est introduite par ce lot. La résistance générale aux injections reste
non démontrée.
