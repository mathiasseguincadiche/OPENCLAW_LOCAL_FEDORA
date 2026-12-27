# Méthodes V26 adaptées à ClawFedora

Ce document décrit comment la collection « Prompts de projets » V26 se traduit dans l'atelier : des **skills versionnés par rôle**, des **modèles** partagés et des **outils** qui restent bornés. Les compétences techniques et les droits d'administration existants sont inchangés.

## Skills par rôle

Un premier lot avait volontairement écarté les skills. En pratique, OpenClaw injectait alors dans chaque prompt ses dix-neuf skills génériques (environ 6 300 caractères, sans rapport avec l'InfraOps). Chaque rôle reçoit maintenant une liste précise de skills de l'atelier, qui remplace celle d'OpenClaw ; le prompt ne garde que leur nom, leur description et leur emplacement, et le rôle lit le `SKILL.md` utile avec `read`.

| Rôle | Skills |
| --- | --- |
| Mentor (chef) | preuves-infraops, plan-projet, expliquer-et-guider, contrat-de-service, diagnostic-incident |
| Recherche | preuves-infraops, veille-officielle |
| Architecte | preuves-infraops, decision-architecture, contrat-de-service, schemas-drawio, complementarite-github-notion, espace-notion |
| DevOps | preuves-infraops, commandes-procedures, terraform-libvirt, ansible-rocky, compose-exploitation, k3s-exploitation, supervision-alertes, charge-k6, ci-github-actions, sauvegarde-restauration, scenarios-exploitation, diagnostic-incident |
| Sécurité | preuves-infraops, durcissement-rocky, revue-secrets, supervision-alertes |
| Auditeur | preuves-infraops, audit-documentaire, redaction-claire, schemas-drawio, complementarite-github-notion, sauvegarde-restauration |
| Rédacteur | preuves-infraops, redaction-claire, fiche-cours, espace-notion, depot-github, commandes-procedures, complementarite-github-notion, document-office |

Sources : `agents/_skills/<nom>/SKILL.md` ; attribution : `config/core/agents.yaml`. La validation refuse un skill inconnu, non attribué, mal formé ou qui ne cite pas ses modèles. Un skill ne cite que les outils et les trames de ses rôles.

## Modèles partagés

Les modèles vivent une seule fois dans `templates/` et sont copiés dans le skill qui les utilise (`skills/<nom>/modeles/`) au déploiement :

| Modèle | Skill |
| --- | --- |
| `templates/projet/fiche-projet.md`, `bilan-lot.md` | plan-projet |
| `templates/projet/rapport-evaluation.md` | audit-documentaire |
| `templates/projet/fiche-schema.md` | schemas-drawio |
| `templates/github/readme-projet.md`, `status.md` | depot-github (et preuves-infraops pour `status.md`, avec `preuve.md`) |
| `templates/github/architecture-adr.md` | decision-architecture |
| `templates/github/runbook.md` | commandes-procedures |
| `templates/notion/accueil-wiki.md` | espace-notion |
| `templates/notion/exercice-infraops.md` | fiche-cours |

## Trames `clawfedora_outline` ajoutées

| Rôle | Trame | Usage |
| --- | --- | --- |
| Mentor | `project_sheet`, `lot_report` | Fiche projet, bilan de lot |
| Architecte | `adr` (rubriques V26), `diagram_sheet` | Décision, fiche du schéma |
| DevOps | `runbook` (structure V26) | Procédure avec point de non-retour |
| Rédacteur | `github_readme` (ordre V26), `course_card` | README, fiche de cours |
| Auditeur | `evaluation` | Rapport d'évaluation à quatre résultats |

## 1. Évolution ciblée des sept rôles

- Le **chef** choisit le travail utile (DIRECT, MENTOR, AUDIT, RÉALISATION)
  sans changer `practice_opt_in` ni contourner le plan humain ; il peut
  proposer une passation avec `clawfedora_outline kind=handover`.
- La **recherche** distingue mieux version installée, annonce, documentation
  actuelle et essai réellement nécessaire.
- L'**architecte** dispose de `service_contract`, de compositions adaptées
  et d'une revue des supports à actualiser.
- Le **DevOps** dispose d'`operations_acceptance`, de scénarios proposés
  (restauration, rollback, incident, accès...) séparés du lint.
- La **sécurité** proportionne les décisions au contexte réel sans affaiblir
  SELinux, le pare-feu ni les approbations.
- Le **rédacteur** prépare une revue des parcours de lecture et conserve
  les sections d'installation des outils.
- L'**auditeur** exige la preuve d'un défaut avant de proposer une refonte ;
  il sait préserver un élément déjà satisfaisant.

Les règles communes de provenance, de non-exécution et de lecture seule
restent en vigueur.

## 2. Schémas Draw.io/SVG : composition explicite

`clawfedora_diagram` accepte des champs **facultatifs**, par page :

| Paramètre | Valeurs | Fonction |
| --- | --- | --- |
| `layout` | `column`, `flow`, `zones`, `timeline`, `hub` | Vertical compatible, parcours en grille, frontières nommées en colonnes, séquence, service central |
| `node_types` | `component`, `person`, `access`, `host`, `service`, `database`, `storage`, `security`, `monitoring`, `backup`, `pipeline` | Familles de la palette V3 corrigée : accès et interface, traitement, données, administration et automatisation, observabilité, sauvegarde, sécurité, infrastructure |
| `edge_types` | `application`, `administration`, `monitoring`, `backup` | Couleur de la nature du flux |
| `boundaries` | Une vraie zone par nœud, si connue | Le mode `zones` dessine des groupes indépendants |
| `audience` | `public`, `private` | `public` refuse adresses privées, domaines internes (`.lan`, `.local`, `.internal`) et courriels |
| `subtitle`, `status_badge`, `footnote` | Textes courts | Ce que montre le schéma, l'état global (« conception validée · non déployée »), la source datée ; cellules éditables dans Draw.io |

Sans paramètres nouveaux, le diagramme historique reste en `column`.
Chaque vue additionnelle peut choisir sa composition. Le SVG est généré
à partir de la même géométrie que le XML Draw.io (ancrages recalculés,
libellés bornés, largeur du canevas adaptée).

Exemple de proposition pour l'architecte :

~~~json
{
  "title": "Chaîne d'administration",
  "layout": "flow",
  "nodes": ["Git", "Pipeline CI", "API", "Base de données"],
  "node_types": ["component", "pipeline", "service", "database"],
  "edges": [[0, 1], [1, 2], [2, 3]],
  "edge_types": ["administration", "administration", "application"],
  "edge_labels": ["commit", "image OCI", "SQL"]
}
~~~

Le résultat ajoute `publication` par vue : diffusion déclarée, informations privées repérées (leur nature, jamais leur valeur), signaux (« valeur à confirmer dans une vue publique ») et lisibilité : plus petite taille de texte affichée à 950 px (README), 760 px (Notion) et 375 px (téléphone), et largeur minimale pour garder 11 px.

Un schéma validé montre l'architecture retenue, en traits pleins ; l'état global passe par `status_badge` et l'avancement détaillé reste dans `STATUS.md`. La palette est celle des schémas OpsDesk V3, corrigée pour que chaque trait et chaque texte coloré atteigne 4,5:1 (le trait d'observabilité, purement graphique, est à 4,39:1).

Trois niveaux de diffusion, repris des schémas OpsDesk V3 : la présentation et la vue globale sont publiques ; la vue détaillée, avec adresses, ressources et valeurs « à confirmer », reste dans la documentation personnelle et ne va jamais sur GitHub.

Pour un SVG existant, y compris un export Draw.io, l'opérateur lance :

~~~bash
python -m clawfedora.svg_review docs/diagrams/architecture.svg --audience public
~~~

Code de sortie 1 seulement si une vue publique montre une information privée, ou si le fichier est illisible. Le rapport signale aussi une police intégrée, une ressource externe et l'absence de `<title>`. Ce sont des signaux, pas une recette visuelle.

Le mode `zones` requiert au moins deux groupes effectivement distincts ;
`flow` refuse les frontières nommées plutôt que les ignorer. Les limites
actuelles restent **8 nœuds et 12 liens par vue**. Le XML est structurellement
contrôlé, **pas** la justesse de l'infrastructure. La lisibilité native
Draw.io, le rendu Notion, GitHub en clair/sombre et sur mobile demandent
encore une recette réelle : ne pas les déclarer certifiés par la CI.

## 3. Changement technique → revue documentaire ciblée

`clawfedora_impact` prépare une liste de relecture **dans un snapshot local
autorisé**, sans accès réseau, GitHub distant ni Notion distant. Avec la copie
précédente du projet, il compare les contenus : anciennes valeurs, versions,
listes, liens cassés, déplacements, règles de relecture, texte des schémas.

Entrée de l'outil :

~~~json
{
  "scope": "projects/exemple",
  "base_scope": "projects/exemple-avant"
}
~~~

Sans `base_scope`, donner `changed_paths`, la liste des fichiers modifiés. Le
moteur ne connaît alors que leurs noms, et le rapport l'annonce (`NAMES_ONLY`).

Usage indépendant en terminal, entre deux commits d'un clone **déjà
disponible** :

~~~bash
python -m clawfedora.document_impact --path /chemin/du/clone \
  --base SHA_COMPLET_AVANT --target SHA_COMPLET_APRES --text
~~~

Ou entre deux dossiers : `--path APRES --before AVANT`. Sans `--text`, la sortie
est en JSON.

La sortie vaut `REVIEW_QUEUE_NOT_SYNCHRONIZATION` :
- `NOW` : à relire maintenant. `LATER` : indices plus faibles, toujours affichés ;
- seule une ligne `CONTRADICTION` est démontrée. Une ancienne valeur encore
  écrite reste un indice à lire ;
- `documents_not_read` nomme chaque document non lu, avec la raison ;
- `direct_references` signifie une occurrence **lue**, pas une contradiction ;
- `potential_review` signifie un fichier à vérifier, pas un défaut prouvé ;
- `NOT_CHECKED` peut signifier source absente du snapshot partiel ;
- chaque page ou image Notion reste `NOT_CHECKED_EXPLICIT_EXPORT_REQUIRED`.

Ce que le moteur trouve et ce qu'il manque :
[résultats mesurés](validation/G11_1B_RESULTATS.md).

**Ne jamais** modifier automatiquement Notion après un changement GitHub :
la source technique, les images publiées et les notes privées ont des droits
et des cycles de validation distincts. Prévisualiser le diff, obtenir un
accord ciblé, relire le rendu réel.

## 4. Quatre situations de consultation documentaire

Le nouvel outil `clawfedora_doc_review`, réservé au rédacteur et à
l'auditeur, relève aussi des **signaux de rédaction localisés** (`writing_signals`) tirés de la liste V26 « Ce qu'il faut éviter » : qualificatif à justifier, formule de remplissage, lien qui ne dit pas où il mène, texte alternatif absent ou vague, bloc de code sans langage, invite `$` ou valeur à remplacer cachée dans une commande shell, vocabulaire d'audit dans un cours, statut hors vocabulaire, nom d'outil d'IA. Chaque signal donne la ligne et un extrait ; un mot signalé peut être justifié. Il prend un contenu Markdown borné (`content`) et un `kind` parmi
`readme`, `procedure`, `course`. Il relève la hiérarchie de titres et
les **indices** de rubriques attendues, puis prépare quatre épreuves :

1. Première découverte (premier écran).
2. Apprentissage de bout en bout (préparation, résultat attendu).
3. Recherche ciblée (port, décision, procédure de restauration).
4. Analyse experte (choix, compromis, preuve rattachée).

**Toutes les épreuves reviennent `NOT_EVALUATED` tant qu'un lecteur ou
une recette visuelle n'a pas été réellement observé.** Un titre présent
ne signifie pas que son contenu est exact. Un titre absent peut être
volontaire pour une réponse courte. Le contrôle n'attribue ni note
arbitraire ni verdict éditorial PASS.

## 5. Passation et validation opérationnelle

L'architecte, le chef et le DevOps disposent de trames facultatives
pour l'artefact livré (version/digest), les prérequis, ports, dépendances,
secrets, diagnostics, sauvegardes, rollback et critères de réception.

`clawfedora_lab_request` peut aussi recevoir, **en plus** de son validateur
statique habituel, un `scenario` parmi :

`reprovision`, `idempotence`, `incident`, `restore`, `rollback`,
`access-control`, `performance`, `resilience`.

Il faut alors décrire la `target`, l'`initial_state`,
l'`expected_observation`, la `stop_condition` et la `recovery`.
La réponse ajoute un `scenario_plan` à l'état
`PROPOSED_NEEDS_OPERATOR_EXECUTION` avec `proof=NOT_COLLECTED`.

**Important :** le reçu du validateur statique ne prouve jamais la
réussite du scénario opérationnel. Aucune VM, service, application ou
backup n'est manipulé par cette nouvelle option. L'exécution et la
preuve sur une cible réelle nécessitent des commandes/receipts opérateur
et les autorisations déjà imposées par ClawFedora.

## 6. Réception et limites

La CI valide aussi le catalogue des skills et leur déploiement. Elle valide les chemins, la structure Draw.io, les bornes de l'API, le
routage des outils et leur lecture seule. La réception finale exige
aussi une **exécution sur Fedora** et l'inspection des SVG dans Draw.io,
GitHub et Notion aux formats concernés.

Ces lots ne changent pas de modèle, n'ajoute pas
d'agent, ne donne pas d'outil shell aux LLM, ne republie pas les notes
Notion et ne prétend pas produire les 20 compositions graphiques V26
de l'archive. Les améliorations de composition sont délibérément
progressives et conservent l'ancien générateur comme repli explicite.

À chaque correction ultérieure : établir le problème et sa preuve,
le gain, le risque, la non-régression et **la condition d'arrêt**.
Un élément correct peut et doit être conservé.
