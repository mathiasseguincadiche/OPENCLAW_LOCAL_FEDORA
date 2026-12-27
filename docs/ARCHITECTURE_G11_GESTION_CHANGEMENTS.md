# G11 — Gestion des changements et cohérence documentaire

[← Documentation](README.md) · [Mesures](validation/G11_MESURES_IMPACT.md) · [Matrice d'essais](validation/G11_MATRICE_QUALIFICATION.md) · [Programme Excellence](PROGRAMME_CLAWFEDORA_EXCELLENCE.md)

**Lot G11-0, 27 décembre 2026. Étude seule : aucun code, aucun droit, aucune configuration ne change.** Référence analysée : `ce03b5c858b061f18aafc9160121d901523798ff`. Proposition à valider par Mathias.

> Aucune modification validée ne doit pouvoir être considérée comme entièrement clôturée tant que ses conséquences documentaires identifiées n'ont pas été traitées, vérifiées ou explicitement acceptées.

Dans ce document : **CODE** = lu dans le code ; **MESURÉ** = essayé ici, sur des copies ; **DOC** = lu dans la documentation d'OpenClaw 2026.12.21 ; **PROPOSÉ** = n'existe pas. Rien n'a été essayé sur le PC : `NOT_RUN`.

## 1. Résumé exécutif

**Le besoin est réel et la plupart des briques existent.** ClawFedora sait déjà lire un dépôt à un commit exact, comparer deux commits, vérifier des liens et des versions, produire les formats, demander un code d'approbation et garder un reçu. Il manque **le fil qui les relie** : rien ne garde la liste des conséquences d'un changement jusqu'à ce que chacune soit traitée.

**Architecture proposée : un « dossier de changement ».** Un fichier JSON local par changement, dans le projet ClawFedora. Il va d'un commit de départ à un commit d'arrivée, liste les documents à revoir avec la raison, et ne se clôt que lorsque chaque ligne a une décision. Les outils actuels font le travail ; le dossier en garde la trace.

**Trois constats changent le plan de départ** ([mesures](validation/G11_MESURES_IMPACT.md)) :

1. Sur l'historique réel d'OpsDesk, le moteur actuel ne retrouve que **34 %** des documents modifiés avec le code. Il ignore aussi les gros documents sans le dire.
2. Un graphe qui suit les liens de proche en proche désigne **34 ou 35 documents sur 46** pour chacun des quatre fichiers essayés. Il ne trie rien. L'historique Git est un meilleur complément.
3. Les agents travaillent sur la copie **initiale** du dépôt, même après une actualisation. Une mise à jour demande donc une mission neuve sur le bon commit.

**Sans nouvelle dépendance, service, agent ou modèle.** Quatre lots de code au lieu de cinq, puis la qualification. Une seule commande nouvelle au lieu de huit.

**Quand :** après la réception E00 pour tout ce qui agit. Le repérage (G11-1) peut être préparé avant, mais pas fusionné dans la version que tu vas qualifier.

**Avis : `GO_ARCHITECTURE_WITH_RESERVATIONS`.** Les réserves sont au §30.

## 2. Besoin et objectifs

Quand une décision change, plusieurs supports deviennent faux sans que rien ne le signale : une procédure, un schéma, une page Notion, un dossier Word. Mathias doit aujourd'hui s'en souvenir.

| Objectif | Ce que cela veut dire |
| --- | --- |
| Repérer | Lister ce qui est touché, avec la raison de chaque ligne |
| Ne rien cacher | Dire ce qui n'a pas été lu, et pourquoi |
| Préparer | Proposer les nouvelles versions, sans rien publier |
| Décider | Mathias accepte, refuse, reporte ou garde une différence |
| Vérifier | Relire la destination après publication |
| Clore | Refuser la clôture tant qu'une ligne reste ouverte |

Hors objectif : synchroniser tout automatiquement, garantir qu'aucun document n'a été oublié, ou modifier une infrastructure à partir d'un texte.

## 3. Inventaire de l'existant

États : `EXISTING_REUSABLE`, `EXISTING_TO_EXTEND`, `EXISTING_INCOMPLETE`, `MISSING`, `REDUNDANT`, `NOT_REQUIRED`, `REQUIRES_PHYSICAL_VALIDATION`. Les modules sont dans `src/clawfedora/`, les tests dans `tests/`.

| Capacité | Implémentation | Tests | Preuves | Limites | Réutilisation |
| --- | --- | --- | --- | --- | --- |
| Repérer les documents qui citent un fichier | `document_impact.py`, outil `clawfedora_impact` (4 rôles) | `test_v26_method_tools.py` | CI, MESURÉ | Markdown seul, sans suite ni version, omissions muettes, 350 documents | `EXISTING_TO_EXTEND` |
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
| Schémas Mermaid | — | — | Aucun dans OpsDesk | Exclus par la charte (Draw.io et SVG) | `NOT_REQUIRED` |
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

## 6. Architecture actuelle

La charte de ClawFedora impose Draw.io. Le mandat G11-0 demande des schémas Mermaid : l'exception ne vaut que pour cette étude.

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
  A[Commit de départ et commit d'arrivée] --> B[1. Différences<br/>sans modèle]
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
  Z -->|oui| Y[Clôture]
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
| Dossier de changement (Python) | Si la clôture est possible | Approuver ou publier |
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
  "source": {"repository": "propriétaire/dépôt", "base": "<SHA>", "target": "<SHA>"},
  "changes": [{"path": "compose.yaml", "change": "modified"}],
  "coverage": {
    "read": 178, "not_read": [{"path": "docs/presentation.png", "reason": "binaire"}],
    "git_history": "used", "notion": "not_checked"
  },
  "items": [{
    "id": "i-03", "target": "docs/exploitation-day2.md",
    "reasons": [{"kind": "OBSERVED", "detail": "cite compose.yaml", "line": 41}],
    "decision": "A_ACTUALISER", "mission": "opsdesk-maj-supervision",
    "proposal_sha256": "<empreinte>",
    "destinations": [{"to": "github:docs/exploitation-day2.md", "state": "VERIFIEE",
                      "receipt": "context/remote-operations/<reçu>.json"}]
  }],
  "history": [{"at": "<date>", "by": "operator", "action": "classer", "item": "i-03"}],
  "closed": null
}
```

Règles :

- L'état du dossier est **calculé** à partir de ses lignes, jamais saisi. Il ne peut donc pas mentir sur elles.
- L'historique s'allonge et ne se réécrit pas.
- Aucun contenu, jeton ou extrait privé : des chemins, des empreintes, des identifiants.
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
| Publique | Contrat du dépôt | Relations entre fichiers versionnés |
| Privée | `context/documentary-map.json` du projet, hors Git | Pages Notion, livrables locaux, différences voulues |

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
| Fichier supprimé | Ses citations deviennent des contradictions démontrées |
| Composant partagé | Chaque projet a son dossier ; aucun mélange entre projets |
| Dépendances en boucle | Un seul niveau de suite, chaque document une seule fois : la boucle n'a pas d'effet |
| Source externe absente | `NON_VERIFIABLE`, bloque la clôture sauf accord écrit |
| Document en partie généré | Zones générées marquées ; le reste intouchable |

## 12. Gestion des dépendances

**Pas de graphe général.** La [mesure](validation/G11_MESURES_IMPACT.md#3-rejeu-de-lhistorique) est nette : suivre les liens de proche en proche désigne presque tout. Le repérage reste une liste de raisons, recalculée à chaque fois et jamais entretenue.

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
2. **Version de base** : le commit d'arrivée du dernier dossier, ou le commit importé.
3. **Version d'arrivée** : un commit exact, jamais « main ».
4. **Conséquences directes** : `CONTRADICTION`, `OBSERVED`, `DECLARED`.
5. **Conséquences indirectes** : `COMPUTED`, et **un seul** niveau pour les paires source et rendu.
6. **Écarter** : archives, preuves datées et journal ne sont jamais proposés à la réécriture.
7. **Classer** par certitude, contradictions en tête.
8. **Plan** : seulement les lignes marquées « à actualiser ».
9. **Vérifier** : relancer les mêmes contrôles sur le nouveau commit.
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

Le dossier de mission demandé existe donc déjà presque entier : analyse, plan, tâches, sorties, preuves, verdict. G11 y joint l'extrait du dossier de changement comme source de la mission.

Limites reprises telles quelles : 1 à 4 tâches par plan, une à la fois, 2 essais par tâche, puis arrêt. Un changement qui touche douze documents fait donc trois missions. **C'est un garde-fou utile** : Mathias ne relira pas douze documents d'un coup.

Arrêt sans relance : essais épuisés, verdict négatif répété, source modifiée, pause demandée ou précision manquante.

## 14. Événements et déclencheurs

Le PC peut être éteint et le planificateur d'OpenClaw est coupé par décision. **La règle : on regarde quand Mathias ouvre ou demande, et on affiche la date du dernier regard.**

| Déclencheur | Intérêt | Disponible | Fiabilité et prérequis | Coût | Si indisponible | Droit | Automatisation conseillée |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Demande dans OpenClaw | Fort | À ajouter | Projet rattaché | Léger | Terminal | Lecture | **Oui, point d'entrée principal** |
| Reprise d'un projet | Fort | `/reprise` existe | Hors ligne | Léger | Rien | Lecture | Oui : dossiers ouverts et date du dernier regard |
| Fin de mission ou de livraison | Fort | Existe | Local | Léger | Rien | Lecture | Oui : propose d'ouvrir un dossier |
| Commit local | Moyen | Clone connu du projet | Bon, si le clone est à jour | Léger | Commit suivant | Lecture | Au regard seulement, pas de hook Git |
| Lecture d'un nouveau commit GitHub | Fort | Ligne de commande | Internet et code | Léger, réseau | Reporté | Lecture approuvée | Sur demande |
| PR créée ou mise à jour | Moyen | CI du dépôt | Exige le contrat dans le dépôt | Minutes de CI | PR sans contrôle | CI | Contrôles déterministes seuls |
| Fusion dans `main` | Fort | Par la lecture du commit | Même chose | Léger | Reporté | Lecture | Commit de référence conseillé |
| Changement dans Notion | Moyen | Relevés à la main | Jeton de lecture, pages choisies | Réseau | `NON_VERIFIABLE` | Lecture approuvée | Sur demande |
| Préparation d'une publication | Fort | `/depot`, `/page` | Local | Léger | Rien | Lecture | Oui : rappelle les lignes ouvertes |
| Audit volontaire | Moyen | Outils actuels | Local | Moyen | Rien | Lecture | Sur demande |
| Modification d'un fichier local | Faible | Aucun | Trop de bruit | — | — | — | **Non** |
| Contrôle périodique | Faible | Veille de nuit, facultative | PC allumé | Léger | Rattrapé à l'ouverture | Lecture | Plus tard : un rappel, jamais un agent |

Plusieurs commits forment **un seul** dossier, du premier au dernier. Un changement arrivé pendant un dossier ouvert l'actualise : lignes recalculées, décisions gardées si leur document n'a pas bougé, approbations annulées sinon.

## 15. Cycle de vie des modifications

```mermaid
stateDiagram-v2
  [*] --> A_EXAMINER
  A_EXAMINER --> SANS_OBJET : raison écrite
  A_EXAMINER --> A_ACTUALISER
  A_EXAMINER --> DIFFERENCE_VOULUE : raison écrite
  A_EXAMINER --> REPORTE : date et raison
  A_EXAMINER --> NON_VERIFIABLE : source non lue
  NON_VERIFIABLE --> A_EXAMINER : source revenue
  NON_VERIFIABLE --> ACCEPTE_NON_VERIFIE : raison écrite
  A_ACTUALISER --> PROPOSE : mission et audit
  PROPOSE --> A_ACTUALISER : refus ou correction
  PROPOSE --> VERIFIE : toutes ses destinations relues
  VERIFIE --> A_EXAMINER : le document change encore
  REPORTE --> A_EXAMINER : échéance
```

Fins acceptées pour clore : `SANS_OBJET`, `DIFFERENCE_VOULUE`, `ACCEPTE_NON_VERIFIE`, `VERIFIE`. **`REPORTE` ne clôt pas.** Le dossier reste ouvert et visible, sans bloquer le reste du travail.

La règle s'adapte à l'importance :

| Niveau | Exemple | Clôture |
| --- | --- | --- |
| Mineur | Faute de frappe | Automatique, avec la phrase « aucune conséquence repérée » et la couverture |
| Normal | Nouvelle version d'un service | Chaque ligne classée. Les indices `COMPUTED` peuvent l'être ensemble |
| Structurant | Architecture, sécurité, données | Chaque ligne classée une par une, audit indépendant, clôture par Mathias |

Le niveau est proposé par des règles simples (type de fichier, valeur, lien touché). Mathias peut le relever ; l'abaisser demande une raison.

## 16. Approbations humaines

Rien ne change dans les règles : code court montré à une personne, usage unique, 15 minutes, lié au contenu, à la destination, au projet et à son état. Aucun outil de modèle n'y a accès.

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
    P->>P: refait l'aperçu et refuse toute différence
    P->>D: écrit « tentée »
    P->>X: envoie une seule fois
    P->>X: relit
    P->>D: « vérifiée », « échec » ou « incertaine »
  end
  P-->>M: résultat par destination
```

**Approbation groupée : utile, mais en dernier.** Première version : un code par destination, comme aujourd'hui. Ensuite, un seul code pour un ensemble, si tout ceci est vrai :

- cinq destinations au plus, du même dossier, toutes montrées en entier ;
- le code couvre la liste exacte : retirer ou ajouter une ligne donne un nouveau code ;
- aucune suppression ni aucun remplacement d'un document enrichi à la main ;
- chaque envoi vérifie encore la destination au dernier moment.

Mathias peut accepter la PR et refuser la page Notion : les lignes sont indépendantes.

**Nouvelle validation obligatoire** si l'un de ces éléments change : le texte, le commit de base, le bloc Notion, la destination, le type d'opération, ou 15 minutes passées.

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
| `REFUSEE` | Mathias a dit non | La ligne redevient « à examiner » |

Les reçus actuels utilisent `ATTEMPTED`, `STOPPED` et `DONE`. G11 les garde et ajoute la relecture : `DONE` ne suffit pas pour écrire « vérifiée ».

L'état global est calculé : « publié en partie » s'affiche dès que deux destinations diffèrent. La relance ne porte que sur ce qui n'est pas vérifié, et commence par une lecture : si le contenu approuvé est déjà là, la ligne est vérifiée sans second envoi.

Une PR brouillon ouverte n'est pas une publication terminée : elle attend la fusion, puis la vérification sur le nouveau commit.

## 19. Reprise et restauration

- **Arrêt du PC :** le dossier est sur le disque. À la reprise, une opération `TENTEE` devient `INCERTAINE`. Rien ne repart seul.
- **Des semaines plus tard :** le dossier dit d'où il part, où il en est, et depuis quand GitHub et Notion n'ont pas été lus.
- **Annulation :** une ligne ou un dossier peut être abandonné avec une raison. Les propositions sont gardées.
- **Restauration locale :** par les sauvegardes actuelles, qui incluent les projets. Après une restauration, toute destination est à relire : le dossier peut être plus ancien que GitHub.
- **Retour sur GitHub :** une nouvelle PR. **Sur Notion :** une nouvelle modification approuvée, avec l'ancien texte gardé. Aucun retour automatique.
- **Sans retour possible :** ce qui a été lu par d'autres après une publication publique. L'aperçu doit le rappeler.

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
| Notes personnelles | Jamais dans une ligne « à actualiser » sans règle explicite de Mathias |
| Blocs déplacés ou supprimés | Ligne à examiner, aucune recréation automatique |
| Contenu généré | Seulement les blocs que ClawFedora a créés et dont il garde l'identifiant |

Limite réelle : Notion n'offre pas d'écriture conditionnelle. Entre la dernière lecture et l'envoi, une modification simultanée peut être écrasée. Le délai est court, le risque n'est pas nul. **Ne pas modifier une page dans Notion pendant un envoi.**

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

Les huit commandes proposées en font trop : 32 commandes ClawFedora existent déjà, et une petite fenêtre n'en montre que quelques-unes. **Une seule suffit : `/changement`.** Elle affiche, ouvre, classe et clôt. Les phrases comme « Que faut-il mettre à jour ? » passent par le Mentor, qui répond à partir du dossier et ne ferme rien.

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

Mesuré dans un conteneur, pas sur le PC : repérage 0,1 s et liens 0,7 s sur OpsDesk ; rejeu de 423 commits en quelques secondes. Le repérage n'utilise ni GPU ni modèle.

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
| Codes d'approbation | Inchangés jusqu'à G11-4, qui ajoute l'ensemble de destinations |
| Projets existants | Lus sans conversion. Aucun dossier tant que rien n'est ouvert |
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
| E00 | Condition de réception de tout ce qui utilise un modèle ou un vrai compte |

## 27. Stratégie de migration

1. Rien à convertir. Un projet sans dossier garde son comportement.
2. Premier regard sur un projet ancien : le commit importé devient la base. **L'écart passé n'est pas rattrapé automatiquement** ; il est affiché comme « jamais contrôlé ».
3. La carte se remplit au fil des dossiers.
4. Les règles du contrat de ce dépôt servent de premier essai réel.
5. OpsDesk reste inchangé. Les essais se font sur une copie ; ajouter un contrat dans son dépôt demandera un accord séparé.

Retour arrière à chaque lot : retirer le code. Les dossiers restent de simples fichiers JSON lisibles et ignorés par les versions précédentes.

### Indicateurs d'un projet

Des nombres, pas un pourcentage global.

| Indicateur | Exemple fictif |
| --- | --- |
| Dossiers ouverts, dont structurants | 2, dont 1 |
| Lignes à examiner, reportées, non vérifiables | 5, 1, 3 |
| Contradictions démontrées | 1 |
| Documents lus sur documents connus | 43 sur 46 |
| Dernier regard sur GitHub, sur Notion | 3 février ; jamais |
| Livrables plus anciens que leur source | 1 |

État affiché : `INCONNU` si le projet n'a jamais été regardé, `PARTIEL` si une source connue n'a pas été lue, `OUVERT` s'il reste des lignes, sinon `CLOS AU COMMIT <SHA>`. Jamais « à jour » tout court.

## 28. Matrice de qualification

Quarante-huit scénarios, avec attentes, preuves et limites : [matrice d'essais G11](validation/G11_MATRICE_QUALIFICATION.md). Tous sont `NOT_RUN`.

## 29. Découpage en lots

Le découpage proposé avait cinq lots de code. En voici quatre : les dépendances et le repérage vont ensemble, et la commande OpenClaw arrive dès le dossier, sinon personne ne s'en sert avant la fin.

### G11-1 — Repérage fiable (moyen)

| | |
| --- | --- |
| Objectif | Une liste juste, avec ses raisons et ses trous |
| Réutilise | `document_impact`, `github_refresh`, contrat, liens, inventaire à un commit |
| Modifie | Ces modules, l'outil `clawfedora_impact`, le contrat de ce dépôt |
| Nouveau module | Aucun prévu |
| Dépend de | Rien |
| Tests | Scénarios 1 à 8, 10, 26 à 30, 32, 33, 41 à 43 |
| Réception | Plus aucun document ignoré sans être nommé ; déplacement reconnu ; mesure de l'annexe refaite et publiée ; un dépôt de 350 documents et plus accepté |
| Retour arrière | Revenir à la version précédente ; aucune donnée écrite |
| Décision humaine | Règles ajoutées au contrat |

### G11-2 — Dossier de changement (moyen)

| | |
| --- | --- |
| Objectif | Garder, classer et clore |
| Réutilise | Écriture sûre des fichiers de projet, `/reprise`, verrou du worker, jalons |
| Modifie | `native_integrations.py`, `project_resume.py`, plugin (une commande) |
| Nouveau module | `change_dossier.py` |
| Dépend de | G11-1 |
| Tests | Scénarios 20, 22, 27, 31, 34 à 36, 38, 39, 44 |
| Réception | Clôture impossible avec une ligne ouverte ; aucun mélange entre deux projets ; reprise après arrêt ; commande utilisable au clavier |
| Retour arrière | Retirer la commande ; les fichiers restent lisibles |
| Décision humaine | Niveaux et textes affichés |

### G11-3 — Missions de mise à jour (moyen)

| | |
| --- | --- |
| Objectif | Préparer les nouvelles versions des lignes choisies |
| Réutilise | `/creer`, moteur de projet, rôles, audit, assemblage |
| Modifie | `source_connectors.py` (import d'une partie déclarée d'un dépôt), comparaison avec la base dans `/depot livrables` |
| Nouveau module | Aucun prévu |
| Dépend de | G11-2, **E00**, N07 et N10 |
| Tests | Scénarios 9, 11 à 13, 19, 23, 37, 45, 46 |
| Réception | Fichiers non choisis identiques à l'octet près ; document retouché jamais écrasé ; verdict indépendant |
| Retour arrière | Les missions sont des projets ordinaires |
| Décision humaine | Plan de chaque mission |

### G11-4 — Divergences et publication suivie (élevé)

| | |
| --- | --- |
| Objectif | Un état par destination, une reprise sûre, un code pour un ensemble |
| Réutilise | `native_remote`, `chat_approvals`, `github_document_verification`, comparaisons Notion |
| Modifie | Ces modules, sans élargir les droits distants |
| Nouveau module | Un seul, si `change_dossier.py` devient trop gros |
| Dépend de | G11-3, N11 sur des comptes de test |
| Tests | Scénarios 14 à 18, 21, 24, 25, 47, 48 |
| Réception | Aucune double publication ; approbation périmée refusée ; panne sur la seconde destination reprise sans toucher la première |
| Retour arrière | Un code par opération, comme aujourd'hui |
| Décision humaine | Oui ou non à l'approbation groupée. À livrer en deux PR |

### G11-5 — Qualification sur le PC (moyen)

| | |
| --- | --- |
| Objectif | Toute la chaîne sur une copie d'OpsDesk et un cas inédit |
| Dépend de | G11-1 à G11-4 ; alimente E09 et E13 |
| Tests | Toute la matrice, dont le scénario 40 avec de vrais modèles |
| Réception | §30 |
| Décision humaine | Clôture de G11 |

## 30. Critères de clôture

G11 sera clos lorsque :

1. aucun dossier ne peut être clos avec une ligne ouverte, démontré par des essais de refus ;
2. tout ce qui n'a pas été lu est nommé, avec la raison ;
3. aucune source inaccessible n'est comptée comme conforme ;
4. deux évolutions complètes ont réussi sur un dépôt et un espace Notion **de test**, dont une modification simultanée ;
5. aucune publication double, non approuvée ou périmée sur toute la matrice ;
6. un document retouché à la main a traversé toute la chaîne intact ;
7. les 18 contrôles de CI restent verts et aucun seuil n'a baissé ;
8. les mesures sur la B580 sont faites et acceptées par Mathias.

### Réserves et décisions attendues

| N° | Décision | Recommandation |
| --- | --- | --- |
| D1 | Quand fusionner du code G11 ? | **Après E00.** La version que tu qualifies doit rester figée. G11-1 peut être écrit et relu avant |
| D2 | Mermaid dans les projets ? | **Non.** Garder Draw.io et SVG. Un bloc Mermaid existant est signalé, pas réécrit |
| D3 | Où mettre la carte d'OpsDesk ? | **En local d'abord**, rien dans son dépôt |
| D4 | Approbation groupée ? | **Oui, dans la seconde PR de G11-4**, avec les limites du §16 |

Réserves : qualité réelle des modèles inconnue sur ces tâches ; repérage incomplet par nature ; retouche des fichiers Office et Draw.io existants absente ; mesures faites sur deux dépôts seulement ; vrais comptes GitHub et Notion jamais essayés.

## 31. Avis personnel

Étude écrite par celui qui développe : ce n'est pas un audit indépendant.

1. **Pertinent ?** Oui, si l'on vise « ne rien oublier de ce qui a été repéré », et non « tout tenir à jour ».
2. **Déjà là ?** Lecture d'un commit, comparaison, liens, contrat, missions, audit, codes, reçus, sauvegarde. Soit l'essentiel des mécanismes délicats.
3. **Trop complexe ?** Quatre fichiers de manifeste, le graphe transitif, huit commandes, la quinzaine d'états et une description commune de l'architecture.
4. **Insuffisant ?** La demande supposait que l'on sait trouver les documents touchés. Les mesures disent que non. Elle ne parlait ni de l'historique Git, ni de la copie figée des agents, ni du risque de se fier à une liste incomplète.
5. **Plus simple avec OpenClaw ?** Pour l'interface, oui. Pour le registre, non : ses outils natifs laissent un agent modifier l'état.
6. **Manifeste nécessaire ?** Non pour démarrer, utile ensuite. Les documents les plus oubliés, `STATUS.md` et `README.md`, se règlent avec deux règles.
7. **Graphe justifié ?** Non. Mesuré sur OpsDesk : 34 ou 35 documents sur 46, quel que soit le fichier essayé.
8. **Éviter une usine documentaire ?** Un plafond de 40 règles, un état calculé, et aucune règle pour ce qu'un calcul trouve déjà.
9. **Rester simple ?** Une commande, une liste, cinq choix par ligne. Tout le reste est caché tant qu'on ne le demande pas.
10. **Fonctionner hors ligne ?** Oui pour repérer, classer, préparer et clore localement. Les destinations distantes restent « non vérifiables ».
11. **Limiter la charge ?** Aucun modèle pour repérer, vérifier et clore. Une mission seulement sur les lignes choisies.
12. **Éviter les modifications inutiles ?** Proposer d'abord « sans objet », ne jamais régénérer une source inchangée, ne jamais toucher aux archives.
13. **Préserver les créations ?** Une empreinte différente de celle produite interdit l'écrasement. C'est simple et vérifiable.
14. **Limites de GitHub et Notion ?** Pas de transaction commune. Notion peut perdre une modification simultanée. Nos PR ne suppriment, ne déplacent et ne portent pas de fichiers binaires.
15. **Mesurer sans promettre ?** Publier deux nombres, retrouvés et justes, et la liste de ce qui n'a pas été lu. Les refaire à chaque lot.
16. **Première version ?** G11-1 et G11-2, sans agent ni publication. Ils rendent déjà le service principal : ne plus oublier.
17. **À reporter ?** Approbation groupée, relevé Notion comparé, contrôle périodique, retouche Office et Draw.io, tableau de plusieurs projets.
18. **Avant ou après E00 ?** Après. Le PC n'a encore rien exécuté ; ajouter une couche rendrait les pannes plus difficiles à lire. Et la qualité des missions dépend de modèles jamais mesurés.
19. **Si j'en étais responsable cinq ans ?** Je livrerais G11-1 et G11-2, je m'en servirais deux mois sur OpsDesk, puis je déciderais de la suite. Si la carte n'est plus entretenue, je la supprimerais et garderais le dossier.
20. **Ce que je refuserais ?** Toute base de graphe, tout moteur de workflow, la synchronisation dans les deux sens, la surveillance permanente des fichiers, un huitième agent, une interface à part, un score global et une clôture décidée par un modèle.
