# G11 — Gestion des changements et cohérence documentaire

[← Documentation](README.md) · [Mesures](validation/G11_MESURES_IMPACT.md) · [Matrice d'essais](validation/G11_MATRICE_QUALIFICATION.md) · [Programme Excellence](PROGRAMME_CLAWFEDORA_EXCELLENCE.md)

**Lot G11-0, 27 décembre 2026. Étude seule : aucun code, aucun droit, aucune configuration ne change.** Référence analysée : `ce03b5c858b061f18aafc9160121d901523798ff`.

**Révision du 27 décembre 2026, après le contre-audit de ChatGPT** (CA-600-01 à 03). L'orientation générale et les corrections sont validées. Le même jour, Mathias a **remplacé D1** : le logiciel est terminé et qualifié avant toute réception sur le PC. D2 à D4 ne changent pas.

> Aucune modification validée ne doit pouvoir être considérée comme entièrement clôturée tant que ses conséquences documentaires identifiées n'ont pas été traitées, vérifiées ou explicitement acceptées.

Dans ce document : **CODE** = lu dans le code ; **MESURÉ** = essayé ici, sur des copies ; **DOC** = lu dans la documentation d'OpenClaw 2026.12.21 ; **PROPOSÉ** = n'existe pas. Rien n'a été essayé sur le PC : `NOT_RUN`.

## 1. Résumé exécutif

**Le besoin est réel et la plupart des briques existent.** ClawFedora sait déjà lire un dépôt à un commit exact, comparer deux commits, vérifier des liens et des versions, produire les formats, demander un code d'approbation et garder un reçu. Il manque **le fil qui les relie** : rien ne garde la liste des conséquences d'un changement jusqu'à ce que chacune soit traitée.

**Architecture proposée : un « dossier de changement ».** Un fichier JSON local, dans le projet ClawFedora, qui regroupe les changements jusqu'à sa clôture. Il va d'une référence de départ à une référence d'arrivée, liste les documents à revoir avec la raison, et ne se clôt que lorsque chaque ligne a une décision **encore valable**. Les outils actuels font le travail ; le dossier en garde la trace.

**Trois constats changent le plan de départ** ([mesures](validation/G11_MESURES_IMPACT.md)) :

1. Sur l'historique réel d'OpsDesk, le moteur actuel ne retrouve que **34 %** des documents modifiés avec le code. Il ignore aussi les gros documents sans le dire.
2. Un graphe qui suit les liens de proche en proche désigne **34 ou 35 documents sur 46** pour chacun des quatre fichiers essayés. Il ne trie rien. L'historique Git est un meilleur complément, sans être complet.
3. Les agents travaillent sur la copie **initiale** du dépôt, même après une actualisation. Une mise à jour demande donc une mission neuve sur le bon commit.

**Trois règles ajoutées après le contre-audit :**

- une décision est liée à ce qui l'a justifiée ; si la source change, elle est à revoir, même si le document n'a pas bougé (§15) ;
- l'analyse part **seule** après chaque livraison validée et chaque nouveau commit connu, sans modèle et sans publier (§14) ;
- le repérage est jugé sur un jeu de cas annotés d'avance, pas seulement sur l'historique ([jeu de référence](validation/G11_MATRICE_QUALIFICATION.md#jeu-de-référence)).

**Sans nouvelle dépendance, service, agent ou modèle.** Quatre lots de code au lieu de cinq, puis la qualification. Une seule commande nouvelle au lieu de huit.

**Quand :** dès maintenant, lot par lot, sans attendre le PC (D1). La réception physique E00 vient après le gel du candidat complet.

**Avis : `GO_ARCHITECTURE_WITH_RESERVATIONS`.** Les réserves sont au §30.

## 2. Besoin et objectifs

Quand une décision change, plusieurs supports deviennent faux sans que rien ne le signale : une procédure, un schéma, une page Notion, un dossier Word. Mathias doit aujourd'hui s'en souvenir.

| Objectif | Ce que cela veut dire |
| --- | --- |
| Repérer | Lister ce qui est touché, avec la raison de chaque ligne |
| Ne rien cacher | Dire ce qui n'a pas été lu, et pourquoi |
| Préparer | Proposer les nouvelles versions, sans rien publier |
| Décider | Mathias accepte, refuse, reporte ou garde une différence |
| Vérifier | Relire la destination après publication, et revoir une décision dont la source a changé |
| Déclencher | Lancer l'analyse sans que Mathias ait à y penser |
| Clore | Refuser la clôture tant qu'une ligne reste ouverte |

Hors objectif : synchroniser tout automatiquement, garantir qu'aucun document n'a été oublié, ou modifier une infrastructure à partir d'un texte.

## 3. Inventaire de l'existant

États : `EXISTING_REUSABLE`, `EXISTING_TO_EXTEND`, `EXISTING_INCOMPLETE`, `MISSING`, `REDUNDANT`, `NOT_REQUIRED`, `REQUIRES_PHYSICAL_VALIDATION`. Les modules sont dans `src/clawfedora/`, les tests dans `tests/`.

| Capacité | Implémentation | Tests | Preuves | Limites | Réutilisation |
| --- | --- | --- | --- | --- | --- |
| Repérer les documents qui citent un fichier | `document_impact.py`, outil `clawfedora_impact` (4 rôles) | `test_v26_method_tools.py` | CI, MESURÉ | Au moment de l'étude : Markdown seul, sans suite ni version, omissions muettes, 350 documents. [Étendu en G11-1B](validation/G11_1B_RESULTATS.md) | `EXISTING_TO_EXTEND` |
| Comparer deux commits d'un dépôt | `github_refresh.py` | `test_github_refresh.py` | CI, réseau simulé | Pas de renommage ; en ligne de commande seulement | `EXISTING_TO_EXTEND` |
| Déclarer une source et ses copies | `github_document_coherence.py`, `.github/clawfedora-doc-contract.json` | `test_github_document_coherence.py` | CI, MESURÉ (7 règles) | Versions et chemins ; ne lit pas un `Dockerfile` ni une phrase | `EXISTING_TO_EXTEND` |
| Vérifier liens et ancres à un commit | `github_document_links.py` | `test_github_document_*.py` | CI, MESURÉ sur OpsDesk | Markdown ; liens externes non suivis | `EXISTING_REUSABLE` |
| Vérifier qu'une correction est arrivée | `github_document_verification.py` | `test_github_document_verification.py` | CI | GitHub, corrections texte | `EXISTING_REUSABLE` |
| Comparer des faits GitHub et Notion | `editorial_coherence.py` | `test_editorial_coherence.py` | CI | Phrases marquées à la main, 24 fichiers | `EXISTING_REUSABLE` |
| Comparer les sorties d'une même source | `document_coherence.py` | `test_document_coherence.py` | CI | Documents produits par ClawFedora | `EXISTING_REUSABLE` |
| Suivre la source d'une page Notion copiée | `notion_source_truth.py` | `test_notion_source_truth.py` | CI | Déclarations en ligne de commande | `EXISTING_REUSABLE` |
| Comparer deux états de Notion | `notion_inventory_diff.py`, `notion_non_regression.py` | `test_notion_native_inventory.py`, `test_notion_non_regression.py` | CI, faux Notion | Relevés choisis par l'opérateur | `EXISTING_REUSABLE` |
| Refaire les tâches touchées par une révision | `project_revision.py` | `test_project_revision.py` | CI, candidat | Suit les tâches, pas les documents ; possible sur un projet terminé | `EXISTING_REUSABLE` |
| Conduire une mission | `project_engine.py`, `project_worker.py`, `native_missions.py` | suites projet | CI, candidat | 1 à 4 tâches par plan proposé, 2 essais par tâche | `EXISTING_REUSABLE` |
| Approuver par un code | `chat_approvals.py` | `test_chat_approvals.py` | CI, candidat | Une opération, 15 minutes, un seul usage | `EXISTING_REUSABLE`, puis `EXISTING_TO_EXTEND` |
| Ouvrir une PR brouillon | `github_pr.py`, `project_work_pr.py`, `/depot` | `test_github_pr.py`, `test_project_work_pr.py` | CI, faux GitHub | Texte seul ; ni suppression, ni déplacement, ni workflow | `EXISTING_INCOMPLETE` |
| Modifier Notion | `notion_write.py`, `notion_batch.py`, `/page` | suites Notion | CI, faux Notion | 1 bloc dans OpenClaw, 5 en ligne de commande | `EXISTING_REUSABLE` |
| Garder un reçu d'opération | `native_remote.py`, `context/remote-operations` | `test_native_remote.py` | CI, candidat | Par opération, non relié à un changement | `EXISTING_TO_EXTEND` |
| Relire la destination | `notion_write.py` (relecture du bloc), `github_document_verification.py` | mêmes suites | CI | Manuel côté GitHub | `EXISTING_TO_EXTEND` |
| Produire Word, PDF, ODT, PowerPoint, Excel | `document_exports.py`, `document_assembly.py`, `presentation_documents.py`, `spreadsheet_documents.py` | suites G03, Atlas | CI ; Office réel `NOT_RUN` | Crée des fichiers neufs | `EXISTING_REUSABLE`, `REQUIRES_PHYSICAL_VALIDATION` |
| Modifier un Word ou un PowerPoint existant | — | — | — | Aucun code n'ouvre un fichier existant pour le modifier. Prévu en E05 | `MISSING` |
| Modifier un schéma Draw.io fait à la main | `drawio.py` crée et contrôle ; `drawio_native_export.py` exporte | suites Draw.io | CI | Aucune retouche ciblée conservant les positions | `MISSING` |
| Schémas Mermaid | — | — | Aucun dans OpsDesk | Signaler suffit (D2) ; aucun moteur de réécriture | `NOT_REQUIRED` |
| Séparer public et privé | `public_boundary.py`, `github_document_boundaries.py` | `test_public_boundary.py` | CI | Signaux de texte, pas une preuve | `EXISTING_REUSABLE` |
| Reprendre un projet ancien | `project_resume.py`, `/reprise` | recette de continuité | CI, candidat | Ne dit pas depuis quand GitHub n'a pas été lu | `EXISTING_TO_EXTEND` |
| Sauvegarder et restaurer | `lifecycle.py` | suites de sauvegarde | CI ; PC `NOT_RUN` | Le dossier de projet y est déjà inclus | `EXISTING_REUSABLE`, `REQUIRES_PHYSICAL_VALIDATION` |
| Suivre un changement jusqu'à sa clôture | — | — | — | Rien ne relie ces briques | `MISSING` |
| Suivre plusieurs publications d'un même changement | — | — | — | Pas d'état par destination | `MISSING` |

Trois outils répondent déjà « impact », chacun à sa question : `document_impact` (documents), `project_revision.impact` (tâches), `github_refresh._affected` (jalons et preuves à revoir, en bloc). Le dernier est trop grossier : `REDUNDANT` une fois G11-1 livré. Les quatre contrôles de cohérence se recoupent en partie, mais lisent des sources différentes. **Ne pas les fusionner** : G11 lit leurs rapports.

## 4. Capacités réutilisables

Le chemin complet existe presque déjà. Avec les commandes d'aujourd'hui, dans une conversation neuve :

1. `/creer`, puis `/depot lire propriétaire/dépôt SHA` : le projet reçoit le dépôt au bon commit.
2. `/analyser`, `/planifier`, `/lancer`, `/auditer`, `/relire`, `/livrer` : les agents préparent et l'Auditeur contrôle.
3. `/depot livrables …` : une PR brouillon, après lecture complète et code.
4. `/page modifier …` : un bloc Notion, après comparaison et code.

Il manque la liste de départ, le lien entre ces étapes, l'état par destination et la clôture. **C'est cela, G11.**

## 5. Écarts et limites

| N° | Écart | Origine | Traité en |
| --- | --- | --- | --- |
| 1 | Le moteur ignore les documents trop gros sans le dire | MESURÉ | G11-1 |
| 2 | Il refuse tout au-delà de 350 documents. Ce dépôt en a 325 avant cette étude | MESURÉ | G11-1 |
| 3 | Il ne regarde que le Markdown : ni `compose.yaml`, ni workflow, ni Draw.io | CODE | G11-1 |
| 4 | Un déplacement est vu comme une suppression et un ajout | MESURÉ | G11-1 |
| 5 | L'appelant doit fournir lui-même la liste des fichiers modifiés | CODE | G11-1 |
| 6 | Aucun résultat n'est conservé d'une fois à l'autre | CODE | G11-2 |
| 7 | Après une actualisation, la recherche lit la nouvelle version, mais le worker garde l'ancienne (`INITIAL_INTAKE_UNCHANGED`) | CODE | G11-3, par une mission neuve |
| 8 | L'actualisation d'un dépôt n'a pas de commande dans OpenClaw | CODE | G11-2 |
| 9 | Une page Notion ne s'actualise pas dans un projet analysé | CODE | G11-4 |
| 10 | Une PR ne peut ni supprimer, ni déplacer, ni porter un PDF ou une image PNG | CODE | Signalé, geste manuel |
| 11 | Aucun fichier Office ni schéma existant n'est retouché | CODE | E05, hors G11 |
| 12 | Un dépôt de plus de 240 fichiers texte ne s'importe pas | MESURÉ | G11-3, import partiel déclaré |
| 13 | Aucun point du code ne lance une analyse après une livraison | CODE | G11-2 |
| 14 | Le plan d'écriture Notion garde l'empreinte de l'ancien texte, pas le texte | CODE | G11-4 |
| 15 | Aucun export d'un projet seul : seule la sauvegarde complète existe | CODE | G11-2, pour la carte et les dossiers |

## 6. Architecture actuelle

Le mandat G11-0 demande des schémas Mermaid. Pour les schémas personnalisés, Draw.io et SVG restent la règle (D2).

```mermaid
flowchart LR
  M[Mathias] --> UI[Control UI ou terminal OpenClaw]
  UI -->|commandes sans modèle| N[native_missions<br/>native_integrations<br/>native_remote]
  UI -->|question| G[Gateway : une réponse à la fois]
  G --> O[Ollama, trois modèles]
  N --> W[Worker ClawFedora]
  W --> G
  W --> P[(Projet : sources figées,<br/>plan, livrables, reçus)]
  N -->|après un code| R[GitHub ou Notion]
  subgraph L[Outils séparés, surtout en ligne de commande]
    I[document_impact]
    F[github_refresh]
    C[contrat documentaire]
    V[liens, cohérence, vérification]
  end
  P -.->|l'opérateur fait le lien| L
```

## 7. Architecture cible

```mermaid
flowchart TD
  V[Livraison validée ou<br/>nouveau commit connu] ==>|automatique| A[Références de départ<br/>et d'arrivée]
  A --> B[1. Différences<br/>sans modèle]
  K[(Carte documentaire<br/>quelques règles)] --> C
  H[Historique Git<br/>si un clone existe] --> C
  B --> C[2. Repérage avec raisons<br/>sans modèle]
  C --> D[(3. Dossier de changement)]
  S[Rôle : suggestion] -.->|à confirmer| D
  D --> E{4. Mathias classe<br/>chaque ligne}
  E -->|à actualiser| F[5. Mission neuve<br/>sur le commit d'arrivée]
  F --> G[6. Audit indépendant]
  G --> T[7. Aperçu exact et code<br/>par destination]
  T --> U[Outils actuels :<br/>PR brouillon, bloc Notion, fichier local]
  U --> X[8. Relecture de la destination]
  X --> D
  E -->|sans objet, différence voulue, report| D
  D --> Z{9. Toutes les lignes<br/>ont une fin ?}
  Z -->|oui| Y[Clôture, ou clôture<br/>avec réserves]
  Y -.->|nouvelle référence| V
  Z -->|non| E
```

Quatre éléments **PROPOSÉS**, tous locaux :

| Élément | Rôle | Forme |
| --- | --- | --- |
| Repérage étendu | Étapes 1 et 2 | Extension de `document_impact.py` et de `github_refresh.py` |
| Dossier de changement | Étapes 3, 4 et 9 | `context/changes/<identifiant>.json` dans le projet |
| Carte documentaire | Ce que le calcul ne devine pas | Extension du contrat existant, plus une partie privée locale |
| Suivi des destinations | Étapes 7 et 8 | Lignes du dossier, reliées aux reçus actuels |

## 8. Schémas techniques

Les §6 et §7 montrent les composants. Le §15 montre les états d'une ligne, le §16 l'échange d'approbation. Aucun autre schéma n'est utile à la décision.

## 9. Responsabilités

| Composant | Décide | Ne fait jamais |
| --- | --- | --- |
| Mathias | Classement, approbations, clôture, fusion des PR | — |
| Repérage (Python) | La liste et sa raison | Dire qu'un document est faux |
| Dossier de changement (Python) | Si une décision tient encore, et si la clôture est possible | Approuver ou publier |
| Agents | Rien : ils proposent des textes et des suggestions | Fermer une ligne, publier, modifier la carte |
| Auditeur | Un verdict sur le travail d'un autre rôle | Corriger ce qu'il audite |
| Outils GitHub et Notion actuels | S'ils acceptent l'envoi | Réessayer seuls |
| OpenClaw | L'affichage et la conversation | Garder l'état officiel |

## 10. Modèle de données

Un dossier est un fichier lisible, écrit d'un seul bloc comme les autres fichiers du projet.

```json
{
  "schema": 1,
  "id": "chg-2027-02-03-supervision",
  "project_id": "opsdesk",
  "title": "Nouvelle architecture de supervision",
  "level": "structurant",
  "source": {
    "repository": "propriétaire/dépôt",
    "base": {"commit": "<SHA>"},
    "target": {"commit": "<SHA>", "delivery": "<empreinte de la livraison>"}
  },
  "opened_by": "livraison",
  "changes": [{"path": "compose.yaml", "change": "modified"}],
  "coverage": {
    "read": 178, "not_read": [{"path": "docs/presentation.png", "reason": "binaire"}],
    "git_history": "used", "notion": "not_checked"
  },
  "items": [{
    "id": "i-03", "target": "docs/exploitation-day2.md",
    "reasons": [{"kind": "OBSERVED", "source": "compose.yaml", "line": 41}],
    "decision": {
      "state": "VERIFIE", "at": "<date>", "note": "",
      "proof": "context/remote-operations/<reçu>.json",
      "context": {
        "document": "<empreinte du document vérifié>",
        "sources": {"compose.yaml": "<empreinte>", "postgres-version": "17"},
        "rules": {"postgres-version": "<empreinte de la règle>"},
        "reasons": ["OBSERVED:compose.yaml", "DECLARED:postgres-version"],
        "scope": "commit <SHA>, fichier entier"
      }
    },
    "mission": "opsdesk-maj-supervision",
    "destinations": [{"to": "github:docs/exploitation-day2.md", "state": "VERIFIEE",
                      "proposal_sha256": "<empreinte>",
                      "receipt": "context/remote-operations/<reçu>.json"}]
  }],
  "history": [{"at": "<date>", "by": "operator", "action": "classer", "item": "i-03",
               "previous": null}],
  "closed": null
}
```

Règles :

- **Le contexte d'une décision** (`context`) garde seulement ce qui a servi à la prendre : empreinte du document, valeur ou empreinte de chaque source, règle et raisons. Pas de copie de contenu. Le §15 dit quand il périme.
- Chaque source garde l'empreinte de son fichier. Une règle ajoute la **valeur** suivie (« 17 »), ou remplace l'empreinte par elle si Mathias l'a déclaré (§15).
- Les raisons sont comparées sans numéro de ligne ni statistique : un paragraphe déplacé ne périme rien.
- L'état du dossier est **calculé** à partir de ses lignes, jamais saisi. Il ne peut donc pas mentir sur elles.
- L'historique s'allonge et ne se réécrit pas. Une décision remplacée y reste entière, avec son contexte.
- Aucun contenu ni jeton : des chemins, des empreintes, des identifiants. Une valeur jugée sensible est gardée en empreinte.
- **Un seul dossier ouvert** par projet et par dépôt. Les changements suivants s'y ajoutent.
- Limites de départ proposées : 200 lignes par dossier, 100 dossiers par projet. Au-delà, un refus clair, jamais une coupe muette.

**Pourquoi des fichiers et non une base.** SQLite est déjà employé pour la recherche. Il n'apporterait rien ici : quelques dizaines de dossiers par projet, un seul écrivain, et un fichier JSON se sauvegarde, se compare et se répare à la main.

## 11. Sources de vérité

| Information | Fait autorité | Les autres supports |
| --- | --- | --- |
| Code, configuration, versions, ports | GitHub, au commit fusionné | Copient ou renvoient |
| Décision d'architecture | ADR dans GitHub | Résument et renvoient |
| État réel des machines | Preuve datée sur la cible | Ni GitHub ni Notion ne le prouvent |
| Procédure technique | GitHub | Notion explique, sans autorité technique |
| Cours, exercices, progression, notes | Notion | Jamais recopiés dans GitHub |
| Adresses et vue détaillée | Notion privé ou document local | Interdits dans GitHub public |
| Schéma | Fichier `.drawio` | Le SVG et le PNG en découlent |
| Dossier produit (PDF, Word…) | Source Markdown ou JSON de l'édition | Le fichier rendu en découle |
| Document enrichi à la main | Le fichier lui-même | La source ne l'écrase plus |
| Avancement | `STATUS.md` du projet | Renvoient |

### Faut-il un manifeste ?

**Oui, mais un seul, court et facultatif.** Pas quatre fichiers YAML. Le dépôt a déjà un contrat (`.github/clawfedora-doc-contract.json`), testé et utilisé par la CI. G11 lui ajoute un seul type de règle :

```json
{"id": "supervision", "kind": "review",
 "when": ["compose.yaml", "monitoring/**"],
 "review": ["docs/exploitation-day2.md", "docs/diagrams/architecture-globale-v3.drawio"]}
```

| Partie | Emplacement | Contenu |
| --- | --- | --- |
| Publique, si le projet l'adopte | Contrat du dépôt | Relations entre fichiers versionnés |
| Privée | `context/documentary-map.json` du projet, hors Git | Pages Notion, livrables locaux, différences voulues. Pour OpsDesk, toute la carte (D3) |

Une relation peut aussi être **stricte** (`"strict": true`) : ses documents ne peuvent pas être acceptés sans vérification.

- **Les dépendances explicites sont conservées.** Une règle relie des éléments qui dépendent vraiment l'un de l'autre, même sans lien écrit. Seule la propagation générale est écartée.
- **Au plus 40 règles**, la limite actuelle. Une règle vise un dossier entier. Si 40 ne suffisent pas, la documentation est trop dispersée.
- **On n'écrit que ce que le calcul rate.** Un lien déjà présent ne se déclare pas.
- **Tout démarre sans carte.** Après chaque dossier clos, le système propose une règle si une ligne a été ajoutée à la main. Mathias accepte ou non.
- Une règle qui vise un fichier disparu est une erreur visible.

### Cas particuliers

| Cas | Réponse |
| --- | --- |
| Projet ancien ou sans carte | Repérage par liens et historique ; couverture affichée |
| Projet incomplet | « Non lu » listé, jamais « à jour » |
| Fichier déplacé | Même contenu : relié sûrement. Contenu voisin : proposé, à confirmer |
| Fichier supprimé | Les liens vers lui sont des contradictions démontrées. Une simple mention est à relire maintenant, sans être affirmée ([G11-6-FINAL-01](validation/G11_6_RESULTATS.md#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve), à valider par Mathias) |
| Composant partagé | Chaque projet a son dossier ; aucun mélange entre projets |
| Dépendances en boucle | Un seul niveau de suite, chaque document une seule fois : la boucle n'a pas d'effet |
| Source externe absente | `NON_VERIFIABLE` : bloque la clôture ordinaire. Un accord écrit permet une clôture **avec réserves** (§15) |
| Document en partie généré | Zones générées marquées ; le reste intouchable |

## 12. Gestion des dépendances

**Pas de graphe général, mais des dépendances déclarées.** La [mesure](validation/G11_MESURES_IMPACT.md#3-rejeu-de-lhistorique) est nette : suivre les liens de proche en proche désigne presque tout. Le repérage reste une liste de raisons, recalculée à chaque fois et jamais entretenue.

| Classe | Signification | Exemple | Certitude |
| --- | --- | --- | --- |
| `CONTRADICTION` | Deux valeurs déclarées diffèrent, ou un lien est cassé | Contrat : 17 contre 18 | Démontrée |
| `OBSERVED` | Le document cite le fichier | Lien, chemin exact | Citation certaine, conséquence non |
| `DECLARED` | Une règle de la carte le dit | Supervision → exploitation | Choix de Mathias |
| `COMPUTED` | Un calcul le suggère | Valeur retirée encore écrite ; fichiers souvent modifiés ensemble ; `.drawio` et `.svg` | Indice, avec son calcul |
| `SUGGESTED` | Un agent le suppose | « Le cours parle aussi de Prometheus » | Hypothèse, toujours affichée comme telle |
| `NOT_CHECKED` | Source non lue | Notion, binaire, trop gros | Aucune |

Les dix étapes demandées :

1. **Détecter** les fichiers modifiés entre deux commits.
2. **Version de base** : la référence d'arrivée du dernier dossier clos, ou le commit importé.
3. **Version d'arrivée** : un commit exact ou une livraison identifiée par son empreinte, jamais « main ».
4. **Conséquences directes** : `CONTRADICTION`, `OBSERVED`, `DECLARED`.
5. **Conséquences indirectes** : `COMPUTED`, et **un seul** niveau pour les paires source et rendu.
6. **Écarter** : archives, preuves datées et journal ne sont jamais proposés à la réécriture.
7. **Classer** par certitude, contradictions en tête.
8. **Plan** : seulement les lignes marquées « à actualiser ».
9. **Vérifier** : relancer les mêmes contrôles sur la nouvelle référence, et comparer le contexte de **chaque décision déjà prise**.
10. **Conserver** le dossier et ses preuves.

**Petite correction.** Si seuls des mots d'un document changent, sans valeur, lien, titre ni commande, le dossier est de niveau `mineur` : enregistré, sans mission ni régénération. Un PDF issu de ce document est signalé « source plus récente », sans plus.

## 13. Collaboration entre les sept agents

Aucun huitième agent. Aucune discussion libre entre agents : elle est coupée dans la configuration (`agentToAgent`), et doit le rester. Ils se transmettent des **fichiers contrôlés** par le worker.

| Rôle | Dans un changement | Appelé quand |
| --- | --- | --- |
| Mentor OPS | Explique le changement, propose le plan | Toujours |
| Architecte | Schémas, ADR, frontières | Architecture touchée |
| DevOps | Procédures, commandes, inventaires | Service ou exploitation touché |
| Sécurité | Effet sur les accès et les secrets | Accès, réseau ou secret touché |
| Recherche | Vérifie une version ou une source externe | Fait extérieur en jeu |
| Rédacteur | README, guides, fiches, présentations | Texte à reprendre |
| Auditeur | Verdict, sans rien modifier | Toujours, si une mission a tourné |

**Une mission de mise à jour est un projet ClawFedora neuf**, relié au dossier par son identifiant. Ses sources sont figées sur le commit d'arrivée. C'est la règle actuelle du dépôt (« créer un autre projet plutôt que modifier les fichiers approuvés »), et la seule façon d'éviter que le worker relise l'ancienne version sans toucher à son code.

### La bonne référence pour chaque mission

| Question | Règle |
| --- | --- |
| Départ et arrivée | Écrits dans la mission : dossier, lignes, référence de départ, commit d'arrivée |
| Sources de l'agent | Copie du dépôt au commit d'arrivée, plus la liste des différences. Jamais la copie du projet d'origine |
| Contrôle avant de commencer | Commit importé et empreintes des fichiers égaux à ceux du dossier. Sinon, refus |
| Livraison pas encore dans GitHub | Pas de mission : elle attend un commit exact, ou les fichiers sont joints un par un |
| Nouvelle version pendant la mission | La mission finit sur sa référence. Ensuite, le contexte des lignes est comparé |
| Contexte inchangé | Résultat utilisable ; l'aperçu de publication est refait sur la nouvelle base |
| Contexte changé | Résultat **obsolète** : gardé, non publiable, ligne à examiner |
| Verdict de l'Auditeur | Toujours écrit « pour le commit `<SHA>` », jamais « à jour » |

Les anciennes missions et leurs preuves ne sont pas modifiées.

Le dossier de mission demandé existe donc déjà presque entier : analyse, plan, tâches, sorties, preuves, verdict. G11 y joint l'extrait du dossier de changement comme source de la mission.

Limites reprises telles quelles : 1 à 4 tâches par plan, une à la fois, 2 essais par tâche, puis arrêt. Un changement qui touche douze documents fait donc trois missions. **C'est un garde-fou utile** : Mathias ne relira pas douze documents d'un coup.

Arrêt sans relance : essais épuisés, verdict négatif répété, source modifiée, pause demandée ou précision manquante.

## 14. Événements et déclencheurs

**Principe : l'analyse part seule quand une référence change. Ce qui n'a pas pu partir est rattrapé au prochain regard, et affiché en attendant.**

Le PC peut être éteint et le planificateur d'OpenClaw est coupé par décision. Il n'y a donc ni surveillance permanente, ni file d'attente.

### Ce qui lance l'analyse

| Événement | Point réel dans le produit | Comportement |
| --- | --- | --- |
| Édition ou sauvegarde d'un fichier | Aucun | Rien |
| **Livraison validée** (projet `COMPLETE`) | Existe : passage à `COMPLETE` après le code de `/livrer`, dans le processus détaché | **Analyse automatique**, juste après |
| Livraison sans fichier technique changé | Empreintes comparées aux sources du projet | Référence notée, aucun dossier |
| Mission en échec, en pause ou interrompue | Existe : le projet n'atteint pas `COMPLETE` | Pas d'analyse : rien n'est validé |
| **Nouveau commit connu** | Existe en ligne de commande (`github_refresh`) ; commande OpenClaw à ajouter | **Analyse automatique** après l'actualisation, demandée et approuvée par Mathias |
| Reprise d'un projet | Existe : `/reprise`, `/projet` | Contrôle local rapide ; rattrape l'analyse manquante |
| Publication préparée | Existe : `/depot`, `/page` | Rappelle les lignes ouvertes ; refuse une proposition obsolète |
| Page Notion modifiée ailleurs | Seulement à une lecture autorisée | Comparée à la dernière lecture |
| Demande manuelle | À ajouter : `/changement` | Analyse immédiate |

**Ce que ClawFedora ne peut pas voir.** Un changement fait ailleurs (éditeur, serveur, GitHub) reste inconnu tant qu'aucun commit n'a été lu. Lire GitHub demande un accord : l'écran affiche alors « dernier regard sur GitHub : date ». Une livraison validée n'est pas non plus la preuve qu'une machine a été modifiée.

### Comment

Le projet garde un **repère** : la dernière référence analysée. À chaque regard, si une référence connue est plus récente, une analyse est due. Ce calcul remplace une file d'événements, et il survit à un arrêt.

| Sujet | Règle |
| --- | --- |
| Référence | Un commit exact, ou l'empreinte du paquet livré (`aggregate_sha256`, déjà calculée) |
| Fichiers livrés sans chemin connu dans le dépôt | Ligne « emplacement à préciser », jamais devinée |
| Modifications non commitées | Hors analyse, et dit à l'écran si un clone est déclaré |
| Modèle, worker ou Ollama indisponible | Sans effet : l'analyse est du Python local |
| Verrou pris, disque plein, erreur | La livraison reste valide. « Analyse non réalisée » s'affiche, avec la raison ; reprise au prochain regard |
| Changements successifs | Ajoutés au dossier ouvert |
| Doublon | Même départ, même arrivée, même contenu, mêmes règles et même correspondance locale des livrables : même dossier, aucune écriture. Une carte locale modifiée est réanalysée même à commit identique, sans publication distante |
| Livraison puis commit identique | Empreintes égales : le commit complète la référence du dossier, sans second dossier |
| Redémarrage | Le repère n'avance qu'après l'écriture complète du dossier. Sinon, l'analyse est refaite |

**Pas de boucle.** Trois protections indépendantes :

1. aucune analyse ne lance une mission : c'est toujours Mathias ;
2. la livraison d'une mission de mise à jour actualise son dossier d'origine et n'en ouvre pas ;
3. un document identique au texte approuvé est « vérifié », pas « modifié ». Seule une contradiction démontrée, comme un lien cassé, peut encore ouvrir une ligne.

### Ce qui est automatique, ce qui ne l'est pas

| Automatique et local | Toujours sur décision de Mathias |
| --- | --- |
| Différences, dépendances, documents concernés, liens, contradictions | Publication GitHub ou Notion |
| Mise à jour de la liste et du contexte des décisions | Remplacement d'un livrable officiel, suppression |
| Plan proposé (quelles lignes ensemble, quel rôle) | Lancement d'une mission, action sur une infrastructure |
| Clôture d'un changement mineur sans conséquence repérée | Arbitrage entre deux sources, toute autre clôture |

### Autres déclencheurs examinés

| Déclencheur | Avis |
| --- | --- |
| CI d'une PR | Contrôles déterministes seuls, si le projet adopte le contrat |
| Hook Git local | Écarté : il modifierait les dépôts de Mathias. Le commit est vu au prochain regard |
| Surveillance des fichiers | Écartée : trop de bruit |
| Contrôle périodique | Plus tard : un rappel dans la veille de nuit facultative, jamais un agent |

## 15. Cycle de vie des modifications

```mermaid
stateDiagram-v2
  [*] --> A_EXAMINER
  A_EXAMINER --> SANS_OBJET : raison écrite
  A_EXAMINER --> A_ACTUALISER
  A_EXAMINER --> DIFFERENCE_VOULUE : raison écrite
  A_EXAMINER --> REPORTE : date et raison
  A_EXAMINER --> VERIFIE : relu, déjà juste
  A_EXAMINER --> NON_VERIFIABLE : source non lue
  NON_VERIFIABLE --> A_EXAMINER : source revenue
  NON_VERIFIABLE --> ACCEPTE_NON_VERIFIE : raison écrite
  A_ACTUALISER --> PROPOSE : mission et audit
  PROPOSE --> A_ACTUALISER : refus ou correction
  PROPOSE --> VERIFIE : destinations relues
  REPORTE --> A_EXAMINER : échéance
  state "Contexte changé" as CC
  SANS_OBJET --> CC
  DIFFERENCE_VOULUE --> CC
  ACCEPTE_NON_VERIFIE --> CC
  VERIFIE --> CC
  PROPOSE --> CC
  REPORTE --> CC
  CC --> A_EXAMINER : ancienne décision gardée
```

« Contexte changé » n'est pas un état enregistré : c'est la comparaison faite à chaque analyse.

### Quand une décision n'est plus valable

**Exemple.** PostgreSQL passe de 16 à 17, le README est corrigé et vérifié. Puis PostgreSQL passe à 18. Le README n'a pas bougé, mais sa vérification valait pour « 17 » : la ligne revient à examiner, avec « `postgres-version` : 17 → 18 ».

**Règle unique :** à chaque analyse, le contexte de chaque décision est recalculé et comparé. Une différence, et la ligne revient à `A_EXAMINER`, avec ce qui a changé. L'ancienne décision reste dans l'historique. Contexte identique : rien ne bouge, même après cent commits.

Le SHA du dépôt **ne fait pas partie** de la comparaison. Et l'on compare avec la décision, pas avec le départ du dossier : un retour de 17 à 16 est donc vu aussi.

| Ce qui change | Effet |
| --- | --- |
| 1. Le document | À examiner. Exception : il est devenu le texte approuvé, donc vérifié |
| 2. La source technique | À examiner, même si le document est identique |
| 3. Une valeur utilisée | À examiner. Si une règle suit cette valeur, la contradiction est démontrée |
| 4. Une dépendance déclarée | À examiner pour les seules lignes de cette règle |
| 5. La raison d'impact | À examiner |
| 6. Une source redevient lisible | À examiner, même si l'absence avait été acceptée |
| 7. Une contradiction apparaît | À examiner, en tête, même sur une différence voulue |
| 8. La destination | Proposition et approbation annulées pour cette destination ; les autres gardent leur résultat |
| 9. Une proposition approuvée ne vaut plus | Code refusé, proposition gardée comme obsolète |
| 10. Un déplacement sans autre changement | Décision suivie au nouveau chemin et notée. Un lien devenu faux rouvre la ligne |
| 11. Une dépendance disparaît | À examiner : le document parle peut-être d'un élément supprimé |
| 12. Une dépendance apparaît | Ligne créée ou rouverte |

Les six décisions suivent la même règle. Voici ce que chacune a de particulier :

| Décision | Particularité |
| --- | --- |
| `VERIFIE` | Vaut pour une référence écrite, jamais pour « maintenant » |
| `SANS_OBJET` | Tombe aussi : la nouvelle valeur, ou le nouveau texte, peut concerner le document |
| `DIFFERENCE_VOULUE` | L'écart accepté était entre deux valeurs précises. Tombe si l'un des deux côtés bouge |
| `ACCEPTE_NON_VERIFIE` | Tombe aussi au retour de la source. Jamais reprise dans un autre dossier |
| `REPORTE` | La date et la raison restent affichées |
| `PROPOSE` | La proposition devient obsolète. Un envoi déjà tenté est d'abord éclairci (§18) |

**Le prix de cette prudence.** Un port changé dans `compose.yaml` rouvre toutes les lignes qui citent ce fichier, même celles qui ne parlent que de versions. Deux remèdes, tous deux choisis par Mathias :

- reconduire plusieurs lignes ensemble, avec une raison ;
- déclarer qu'un document ne dépend que d'une valeur (`"depends_on": "value"` dans la règle). Le contexte garde alors cette valeur à la place de l'empreinte du fichier. En échange, un autre changement du fichier ne rouvre plus ce document.

### Clôture

| Résultat d'une ligne | Permet de clore |
| --- | --- |
| `VERIFIE`, `SANS_OBJET`, `DIFFERENCE_VOULUE` | Oui, clôture ordinaire |
| `ACCEPTE_NON_VERIFIE` | Oui, mais **clôture avec réserves**, si aucune règle stricte ne l'interdit |
| `NON_VERIFIABLE`, `REPORTE`, `A_EXAMINER`, `A_ACTUALISER`, `PROPOSE` | Non |
| Publiée en partie | Non, jusqu'au résultat de chaque destination |

| État du dossier, calculé | Texte affiché |
| --- | --- |
| `OUVERT` | Nombre de lignes par état |
| `PUBLIE_EN_PARTIE` | Destinations faites et restantes |
| `CLOS` | « Conséquences repérées traitées au commit … », avec le compte par décision |
| `CLOS_AVEC_RESERVES` | « Clos avec N conséquence(s) **non vérifiée(s)** », liste comprise |

`CLOS` et `CLOS_AVEC_RESERVES` ci-dessus décrivent le résultat de clôture, jamais la seule satisfaction des conditions. Tant que `closed` n'a pas été enregistré par Mathias, le dossier reste `OUVERT` et porte séparément `closure_possible` et `closable`. Seule la clôture automatique d'un changement mineur peut enregistrer `closed` sans nouvelle décision humaine. Une référence en attente, une erreur d'analyse ou un contexte à recalculer sur le même dépôt ajoute un blocage ; ceux d'un dépôt indépendant n'en ajoutent pas. Il en va de même si la carte a changé depuis la dernière analyse, ou si un commit connu n'a pas été analysé (précision du 28 décembre 2026, CA-604-08).

Les six résultats restent toujours comptés à part : vérifié, accepté sans vérification, différence voulue, sans objet, reporté, publié en partie. « Intégralement vérifié » ne s'écrit que si toutes les lignes sont `VERIFIE`. Le nombre de documents non lus est rappelé à chaque clôture. Un document non lu mais **visé** par une règle ou un lien est une ligne `NON_VERIFIABLE`, pas un simple nombre.

**`REPORTE` ne clôt pas.** Le dossier reste ouvert et visible, sans bloquer le reste du travail.

**Après la clôture.** Le dossier clos devient une preuve datée : plus aucune écriture. Une nouvelle référence ouvre un **nouveau** dossier, dont le départ est l'arrivée du précédent. L'analyse y compare aussi la **dernière décision connue de chaque document**, lue dans les dossiers clos : si son contexte a changé, une ligne s'ouvre dans le nouveau dossier, même quand le repérage ne l'aurait pas trouvée. Une différence voulue dont le contexte est identique y est rappelée avec un lien vers son dossier. Une réserve reste comptée au niveau du projet jusqu'à ce qu'un nouveau dossier la vérifie.

### Niveaux

La règle s'adapte à l'importance :

| Niveau | Exemple | Clôture |
| --- | --- | --- |
| Mineur | Faute de frappe, aucune ligne trouvée | Automatique, avec la phrase « aucune conséquence repérée » et la couverture |
| Normal | Nouvelle version d'un service | Chaque ligne classée. Les indices `COMPUTED` peuvent l'être ensemble |
| Structurant | Architecture, sécurité, données | Chaque ligne classée une par une, audit indépendant, clôture par Mathias |

Le niveau est proposé par des règles simples (type de fichier, valeur, lien touché). Mathias peut le relever ; l'abaisser demande une raison.

Pour un changement structurant ou une exception, une chaîne `proof` ne suffit pas. La preuve attendue est le `evidence/review_report.json` du mécanisme d'audit existant, avec verdict `PASS`, reviewer `auditeur-qualite`, inventaire scellé encore valide et liaison `change_dossier` au projet, au dossier, à la référence et au contenu analysé. Les décisions ordinaires conservent une pièce justificative déclarée sans la présenter comme un audit vérifié. Après import, une ancienne vérification est conservée comme historique mais marquée `PORTED_NOT_RECHECKED_AFTER_IMPORT`.

## 16. Approbations humaines

Les règles actuelles sont conservées : code court montré à une personne, usage unique, 15 minutes, lié au contenu, à la destination, au projet et à son état. Aucun outil de modèle n'y a accès.

```mermaid
sequenceDiagram
  actor M as Mathias
  participant O as OpenClaw
  participant D as Dossier
  participant P as Processus détaché
  participant X as GitHub ou Notion
  M->>O: demande l'aperçu des lignes 3 et 5
  O->>D: lit les propositions et leurs empreintes
  O-->>M: contenu complet, destinations, code
  M->>O: /approuver … CODE
  O->>P: lance les opérations approuvées
  loop chaque destination, dans l'ordre
    P->>P: refait l'aperçu, compare le contexte, refuse toute différence
    P->>D: écrit « tentée »
    P->>X: envoie une seule fois
    P->>X: relit
    P->>D: « vérifiée », « échec » ou « incertaine »
  end
  P-->>M: résultat par destination
```

**Approbation groupée : retenue (D4), dans la seconde PR de G11-4.** Avant elle, un code par destination, comme aujourd'hui. Mathias choisit les opérations à inclure, puis reçoit un seul code, si tout ceci est vrai :

- cinq destinations au plus, du même dossier, toutes montrées en entier ;
- le code couvre la liste exacte : retirer ou ajouter une ligne donne un nouveau code ;
- aucune suppression ni aucun remplacement d'un document enrichi à la main ;
- chaque envoi vérifie encore la destination et le contexte au dernier moment ;
- le code ne sert qu'une fois : il n'autorise rien pour la suite ;
- un échec n'annule pas les envois réussis et ne relance rien.

Mathias peut accepter la PR et refuser la page Notion : les lignes sont indépendantes.

**Nouvelle validation obligatoire** si l'un de ces éléments change : le texte, le commit de base, le bloc Notion, la destination, le type d'opération, le contexte de la décision, ou 15 minutes passées. Un nouveau commit sans rapport ne change pas la décision, mais une PR demande quand même un nouvel aperçu : sa base doit être le dernier `main`.

Toujours humains : toute publication, tout remplacement d'un livrable officiel, toute suppression, tout choix métier, toute action sur une infrastructure et toute fusion.

## 17. Gestion des conflits

| Situation | Réponse |
| --- | --- |
| GitHub a avancé depuis la proposition | Envoi refusé, dossier actualisé (déjà le cas pour la base d'une PR) |
| Le bloc Notion a changé | Envoi refusé, nouvel aperçu (déjà le cas) |
| GitHub et Notion ont changé tous les deux | Deux lignes séparées, comparées à la dernière version commune |
| Notion dit autre chose que le code | Divergence affichée. **Aucun effet sur le code** |
| Le retour de notre propre publication | Contenu identique à celui approuvé : ligne vérifiée, pas de nouveau dossier. Pas de boucle |

Cinq décisions possibles pour une divergence :

| Choix de Mathias | Effet |
| --- | --- |
| La référence technique a raison | La page devient « à actualiser » |
| Le document exprime un nouveau besoin | Une demande est notée ; rien n'est modifié |
| Préparer un changement technique | Un projet séparé, avec son propre plan et ses approbations |
| Garder la différence | Raison et date, revue si l'un des deux côtés change |
| Reporter | Le dossier reste ouvert |

## 18. Publications partielles

Il n'existe pas de transaction commune à GitHub, Notion et au disque. G11 ne le promet pas : **chaque destination a son propre état**.

| État | Sens | Suite permise |
| --- | --- | --- |
| `PREPAREE` | Contenu prêt, rien envoyé | Approuver, abandonner |
| `APPROUVEE` | Code accepté | Envoyer |
| `TENTEE` | Reçu écrit juste avant l'envoi | Contrôler si l'on s'est arrêté là |
| `INCERTAINE` | Interruption ou réponse perdue | **Relire la destination**, jamais renvoyer d'office |
| `VERIFIEE` | Relu, identique à l'approuvé | Fin |
| `ECHEC` | Refus certain, rien de changé | Nouvel aperçu et nouveau code |
| `OBSOLETE` | Le contexte a changé avant l'envoi | Nouvelle proposition |
| `REFUSEE` | Mathias a dit non | La ligne redevient « à examiner » |

Les reçus actuels utilisent `ATTEMPTED`, `STOPPED` et `DONE`. G11 les garde et ajoute la relecture : `DONE` ne suffit pas pour écrire « vérifiée ».

L'état global est calculé : « publié en partie » s'affiche dès que deux destinations diffèrent. La relance ne porte que sur ce qui n'est pas vérifié, et commence par une lecture : si le contenu approuvé est déjà là, la ligne est vérifiée sans second envoi.

En clair :

- chaque destination a son propre résultat ;
- une PR réussie n'est jamais refaite parce que Notion a échoué ;
- un résultat incertain est relu avant toute nouvelle tentative ;
- un texte modifié redemande un aperçu et un code ;
- « publié en partie » reste affiché jusqu'au bout ;
- une destination injoignable n'est jamais déclarée conforme.

Si la source change alors qu'un envoi est `TENTEE` ou `INCERTAINE`, on relit d'abord la destination. Ce qui a été publié reste noté comme un fait ; la ligne revient ensuite à examiner.

Une PR brouillon ouverte n'est pas une publication terminée : elle attend la fusion, puis la vérification sur le nouveau commit.

## 19. Reprise et restauration

- **Arrêt du PC :** le dossier est sur le disque. À la reprise, une opération `TENTEE` devient `INCERTAINE`. Rien ne repart seul.
- **Des semaines plus tard :** le dossier dit d'où il part, où il en est, et depuis quand GitHub et Notion n'ont pas été lus.
- **Annulation :** une ligne ou un dossier peut être abandonné avec une raison. Les propositions sont gardées.
- **Restauration locale :** par les sauvegardes actuelles, qui incluent les projets. Après une restauration, toute destination est à relire : le dossier peut être plus ancien que GitHub.
- **Retour sur GitHub :** une nouvelle PR. **Sur Notion :** une nouvelle modification approuvée. Aujourd'hui, seule l'empreinte de l'ancien texte est gardée ; G11-4 garde le texte en local (§21). Aucun retour automatique.
- **Sans retour possible :** ce qui a été lu par d'autres après une publication publique. L'aperçu doit le rappeler.

### Garder la carte et les dossiers pendant des années

Ils vivent dans `context/` d'un **projet de référence** par dépôt, qui reste ouvert. Les missions, elles, sont des projets neufs qui pointent vers lui.

| Besoin | Moyen | Existe ? |
| --- | --- | --- |
| Sauvegarde et restauration | Sauvegarde actuelle : tout `projects/` y est, avec empreintes | Oui ; PC `NOT_RUN` |
| Changer de machine | Même restauration ([fiche 09](fiches/09-entretenir.md#tout-reconstituer-après-une-panne)). Aucun chemin absolu dans ces fichiers | Oui |
| Export volontaire d'un seul projet | Carte et dossiers dans un fichier JSON, relu avant l'écriture. Marqué **privé** | G11-2 |
| Import dans un autre projet | Même dépôt exigé, format contrôlé, aucun mélange. Dossiers clos en lecture seule ; contexte des autres recalculé | G11-2 |
| Format plus ancien | Lu tel quel, converti à la première écriture ; l'original est gardé | G11-2 |
| Format plus récent | Refusé sans rien modifier | G11-2 |
| Longue absence | Analyse au premier regard. Codes tous périmés | G11-2 |

Les jetons et les codes ne sont pas sauvegardés : ils sont à refaire. L'export n'est pas une seconde sauvegarde.

Limite actuelle : `github_refresh` garde une copie entière par commit, 100 au plus par projet. Au-delà, il faut un nouveau projet de référence, et cet import.

## 20. GitHub

| Sujet | Choix |
| --- | --- |
| Identité d'un fichier | Chemin et empreinte au commit exact |
| Base | Toujours un SHA complet |
| Publication | PR brouillon, une branche neuve par essai. Mathias fusionne |
| Suppressions, déplacements, images PNG, PDF | Hors de portée de l'outil. Le dossier liste le geste à faire à la main et le vérifie ensuite |
| Historique Git | Lu dans un clone local si Mathias en a un ; sinon « non disponible » |
| CI | Voir ci-dessous |

La CI a **deux périmètres distincts** : la documentation de ce dépôt, et celle d'un projet suivi.

| Contrôle, sans modèle ni Notion | Ce dépôt | Projet suivi |
| --- | --- | --- |
| Contrat valide, chemins existants | Bloquant | Bloquant, si le projet adopte le contrat |
| Liens locaux, fichier supprimé mais cité | Bloquant (déjà testé pour les guides) | Bloquant |
| Versions déclarées divergentes | Bloquant (déjà le cas) | Bloquant |
| `.drawio` modifié sans son SVG | Bloquant | Bloquant |
| Document à relire selon la carte | Information | Information |
| Valeur retirée encore présente | Information | Information |
| Livrable plus ancien que sa source | Information | Local seulement |
| Notion, liens externes | Non contrôlé, écrit comme tel | Non contrôlé |

Un « à relire » ne bloque jamais la CI : sinon chacun apprendra à le contourner. La clôture se contrôle dans le dossier, pas sur GitHub.

## 21. Notion

| Sujet | Choix |
| --- | --- |
| Identité | Identifiant de page et de bloc, jamais le titre |
| Détection | Relevé demandé, comparé au précédent. Pas de surveillance permanente |
| Écriture | Outils actuels : un bloc dans OpenClaw, jusqu'à cinq en ligne de commande |
| Images | `notion_studio.py` peut en envoyer lors d'une création en ligne de commande. Une image déjà en place n'est ni lue ni remplacée : geste manuel signalé |
| Notes personnelles | Jamais dans une ligne « à actualiser » sans règle explicite de Mathias |
| Blocs déplacés ou supprimés | Ligne à examiner, aucune recréation automatique |
| Contenu généré | Seulement les blocs que ClawFedora a créés et dont il garde l'identifiant |

**Modification simultanée.** Notion n'offre pas d'écriture conditionnelle. Entre la dernière lecture et l'envoi, une modification peut être écrasée. Le délai est court, le risque n'est pas nul. Aucune garantie de transaction n'est promise.

| Étape | Mécanisme | Existe ? |
| --- | --- | --- |
| Avant l'envoi | Relecture du bloc, comparaison avec la version approuvée (texte et date de modification) | Oui |
| Différence visible | Refus, nouvel aperçu | Oui |
| Bloc avec liens, mise en forme ou sous-blocs | Refus : l'outil ne sait pas les préserver | Oui |
| Garder l'ancien texte | Dans le projet, accès privé, avant l'envoi. Aujourd'hui : son empreinte seulement | G11-4 |
| Après l'envoi | Relecture ; tout écart est affiché comme une divergence | Oui pour la relecture |
| Retour en arrière | Nouvelle modification approuvée à partir du texte gardé. L'historique de page de Notion reste un second recours, à la main | G11-4 |

La relecture montre un texte modifié **après** l'envoi. Elle ne révèle pas un texte écrasé juste avant : seul l'historique de Notion le peut. Consigne : **ne pas modifier une page pendant un envoi.** Si le contenu personnel ne peut pas être préservé sûrement, G11 prépare un texte à part, que Mathias reporte lui-même.

Le texte d'une page est une donnée non fiable. Il ne déclenche ni commande, ni changement de code, ni approbation.

## 22. Livrables multiformats et schémas

Tout dépend de l'origine du fichier :

| Cas | Traitement |
| --- | --- |
| Produit par ClawFedora, inchangé | Refait en entier depuis sa source, après accord |
| Produit, puis retouché à la main (empreinte différente) | **Jamais écrasé.** Nouvelle version à côté, liste des écarts |
| Fait à la main | Liste des passages à changer ; Mathias les reporte |
| Schéma produit par un gabarit | Refait, `.drawio` et `.svg` ensemble |
| Schéma fait à la main | Liste des éléments à changer. Pas de remplacement par un gabarit |
| PDF | Jamais modifié : refait depuis sa source, ou signalé |

Une source inchangée ne donne lieu à aucune régénération : l'assemblage actuel sait déjà réutiliser les parties identiques. Un projet garde ainsi sa palette, ses polices et ses mises en page.

| Format | Possible aujourd'hui | Limite |
| --- | --- | --- |
| Word, PowerPoint, Excel | Créer un fichier neuf | Aucune modification d'un fichier existant |
| OpenDocument texte | Créer un fichier neuf | Idem |
| PDF | Créer depuis la source | Jamais modifié |
| Draw.io | Créer depuis un gabarit, contrôler | Aucune retouche ciblée d'un schéma personnalisé |
| SVG | Exporté avec le schéma | Suit son `.drawio` ; un SVG seul est signalé |
| Image dans Notion | Envoi à la création | Pas de remplacement, contenu non analysé |

Une régénération impossible ou incomplète est écrite dans la ligne, avec la raison. **Un fichier produit n'est pas une preuve de qualité visuelle** : il faut l'ouvrir et le regarder, sur le PC pour Office.

**Une description commune de l'architecture ?** Non pour l'instant. Un fichier unique d'où sortiraient tous les schémas ferait perdre les dessins soignés à la main et demanderait un double entretien. Les trois vues (publique, Notion privée, locale complète) restent trois fichiers, reliés par une règle de la carte. `public_boundary` contrôle la vue publique.

La retouche fine d'un Word, d'un PowerPoint ou d'un Draw.io existant appartient au chantier **E05**. G11 en profitera quand elle existera et ne la remplace pas.

## 23. Intégration dans OpenClaw

| Besoin | Moyen | Nature |
| --- | --- | --- |
| Lire l'état et classer une ligne | Commande du plugin `clawfedora-toolkit` | Extension |
| Demander en langage naturel | Le Mentor lit le dossier et indique la commande à taper | Configuration, outil de lecture étendu |
| Relire un livrable | `/livrables`, `/fichiers` | Existe |
| Publier | `/depot`, `/page`, `/approuver` | Existe |
| Préparer la carte, gros relevés | Terminal | Existe, à compléter |

Les huit commandes proposées en font trop : 33 commandes ClawFedora existent désormais, et une petite fenêtre n'en montre que quelques-unes. **Une seule suffit : `/changement`.** Elle affiche, ouvre, classe et clôt. Les phrases comme « Que faut-il mettre à jour ? » passent par le Mentor, qui répond à partir du dossier et ne ferme rien.

### Expliquer sans ralentir

G11 ne crée pas de parcours pédagogique. `/changement` donne d'abord une ligne par document. Le détail d'une ligne répond, sans modèle, aux questions : ce qui a changé, pourquoi ce document, quelle source, quelle différence, comment vérifier, quelles limites.

Pour comprendre une notion, Mathias demande au Mentor, qui suit la consigne existante `expliquer-et-guider`. Les exercices restent soumis au choix de pratique du projet. En intervention rapide, rien de cela n'est imposé.

Capacités natives d'OpenClaw 2026.12.21 examinées (**DOC**, non essayées) :

| Capacité | Avis |
| --- | --- |
| Workboard (tableau de cartes) | Écarté. Les agents peuvent en modifier les cartes : ce serait une seconde vérité, sans nos preuves |
| Lobster (étapes avec approbation) | Écarté. Paquet à ajouter, qui lance des commandes dans le Gateway et approuve par un autre chemin que nos codes |
| Tâches programmées | Écartées. Le planificateur est coupé par décision |
| Consignes permanentes (*standing orders*) | Écartées. Elles donnent une autorité durable à un agent |
| Memory wiki | Écarté. Une seconde source de vérité |
| Extension GitHub | Écartée. GitHub est fermé côté Gateway (R07, R20) |
| Copies de travail Git (*worktrees*) | Non nécessaires. Les missions ont déjà leur dossier |

Conclusion : OpenClaw sert d'interface et d'exécution des agents, pas de registre. Aucune interface séparée.

## 24. Performances et contraintes de la B580

Mesuré dans un conteneur, pas sur le PC : repérage 0,1 s et liens 0,7 s sur OpsDesk ; rejeu de 423 commits en 5 s. L'analyse automatique n'utilise ni GPU ni modèle. Elle reste possible en mode jeu, car elle ne prend pas la place d'une génération.

Le coût réel est celui des missions. Une mission de quatre tâches demande au moins **huit réponses de modèle** : analyse, plan, quatre tâches, deux contrôles. Elles passent une par une. Leur durée sur la B580 est **inconnue** ; elle dépend des mesures N05 et N16.

Conséquences : pas de mission pour un changement mineur, seulement les documents choisis, regroupement par rôle pour éviter les changements de modèle, et rien pendant un jeu (`pause` et mode jeu actuels).

| À mesurer sur le PC | Pourquoi |
| --- | --- |
| Durée d'une mission de 1 puis 4 tâches | Fixer un nombre de documents raisonnable |
| Changements de modèle par mission | Regrouper si besoin |
| Mémoire vidéo pendant un audit long | Ne pas dépasser 12 Go |
| Repérage sur un grand dépôt | Confirmer que le disque suffit |

## 25. Confidentialité

| Donnée | Emplacement | Règle |
| --- | --- | --- |
| Dossier de changement | Projet local, accès au seul compte | Chemins et empreintes, aucun contenu |
| Partie privée de la carte | Projet local | Jamais dans Git |
| Contrat public | Dépôt | Aucun identifiant Notion, adresse ni chemin privé |
| Jetons | Fichiers privés actuels | Jamais vus par le Gateway, un modèle ou un journal |
| Journal, rapport, test | Local ou CI | Données inventées dans les tests |

Un aperçu destiné à GitHub passe toujours par `public_boundary`. Un même changement peut toucher GitHub public et Notion privé : les deux textes sont préparés à part, et le texte privé ne sert jamais de source au texte public. Un document importé peut contenir des consignes piégées : elles restent des données.

## 26. Compatibilité avec l'existant

| Élément | Effet de G11 |
| --- | --- |
| Sept rôles, trois modèles, Ollama, une réponse à la fois | Aucun |
| Porte d'inférence, relais, identités R03, droits R18 | Aucun. `/changement` suit les droits des commandes actuelles |
| Codes d'approbation | Règles inchangées. G11-4 ajoute l'ensemble de destinations et le contexte à l'empreinte |
| Livraison d'un projet | Même résultat. L'analyse vient après et ne peut pas la faire échouer |
| Projets existants | Lus sans conversion. Aucun dossier avant un premier changement analysé |
| Contrat documentaire, schéma 1 | Toujours accepté |
| Atelier | Aucun ajout, aucun retrait |
| Limites de taille des consignes | Aucun nouvel outil de modèle : `clawfedora_project` et `clawfedora_impact` sont étendus |

### Relation avec les autres chantiers

G11 n'ouvre pas une seconde feuille de route. C'est le fil commun de sujets déjà prévus.

| Chantier | Lien |
| --- | --- |
| G03, E05 | Produisent les documents. La retouche de fichiers existants reste chez E05 |
| G05 | Fournit commandes, missions, reçus et codes |
| G06 | Fournit les vérifications techniques d'un changement de code |
| G07 | Fournit les moteurs de schémas |
| G08, E03 | La recherche retrouve l'ancien et le nouveau ; elle ne décide pas |
| G09, E09 | **Le lien le plus fort** : le critère d'E09 (« deux évolutions complètes », modification simultanée, approbation périmée) sera démontré par G11 |
| G10, E12 | Fournissent reprise et sauvegarde |
| E04 | Fournit la mission. Pas de second moteur |
| E13 | Le projet complet passera par un dossier de changement |
| E00 | Réception physique finale, après le gel. Elle ne conditionne plus le développement ; elle seule prouve ce qui dépend d'un vrai modèle, d'un vrai compte ou du PC |

## 27. Stratégie de migration

1. Rien à convertir. Un projet sans dossier garde son comportement.
2. Premier regard sur un projet ancien : le commit importé devient la base. **L'écart passé n'est pas rattrapé automatiquement** ; il est affiché comme « jamais contrôlé ».
3. La carte se remplit au fil des dossiers.
4. Les règles du contrat de ce dépôt servent de premier essai réel.
5. OpsDesk reste inchangé et sa carte est locale (D3). Les essais se font sur une copie ; ajouter un contrat dans son dépôt demandera un accord séparé.

Retour arrière à chaque lot : retirer le code. Les dossiers restent de simples fichiers JSON lisibles et ignorés par les versions précédentes.

### Indicateurs d'un projet

Des nombres, pas un pourcentage global.

| Indicateur | Exemple fictif |
| --- | --- |
| Dossier ouvert, niveau | Oui, structurant |
| Conséquences vérifiées, acceptées sans vérification | 12, 2 |
| Analyse non réalisée | Aucune |
| Lignes à examiner, reportées, non vérifiables | 5, 1, 3 |
| Contradictions démontrées | 1 |
| Documents lus sur documents connus | 43 sur 46 |
| Dernier regard sur GitHub, sur Notion | 3 février ; jamais |
| Livrables plus anciens que leur source | 1 |

État affiché : `INCONNU` si le projet n'a jamais été regardé, `ANALYSE DUE` si une référence connue n'a pas été analysée, `PARTIEL` si une source connue n'a pas été lue, `OUVERT` s'il reste des lignes, `CLOS AVEC RÉSERVES`, sinon `CLOS AU COMMIT <SHA>`. Jamais « à jour » tout court.

## 28. Matrice de qualification

Soixante-quatorze scénarios, un jeu de référence annoté et ses critères : [matrice d'essais G11](validation/G11_MATRICE_QUALIFICATION.md). Tous sont `NOT_RUN`.

## 29. Découpage en lots

Découpage validé par Mathias. Chaque lot est développé, testé, contre-audité et fusionné avant le suivant, sans attendre le PC. Le mandat avait cinq lots de code, en voici quatre : les dépendances et le repérage vont ensemble, et la commande OpenClaw arrive dès le dossier, sinon personne ne s'en sert avant la fin.

### G11-1 — Repérage fiable (moyen)

| | |
| --- | --- |
| Objectif | Une liste juste, avec ses raisons et ses trous |
| Réutilise | `document_impact`, `github_refresh`, contrat, liens, inventaire à un commit |
| Modifie | Ces modules, l'outil `clawfedora_impact`, le contrat de ce dépôt |
| Nouveau module | Aucun prévu. G11-1B en a ajouté deux, `document_states.py` et `document_signals.py`, pour ne pas faire un seul fichier de 1 700 lignes |
| Avant le code | Jeu de référence annoté, moteur actuel mesuré dessus, objectifs figés |
| Dépend de | G11-0 fusionné et instruction de Mathias |
| Tests | Scénarios 1 à 8, 10, 26 à 30, 32, 33, 41 à 43, 72 |
| Réception | [Critères du jeu de référence](validation/G11_MATRICE_QUALIFICATION.md#critères-dacceptation) ; aucun document ignoré sans être nommé ; déplacement reconnu ; un dépôt de 350 documents et plus accepté ; mesure de l'annexe refaite |
| Retour arrière | Revenir à la version précédente ; aucune donnée écrite |
| Décision humaine | Règles ajoutées au contrat |

#### Point de départ de G11-1

Deux PR, pour que la mesure précède vraiment le code. La première, G11-1A, est [fusionnée](validation/G11_1_REFERENCE.md) ; la seconde, G11-1B, est [développée](validation/G11_1B_RESULTATS.md), à contre-auditer. L'actualisation d'un projet importé (`github_refresh`) ne l'appelle pas encore : ce lien appartient au dossier de changement, G11-2.

1. **Jeu de référence, sans toucher au moteur.** Projets inventés, commits d'OpsDesk en lecture seule, moteur actuel mesuré, objectifs figés.
2. **Moteur**, jugé sur ce jeu.

Avant la première PR, il faut deux choses de l'extérieur :

- **l'annotation de ChatGPT.** Claude publie le paquet de cas **sans ses propres réponses**, avec leur empreinte. ChatGPT annote, puis les deux jeux de réponses sont publiés et Mathias tranche les écarts ;
- **le jeu réservé**, au moins huit cas, écrit par ChatGPT ou Mathias. Claude n'en reçoit que l'empreinte, et l'ouvre en G11-5A.

Le jeu réservé n'est pas nécessaire pour commencer. L'annotation l'est avant la seconde PR.

### G11-2 — Dossier de changement (moyen)

| | |
| --- | --- |
| Objectif | Analyser seul après validation, garder, classer, revoir et clore |
| Réutilise | Écriture sûre des fichiers de projet, `/reprise`, verrou du worker, jalons |
| Modifie | `native_missions.py` et `native_integrations.py` (analyse après livraison, commande), `project_resume.py` (rattrapage), plugin (une commande) |
| Nouveau module | `change_dossier.py` |
| Dépend de | G11-1 |
| Tests | Scénarios 20, 22, 27, 31, 34 à 36, 38, 39, 44, 49 à 57, 59 à 65, 67 à 70, 74 |
| Réception | Analyse faite sans demande après une livraison, ou signalée comme due ; décision périmée dès que sa source change, et seulement alors ; clôture impossible avec une ligne ouverte ; aucun mélange entre deux projets ; reprise après arrêt ; commande utilisable au clavier |
| Retour arrière | Retirer la commande ; les fichiers restent lisibles |
| Décision humaine | Niveaux et textes affichés |

**Suivi d’implémentation, sans modification du contrat :** [guide utilisateur](G11_CHANGEMENT.md) et [résultats G11-2](validation/G11_2_RESULTATS.md). G11-2 est fusionné (`2ed2290f`).

### G11-3 — Missions de mise à jour (moyen)

| | |
| --- | --- |
| Objectif | Préparer les nouvelles versions des lignes choisies |
| Réutilise | `/creer`, moteur de projet, rôles, audit, assemblage |
| Modifie | `source_connectors.py` (import d'une partie déclarée d'un dépôt), comparaison avec la base dans `/depot livrables` |
| Nouveau module | Aucun prévu |
| Dépend de | G11-2. Essais avec des réponses de modèles simulées ; qualité réelle en G11-5B (N07, N10) |
| Tests | Scénarios 9, 11 à 13, 19, 23, 37, 45, 46, 66 |
| Réception | Mission refusée si ses sources ne sont pas celles du dossier ; fichiers non choisis identiques à l'octet près ; document retouché jamais écrasé ; verdict indépendant |
| Retour arrière | Les missions sont des projets ordinaires |
| Décision humaine | Plan de chaque mission |

**Suivi d’implémentation, sans modification du contrat :** [guide](G11_CHANGEMENT.md#préparer-les-nouvelles-versions) et [résultats G11-3](validation/G11_3_RESULTATS.md). Un module séparé, `change_missions.py`, a finalement été créé pour ne pas alourdir `change_dossier.py`. La copie de la mission est une partie déclarée du dépôt, pas le dépôt entier : l’analyse demande une réponse par document lu, ce qu’un modèle local ne peut pas donner pour des centaines de fichiers.

### G11-4 — Divergences et publication suivie (élevé)

| | |
| --- | --- |
| Objectif | Un état par destination, une reprise sûre, un code pour un ensemble |
| Réutilise | `native_remote`, `chat_approvals`, `github_document_verification`, comparaisons Notion |
| Modifie | Ces modules, sans élargir les droits distants |
| Nouveau module | Un seul, si `change_dossier.py` devient trop gros |
| Dépend de | G11-3. Essais avec de faux services ; comptes de test en G11-5B (N11) |
| Tests | Scénarios 14 à 18, 21, 24, 25, 47, 48, 58, 71 |
| Réception | Aucune double publication ; approbation périmée refusée ; panne sur la seconde destination reprise sans toucher la première |
| Retour arrière | Un code par opération, comme aujourd'hui |
| Découpage | Deux PR : suivi par destination, puis approbation groupée (D4) |
| Décision humaine | Aucune nouvelle ; chaque envoi reste approuvé |

**Suivi d’implémentation, sans modification du contrat :** première PR, G11-4A, dans `change_publications.py` ; [guide](G11_CHANGEMENT.md#publier-et-vérifier) et [résultats](validation/G11_4A_RESULTATS.md). Une PR ouverte reste `TENTEE`, avec un reçu `DONE` : seule la relecture de `main` donne `VERIFIEE`. Seconde PR, G11-4B : `/depot ensemble`, dans `native_remote.py` ; [guide](G11_CHANGEMENT.md#plusieurs-destinations-avec-un-seul-code) et [résultats](validation/G11_4B_RESULTATS.md).

### G11-5 — Qualification, en deux parties (moyen)

| | G11-5A, logicielle | G11-5B, physique |
| --- | --- | --- |
| Quand | Après G11-4, avant le gel | Dernière phase, après N01 à N16 |
| Objectif | Toute la chaîne, modèles et services simulés | La même, sur le PC |
| Dépend de | G11-1 à G11-4 | Gel, Fedora et ClawFedora installés |
| Tests | Partie S et C des 74 scénarios, jeu réservé compris | Partie P de 12 scénarios : 9, 11 à 13, 18 à 20, 30, 40, 45, 63, 69 |
| Terrain | Projets inventés, copie d'OpsDesk, vrai OpenClaw isolé, systemd réel si possible | Comptes de test, vrais modèles, B580, un projet repris |
| Couvre aussi | Relevé complet par scénario ([méthode](validation/G11_MATRICE_QUALIFICATION.md#deux-parties-g11-5a-et-g11-5b)) | Qualité des propositions, rendu visuel, durée, utilité au quotidien |
| Décision humaine | Lecture du relevé | Avis de Mathias, clôture de G11 |

**Suivi d’implémentation, sans modification du contrat :** G11-5A jouée le 29 décembre 2026, sauf le jeu réservé ; [résultats](validation/G11_5A_RESULTATS.md) et [relevé](validation/G11_5A_RELEVE.md). ChatGPT a joué ce jeu depuis : `PASS`. [G11-6](validation/G11_6_RESULTATS.md) propose un repérage amélioré, sans changer le contrat : quatrième candidat `FAIL` au second jeu réservé, cinquième, sixième et septième refusés au contre-audit, neuvième à qualifier.

**G11-5B ne bloque jamais G11-5A.** Alimente E09 et E13.

## 30. Critères de clôture

**Clôture logicielle, en fin de G11-5A.** Conditions :

1. aucun dossier ne peut être clos avec une ligne ouverte, démontré par des essais de refus ;
2. tout ce qui n'a pas été lu est nommé, avec la raison ;
3. aucune source inaccessible n'est comptée comme conforme ;
4. deux évolutions complètes ont réussi avec de faux GitHub et Notion, dont une modification simultanée ;
5. aucune publication double, non approuvée ou périmée sur toute la matrice ;
6. un document retouché à la main a traversé toute la chaîne intact ;
7. les 18 contrôles de CI restent verts et aucun seuil n'a baissé ;
8. une source modifiée rouvre les décisions qui en dépendent, et elles seules ;
9. aucune livraison validée n'échappe à l'analyse sans que l'écran le dise ;
10. les critères du jeu de référence sont tenus, y compris sur le jeu réservé ;
11. un dossier clos avec réserves n'est jamais affiché comme intégralement vérifié ;
12. la carte et les dossiers ont survécu à une restauration.

G11 est alors « développé et qualifié logiciellement, qualification physique `NOT_RUN` ».

**Clôture définitive, en fin de G11-5B.** En plus :

13. les deux évolutions du point 4 ont réussi sur un dépôt et un espace Notion **de test** ;
14. les propositions de vrais modèles sont jugées utiles par Mathias ;
15. les mesures sur la B580 sont faites et acceptées par Mathias.

### Décisions de Mathias

Rendues le 27 décembre 2026, D1 révisée le même jour. Texte de référence : [registre, D-G11](REGISTRE_DECISIONS_ARCHITECTURE.md#d-g11--gestion-des-changements-décidée-le-27-décembre-2026-non-réalisée).

| N° | Décision |
| --- | --- |
| D1, révisée | Développement et qualification logicielle complets, puis gel, puis PC. Remplace « E00 d'abord » |
| D2 | Draw.io et SVG par défaut. Un Mermaid utile peut rester ; il est signalé, pas réécrit |
| D3 | Carte d'OpsDesk en local. Rien d'automatique dans son dépôt |
| D4 | Approbation groupée, dans la seconde PR de G11-4 |

### Réserves

- La qualité des modèles sur ces tâches est inconnue.
- Le repérage est incomplet par nature. Les conséquences implicites n'ont qu'un objectif, pas une garantie.
- Un changement fait hors de ClawFedora n'est vu qu'à la lecture d'un commit.
- Aucun fichier Office ni schéma existant n'est retouché.
- Une modification Notion simultanée peut être écrasée.
- Les mesures portent sur deux dépôts du même auteur. Les vrais comptes n'ont jamais été essayés.

## 31. Avis personnel

Étude écrite par celui qui développe : ce n'est pas un audit indépendant.

1. **Pertinent ?** Oui, si l'on vise « ne rien oublier de ce qui a été repéré », et non « tout tenir à jour ».
2. **Déjà là ?** Lecture d'un commit, comparaison, liens, contrat, missions, audit, codes, reçus, sauvegarde. Soit l'essentiel des mécanismes délicats.
3. **Trop complexe ?** Quatre fichiers de manifeste, le graphe transitif, huit commandes, la quinzaine d'états et une description commune de l'architecture.
4. **Insuffisant ?** La demande supposait que l'on sait trouver les documents touchés. Les mesures disent que non. Elle ne parlait ni de l'historique Git, ni de la copie figée des agents, ni du risque de se fier à une liste incomplète. **Ma première version avait aussi ses trous**, vus par le contre-audit : une décision survivait au changement de sa source, et l'analyse attendait une demande.
5. **Plus simple avec OpenClaw ?** Pour l'interface, oui. Pour le registre, non : ses outils natifs laissent un agent modifier l'état.
6. **Manifeste nécessaire ?** Non pour démarrer, utile ensuite. Les documents les plus oubliés, `STATUS.md` et `README.md`, se règlent avec deux règles.
7. **Graphe justifié ?** Non, sauf les dépendances déclarées, qui restent. Mesuré sur OpsDesk : 34 ou 35 documents sur 46, quel que soit le fichier essayé.
8. **Éviter une usine documentaire ?** Un plafond de 40 règles, un état calculé, et aucune règle pour ce qu'un calcul trouve déjà.
9. **Rester simple ?** Une analyse qui part seule, une commande, une liste, cinq choix par ligne. Tout le reste est caché tant qu'on ne le demande pas.
10. **Fonctionner hors ligne ?** Oui pour repérer, classer, préparer et clore localement. Les destinations distantes restent « non vérifiables ».
11. **Limiter la charge ?** Aucun modèle pour repérer, vérifier et clore. Une mission seulement sur les lignes choisies.
12. **Éviter les modifications inutiles ?** Proposer d'abord « sans objet », ne jamais régénérer une source inchangée, ne jamais toucher aux archives.
13. **Préserver les créations ?** Une empreinte différente de celle produite interdit l'écrasement. C'est simple et vérifiable.
14. **Limites de GitHub et Notion ?** Pas de transaction commune. Notion peut perdre une modification simultanée. Nos PR ne suppriment, ne déplacent et ne portent pas de fichiers binaires.
15. **Mesurer sans promettre ?** Un jeu annoté d'avance, dont une part gardée par quelqu'un d'autre que le développeur, et la liste de ce qui n'a pas été lu.
16. **Première version ?** G11-1 et G11-2, sans agent ni publication. Ils rendent déjà le service principal : ne plus oublier.
17. **À reporter ?** Approbation groupée, relevé Notion comparé, contrôle périodique, retouche Office et Draw.io, tableau de plusieurs projets.
18. **Avant ou après E00 ?** J'avais conseillé après, pour lire plus facilement les pannes du socle. Mathias a choisi avant, et son motif tient : rien dans G11-1, G11-2 et G11-4 ne demande le PC. Il reste un risque : plus de code sera reçu d'un coup. La répétition générale et l'ordre des essais (socle d'abord, G11 ensuite) le limitent.
19. **Si j'en étais responsable cinq ans ?** Je livrerais G11-1 et G11-2, je m'en servirais deux mois sur OpsDesk, puis je déciderais de la suite. Avec la nouvelle D1, cet usage réel viendra après les quatre lots. Si la carte n'est plus entretenue, je la supprimerais et garderais le dossier.
20. **Ce que je refuserais ?** Toute base de graphe, tout moteur de workflow, la synchronisation dans les deux sens, la surveillance permanente des fichiers, un huitième agent, une interface à part, un score global et une clôture décidée par un modèle.
