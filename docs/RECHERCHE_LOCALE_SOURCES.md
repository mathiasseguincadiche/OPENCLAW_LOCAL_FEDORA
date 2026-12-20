# Recherche locale de preuves — plusieurs documents, pas un seul extrait

[← Guide](GUIDE.md) · [Architecture](fiches/11-comment-ca-marche.md) · [Qualité](archives/2026/PLAN_QUALITE_2026.md)

## Pourquoi changer la recherche ?

Sur un dépôt Terraform/Ansible multi-fichiers, les quatre extraits les mieux
classés par BM25 peuvent provenir **du même fichier**. Un agent risque alors
d'ignorer un second document pourtant lié à la question, simplement parce
que le premier répète plus souvent les termes recherchés.

Le moteur local `clawfedora.knowledge.search` utilise **SQLite FTS5**
sur la machine de l'utilisateur ; il ne requiert **aucune API, aucun modèle
d'embedding, aucun service cloud**.

## Nouvelle sélection à sources diversifiées

1. La requête est bornée et transformée en mots simples (pas de SQL utilisateur).
2. SQLite classe un **ensemble borné** d'extraits par BM25, chemin, page et ligne.
3. Tant que possible, la sélection conserve **le meilleur extrait de chaque
   document distinct**, avant de compléter les places restantes avec les autres
   passages les mieux classés.
4. Les limites historiques sont conservées : **quatre extraits maximum et
   4 000 caractères au total** suivant `knowledge_policy.yaml`.
5. Chaque extrait conserve son **vrai chemin, page, ligne et métadonnées** ;
   une note de recherche périmée reste marquée comme telle.

Par exemple, si les fichiers `module.tf` et `playbook.yml` contiennent
des éléments pertinents, le résultat cherche à faire apparaître **les deux**
dans le contexte, plutôt que quatre passages du module Terraform.

## Reçus de citation Web — incrément G04-1

La commande `clawfedora project research` accepte désormais un passage et son
empreinte SHA-256 dans chaque source. Ce reçu est uniquement un contrôle local
de cohérence : **il ne déclenche aucune requête Web et ne prouve ni que l'URL a
été consultée, ni que le passage y figure, ni qu'il est exact ou actuel**.

~~~json
{
  "title": "Documentation Terraform",
  "text": "Note de recherche à confronter à la source originale.",
  "sources": [
    {
      "url": "https://example.org/terraform#validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "version": "1.0",
      "section": "validate",
      "passage": "La documentation officielle distingue validate de apply.",
      "passage_sha256": "784ee515edad17b55049274b27fface0c2e3b445228b7b10bf24b4a48562c362"
    }
  ]
}
~~~

~~~bash
clawfedora project research --project-id opsdesk --file research-note.json
~~~

`passage` et `passage_sha256` doivent être fournis ensemble. Le passage est
limité à 4 000 caractères et une note reste limitée à quatre sources. Les
doublons sont retirés sur le couple URL normalisée par suppression des espaces
extêmes + passage ; deux passages distincts d'une même URL sont conservés.

Le statut est recalculé à la lecture, sans faire confiance à une valeur stockée :

| `citation_status` | Signification |
| --- | --- |
| `NOT_VERIFIED` | Ancienne source sans reçu, ou source legacy sans passage ; aucun contrôle de fetch |
| `HASH_MATCHED_NOT_FETCH_VERIFIED` | SHA-256 identique au passage stocké, mais URL non consultée et contenu non authentifié |
| `INVALID` | Reçu altéré ou incohérent détecté à la lecture ; un reçu invalide est refusé à l'enregistrement |

Le JSON privé de la note conserve le passage complet et porte
`web_fetch_verification: NOT_RUN`. Les métadonnées renvoyées par la recherche
se limitent à l'URL, la date, la version, la section, l'empreinte, le statut et,
avec les plans concernés, le lien de sous-question, le type et le groupe
d'indépendance : elles excluent le passage et les champs inconnus ou invalides. Cette précaution évite d'injecter du texte externe non vérifié dans le
contexte de recherche.

Les anciennes sources `url`/`accessed_at`/`version`/`section` restent acceptées
sans migration et sont marquées `NOT_VERIFIED`. Sans `research_plan`, aucune
couverture n'est ajoutée. La qualification E02 réelle reste `NOT_RUN`.

## Plan et couverture de reçus — incrément G04-2

`project research` accepte facultativement un `research_plan` déclaré dans le
JSON, avec une question, une à quatre sous-questions et un budget `max_receipts`
de un à quatre. Ce plan n'est **pas généré par un modèle** et ne lance aucune
recherche. Chaque source doit alors porter un `subquestion_id` déclaré dans le
plan ; un lien inconnu, absent ou orphelin est refusé à l'écriture et marqué
`INVALID` à la lecture.

~~~json
{
  "title": "Documentation Terraform",
  "text": "Note de recherche à confronter à la source originale.",
  "research_plan": {
    "question": "Que vérifie Terraform validate ?",
    "subquestions": [
      {"id": "validate", "question": "Quelle est la portée de validate ?"}
    ],
    "max_receipts": 1
  },
  "sources": [
    {
      "url": "https://example.org/terraform#validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "passage": "La documentation officielle distingue validate de apply.",
      "passage_sha256": "784ee515edad17b55049274b27fface0c2e3b445228b7b10bf24b4a48562c362"
    }
  ]
}
~~~

~~~bash
clawfedora project research --project-id opsdesk --file research-note.json
~~~

Les questions sont limitées à 500 caractères et les identifiants à 64 caractères
(`A-Z`, `a-z`, chiffres, `.`, `_` et `-`, avec un premier caractère alphanumérique).
La déduplication conserve l'URL, le passage **et** `subquestion_id` : une même
citation liée à deux sous-questions reste donc deux reçus distincts. Sans plan,
l'ancienne déduplication URL + passage est inchangée.

La note privée conserve le plan et calcule `research_coverage`. Ce statut est
recalculé à la lecture, sans croire une valeur stockée :

| `research_coverage.status` | Signification |
| --- | --- |
| `RECEIPTS_COVERED` | Chaque sous-question a au moins un reçu `HASH_MATCHED_NOT_FETCH_VERIFIED` |
| `INCOMPLETE` | Des reçus manquent ou restent non vérifiés, sous le budget conservé |
| `BUDGET_EXHAUSTED` | Des sous-questions restent non couvertes et le budget de reçus est atteint |
| `INVALID` | Plan, lien, reçu ou dépassement de budget détecté à la lecture |

Le rapport distingue `covered_subquestion_ids`, `missing_subquestion_ids` et
`unverified_subquestion_ids`, avec `receipts_used` et `max_receipts`. Un dépassement
est refusé à l'écriture et invalide la couverture à la lecture. **Le budget compte
les reçus conservés après déduplication, pas des appels, retries, durées ou coûts
réseau**, qui n'existent pas dans cet incrément.

`RECEIPTS_COVERED` prouve seulement le raccord structurel entre identifiants et
reçus cohérents. Il ne prouve ni une réponse exacte, ni une source consultée, ni
une contradiction résolue. Le plan complet et les passages restent dans la note
privée ; l'index ne conserve que les identifiants et la couverture recalculée.

Restent hors de G04-2 : planification automatique par modèle, reformulation et
recherches successives, lecture HTML/PDF, classement éditorial des sources et
résolution de contradictions, modes rapide/approfondi/expertise, budgets
temps/coût/appels, contrôle réseau des redirections et qualification E02 native.

## Indépendance déclarée des sources — incrément G04-3

Un plan peut facultativement déclarer `required_independent_sources`, de un à
`max_receipts`. Chaque source doit alors fournir `source_kind` (`primary`,
`secondary` ou `unclassified`) et un `independence_id` de 64 caractères maximum,
selon le même format d'identifiant que les sous-questions. Ces champs sont refusés
sans ce seuil. Ils décrivent des **déclarations fournies
dans le JSON**, pas une indépendance éditoriale vérifiée.

~~~json
{
  "title": "Comparaison Terraform",
  "text": "Deux déclarations primaires à confronter.",
  "research_plan": {
    "question": "Que vérifie Terraform validate ?",
    "subquestions": [
      {"id": "validate", "question": "Quelle est la portée de validate ?"}
    ],
    "max_receipts": 2,
    "required_independent_sources": 2
  },
  "sources": [
    {
      "url": "https://docs.example.org/validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "source_kind": "primary",
      "independence_id": "documentation-terraform",
      "passage": "La documentation officielle distingue validate de apply.",
      "passage_sha256": "784ee515edad17b55049274b27fface0c2e3b445228b7b10bf24b4a48562c362"
    },
    {
      "url": "https://vendor.example.org/validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "source_kind": "primary",
      "independence_id": "documentation-vendor",
      "passage": "La documentation officielle distingue validate de apply.",
      "passage_sha256": "784ee515edad17b55049274b27fface0c2e3b445228b7b10bf24b4a48562c362"
    }
  ]
}
~~~

`research_independence` est calculé séparément de `research_coverage` et recalculé
à la lecture. Seuls les reçus `primary` avec `HASH_MATCHED_NOT_FETCH_VERIFIED`
comptent dans les groupes. Les sources `secondary`, `unclassified` ou non vérifiées
ne satisfont pas le seuil.

| `research_independence.status` | Signification |
| --- | --- |
| `DECLARED_SATISFIED` | Chaque sous-question atteint le seuil de groupes primaires déclarés distincts |
| `DECLARED_INSUFFICIENT` | Au moins une sous-question n'atteint pas le seuil |
| `INVALID` | Déclaration, lien, reçu, cohérence d'URL ou dépassement de budget invalide |

Chaque sous-question expose `declared_primary_independent_ids` et `satisfied`.
Un même `independence_id` présent sur plusieurs URL ne compte qu'une fois. Une même
URL, **comparée sans son fragment**, doit conserver le même couple
`independence_id` + `source_kind` dans tout le plan ; une divergence est refusée à
l'écriture et invalide le résultat à la lecture. Ainsi, `#section-a` et `#section-b`
ne créent pas deux groupes. Un dépassement de `max_receipts` invalide également
`research_independence` à la lecture, comme `research_coverage`.

`RECEIPTS_COVERED` peut donc cohabiter avec `DECLARED_INSUFFICIENT` : les reçus
couvrent structurellement la question, mais le seuil déclaré d'indépendance n'est
pas atteint. Aucun de ces statuts ne vérifie la propriété des domaines, la pertinence,
l'indépendance réelle des rédactions ou la véracité des passages. La détection et la
résolution de contradictions restent hors de G04-3.

Restent également hors de G04-3 : planification automatique, recherches successives,
lecture HTML/PDF, classement éditorial des sources, modes rapide/approfondi/expertise,
budgets temps/coût/appels, contrôle réseau des redirections et qualification E02
native. Tous restent `NOT_RUN`.

## Contradictions déclarées entre reçus — incrément G04-4

Un plan peut facultativement porter `contradiction_review: true`. Cette option exige
aussi `required_independent_sources` : la revue réutilise les déclarations
`source_kind` et `independence_id` de G04-3. Chaque source doit alors déclarer un
`claim_id` et une position `claim_stance`, soit `supports`, soit `contradicts`.
Ces champs sont refusés sans revue de contradictions. L'identifiant de claim est
opaque. Dans une note, il ne peut être associé qu'à une seule sous-question :
toute réutilisation entre plusieurs `subquestion_id` est refusée à l'écriture et
invalide le rapport à la lecture. Aucun énoncé canonique n'est déduit ni indexé.

~~~json
{
  "title": "Contradiction Terraform déclarée",
  "text": "Deux positions à confronter humainement.",
  "research_plan": {
    "question": "Terraform validate déploie-t-il l'infrastructure ?",
    "subquestions": [
      {"id": "validate", "question": "Quelle est la portée de validate ?"}
    ],
    "max_receipts": 2,
    "required_independent_sources": 2,
    "contradiction_review": true
  },
  "sources": [
    {
      "url": "https://docs.example.org/validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "source_kind": "primary",
      "independence_id": "documentation-terraform",
      "claim_id": "validate-deploie",
      "claim_stance": "contradicts",
      "passage": "Terraform validate vérifie la configuration sans la déployer.",
      "passage_sha256": "15ecdde7739b86a6962cfa1ff52cbcefa1145fd3a115ce1ad941e8b0ddc505bc"
    },
    {
      "url": "https://vendor.example.org/validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "source_kind": "primary",
      "independence_id": "documentation-vendor",
      "claim_id": "validate-deploie",
      "claim_stance": "supports",
      "passage": "Terraform validate déploie l'infrastructure.",
      "passage_sha256": "bed18412dd0eca85e767e4a51da59e72d0a9fcf6f10204628251c7c538e05d2b"
    }
  ]
}
~~~

`research_contradictions` est calculé séparément de la couverture et de
l'indépendance, puis recalculé à la lecture sans croire le rapport stocké. Seuls
les reçus `primary` avec `HASH_MATCHED_NOT_FETCH_VERIFIED` comptent, une fois par
`independence_id` et par position. Les sources secondaires, non classifiées ou non
vérifiées restent visibles dans leurs déclarations mais ne satisfont aucune position.

| `research_contradictions.status` | Signification |
| --- | --- |
| `DECLARED_CONTRADICTION_PRESENT` | Au moins un claim possède des positions `supports` et `contradicts` portées par des groupes primaires déclarés distincts |
| `DECLARED_CONTRADICTION_NOT_ESTABLISHED` | Aucun claim contesté n'est établi par les déclarations valides ; cela ne prouve pas l'absence d'une contradiction réelle |
| `INVALID` | Plan, déclaration, lien, reçu, cohérence d'URL/groupe ou dépassement de budget invalide |

Chaque claim expose son identifiant, ses groupes `supporting_independent_ids` et
`contradicting_independent_ids`, avec l'un des statuts suivants :

| `claims[].status` | Signification |
| --- | --- |
| `DECLARED_CONTESTED` | Les deux positions sont portées par au moins un groupe primaire vérifié chacune |
| `DECLARED_ONE_SIDED` | Une seule position est comptée |
| `DECLARED_UNVERIFIED` | Aucune position n'est comptée, faute de reçu primaire à hash cohérent |

Une même URL, comparée sans fragment, ne peut pas porter deux positions pour un
même claim. Un même `independence_id` ne peut pas non plus soutenir et contester
le même claim dans la note : ces divergences sont refusées à l'écriture et
invalident le rapport à la lecture. Un dépassement de `max_receipts` invalide les
rapports de couverture, d'indépendance et de contradictions.

Les passages restent exclus des métadonnées de recherche. Les identifiants de
claim invalides sont exclus et marquent le reçu `INVALID`. Les champs
`semantic_detection`, `resolution` et `web_fetch_verification` restent `NOT_RUN` :
**aucun texte n'est comparé sémantiquement, aucune contradiction n'est détectée
automatiquement ou résolue, et aucune source n'est consultée**. La revue humaine,
les recherches successives, les modes rapide/approfondi/expertise et la
qualification E02/Fedora/B580 restent hors de G04-4.

## Journal déclaratif et budget d'appels — incrément G04-5

Un plan peut facultativement porter `max_calls`, entier de un à huit. Le journal
`research_calls` est alors obligatoire, même s'il est vide. Sans `max_calls`, ce
journal doit être absent : une liste ou la valeur `null` est refusée à l'écriture
et produit `research_call_budget=INVALID` si elle est injectée à la lecture.
Avec `max_calls`, un journal absent ou `null` est également invalide.

Chaque entrée déclare exactement quatre champs :

| Champ | Valeurs |
| --- | --- |
| `call_id` | Identifiant unique dans la note, de 64 caractères maximum |
| `kind` | `query` pour une requête déclarée ou `fetch` pour une consultation déclarée |
| `subquestion_id` | Identifiant présent dans le plan |
| `outcome` | `DECLARED_SUCCEEDED` ou `DECLARED_FAILED` |

~~~json
{
  "title": "Journal Terraform déclaratif",
  "text": "Deux appels fictifs à confronter aux reçus.",
  "research_plan": {
    "question": "Que vérifie Terraform validate ?",
    "subquestions": [
      {"id": "validate", "question": "Quelle est la portée de validate ?"}
    ],
    "max_receipts": 1,
    "max_calls": 2
  },
  "sources": [
    {
      "url": "https://example.org/terraform#validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "subquestion_id": "validate",
      "passage": "La documentation officielle distingue validate de apply.",
      "passage_sha256": "784ee515edad17b55049274b27fface0c2e3b445228b7b10bf24b4a48562c362"
    }
  ],
  "research_calls": [
    {
      "call_id": "query-validate-1",
      "kind": "query",
      "subquestion_id": "validate",
      "outcome": "DECLARED_SUCCEEDED"
    },
    {
      "call_id": "fetch-validate-2",
      "kind": "fetch",
      "subquestion_id": "validate",
      "outcome": "DECLARED_FAILED"
    }
  ]
}
~~~

Les champs inconnus sont refusés : le journal ne contient ni texte de requête,
ni URL, ni instruction exécutable. Les échecs déclarés comptent dans le budget.
Un retry nécessite un `call_id` distinct et compte comme un appel supplémentaire ;
les doublons d'identifiant sont refusés.

`research_call_budget` est recalculé à la lecture sans croire le rapport stocké.
Il expose `calls_used`, `max_calls`, `queries_used`, `fetches_used`, les comptes
par `outcome` et le booléen `budget_exhausted`. Son statut est structurel :

| `research_call_budget.status` | Signification |
| --- | --- |
| `CALLS_REMAINING` | La couverture de reçus n'est pas complète et le nombre d'appels est inférieur à `max_calls` |
| `BUDGET_EXHAUSTED` | La couverture n'est pas complète et le budget d'appels est atteint |
| `RECEIPTS_COVERED` | La couverture de reçus existante est `RECEIPTS_COVERED`, indépendamment des résultats d'appels déclarés |
| `INVALID` | Plan, journal, lien, identifiant, doublon, dépassement ou couverture invalide |

`RECEIPTS_COVERED` ne signifie donc pas que les appels ont réussi. Si la couverture
et le budget sont tous deux atteints, le statut reste `RECEIPTS_COVERED` et
`budget_exhausted` vaut `true`. Les budgets `max_receipts` et `max_calls` sont
indépendants : dépasser le second invalide seulement le rapport d'appels, tandis
qu'une couverture invalide invalide aussi ce rapport.

Le journal brut et les `call_id` restent dans la note privée et sont exclus de
l'index ; seuls les comptes du rapport sont exposés. **Ces entrées sont des
déclarations non authentifiées** : elles ne prouvent ni requête, ni consultation,
ni succès, ni échec réel. Aucun appel réseau, retry, arrêt automatique, temps ou
coût n'est exécuté ou mesuré. `web_fetch_verification` reste `NOT_RUN`, et la
qualification E02/Fedora/B580/humaine reste hors de G04-5.

## Banc de recherche synthétique — incrément G04-6

Le module `clawfedora.research_synthetic` rejoue des scénarios JSON déterministes
en mémoire. Il réutilise les validateurs et rapports G04-1 à G04-5, sans ouvrir de
socket, de DNS, de fetch Web ou de service local. Le corpus et le lanceur sont :

- [Scénarios synthétiques](exemples/e02-synthetic-scenarios.json) ;
- [Démo assainie](../scripts/validation/demo_synthetic_research.py).

~~~bash
PYTHONPATH=src .venv/bin/python scripts/validation/demo_synthetic_research.py
~~~

Un scénario contient `scenario_id`, `research_plan` et `steps`. `max_calls` est
obligatoire et une à huit étapes sont acceptées. Toutes les étapes sont validées
avant la première exécution, y compris celles qui seront ensuite ignorées.

~~~json
{
  "scenario_id": "E02-EXEMPLE",
  "research_plan": {
    "question": "Que vérifie Terraform validate ?",
    "subquestions": [{"id": "q1", "question": "Portée de validate"}],
    "max_receipts": 1,
    "max_calls": 2
  },
  "steps": [
    {"call_id": "query-1", "kind": "query", "subquestion_id": "q1", "status": "success"},
    {
      "call_id": "fetch-2",
      "kind": "fetch",
      "subquestion_id": "q1",
      "status": "success",
      "url": "https://docs.test/validate",
      "accessed_at": "2024-01-01T00:00:00+00:00",
      "passage": "Validate vérifie la configuration sans la déployer."
    }
  ]
}
~~~

Les étapes `query` ne créent pas de reçu. Une étape `fetch` en `success` crée un
reçu daté avec empreinte SHA-256 ; en `error`, elle journalise un échec sans
inventer de passage ; en `redirect`, elle journalise `REDIRECT_REFUSED` et arrête
le scénario. Les champs acceptés dépendent du couple `kind`/`status` :

| Étape | Champs requis | Champs facultatifs |
| --- | --- | --- |
| `query` en `success` ou `error` | `call_id`, `kind`, `subquestion_id`, `status` | aucun |
| `query` en `redirect` | champs communs + `location` | aucun |
| `fetch` en `success` | champs communs + `url`, `passage`, `accessed_at` | `version`, `section`, déclarations G04-3/G04-4 |
| `fetch` en `error` | champs communs + `url` | aucun |
| `fetch` en `redirect` | champs communs + `url`, `location` | aucun |

Seules des origines HTTPS dont le nom d'hôte termine par `.test` sont admises.
Le nom fait au plus 253 caractères et chaque label ASCII de un à 63 caractères,
sans label vide ni tiret initial ou final. Les ports explicites, même vides,
userinfo et mots de passe, même vides, caractères de contrôle, adresses IP,
`localhost` et domaines publics sont refusés. Une `location` de redirection est
seulement une donnée bornée : elle n'est ni résolue ni suivie, même si elle
désigne une adresse privée.

Le replayer vérifie les budgets **avant** chaque appel. Les reçus identiques sont
dédupliqués selon les règles existantes, tandis que chaque `call_id` distinct
compte dans le journal. Les motifs d'arrêt sont :

| `stop_reason` | Signification |
| --- | --- |
| `RECEIPTS_COVERED` | Couverture complète et exigences du plan satisfaites, hors revue de contradictions |
| `BUDGET_EXHAUSTED` | `max_calls` atteint avant une étape supplémentaire |
| `RECEIPT_BUDGET_EXHAUSTED` | Le reçu suivant dépasserait `max_receipts` |
| `REDIRECT_REFUSED` | Une redirection est rencontrée et n'est pas suivie |
| `STEPS_EXHAUSTED` | Les étapes du scénario sont terminées avant `max_calls`, avec des exigences éventuellement non satisfaites |

L'arrêt précoce ne regarde pas seulement la couverture. Si le plan exige une
indépendance, celle-ci doit être `DECLARED_SATISFIED`. Avec
`contradiction_review`, aucun arrêt précoce n'est autorisé sur la couverture ou
le nombre de groupes : le replayer continue jusqu'aux étapes, budgets ou à une
redirection. Une contradiction précoce ou tardive est ainsi conservée dans le
rapport, sans masquer les étapes suivantes. `DECLARED_CONTRADICTION_NOT_ESTABLISHED`
décrit seulement les reçus effectivement rejoués, jamais une absence prouvée hors
du scénario. Le `research_call_budget` conserve sa propre sémantique G04-5 : son
statut peut donc différer du motif d'arrêt réel du replayer.

Le résultat Python privé contient les reçus et le journal pour les tests et
l'intégration à `store_note`. La démo n'imprime que des résumés : identifiants de
scénario, comptes, codes d'erreur et statuts. Elle exclut plan, passages, sources,
journal brut et `call_id`, avec le verdict `SYNTHETIC_E02_REPLAY_NOT_QUALIFIED`.

Ces exécutions sont des **replays synthétiques**, pas des consultations Web.
Aucun planificateur automatique, modèle, retry réel, temps, coût, détection
sémantique ou résolution de contradiction n'est ajouté. `network_execution`
vaut `NOT_RUN` et la qualification E02/Fedora/B580/humaine reste `NOT_RUN`.

## Rejeu CLI persistant — incrément G04-7

La commande `clawfedora project research-replay` rejoue un scénario seul ou une
entrée du corpus G04-6. Pour le corpus, `--scenario-id` est obligatoire et la
sélection doit être unique. Les valeurs `expected` sont ignorées : seul le résultat
calculé par le replayer est affiché.

~~~bash
# Rejeu seul, sans écriture
clawfedora project research-replay --project-id opsdesk --file scenario.json

# Sélection dans le corpus, toujours sans écriture
clawfedora project research-replay --project-id opsdesk \
  --file docs/exemples/e02-synthetic-scenarios.json \
  --scenario-id E02-COMPOSITION

# Écriture explicite de la note puis vérification de son indexation
clawfedora project research-replay --project-id opsdesk \
  --file docs/exemples/e02-synthetic-scenarios.json \
  --scenario-id E02-COMPOSITION --apply
~~~

Sans `--apply`, la branche retourne avant `require_storage` et `worker_lock` :
aucun runtime, projet, index, fichier de verrouillage ou autre fichier n'est créé
ou modifié. Un `--apply` sans reçu retourne également avant ces opérations. Avec
des reçus, `--apply` écrit une note privée via `store_note`, reconstruit l'index
sous le verrou worker, puis vérifie la note précise en lecture seule.

La note reçoit un titre et un texte fixes qui la identifient comme synthétique.
Elle conserve les `accessed_at` originaux des reçus, y compris leur fuseau, dans
la note et les métadonnées de recherche. L'expiration calculée à partir de ces
dates peut la rendre `stale` : indexée ne signifie ni fraîche ni qualifiée. Seuls
les champs supportés par `store_note` sont persistés ; les métadonnées propres au
replay restent dans le résumé de commande.

L'identité attendue est dérivée dans `store_note` **avant** `write_json`, à partir
du payload préparé et des octets produits par `serialize_json`, la sérialisation
partagée avec l'écriture. Elle n'est jamais capturée par une relecture du fichier
après écriture. Elle est revérifiée avant `build_index` : une substitution immédiate
après `write_json`, même avant tout callback, produit `NOTE_IDENTITY_CHANGED` avec
le code 2, jamais `STORED_AND_INDEXED`.

`note_stored` et `note_indexed` sont distincts. Le second ne vaut `true` que si le
chemin exact de la nouvelle note possède le digest, le nombre de caractères et
tous les chunks recalculés depuis son contenu et la politique courante : texte,
page, ligne et métadonnées sont comparés. `note_indexed` et la recherche appliquent
cette même comparaison intégrale sur un snapshot SQLite cohérent, avec des candidats
et des lectures de chunks bornés. Pour le rejeu, `note_indexed` reçoit aussi
`expected_identity` : le fichier courant, le document et tous les chunks doivent
correspondre à cette identité préparée, puis une seconde lecture confirme le même
instantané de note. Indexer une note substituée puis restaurer l'originale ne peut
donc plus produire un succès ; l'index divergent retourne `INDEX_UNCONFIRMED`.
Tout chunk absent, supplémentaire, dupliqué ou altéré invalide la note ; une
métadonnée JSON malformée est ignorée sans interrompre les autres résultats.
Une simple absence d'exception dans `build_index` ne suffit pas.
Dans les sorties, `false` signifie « non confirmé » et non nécessairement « absent »,
notamment après une erreur d'E/S.

Le chemin rapide de `build_index` ne réutilise une note que si son document et tous
ses chunks sont exactement valides. Sinon, la reconstruction supprime et réinsère
ses chunks, même lorsque le digest du fichier est inchangé. Les notes sont lues dans
un instantané borné ouvert sans suivi de lien et avec `O_NONBLOCK` lorsque disponible,
puis `fstat` exige un fichier régulier : un FIFO ou un autre fichier non régulier est
refusé sans attente bloquante pendant la lecture comme pendant la reconstruction.

La vérification et l'annonce du résultat sont effectuées sous le `worker_lock` :
un second worker ne peut pas modifier l'index entre le contrôle et l'annonce.
Le code de sortie est fixé avec le verdict ; une erreur de libération ultérieure
ne produit pas de second verdict contradictoire.

| `persistence` | Code | `note_stored` | `note_indexed` | Signification |
| --- | ---: | --- | --- | --- |
| `DRY_RUN` | 0 | false | false | Rejeu sans écriture |
| `STORED_AND_INDEXED` | 0 | true | true | Note enregistrée et index courant vérifié |
| `NO_RECEIPTS` | 2 | false | false | Aucun reçu à persister |
| `REFUSED` | 2 | false | false | Scénario refusé, erreur `REPLAY_REFUSED` |
| `NOTE_FAILED` | 2 | false | false | Persistance non confirmée, erreur `NOTE_PERSISTENCE_FAILED` |
| `NOTE_IDENTITY_CHANGED` | 2 | true | false | Identité de la note divergente, erreur `NOTE_IDENTITY_CHANGED` |
| `INDEX_FAILED` | 2 | true | false | Note enregistrée, indexation en erreur `INDEX_FAILED` |
| `INDEX_UNCONFIRMED` | 2 | true | false | Note enregistrée mais index non prouvé, erreur `NOTE_NOT_INDEXED` |

Seul `STORED_AND_INDEXED` avec les deux indicateurs à `true` annonce un succès
d'écriture complet. Les erreurs de rejeu, de persistance et d'indexation sont
remplacées par des codes génériques, y compris pour `sqlite3.Error` : le contenu
du scénario et les messages d'exception ne sont pas recopiés. La sortie reste
assainie, sans plan, passages, sources brutes, journal brut ou `call_id`.

Ces commandes restent des replays synthétiques locaux. Elles n'ajoutent aucun
fetch Web, modèle, service, coût ou qualification E02/Fedora/B580/humaine.

## Consolidation des reçus persistants — lot 1

**A02 — contrat à la relecture.** Chaque reçu persistant est validé avec
`_validated_source`, après retrait de l'ancien `citation_status` stocké. URL, date
avec fuseau, longueur du passage, champs facultatifs et déclarations sont donc
soumis au même contrat qu'à l'enregistrement. Les rapports de couverture,
d'indépendance, de contradictions et d'appels sont calculés sur ces reçus validés,
pas sur le JSON brut. Un reçu invalide est réduit à `{"citation_status": "INVALID"}` :
aucun objet imbriqué ou contenu indésirable n'est recopié dans les résultats. Les
anciennes notes légitimes, les reçus sans passage `NOT_VERIFIED` et les distinctions
entre rapports sont conservés. `HASH_MATCHED_NOT_FETCH_VERIFIED` signale seulement
une correspondance de hash, jamais une consultation Web réelle.

**A03 — comparaison canonique des URL.** `canonical_source_url` est utilisé par
`research_independence` et `research_contradictions`. La casse du schéma et de l'hôte
est neutralisée, les fragments supprimés et les ports 80/HTTP et 443/HTTPS traités
comme absents. Les chemins, leurs casse et slash finaux, les paramètres et les ports
non par défaut restent distincts. Cette canonicalisation sert uniquement aux
comparaisons : les URL originales restent affichées sans réécriture. Les groupes et
positions divergentes sur une même URL canonique sont refusés ou invalident les
rapports persistants. Cela ne prouve toujours pas une indépendance éditoriale réelle.

**A04 — fraîcheur conservative.** Lorsque des reçus sont identiques selon les champs
de déduplication, leur `accessed_at` le plus ancien est conservé, quel que soit leur
ordre. La même règle s'applique à l'enregistrement direct et au rejeu synthétique :
un doublon ancien rend la note périmée même s'il arrive après un reçu récent, tandis
que des reçus réellement récents restent non périmés. Le nombre de reçus dédupliqués,
les appels déclarés et les budgets ne changent pas.

**A06 — expiration invalide.** Une valeur `expires_at` absente ou une date ISO avec
fuseau valide conserve le comportement existant. Une valeur invalide ou sans fuseau
est signalée dans `index-status.json` par `skipped.reason="expires_at invalide"` ;
la note concernée n'est pas indexée. La recherche ignore également cette note dans
un ancien index au lieu de lever `ValueError` ou `TypeError`, et continue de retourner
les autres notes valides.

**CA-568-01 — plan persistant invalide.** `validate_plan` contrôle la structure du
plan avant tout appel à `_validated_source`, qui reçoit ensuite uniquement le plan
normalisé. Un plan invalide ne provoque donc pas de `KeyError` dans les validateurs
de reçus : les sources exposées sont réduites à `{"citation_status": "INVALID"}`,
les rapports présents deviennent `INVALID` et les autres notes valides restent
indexées et consultables.

**CA-568-02 — chemin racine canonique.** Un chemin HTTP(S) vide est comparé comme
`/`. Ainsi, `https://docs.test` et `https://docs.test/` ne peuvent pas porter des
déclarations divergentes, à l'enregistrement comme à la relecture. Les distinctions
entre `/a` et `/a/`, la casse des chemins, les paramètres et les ports non standards
restent significatives ; les URL originales affichées ne sont pas réécrites.

**CA-568-03 — collection de sources persistante.** La relecture réapplique
`notes.max_sources` et refuse une note de recherche dont la collection est vide.
Une collection hors contrat est réduite à une marque `INVALID` minimale au lieu
d'exposer des reçus apparemment valides. Une décision sans source conserve une
liste vide et une ancienne note de recherche légitime sans reçu conserve
`NOT_VERIFIED`.

## Recherche croisée avec le dernier snapshot GitHub approuvé

Pour les projets longs, un import GitHub initial peut devenir obsolète après
l'enregistrement d'un nouveau commit via
[`clawfedora-github-refresh`](GITHUB_SNAPSHOT_REFRESH.md).

Le moteur local distingue maintenant :
- les sources documentaires **initiales** de l'index FTS5 (dont les
  pages Notion importées en privé et les décisions datées) ;
- les fichiers textuels de la **dernière révision GitHub vérifiée**,
  conservés avec leurs SHA complets et leurs empreintes.

La recherche croisée `clawfedora.project_retrieval.retrieve` lit le
snapshot **déjà téléchargé et approuvé**, sans appel réseau et sans modifier
l'index FTS5, les tâches ou les pages Notion. Une version GitHub remplacée
ne consomme plus de place parmi les résultats : l'exclusion intervient
**avant** la sélection des meilleurs extraits FTS5. Cela évite que plusieurs
extraits du vieux code masquent une documentation Notion encore pertinente.

Les quatre résultats maximum privilégient des **fichiers distincts**
et conservent leurs chemins, lignes, empreintes, provenance et SHA GitHub.
La limite globale reste de 4 000 caractères, et chaque extrait est réduit
à 700 caractères dans ce mode pour rendre visibles plusieurs sources.

### Utilisation

~~~bash
# Recherche locale : aucune synchronisation distante, aucune opération cloud.
clawfedora-source-search --project-id opsdesk \
  --query "Terraform Ansible configuration réseau"

# Rechercher uniquement dans l'index de départ, sans révision GitHub.
clawfedora-source-search --project-id opsdesk \
  --query "ancien état du projet" --initial-only
~~~

Dans le **chat de l'Atelier**, un fil lié au projet reçoit aussi ces passages
croisés avec sa réponse pédagogique. Tout reste sur le PC : aucun modèle
cloud n'existe.

Il n'y a **aucune recherche transversale entre plusieurs projets** :
un projet GitHub public et un projet Notion privé séparés ne sont pas
fusionnés en coulisse. Pour croiser leurs sources, elles doivent avoir été
importées explicitement dans **le même projet local**, dans le respect de
la politique de sources figées à l'entrée. Aucun connecteur Notion ou
GitHub n'est interrogé lors d'une question.

Un extrait trouvé est une piste documentaire, **pas une exécution Terraform,
une CI vérifiée ou une preuve de compétence**. Les tests vérifient sur
corpus synthétiques les références, la séparation cloud et le signalement
de la corruption ; la pertinence pédagogique finale sur OpsDesk est à
qualifier sur une véritable installation Fedora.

### Recette de qualification reproductible

La commande `clawfedora-retrieval-acceptance` mesure, sur un corpus de questions
adaptées au projet, la couverture documentaire, la diversité des fichiers,
la stabilité des citations et le respect de la version GitHub courante.
Elle ne publie pas les extraits privés et ne modifie pas l'index local.

Voir la [procédure de qualification sous Fedora](QUALIFICATION_RECHERCHE_LOCALE.md)
et son [fichier de scénarios personnalisable](exemples/recette-recherche-opsdesk.example.json).
Une CI verte ne remplace pas l'observation sur la machine Fedora.

## Ce que la recherche ne prouve pas

- Une correspondance textuelle n'est **pas** une validation du sens ou de
  la justesse des documents ;
- l'index ne garantit pas de lire **toutes** les sources utiles (documents
  limités, formats pris en charge, PDF textuels jusqu'à 20 pages) ;
- le nombre de candidats est borné (au plus 128) ; un document très mal classé
  peut donc rester absent malgré la diversification ;
- aucune affirmation de l'agent ne devient une preuve de CI, un test Terraform
  ou un déploiement réel ;
- **la recherche reste sur le PC**, comme l'inférence.

## Portée pour les explications pédagogiques

La recherche SQLite FTS5 fournit **jusqu'à quatre passages et 4 000 caractères au total**, avec chemins, pages et lignes. Elle aide à retrouver une preuve dans les documents d'un projet ; elle ne constitue ni une mémoire automatique de conversation ni une recherche sémantique garantie. Pour continuer d'une séance à l'autre, l'utilisateur enregistre **volontairement** les acquis utiles dans sa [fiche mentor](fiches/05-apprendre.md). Pour une revue d'exactitude, confronter les citations aux sources et ne pas confondre un extrait trouvé avec un test technique.

## Comment qualifier la pertinence, à la fin

Préparer plusieurs mini-corpus synthétiques avec une question attendue,
des documents pertinents et du bruit répétitif. Mesurer : couverture des
sources pertinentes dans les quatre résultats, justesse des chemins/pages,
taux de citations réellement correspondantes, stabilité après réindexation,
latence et taille de contexte.

La CI ne vérifie aujourd'hui que des corpus de tests synthétiques et le
respect des limites. Ce n'est **pas encore un benchmark de réponse des modèles**.
