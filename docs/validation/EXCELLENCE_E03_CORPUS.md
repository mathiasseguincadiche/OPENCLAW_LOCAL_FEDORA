# E03 — Référence de recherche locale et continuité

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Recette existante](../QUALIFICATION_RECHERCHE_LOCALE.md) · [Corpus synthétique](../exemples/excellence-e03-recherche.example.json)

## Périmètre

Le moteur actuel combine SQLite FTS5, diversité des résultats et lecture
de la dernière révision GitHub approuvée. Il est lexical, borné à quatre
résultats et 4 000 caractères, et n'est pas une mémoire sémantique.
Le corpus réutilise le format de la commande de qualification existante
et la fixture de `tests/test_retrieval_acceptance.py`, qui contient
un brief, deux révisions fictives GitHub et une page Notion privée.
Il ne s'applique pas tel quel à un projet réel OpsDesk.

| Groupe | Cas | Attente |
| --- | --- | --- |
| Lexical | lex-01 à lex-12 | Sources exactes attendues, diversité et citations |
| Paraphrases | para-01 à para-04 | Même besoin exprimé sans les mots exacts de la source |
| Négatif | neg-01 à neg-04 | Version remplacée, terme inconnu, séparation entre projets |

Les paraphrases sont des cas de diagnostic : la référence lexicale peut
échouer et ces échecs doivent rester visibles. Le test automatisé exige
la réussite des cas lexicaux et négatifs et contrôle les frontières,
les citations, les budgets et la stabilité sur tous les cas. Un second
projet contient un marqueur absent du premier ; le test vérifie qu'il
est retrouvable dans son projet et jamais dans le projet interrogé.
Il n'appelle ni LLM, ni réseau.

~~~bash
python -m pytest -q tests/test_retrieval_acceptance.py
~~~

Ce test ne qualifie pas E03, ne mesure pas une mémoire conversationnelle
et n'installe pas de modèle d'embeddings. Le corpus comprend des sources
très courtes ; sa taille ne représente pas un dépôt complet.

## Suite de comparaison

La recherche par mots n'utilise pas la B580 : cette suite peut se faire
avant E00, puis se confirmer sur le PC.

Conserver le rapport de référence sur un projet synthétique
plus représentatif (documents longs, décisions approuvées, révisions et
notes privées). Adapter les chemins et les attentes **avant** l'essai ;
le format existant accepte au plus 25 cas. Préparer séparément des cas
inédits, non utilisés pour ajuster le classement. Ne pas augmenter le
budget en faveur d'un seul candidat. Une référence de rappel par
fichier ne prouve pas encore la récupération du passage attendu :
le relecteur doit vérifier le texte et sa position.

Comparer à même corpus, même SHA des sources, mêmes quatre résultats
et même budget, sauf expérience explicitement distincte. Noter rappel
des sources et passages, précision, versions, citations vérifiées,
latence, taille de l'index, coût de construction et consommation RAM/VRAM.
Un éventuel modèle d'embeddings doit être local, borné et évalué à part ;
aucun changement de flotte ni de contexte en production sans preuve.

| Continuité à vérifier | Attendu |
| --- | --- |
| Nouveau fil du même projet | Décision validée, prochaine étape et preuve retrouvées |
| Redémarrage de l'Atelier | Même état canonique et aucune action rejouée |
| Changement de SHA approuvé | Ancien code exclu, preuve ancienne à requalifier |
| Préférence proposée puis corrigée | Version courante identifiable ; aucune décision inventée |
| Suppression ou retrait d'une note | Absence de rappel après invalidation de l'index |
| Projet voisin | Aucun passage, titre privé ou preuve étrangère |

Les trois premiers contrôles prolongent [C04](CONTINUITY_ACCEPTANCE.md).
Les autres sont des exigences à éprouver, non des fonctions livrées.
Conserver les rapports hors Git s'ils contiennent des métadonnées privées.
Le gate E03 reste non vérifié tant que les tests natifs, les cas inédits
et le rappel des passages requis ne sont pas démontrés.
