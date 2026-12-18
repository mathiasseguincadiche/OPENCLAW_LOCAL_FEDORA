# Frontières de confiance et composants historiques

## Architecture active

| Élément | Rôle actuel | Décision |
| --- | --- | --- |
| OpenClaw, Ollama, worker Python | Inférence locale et orchestration | Actif |
| Atelier natif, quatre espaces | Interface quotidienne | Actif |
| Passerelle de chat (`chat_gateway.py`) | Contrôleur d'admission du chat natif, en mémoire et sans port public | Actif |
| Open WebUI, scripts et plugins associés | Retirés du dépôt | La désinstallation arrête encore d'anciennes unités ; `state/webui` reste exclu des sauvegardes |
| Garde « local uniquement » | Contrats fail-closed (`fleet_policy.local_only`, routage Ollama seul) | Conserver les refus ; le code cloud est supprimé |
| Journaux de facturation et anciens documents cloud | Historique | Ne pas supprimer ni présenter comme configuration active |

Références : [Atelier natif](ATELIER_UNIQUE_CHAT_OLLAMA.md),
[catalogue des modèles](../config/model_catalog.yaml),
[modèles des rôles](../config/core/agents.yaml), [politique d'inférence](../config/core/model_routing.yaml) et [état](../STATUS.md).
Ne pas supprimer d'anciens reçus ou journaux avant sauvegarde et essai de
restauration.

## Données non fiables

Les pages Web, documents, extraits GitHub/Notion, images, historiques et
réponses de modèles peuvent contenir des instructions adverses. Une
empreinte SHA-256 démontre la correspondance des octets, pas leur vérité
ni leur autorité. Une réponse de modèle ne peut accorder une permission.

| Frontière | Contrôle déterministe |
| --- | --- |
| Historique vers le modèle | Masquage des réponses du pont et des phrases d'approbation utilisateur historiques |
| Requête HTTP locale | Host et Origin exacts, clé opérateur distinct pour tout POST, refus avant lecture du corps |
| Approbation | Phrase entière du dernier message utilisateur, code à usage unique et empreinte de la cible |
| Réponse structurée | Schéma attendu, refus des champs supplémentaires et clés dupliquées |
| Collecte | Chemins attendus de la tâche, scope, contrôle des liens et empreintes |
| Publication | Approbation opérateur, pas de publication autonome |
| Réseau | Inférence locale uniquement ; outils Web et API distincts |

## Actions HTTP locales (G02/C8)

Une requête avec un `Origin` local et `human_approved: true` ne constitue pas
une authentification. Tout POST exige désormais une clé aléatoire de 256 bits
propre au processus Atelier. Le navigateur gère l'authentification HTTP Basic
sur l'origine de boucle locale ; seul `GET /api/session` déclenche le défi.
Un POST non authentifié est refusé avec 403, sans exécution ni rejeu automatique.
Les contrôles de plans, empreintes et confirmations humaines restent distincts.

La clé est publiée après la prise effective du port dans
`/run/user/<uid>/clawfedora-operator-18890.key` (fichier 0600, répertoire 0700,
propriétaire vérifié, aucun lien, remplacement atomique). Elle est renouvelée
au prochain démarrage ; aucun repli sur /tmp. Elle ne figure ni dans les
variables des agents, ni dans les ressources Web, ni dans les URL, ni dans
les sauvegardes. Seuls l'opérateur et la recette locale explicite la lisent.
Voir [l'activation](fiches/02-premier-essai.md#activer-les-actions-de-latelier).

**Périmètre :** les GET de lecture, dont les projets, discussions et artefacts,
restent accessibles localement pour les consultations et captures visuelles.
Ce contrôle n'est donc pas une protection de confidentialité des lectures.
Un processus malveillant exécuté avec le même UID peut lire les données et le
fichier de clé ; il n'existe pas ici d'isolation entre applications du même
compte. Ne pas exposer l'Atelier via un proxy ou le réseau.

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
