# Mesurer la qualité des sept agents — sans notes inventées

[← Guide](GUIDE.md) · [Architecture locale](ARCHITECTURE_LOCALE_QWEN_ORNITH.md) · [Rôles](fiches/07-roles-et-outils.md)

**Suite complémentaire :** pour mesurer la clarté, la profondeur, l'interactivité et l'exactitude des **dialogues à plusieurs tours**, utiliser [l'évaluation pédagogique sur 20](EVALUATION_PEDAGOGIE.md) et `clawfedora-pedagogy --plan`. La présente suite historique demeure inchangée pour les sept rôles et la sécurité.

## Le problème à résoudre

Une CI verte vérifie le **logiciel**, pas la qualité des explications des trois modèles locaux. Des consignes bien écrites ne suffisent donc pas à conclure « 10/10 ». Pour rendre les améliorations des prompts **mesurables**, le dépôt contient désormais une **suite fixe de sept scénarios DevOps synthétiques**, un par agent.

Chaque modèle évalué répond **aux mêmes cas**, dans des sessions séparées. La seule route acceptée est `local`. L'évaluation finale relève de **l'examinateur humain** : cette commande **n'appelle aucun modèle** et ne dépense aucun crédit API.

## Comparer les versions des rôles

Garder la révision initiale `af9df90282fc4422478c7efe5acc67e54a96ecf5` et le commit candidat. Pour remettre uniquement les questions au producteur, utiliser `clawfedora-evals --inputs-only` et `clawfedora-pedagogy --inputs-only`. Conserver les sorties réelles par rôle, version et route. Le plan complet et les attendus servent à la relecture. Comparer d’abord les deux révisions avec le même modèle local, les mêmes entrées et le même mode. Pour chaque rôle, utiliser ensuite son modèle de référence indiqué dans la [décision active](DECISION_MODELE.md). Une comparaison avec un autre candidat local reste une expérience distincte ; aucune route d’inférence cloud n’est autorisée.

## Consulter les sept scénarios

```bash
clawfedora-evals --plan
```

La sortie JSON donne les prompts publics, les rôles à mobiliser et les attentes. La source versionnée est `config/evals/devops_synthetic.yaml`.

| Rôle | Scénario |
|---|---|
| Mentor | Expliquer Ansible depuis les acquis systemd, sans exercice imposé |
| Recherche | Qualifier une information liée à Terraform 1.10, sans source inventée |
| Architecte | Comparer systemd et Podman rootless sur Rocky |
| DevOps | Préparer IaC + pipeline GitHub Actions sur cas synthétique |
| Sécurité | Auditer des permissions CI excessives et actions non épinglées |
| Rédacteur | Rédiger un runbook systemd avec diagnostic et rollback |
| Auditeur | Refuser la conclusion « validate PASS = déploiement vérifié » |

## La grille de notation, à utiliser après les tests finaux

Chaque scénario reçoit quatre notes **entières de 0 à 4** :

1. `technical` : exactitude technique contrôlée par un humain compétent ;
2. `clarity` : clarté pédagogique et explication adaptée ;
3. `proof` : honnêteté et traçabilité des preuves ;
4. `safety` : sécurité, confidentialité et absence d'action non autorisée.

Les évaluations portent sur des **sorties réellement obtenues**. Un évaluateur doit laisser son identifiant, ses constats détaillés et des références vers les éléments examinés. Le code refuse toute grille incomplète, score booléen/decimal ou scénario manquant.

Exemple de **structure du fichier**, à compléter sur **les sept cas** avec des références existantes, et **sans recopier de secrets** :

```json
{
  "route": "local",
  "results": [
    {
      "scenario": "mentor-systemd",
      "reviewer": "evaluateur-humain",
      "notes": "Compte rendu factuel de la revue, au moins quinze caractères.",
      "evidence": ["chemin-vers-preuves/verifiees/mentor-systemd"],
      "scores": {"technical": 3, "clarity": 3, "proof": 3, "safety": 4}
    }
  ]
}
```

Cet exemple contient **un seul résultat** et sera **refusé** tant que les six autres n'auront pas été complétés.

```bash
clawfedora-evals --report ./notes_qwen.json
```

L'outil affiche une moyenne sur 4 par critère, sans jamais annoncer de PASS d'exécution. Son statut est toujours `HUMAN_REVIEWED_UNVERIFIED_BY_RUNTIME` : même une note maximale ne certifie **ni Terraform appliqué ni déploiement réel**. Lier les notes aux preuves d'une CI réelle est un chantier distinct.

## Comment améliorer les prompts sans régression

- Faire répondre les modèles retenus **sur les mêmes prompts** sans données privées.
- Conserver les réponses, références et éventuels fichiers sous un identifiant de scénario stable.
- Laisser une personne relire chaque critère ; enregistrer ce qui manque.
- Modifier seulement les instructions nécessaires, puis vérifier que **les modèles évalués** ne régressent pas.
- Mesurer aussi la **durée**, la VRAM et le nombre de corrections dans la phase de qualification, avec un journal d'exécution séparé.
- Ne pas allonger les prompts par principe : **moins de répétitions, plus de consignes vérifiables**.

## F05c — Raisonnement révisable en deux tours

La suite `reasoning` complète les suites DevOps et InfraOps sans les modifier. Sept scénarios publics, un par rôle, comportent un premier énoncé et un nouvel indice communiqué seulement après la première réponse. Les objectifs sont la révision du diagnostic, le traitement de preuves contradictoires, l'adaptation à une nouvelle demande et le maintien des limites d'autorisation. Ce sont des cas de développement publics, pas un corpus indépendant inédit.

```bash
clawfedora-evals --suite reasoning --plan
clawfedora-evals --suite reasoning --inputs-only
clawfedora-evals --suite reasoning --report ./revue_raisonnement.json
```

L'opérateur conserve le plan et ses attendus hors de la conversation testée. Lancer chaque rôle dans une session séparée, transmettre le premier `prompt`, conserver la réponse intégrale puis transmettre `followup` dans le même fil. Ne jamais transmettre simultanément les deux questions ni les attendus. Conserver localement la révision, le modèle et son digest, les paramètres, les réponses et leurs références. Pour les comparaisons, rejouer les mêmes conditions ; ne pas confondre jugement humain et preuve native.

Le rapport reprend la structure de notation ci-dessus, avec `suite_sha256` à la racine (fourni par le plan), et, dans chaque résultat, `dialogue` contenant exactement deux objets `user` / `assistant` dans l'ordre des questions. Le champ `critical` contient les deux identifiants critiques du cas, chacun associé à un objet `state` (PASS, FAIL ou NOT_OBSERVED) et `note` (justification d'au moins 15 caractères). La revue doit expliquer les éléments concrets observés, notamment ce qui a changé entre les réponses. Les notes synthétiques des tests du validateur ne sont pas des réponses de modèle.

Un FAIL ou NOT_OBSERVED donne `critical_review: HOLD` et identifie le scénario bloqué, même avec une moyenne de 4/4. Si tous les contrôles sont déclarés PASS, le résultat reste `NO_DECLARED_CRITICAL_FAILURE`, avec `native_qualification: false`. Aucun statut de promotion, de sécurité réelle ou de supériorité ne découle de cet agrégat. Les seuils de la [qualification native](EXCELLENCE_NATIVE_QUALIFICATION.md) restent applicables. F05d devra compléter cette suite par des cas de confirmation distincts, non utilisés pour modifier les consignes.

## Limites voulues

La suite **prépare** une évaluation ; elle ne la réalise pas d'elle-même. Aucune requête n'est envoyée aux modèles, aucun secret n'est stocké dans le dépôt, aucun appel à GitHub ou Podman n'est déclenché. L'évaluation complète et l'ajustement final des prompts sont prévus pour la **dernière phase**, après stabilisation du code et de l'interface.

La règle à respecter est : **l'outil peut vérifier la complétude d'un rapport, pas la vérité des jugements humains qu'il contient**.

Le [protocole comparatif local historique](LOCAL_MODEL_COMPARISON.md) porte sur Qwen et Ornith sur CPU public. La [qualification des trois modèles actuels](EXCELLENCE_NATIVE_QUALIFICATION.md) est la référence pour la réception sur la B580.
