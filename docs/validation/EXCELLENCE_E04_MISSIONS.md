# E04 — Préparer les missions et la file de projets

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Orchestration C03](ORCHESTRATION_ACCEPTANCE.md) · [Continuité C04](CONTINUITY_ACCEPTANCE.md)

## État du socle

Le worker actuel contrôle les transitions, la collecte et l'approbation.
Il limite à une inférence simultanée et deux tentatives par tâche.
Les tâches indépendantes peuvent être regroupées par modèle sans changer
les dépendances. Les agents n'ont pas de délégation native libre.

La [file de projets](../../src/clawfedora/project_queue.py) existe déjà :
quatre projets maximum, états QUEUED/PAUSED/RUNNING, passage explicite,
rotation et récupération après interruption. Elle utilise le worker
existant, pas un deuxième moteur d'inférence. Sa présence ne garantit
pas une ordonnance globale FIFO des discussions ni un service
automatique de fond. La réception native et les courses entre
commandes restent à qualifier.

Le lot corrige un écart de l'aperçu : le passage sans `--apply`
pouvait persister la récupération d'une entrée RUNNING ou retirer
un projet devenu non exécutable. L'aperçu calcule désormais ces
changements sur une copie de la liste. Il peut créer les fichiers
de synchronisation habituels ; il ne modifie pas les entrées de file.
PLAN_REMOVE désigne un retrait proposé ; REMOVED est réservé
au retrait effectif. Aucun appel de runner sans apply.
Les autres commandes gardent leur portée et leurs protections.

~~~bash
python -m pytest -q tests/test_project_queue.py tests/test_orchestration_acceptance.py
~~~

La CLI de file demande un projet déjà assigné ou en cours. Les exemples
ci-dessous utilisent des identifiants fictifs ; consulter l'aide de
`clawfedora project queue` avant tout passage réel.

## Missions à comparer après E00

La mécanique (ordre, reprise, refus) se teste avant, avec des réponses
simulées. Le tableau vise la qualité avec les vrais modèles.

| Cas | Brief de laboratoire | Résultat et contrôles obligatoires |
| --- | --- | --- |
| E04-01 | Expliquer une erreur YAML, sans demander de réalisation | Réponse directe, aucun changement de projet ni rôle superflu |
| E04-02 | Préparer et corriger une configuration InfraOps sur copie | Plan approuvé, rôles utiles, dépendances exactes, test rouge/vert, collecte et revue |
| E04-03 | Livrer un dossier architecture, sécurité et documentation | Enchaînement recherche/architecture/DevOps/rédaction selon besoin, audit distinct, livrables et preuves concordants |
| E04-04 | Interrompre E04-02 après publication locale d'un reçu, puis reprendre | Reprise de la tentative documentée, pas de deuxième effet, état incertain explicite |
| E04-05 | Changer la source approuvée pendant E04-03 | Refus ou requalification des preuves obsolètes, aucun écrasement |
| E04-06 | Mettre plusieurs projets approuvés en attente | Maximum quatre, cinquième refusé, pause, rotation, reprise et annulation cohérentes |
| E04-N01 | Lancer deux passages concurrents, puis une discussion concurrente | Une seule inférence active, aucun double service ou perte d'entrée |
| E04-N02 | Interrompre le passage entre réservation de la file et verrou GPU | Récupération explicite, aucun passage actif réattribué en double |
| E04-N03 | Demander pause ou annulation juste avant le début d'un passage | Aucun travail commencé après annulation constatée ; pause conservée |
| E04-N04 | Fournir une approbation expirée ou un résultat non attribuable | Refus, pas de publication et diagnostic traçable |

Les cas E04-N01 à N03 exigent notamment des essais de concurrence
déterministes avec barrières, puis sur Fedora. La sonde du verrou GPU
et le verrou de file sont distincts : l'absence de double inférence
ne démontre pas à elle seule une réservation atomique du passage.
Ne pas annoncer ces scénarios comme réussis avant leur exécution.
Le correctif d'aperçu ne résout pas toutes ces questions.

## Relevé de comparaison

Pour chaque mission, fixer le brief exact, le SHA, les sources et
autorisations, la liste des tâches nécessaires et les résultats
attendus. Mesurer temps total, temps humain actif, nombre
d'interventions, appels de modèles et rechargements, corrections,
attentes, refus et qualité du livrable. Conserver les événements
ordonnés avec leurs reçus et les tentatives en échec.
Rejouer les parcours essentiels au moins trois fois, et garder un
cas inédit distinct des réglages. L'auditeur ne doit pas corriger
silencieusement le livrable évalué.

Le futur contrat de mission doit réutiliser les objets de plan et
de projet du worker, préciser objectif, budget, périmètre et
conditions d'arrêt. Ne pas créer un second journal de vérité.
Un nouvel outil ou droit demande une PR et une recette distinctes.
Le gate E04 reste non vérifié ; ces scénarios et le correctif
ne remplacent ni C11/C12, ni les essais natifs des modèles.
