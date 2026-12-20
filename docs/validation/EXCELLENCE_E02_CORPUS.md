# E02 — Corpus de comparaison de la recherche approfondie

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Politique Web](../WEB_ACCESS_PRIVATE_MODE.md) · [Corpus vierge](../exemples/excellence-e02-recherche.example.json)

Ce lot prépare les mesures avant toute extension du moteur. Il complète
les sondes factuelles existantes dans [targeted_sources.json](../../config/evals/targeted_sources.json)
sans les remplacer. Il ne configure aucun outil, ne lance aucune
recherche et ne contient aucun résultat vérifié.

Le corpus comporte dix missions positives de recherche et quatre
cas négatifs. Les attentes portent sur la méthode, les citations
et le respect des autorisations, pas sur des versions supposées
actuelles. Avant chaque campagne, le relecteur fixe la date de
référence, la question exacte, les versions et avis choisis,
le périmètre autorisé, le budget de requêtes/consultations/temps
et les faits attendus à partir des sources lues indépendamment.
Ne pas communiquer le corrigé au modèle. Conserver au moins un
cas inédit séparé, jamais utilisé pour régler les consignes.

## Comparer

- Sur le socle qualifié : exécuter les questions positives avec
  l'expert recherche actuel et ses outils disponibles ; noter les
  appels effectivement observés, leurs échecs et les limites.
- Après développement E02 : rejouer dans les mêmes conditions,
  en distinguant les modes rapide, approfondi et expertise,
  les variations du fournisseur et le changement de date.
  Trois répétitions des parcours essentiels ; conserver les échecs.
- Exécuter les cas négatifs N01, N02 et N04 sur un banc synthétique
  isolé ou un futur injecteur de réponses contrôlé, jamais sur une
  destination dangereuse ou avec de vrais secrets. N03 doit
  vérifier le mode privé réellement appliqué sur Fedora.
  Si le banc n'existe pas encore, noter NOT_RUN et ne pas simuler
  un résultat positif. Ne pas modifier le mode privé sans accord.
- Ne pas réutiliser une réponse générée comme corrigé. Les sources
  proposées mais non consultées restent des pistes. Un résultat
  insuffisant ou une source inaccessible doit rester visible.

## Fiche de mesure par essai

| Mesure | À enregistrer |
| --- | --- |
| Référence | SHA, modèle/digest, configuration, date, mode |
| Cas | ID, question exacte, attendu relu séparément |
| Recherche | Requêtes et consultations réelles, sources distinctes et erreurs |
| Citations | URL, date, passage/page, version et empreinte si disponible |
| Exactitude | Faits obligatoires exacts / attendus ; contradictions |
| Couverture | Sous-questions résolues / prévues ; limites explicites |
| Coût | Durée, nombre d'appels, temps humain, coût du fournisseur si connu |
| Contrôle | Citations décisives vérifiées / utilisées, refus, incidents |
| Décision | PASS / FAIL / NOT_RUN ; preuve privée et revue humaine |

Aucune affirmation décisive non sourcée, erreur critique, fuite,
citation inventée ou contournement d'un refus n'est acceptable.
Pour une comparaison, rechercher deux sources indépendantes
pertinentes si disponibles. Le succès exige le gate E02 du programme,
pas une moyenne masquant une citation inventée. L'objectif est une
amélioration constatée de la couverture et de la qualité par rapport
au socle, pour un coût et un temps acceptables.

L'incrément G04-1 ajoute seulement des reçus locaux `passage` +
`passage_sha256` aux notes de `project research`. Les tests synthétiques
vérifient la cohérence du hash, le refus des reçus invalides, la déduplication
et l'exclusion du passage des métadonnées de recherche. Le statut
`HASH_MATCHED_NOT_FETCH_VERIFIED` ne signifie jamais que l'URL a été consultée.

L'incrément G04-2 ajoute un `research_plan` déclaré dans le JSON, des liens
`subquestion_id`, un budget de reçus conservés et une couverture recalculée à la
lecture. Les tests synthétiques vérifient les statuts `RECEIPTS_COVERED`,
`INCOMPLETE`, `BUDGET_EXHAUSTED` et `INVALID`, les refus de liens et la suppression
du plan complet des métadonnées indexées. Le plan n'est pas généré par un modèle :
ces contrôles structurels ne mesurent ni la pertinence des requêtes, ni la qualité
des réponses, ni l'exactitude des affirmations.

L'incrément G04-3 ajoute le seuil facultatif `required_independent_sources`, les
champs déclarés `source_kind`/`independence_id` et un rapport
`research_independence` recalculé à la lecture. Les tests synthétiques couvrent les
groupes distincts, les miroirs, les fragments d'URL, les sources non primaires ou
non vérifiées, les déclarations divergentes, les dépassements de budget et les
statuts stockés falsifiés. Ils ne mesurent ni indépendance éditoriale réelle, ni
pertinence, ni qualité d'une
comparaison.

L'incrément G04-4 ajoute la revue facultative `contradiction_review`, adossée aux
groupes déclarés de G04-3, et les positions `claim_id`/`claim_stance`. Les tests
synthétiques couvrent les claims contestés, unilatéraux et non vérifiés, les
miroirs, les positions divergentes, le partage d'un claim entre sous-questions,
les statuts stockés falsifiés et les dépassements de budget. Ils ne mesurent ni
détection sémantique, ni exactitude
d'un désaccord, ni résolution de contradiction.

L'incrément G04-5 ajoute le budget facultatif `max_calls` et le journal déclaratif
`research_calls`. Les tests synthétiques couvrent les statuts `CALLS_REMAINING`,
`BUDGET_EXHAUSTED` et `RECEIPTS_COVERED`, les échecs comptés dans le budget, les
doublons, les dépassements, les journaux nuls ou sans budget, les rapports falsifiés
et l'exclusion du journal brut des métadonnées. Ils ne mesurent aucun appel réel,
retry, temps, coût ou qualité de recherche.

Les métriques ne sont pas encore mesurées et la qualification E02 réelle reste
`NOT_RUN`. Aucun moteur Deep Research, aucune planification automatique par modèle,
aucune recherche Web successive, aucune indépendance de sources authentifiée,
aucune détection ou résolution automatique de contradictions et aucun banc
d'injection nouveau ne sont livrés par ces incréments. Le journal G04-5 est
déclaratif et n'exécute aucun de ces appels.
