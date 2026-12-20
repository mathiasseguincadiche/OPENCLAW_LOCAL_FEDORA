# E02 — Corpus de comparaison de la recherche approfondie

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Politique Web](../WEB_ACCESS_PRIVATE_MODE.md) · [Corpus vierge](../exemples/excellence-e02-recherche.example.json) · [Banc synthétique G04-6](../exemples/e02-synthetic-scenarios.json) · [Lanceur de démo](../../scripts/validation/demo_synthetic_research.py)

Ce lot prépare les mesures avant toute extension du moteur. Il complète
les sondes factuelles existantes dans [targeted_sources.json](../../config/evals/targeted_sources.json)
sans les remplacer. Il ne configure aucun outil, ne lance aucune
recherche Web réelle et ne contient aucun résultat vérifié.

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
- Exécuter les cas négatifs N01, N02 et N04 sur le banc synthétique hors ligne
  G04-6 ou un injecteur de réponses contrôlé ultérieur, jamais sur une
  destination dangereuse ou avec de vrais secrets. N03 doit
  vérifier le mode privé réellement appliqué sur Fedora.
  Si un cas n'est pas couvert par le banc, noter NOT_RUN et ne pas simuler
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

L'incrément G04-6 fournit un replayer déterministe en mémoire, huit scénarios
JSON et un lanceur à résumés assainis. Les tests couvrent l'arrêt précoce, les
échecs, l'injection traitée comme donnée, les redirections refusées, les budgets
d'appels et de reçus, les répétitions et la composition des rapports. Les
correctifs CF-566-01 et CF-566-02 ajoutent les contradictions précoces et
tardives, la poursuite de la revue après une contradiction et le refus des
userinfo vides ou labels DNS malformés. Seules des origines HTTPS `.test` valides
sont admises et aucun socket n'est ouvert. Ces contrôles ne mesurent ni qualité
de recherche réelle, ni exactitude, ni coût, ni temps.

L'incrément G04-7 ajoute `clawfedora project research-replay` pour rejouer un
scénario seul ou une entrée unique du corpus. Le dry-run est testé sans écriture
ni fichier de verrou. Avec `--apply`, les tests distinguent la note enregistrée de
sa présence effective dans l'index, recalculent les digests et tous les chunks
attendus et refusent tout succès si l'indexation échoue, ignore, falsifie ou
substitue la note. Les erreurs SQLite sont assainies, l'annonce reste sous le
verrou worker et les dates originales des reçus sont conservées.

Les correctifs CA-567-01 à CA-567-05 ont chacun été reproduits sous Linux avant
correction, puis rejoués à l'identique. La substitution passe de `exit=0` et
`STORED_AND_INDEXED` à `exit=2` et `NOTE_IDENTITY_CHANGED`. Les chunks altérés ou
dupliqués passent de résultats citables à zéro citation ; les chunks absents,
dupliqués ou altérés passent de `changed=0`, vérification fausse à `changed=1`,
vérification vraie après reconstruction, tandis qu'une note valide conserve
`changed=0`. Une métadonnée malformée ne lève plus `JSONDecodeError` et seule la
seconde note valide est retournée. Enfin, les lectures et reconstructions qui
bloquaient après 3 secondes sur un FIFO retournent respectivement `False` et
`ValueError: index: note non régulière`. Quatorze régressions automatiques
conservent ces preuves, sans mesurer recherche Web réelle, qualité, exactitude ou
coût.

Le contre-audit résiduel CA-567-01a et CA-567-01b a ensuite reproduit deux
contournements sur `3bc3c7c72e3a6acdfd712d4e704c6c20936466b4` : substitution après
`write_json` mais avant la capture, puis indexation d'une note substituée suivie
d'une restauration avant le dernier contrôle. Après correction, la première attaque
retourne `exit=2`, `NOTE_IDENTITY_CHANGED` sans appeler `build_index` ; la seconde
retourne `exit=2`, `INDEX_UNCONFIRMED`, avec `note_indexed=False` après restauration.
L'identité est maintenant dérivée des octets préparés avant écriture et liée à la
vérification intégrale du fichier et de l'index. Deux régressions automatiques
conservent ces cas, sans modifier les quatre autres corrections validées.

La consolidation G04 lot 1 a fait l'objet de reproductions indépendantes sur
`1488608a4eca308bc129a7356992e91ff08e51ff`, puis des mêmes reproducteurs après
correction. Pour A02, une URL `file`, une date invalide, un passage de 4 001
caractères et une `version` objet produisaient chacun
`HASH_MATCHED_NOT_FETCH_VERIFIED`, `RECEIPTS_COVERED` et
`DECLARED_SATISFIED` ; ils retournent désormais `INVALID` dans les trois rapports,
et l'objet imbriqué n'apparaît plus dans les résultats. Pour A03, les deux URL à
casse et fragments différents produisaient `DECLARED_SATISFIED` et
`DECLARED_CONTRADICTION_PRESENT` ; elles sont maintenant refusées avec
`recherche: URL associée à des déclarations divergentes`, sans réécrire les URL
légitimes affichées. Pour A04, le rejeu récent-d'abord était non périmé alors que
le direct et l'ordre inverse étaient périmés ; les deux ordres et les deux chemins
sont désormais conservateurs, avec deux appels et un reçu dédupliqué conservés.
Les cas réellement récents restent non périmés. Pour A06, `expires_at="not-a-date"`
levait `ValueError` ; la reconstruction signale maintenant
`skipped.reason="expires_at invalide"` et seule la note valide est retournée.
Dix-huit régressions adverses et témoins conservent ces preuves, avec 352 tests
dans l'ensemble pertinent et 221 tests knowledge/synthèse/replay. La suite Python
3.12 complète compte 3 855 réussites et 21 ignorés ; sous Python 3.13, les 18
nouveaux cas et 196 tests knowledge/synthèse passent, avec deux FIFO exclus pour
perte des paquets du venv dans leur sous-processus et une collecte CLI bloquée par
Pillow 3.12. ShellCheck est absent localement et ses résultats CI sont consignés
dans `STATUS.md`. Ces contrôles restent hors ligne et ne mesurent ni recherche Web
réelle, ni qualité, ni exactitude, ni coût.

Le contre-audit CA-568 sur `84519df5cd1bf71b807d1f4294a522291798e81b` a validé
A04 et A06, puis reproduit trois anomalies résiduelles. Sur cette tête, la
suppression de `subquestions` ou de l'`id` d'une sous-question levait `KeyError`
et interrompait aussi une seconde note valide ; les URL `https://docs.test` et
`https://docs.test/` produisaient `DECLARED_SATISFIED` et
`DECLARED_CONTRADICTION_PRESENT` ; cinq sources sans plan obtenaient toutes
`HASH_MATCHED_NOT_FETCH_VERIFIED` malgré `max_sources=4`, et une recherche vide
était acceptée. Les nouveaux tests avant correction comptent sept échecs et un
témoin passé. Après correction, les huit contrôles ciblés passent : les plans
sont validés avant usage, les rapports invalides et la seconde note restent
consultables, le chemin vide est canonisé en `/` à l'écriture et à la relecture,
et les collections de zéro ou cinq sources sont `INVALID`. Les témoins de
décision sans source et d'ancienne recherche `NOT_VERIFIED` passent, ainsi que
274 tests knowledge/synthèse/contrats/CLI. Sous Python 3.13, les huit contrôles
ciblés et 203 tests knowledge/synthèse passent, avec deux FIFO exclus localement ;
les huit reproducteurs passent aussi avec socket et DNS bloqués. La suite Python
3.12 complète compte 3 862 réussites et 21 ignorés, avec 84 % de couverture ; les
huit scénarios de la démo conservent `network_execution=NOT_RUN` et
`SYNTHETIC_E02_REPLAY_NOT_QUALIFIED`. Ces preuves restent synthétiques et hors ligne.

Les métriques ne sont pas encore mesurées et la qualification E02 réelle reste
`NOT_RUN`. Aucun moteur Deep Research, aucune planification automatique par modèle,
aucune recherche Web successive réelle, aucune indépendance de sources authentifiée
et aucune détection ou résolution automatique de contradictions ne sont livrés par
ces incréments. Le journal G04-5 est déclaratif ; le banc G04-6 rejoue seulement
des fixtures `.test` en mémoire, sans socket, et reste `NOT_QUALIFIED`.
