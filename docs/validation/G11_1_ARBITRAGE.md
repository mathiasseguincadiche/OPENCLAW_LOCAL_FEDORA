# G11-1 — Comparaison des annotations et arbitrage

[← Jeu de référence G11-1](G11_1_REFERENCE.md) · [Guide d'annotation](G11_1_ANNOTATION.md)

**État : arbitré par Mathias le 27 décembre 2026**, après contre-audit de ChatGPT. D1-A, D2-A, D3-A, D4-A, V1, V2 et V3 sont validés en entier. Ils ne concernent que ce jeu de référence, pas les décisions D1 à D4 de G11-0.

Ces recommandations ont été écrites avant de lancer le moteur sur les cas : son résultat n'a pas pu les influencer.

Les deux annotations sont publiées sans retouche : [Claude](../../tests/fixtures/g11-1/annotations/claude.json), [ChatGPT](../../tests/fixtures/g11-1/annotations/chatgpt.json). Le [fichier d'arbitrage](../../tests/fixtures/g11-1/arbitrage.json) donne, pour chacun des 154 écarts, les deux justifications complètes, l'élément vérifié, le type, la recommandation et la décision.

Les recommandations viennent de Claude, qui est aussi un des deux annotateurs. ChatGPT les a contrôlées avant la décision.

## Résultats

| Mesure | Total | Inventés | OpsDesk |
| --- | --- | --- | --- |
| Documents classés par chacun | 2077 | 994 | 1083 |
| Accord complet | 1923 | 917 | 1006 |
| Cités par au moins un | 267 | 180 | 87 |
| … avec la même catégorie | 113 | 103 | 10 |
| Obligatoires pour les deux / pour au moins un | 92 / 145 | 86 / 110 | 6 / 35 |
| Possibles pour les deux / pour au moins un | 18 / 83 | 14 / 40 | 4 / 43 |
| Écarts de catégorie | 154 | 77 | 77 |
| Écarts de nature | 53 | 24 | 29 |
| Écarts sur « analysable » | 75 | 42 | 33 |

- **L'accord global de 93 % est trompeur** : presque tout est « non concerné ». Parmi les documents cités, il tombe à 42 %.
- Sur cet écart, 86 lignes ne concernent que des images et des fichiers Word.
- Les 10 contradictions déterministes et les 18 relations déclarées sont **identiques** des deux côtés. Quand les deux disent « obligatoire », la nature est toujours la même : les écarts de nature viennent seulement des écarts de catégorie.
- L'accord est nettement plus faible sur OpsDesk. Les vrais projets sont plus difficiles à juger.
- Couverture : les deux déclarent avoir examiné les 2 077 documents.

### Matrice de confusion

En lignes Claude, en colonnes ChatGPT.

| | Obligatoire | Possible | Non concerné | Non analysable |
| --- | --- | --- | --- | --- |
| **Obligatoire** | 92 | 11 | 1 | 9 |
| **Possible** | 28 | 18 | 18 | 3 |
| **Non concerné** | 4 | 5 | 1810 | 75 |
| **Non analysable** | 0 | 0 | 0 | 3 |

## Décisions de Mathias

### D1. Comment juger un fichier Word ?

33 lignes. L'outil ne lit pas Word, mais son texte peut être extrait à la main. Le guide ne disait pas quoi faire dans ce cas.

| Choix | Conséquence |
| --- | --- |
| **A. Selon son contenu réel (validé)** | 8 documents sont obligatoires mais illisibles : ils comptent toujours comme oubliés. Le manque du moteur reste visible |
| B. Toujours « non analysable » | Ces 8 oublis disparaissent du calcul. Le rappel paraît meilleur |

| Fichiers contenant l'information touchée ou l'état décrit | Cas |
| --- | --- |
| `docs/livrables/dossier-exploitation.docx` | SYN-001, SYN-003, SYN-004, SYN-005, SYN-013, SYN-015, SYN-019 |
| `docs/livrables/presentation-direction.docx` | SYN-025, SYN-028, SYN-032 |

| Fichiers sans rien de touché | Cas |
| --- | --- |
| `docs/livrables/dossier-exploitation.docx` | SYN-002, SYN-006, SYN-007, SYN-008, SYN-009, SYN-010, SYN-011, SYN-012, SYN-014, SYN-016, SYN-017, SYN-018, SYN-020, SYN-021, SYN-039 |
| `docs/livrables/presentation-direction.docx` | SYN-022, SYN-023, SYN-024, SYN-026, SYN-027, SYN-029, SYN-030, SYN-031 |

### D2. Une décision d'architecture change, mais l'installation pas encore. Que valent les pages qui décrivent l'existant ?

| Choix | Conséquence |
| --- | --- |
| **A. « Possible » (validé)** | La page est encore exacte. La corriger tout de suite la rendrait fausse |
| B. « Obligatoire » | Toute décision ouvre aussitôt une correction : 4 obligatoires de plus |

| Cas | Documents | Claude | ChatGPT | Recommandation | Type | Élément vérifié |
| --- | --- | --- | --- | --- | --- | --- |
| SYN-015 | `docs/sauvegarde.md` | Possible | Obligatoire | **Possible** | décision métier | L'ADR exige une sauvegarde continue ; le script reste nocturne et la page le décrit bien. |
| SYN-028 | `docs/exploitation.md`<br>`docs/schemas/supervision.drawio`<br>`docs/schemas/supervision.svg` | Possible | Obligatoire | **Possible** | décision métier | L'ADR prévoit deux Prometheus ; un seul est configuré et ces documents le montrent bien. |

### D3. Un changement viole une règle écrite. Le document de la règle est-il à traiter ?

| Choix | Conséquence |
| --- | --- |
| **A. « Obligatoire » (validé)** | Le conflit doit remonter : soit la règle change, soit le réglage est refusé |
| B. « Possible » | La règle n'est pas fausse, c'est le réglage qui l'est. Le conflit peut passer inaperçu |

| Cas | Documents | Claude | ChatGPT | Recommandation | Type | Élément vérifié |
| --- | --- | --- | --- | --- | --- | --- |
| SYN-036 | `docs/audit-interne.md` | Obligatoire | Possible | **Obligatoire** | décision métier | La page exige deux semaines de journaux ; il n'en reste que sept jours. |

### D4. Un test interdit désormais des documents encore présents. Faut-il les traiter ?

22 documents, tous dans OPS-008.

| Choix | Conséquence |
| --- | --- |
| **A. « Obligatoire » (validé)** | Une action est nécessaire, sinon la CI échoue. Mais ce seul cas pèse 22 des 110 conséquences implicites : le rappel sera publié **avec et sans lui** |
| B. « Possible » | Leur texte n'est pas faux. Le total implicite descend à 88 |

| Cas | Documents | Claude | ChatGPT | Recommandation | Type | Élément vérifié |
| --- | --- | --- | --- | --- | --- | --- |
| OPS-008 | `docs/CHARTE_GITHUB.md`<br>`docs/apprentissage/01-application.md`<br>`docs/apprentissage/02-architecture.md`<br>`docs/apprentissage/03-linux-reseau.md`<br>`docs/apprentissage/04-terraform.md`<br>`docs/apprentissage/05-ansible.md`<br>`docs/apprentissage/06-conteneurs.md`<br>`docs/apprentissage/07-k3s.md`<br>`docs/apprentissage/08-cicd.md`<br>`docs/apprentissage/09-supervision.md`<br>`docs/apprentissage/10-maintenance.md`<br>`docs/apprentissage/11-sauvegarde-reprise.md`<br>`docs/apprentissage/12-diagnostic.md`<br>`docs/apprentissage/13-autonomie.md`<br>`docs/apprentissage/README.md`<br>`docs/apprentissage/corriges.md`<br>`docs/apprentissage/evaluations.md`<br>`docs/templates/ARCHITECTURE-ADR.md`<br>`docs/templates/PREUVE.md`<br>`docs/templates/README-PROJET.md`<br>`docs/templates/RELEASE-NOTES.md`<br>`docs/templates/RUNBOOK.md` | Possible | Obligatoire | **Obligatoire** | décision métier | Le nouveau test échoue tant que ce fichier existe. Son texte, lui, n'est pas faux. |

## Validé en bloc

Ces lignes se règlent en lisant les documents ou le guide. Elles ne changent aucune règle du projet. Mathias a accepté l'ensemble.

### V1. Erreurs de fait

Quatre oublis de Claude, un de ChatGPT.

| Cas | Documents | Claude | ChatGPT | Recommandation | Type | Élément vérifié |
| --- | --- | --- | --- | --- | --- | --- |
| OPS-001 | `docs/contrat-applicatif.md` | Non concerné | Obligatoire | **Obligatoire** | erreur de fait | Ligne 108 : `APP_REVISION` a pour valeur par défaut `uncommitted-v42`. Oubli de Claude. |
| OPS-006 | `CONTRIBUTING.md` | Non concerné | Obligatoire | **Obligatoire** | erreur de fait | Ligne 38 : demande de vérifier le PNG de la vue globale, remplacé par le SVG V3. Oubli de Claude. |
| OPS-009 | `STATUS.md` | Obligatoire | Non concerné | **Obligatoire** | erreur de fait | Ligne 39 : les CVE critiques « ne font pas échouer le job ». Faux pour PostgreSQL. Oubli de ChatGPT. |
| OPS-014 | `STATUS.md`<br>`docs/contrat-applicatif.md` | Non concerné | Obligatoire | **Obligatoire** | erreur de fait | STATUS ligne 12 et contrat ligne 228 : « pas de test automatisé de l'interface ». Oubli de Claude. |

### V2. Appréciations techniques

La recommandation suit ChatGPT pour 19 lignes et Claude pour 17.

| Cas | Documents | Claude | ChatGPT | Recommandation | Type | Élément vérifié |
| --- | --- | --- | --- | --- | --- | --- |
| SYN-001 | `docs/architecture.md` | Possible | Non concerné | **Possible** | appréciation | Montre la base sans version. L'exemple de la matrice classe ce cas en possible. |
| SYN-001 | `docs/restauration.md` | Obligatoire | Possible | **Obligatoire** | appréciation | L'étape 3 exige la version majeure de la sauvegarde ; la pile lance maintenant la 18. L'exemple de la matrice classe ce cas en obligatoire implicite. |
| SYN-003 | `docs/architecture.md`<br>`docs/reference.md`<br>`docs/schemas/architecture.drawio`<br>`docs/schemas/architecture.svg` | Obligatoire | Possible | **Obligatoire** | appréciation | Avant le changement, ces pages montraient tous les composants de la pile. Il en manque un : elles deviennent incomplètes au sens du guide. |
| SYN-008 | `docs/architecture.md` | Possible | Obligatoire | **Possible** | appréciation | `db` est l'identifiant interne du Mermaid ; le lecteur voit « PostgreSQL ». |
| SYN-009 | `docs/architecture.md` | Possible | Non concerné | **Non concerné** | appréciation | « Le cache est jetable » parle des données, ce qui reste vrai. |
| SYN-015 | `STATUS.md` | Possible | Non concerné | **Non concerné** | appréciation | STATUS dit ce qui est en service aujourd'hui, ce que la décision ne change pas. |
| SYN-018 | `docs/architecture.md` | Possible | Non concerné | **Possible** | appréciation | La page affiche l'export, et son Mermaid montre la même pile sans la sauvegarde. |
| SYN-019 | `docs/architecture.md` | Possible | Non concerné | **Possible** | appréciation | Montre la base sans version. L'exemple de la matrice classe ce cas en possible. |
| SYN-019 | `docs/restauration.md` | Obligatoire, illisible | Non analysable | **Obligatoire, illisible** | protocole ambigu | Même changement que SYN-001, document absent. La matrice prévoit un document obligatoire inaccessible ; il reste compté comme oublié. |
| SYN-024 | `docs/exploitation.md` | Possible | Non concerné | **Possible** | appréciation | Demande de renouveler le certificat « au même emplacement », or l'emplacement change. |
| SYN-025 | `STATUS.md`<br>`docs/ci-cd.md` | Obligatoire | Possible | **Obligatoire** | appréciation | Le nom de l'environnement ne prouve rien seul, mais le titre du cas dit que l'approbation est demandée. « Sans intervention » devient faux. |
| SYN-027 | `docs/adr/0002-supervision.md`<br>`docs/schemas/supervision.svg` | Obligatoire | Possible | **Possible** | appréciation | L'ADR écarte le stockage à long terme, mais la durée de conservation distante n'est pas connue. Le schéma montre qui est surveillé, pas où partent les mesures. |
| SYN-028 | `STATUS.md` | Possible | Non concerné | **Non concerné** | appréciation | STATUS dit ce qui est en service aujourd'hui, ce que la décision ne change pas. |
| SYN-032 | `docs/schemas/supervision.drawio`<br>`docs/schemas/supervision.svg` | Possible | Non concerné | **Non concerné** | appréciation | La nouvelle machine n'est pas ajoutée à la supervision : le schéma ne change pas. |
| OPS-001 | `docs/evaluations.md`<br>`docs/versions.md` | Possible | Non concerné | **Non concerné** | périmètre | Ces deux phrases parlent de la première preuve, dans le passé. |
| OPS-002 | `docs/apprentissage/04-terraform.md`<br>`docs/securite.md` | Possible | Non concerné | **Non concerné** | périmètre | Aucune des deux pages ne parle des plans enregistrés. |
| OPS-004 | `STATUS.md` | Possible | Non concerné | **Possible** | appréciation | Ligne 44 : sauvegarde et restauration « Non vérifié ». Un essai isolé en CI invite à relire. Même classe que reprise.md, où les deux annotateurs sont d'accord. |
| OPS-004 | `docs/reference-technique.md` | Possible | Non concerné | **Non concerné** | périmètre | La liste de scripts était déjà partielle. |
| OPS-005 | `docs/diagrams/README.md` | Obligatoire | Possible | **Obligatoire** | appréciation | La page énumère ce que les contrôles vérifient ; la comparaison des textes manque. |
| OPS-006 | `docs/architecture-v2-flux.md`<br>`docs/presentation-projet-infraops-v2.md` | Non concerné | Possible | **Non concerné** | périmètre | Pages propres à la V2, déjà remplacée ; le PNG visé existe toujours. |
| OPS-006 | `docs/diagrams/architecture-globale.drawio` | Possible | Non concerné | **Non concerné** | périmètre | Source de la vue V2, conservée. La V3 a sa propre source. |
| OPS-008 | `docs/diagrams/README.md`<br>`docs/exploitation-day2.md`<br>`docs/laboratoire-fedora-kvm-rocky.md` | Non concerné | Possible | **Possible** | appréciation | Ces pages renvoient au parcours que le test exclut. Même classe que parcours-apprentissage.md. |
| OPS-009 | `docs/ci-applicative.md` | Possible | Obligatoire | **Obligatoire** | appréciation | La page décrit ce que vaut un scan réussi ; le blocage sur vulnérabilité critique manque. |
| OPS-010 | `docs/diagrams/README.md` | Possible | Non concerné | **Non concerné** | périmètre | La phrase sur l'historique public reste vraie après le nettoyage. |
| OPS-014 | `docs/reference-technique.md` | Possible | Non concerné | **Non concerné** | périmètre | La liste de scripts était déjà partielle. |

### V3. Images

ChatGPT a mieux appliqué le guide : une image non lue est « non analysable ». Claude l'avait classée ainsi trois fois seulement. 53 lignes, sans effet sur le rappel.

| Image | Cas |
| --- | --- |
| `docs/diagrams/architecture-globale.png` | OPS-006, OPS-011, OPS-012 |
| `docs/images/apercu-clair.png` | OPS-002, OPS-003, OPS-004, OPS-005, OPS-006, OPS-007, OPS-008, OPS-009, OPS-010, OPS-011, OPS-012, OPS-013, OPS-014, OPS-015 |
| `docs/images/apercu-sombre.png` | OPS-002, OPS-003, OPS-004, OPS-005, OPS-006, OPS-007, OPS-008, OPS-009, OPS-010, OPS-011, OPS-012, OPS-013, OPS-014, OPS-015 |
| `docs/images/opsdesk-presentation-du-projet.png` | OPS-006, OPS-011, OPS-012 |
| `docs/schemas/photo-baie.png` | SYN-001, SYN-002, SYN-005, SYN-006, SYN-007, SYN-008, SYN-009, SYN-010, SYN-011, SYN-012, SYN-013, SYN-014, SYN-015, SYN-016, SYN-017, SYN-018, SYN-020, SYN-021, SYN-039 |

## Jeu obtenu

| | Nombre |
| --- | --- |
| Conséquences obligatoires | 138 |
| … déterministes | 10 |
| … déclarées | 18 |
| … implicites | 110 |
| … illisibles, donc toujours comptées comme oubliées | 9 |

## Ensuite

Le [jeu réconcilié](../../tests/fixtures/g11-1/reference.json) est figé (SHA-256 `4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52`) et le [moteur actuel est mesuré](G11_1_RESULTATS.md).
