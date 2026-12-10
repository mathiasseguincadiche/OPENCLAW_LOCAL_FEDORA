# Projets InfraOps de longue durée : feuille de route persistante

L'atelier conserve son moteur de projet court (cadrage, plan de 1 à 4 tâches,
revue et livraison). Pour un projet évolutif comme OpsDesk, une **feuille de
route indépendante** permet de suivre plusieurs dizaines de jalons dans
**le même projet ClawFedora**. Cette fonctionnalité ne remplace ni les tâches
des agents, ni GitHub, ni Notion.

## Initialiser une feuille de route

Créer un projet dans l'atelier comme d'habitude. Préparer un fichier JSON
local (exemple synthétique, **pas un état vérifié d'OpsDesk**) :

~~~json
{
  "milestones": [
    {"id": "exercice-01", "title": "Comprendre le contrat", "depends_on": []},
    {"id": "exercice-02", "title": "Concevoir le réseau", "depends_on": ["exercice-01"]},
    {"id": "exercice-03", "title": "Préparer Linux", "depends_on": ["exercice-02"]}
  ]
}
~~~

Une feuille de route contient de 1 à 100 jalons, des titres courts, des IDs
stables et des dépendances sans cycle. Les dépendances peuvent pointer sur
un jalon déclaré plus loin dans le JSON.

~~~bash
# Prévisualisation : aucune écriture
clawfedora project roadmap-init --project-id mon-projet --file parcours.json

# Initialisation explicite, sous verrou du worker
clawfedora project roadmap-init --project-id mon-projet --file parcours.json --apply

# Lire le suivi ; inclut les notes et l'historique des changements
clawfedora project roadmap --project-id mon-projet

# Prévisualiser un changement
clawfedora project roadmap-set --project-id mon-projet \
  --milestone-id exercice-01 --state IN_PROGRESS --note "Laboratoire préparé"

# Écrire après revue
clawfedora project roadmap-set --project-id mon-projet \
  --milestone-id exercice-01 --state IN_PROGRESS --note "Début personnel" --apply

# Noter un contrôle réussi, rattaché à une preuve de jalon enregistrée
clawfedora project roadmap-control --project-id mon-projet \
  --milestone-id exercice-01 --control VERIFIED --evidence <identifiant> \
  --note "2026-12-10, VM de laboratoire, make test : 42 tests verts" --apply
~~~

Chaque jalon porte les deux axes de la [norme éditoriale](SOCLE_EDITORIAL.md) :

| Axe | Valeurs (code) |
| --- | --- |
| Avancement | Prévu (`PLANNED`), En cours (`IN_PROGRESS`), Réalisé (`IMPLEMENTED`), Abandonné (`ABANDONED`) |
| Contrôle | Non vérifié (`NOT_VERIFIED`), Vérifié (`VERIFIED`), Échec constaté (`FAILED`) |

Un jalon ne devient Réalisé que si ses dépendances le sont déjà. Un jalon
bloqué reste En cours, avec `--blocked` : le blocage est un empêchement, pas
un troisième axe. « Vérifié » exige un jalon Réalisé et l'identifiant d'une
[preuve de jalon](PREUVES_JALONS_INFRAOPS.md) enregistrée ; « Échec constaté »
se note sur un jalon En cours ou Réalisé. Changer l'Avancement remet le
Contrôle à Non vérifié ; l'historique garde l'ancien contrôle. Les changements
sont enregistrés avec date, axe et note.

Une feuille de route de version 1 (`PLANNED`, `IN_PROGRESS`, `BLOCKED`,
`IMPLEMENTED`) se lit sans migration : elle est convertie en mémoire, `BLOCKED`
devenant En cours bloqué. Le fichier n'est réécrit en version 2 qu'au premier
changement appliqué.
La feuille de route n'est **jamais écrasée implicitement** par une nouvelle
initialisation.

## Reprendre dans une nouvelle discussion

Dans **Discussions**, sélectionnez le projet ClawFedora déjà créé et
le rôle souhaité. Le pont OpenClaw fournit un **aperçu en lecture seule**
à partir des fichiers du projet. Il sélectionne les tâches, objectifs,
notes acceptées, chemins de livrables et extraits de sources utiles à la
question. Lorsque la question est générale, quelques tâches et objectifs
gardent la mission visible. Le contexte JSON est plafonné à 7 000 octets.

Une note acceptée reflète une décision de conservation. Les questions du
registre des clarifications encore ouvertes apparaissent sous `TO_CONFIRM`.
Le pont ne transforme pas le résumé généré du cadrage ou les échanges du
chat en faits persistants.

Saisissez `!continuer` (ou `/continuer`) pour afficher, **sans lancer
de modèle ni déclencher de tâche** :

- la mission approuvée et l'état de ses tâches, dont les dépendances,
  le retour guidé ou un arrêt après des corrections inchangées ;
- une publication locale à terminer si un journal correspond à la
  tentative du projet ;
- les jalons déclarés en cours ou bloqués ;
- les jalons planifiés dont toutes les dépendances sont déclarées réalisées ;
- jusqu'à cinq objectifs enregistrés dans le cadrage, avec sa date ;
- jusqu'à cinq points à confirmer, en commençant par les questions bloquantes ;
- jusqu'à cinq références de décisions récemment acceptées, avec titre et date ;
- jusqu'à cinq références de reçus de jalons, avec date, révision Git et état,
  ainsi que le total des reçus à requalifier ;
- la date et l'état de la validation et de la relecture enregistrées ;
- l'état d'intégrité des sources du projet.

Le rapport JSON est également disponible avec la commande suivante.

~~~bash
clawfedora project continuity --project-id mon-projet
~~~

Le rapport identifie la révision et les empreintes du plan et des
assignations. Une divergence entre ces fichiers laisse l'état de la
mission à vérifier. Le statut du projet indique si l’audit ou la livraison reste à faire.

Le JSON indique le chemin relatif et l'empreinte du cadrage, du registre des
clarifications, des propositions, des notes, des reçus de jalons et des rapports
d'audit. L'affichage écarte
les paires proposition-note divergentes et compte les références à vérifier.
Une décision acceptée atteste l'accord de l'opérateur pour conserver la note.
Une validation ou une relecture est à renouveler (`STALE`) si un livrable
ou une preuve de son inventaire a changé depuis le verdict.

Le récapitulatif n'invente pas de décision issue de l'ancien fil. Un échange
non conservé dans les ADR, les notes acceptées ou les autres fichiers du
projet **ne devient pas une mémoire officielle**. Un nouvel agent reçoit
les mêmes états persistés du projet mais pas l'historique privé d'un autre
agent. Il faut toujours utiliser les commandes et validations habituelles
pour exécuter ou publier une modification.

La sélection des jalons est une **suggestion structurelle par dépendances**,
pas un lancement de travail. Les états Réalisé sont des déclarations,
jamais des certifications. Le contrôle complet des preuves n'est réalisé
que lors de la commande explicite `!continuer` pour limiter le travail
disque lors des échanges ordinaires.

La [recette de continuité Atlas](validation/CONTINUITY_ACCEPTANCE.md)
vérifie cette reprise depuis plusieurs fils, pendant une interruption,
après un changement de source et jusqu'à l'audit final.

## Ce que ces états prouvent (et ne prouvent pas)

**Réalisé signifie uniquement « déclaré réalisé par l'opérateur »**.
Un Contrôle « Vérifié » reste une déclaration de l'opérateur
(`OPERATOR_DECLARED`), adossée à une preuve de jalon datée : il ne vaut pas
certification. Seules les vérifications indépendantes, avec leurs sorties
réelles, peuvent contribuer à une qualification technique. Les niveaux d'apprentissage L0-L3 de Notion
ne sont pas attribués par cet outil.

La feuille de route est stockée dans
'projects/<identifiant>/context/continuous_roadmap.json'.
Elle n'altère pas 'project.json', les tâches du plan multi-agent, les
sources figées ni les contrôles cloud. Les conversations Open WebUI gardent
leur propre historique : le contexte du projet doit toujours être sélectionné.

Le tableau de bord Projets présente les jalons en **lecture seule** dans le
dossier ouvert ; la création et les changements d'état passent toujours par
la CLI et ses confirmations.

Pour examiner les changements entre deux commits GitHub au cours d'un
parcours long, consulter [Actualiser les snapshots GitHub](GITHUB_SNAPSHOT_REFRESH.md).
La nouvelle version est conservée séparément, sans modifier les exercices
ni les preuves existantes.

Les correctifs d'un exercice en cours peuvent être préparés sous forme
de [PR brouillon liée au jalon](GITHUB_PR_PROJET_EN_COURS.md), après revue
de diff, vérification du SHA GitHub et approbation explicite. Cette opération
ne certifie pas l'exercice et ne modifie pas sa progression.

Les [preuves d'exécution par jalon](PREUVES_JALONS_INFRAOPS.md)
sont conservées séparément et liées à une cible et un SHA GitHub précis.
Elles ne changent pas les états d'apprentissage et deviennent à requalifier
lorsqu'un nouveau code, une nouvelle cible ou un plan modifié invalide
leur portée.

**Limites de cette première tranche :** pas de saisie graphique, pas
d'actualisation GitHub/Notion, pas de
synchronisation des preuves, pas d'exécution sur Fedora ou sur les VM Rocky.
Une évolution ultérieure pourra associer chaque jalon à un SHA Git et à
des preuves explicites, sans créer de deuxième source de vérité.
