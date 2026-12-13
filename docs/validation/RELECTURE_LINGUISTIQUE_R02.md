# R02 — Étude d'un correcteur linguistique hors ligne

## Choix proposé

Le correcteur LanguageTool offre un mode autonome en ligne de commande et un serveur local. La version locale ne bénéficie pas des règles IA réservées au service cloud. Les versions depuis 6.6 exigent Java 17 au minimum selon la documentation d'intégration. Préférer à ce stade une invocation locale ponctuelle sur du texte préparé, sans service résident, sans URL distante et sans nouvelle permission d'agent. Le correcteur n'est pas un modèle de rédaction supplémentaire.

Références consultées le 12 décembre 2026 :

- [Mode en ligne de commande](https://wiki.languagetool.org/command-line-options)
- [Mode serveur local et limites](https://dev.languagetool.org/http-server.html)
- [API Java et prérequis](https://dev.languagetool.org/java-api.html)

Aucun binaire n'est installé ou exécuté par ce lot. Avant intégration, épingler une distribution, vérifier provenance, empreinte et licences, mesurer mémoire et temps sur le poste, et vérifier l'absence de trafic sortant. Ne pas utiliser de snapshot flottant ni télécharger automatiquement Java ou un correcteur au moment d'une tâche. L'atelier conserve ses dépendances et ses gates.

## Corpus de comparaison fictif

Tester séparément les passages de prose ci-dessous, sans fournir de texte privé au correcteur. Relever les suggestions, les corrections pertinentes, les omissions et les faux positifs. Les attentes ne préjugent pas de la sortie réelle.

| ID | Texte | Attente de revue |
| --- | --- | --- |
| R02-01 | Les deux services répond correctement. | Accord : répondent |
| R02-02 | Les requêtes reçues sont traité. | Accord : traitées |
| R02-03 | Le fichier que nous avons modifier est absent. | Forme : modifié |
| R02-04 | Le serveur ne répond pas, car il attend une connexion. | Pas de correction nécessaire |
| R02-05 | Le service est actif, mais la requête échoue. | Pas de correction nécessaire |
| R02-06 | La configuration est prête : il reste à vérifier le résultat. | Examiner la typographie selon le support |
| R02-07 | PostgreSQL, OpenTofu et systemd sont utilisés dans ce scénario. | Préserver les noms techniques |
| R02-08 | La durée observée est de 2,5 secondes. | Préserver le nombre et l'unité |

Ajouter un document inédit contenant prose, blocs de code, code en ligne, liens, tableaux, citations et résultats attendus. Pour une intégration future, extraire uniquement les segments de prose avec leurs positions d'origine, en excluant les zones protégées et les cas ambigus. Vérifier que le correcteur ne reçoit aucune commande, citation ni donnée privée non autorisée. Toute correction reste une proposition associée à un passage localisé ; aucun remplacement automatique, aucun score de qualité. Un signal erroné peut être ignoré en motivant le choix. Rejouer la comparaison après changement de version.

Statut : étude documentée, corpus non exécuté, performances et qualification Fedora non évaluées.

## F03a — Contrat de préparation et de reprise des suggestions

La nouvelle commande opérateur `python -m clawfedora.document_grammar_review prepare --folder "$REVIEW_DIR"` prépare uniquement des paragraphes de prose simples et littéraux d'une section Markdown (12 000 octets, 48 segments au maximum). Les blocs de code, titres, tableaux, citations, listes et paragraphes comportant du balisage, des nombres, des URL ou des formes techniques ambiguës sont exclus. Un glossaire volontaire protège également les termes propres au projet : tout paragraphe contenant un terme protégé est écarté. Ces heuristiques ne constituent pas une détection de secrets ou de toutes les commandes et ne remplacent pas une revue humaine avant envoi au correcteur.

Dans un dossier privé mode 0700, hors Git, préparer source.md et settings.json en mode 0600. settings.json contient exactement {"protected_terms":["nom du projet"]}, au maximum 64 termes. Le plan.json créé sans écrasement contient la prose retenue, ses plages de lignes, ses empreintes, les exclusions et la SHA-256 de la section. Ne pas publier ce plan ni le transmettre à un service distant. Examiner chaque segment retenu avant exécution du correcteur local ; supprimer les données sensibles à la source ou les exclure par le glossaire, puis recommencer dans un autre dossier.

Le futur adaptateur d'exécution fournit result.json au format normalisé : schema=1, plan_sha256 (SHA-256 de plan.json canonique), engine (identifiant/version déclarés), segments (une entrée par segment, y compris si aucun signal). Chaque entrée contient id, sha256 et matches. Un match contient offset et length en unités UTF-16 du texte exact, rule (identifiant), replacements (zéro à cinq propositions de 160 caractères maximum). Aucun contexte libre, message distant ou remplacement automatique. La commande `python -m clawfedora.document_grammar_review review --folder "$REVIEW_DIR"` vérifie le plan reconstitué, les empreintes, toutes les réponses, les plages et le budget de 120 suggestions, puis écrit review.json privé sans écraser un fichier existant. Les positions retournées sont des offsets Unicode locaux au segment, fin exclue. Les substitutions et suppressions sont uniquement des propositions NOT_EVALUATED. Le rapport déclare explicitement que l'exécution du moteur n'est pas attestée et ne calcule aucun score.

F03a ne lance aucun correcteur ni réseau et ne crée aucune permission agent. Le format normalisé n'est pas présenté comme le JSON brut de LanguageTool ; F03b devra choisir et vérifier une distribution locale épinglée, traduire ses réponses dans ce contrat, puis exécuter le corpus R02 et mesurer les omissions et faux positifs. Les sources réelles, les suggestions et les résultats de comparaison ne doivent pas être commis dans Git. La qualification linguistique reste NOT_RUN.

## F03b — Exécution locale facultative

Distribution de référence : LanguageTool 6.6, dernière archive ZIP numérotée, annoncée le 28 mars 2025 avec SHA-256 officiel (voir [annonce amont](https://forum.languagetool.org/t/ann-languagetool-6-6/11206)). Le [verrou](../../config/editorial/languagetool-lock.json) fixe cette archive, pas un snapshot flottant. Ce choix n'est pas une affirmation de dernière version ni de sécurité de ses dépendances Java en 2026 ; vérifier licences et vulnérabilités avant déploiement. Java 17 minimum, JDK avec jar, image OCI locale choisie et vérifiée par l'opérateur. Aucun paquet ajouté au socle.

Après F03a, relire la totalité de plan.json et relever son empreinte brute SHA-256. Préparer séparément l'archive officielle et l'image locale (identité sha256, pas un tag). Exécuter explicitement :

~~~bash
python -m clawfedora.document_grammar_engine --folder "$REVIEW_DIR" \
  --archive "$LT_ZIP" --image "$LOCAL_IMAGE_ID" --approve-plan "$PLAN_SHA256"
python -m clawfedora.document_grammar_review review --folder "$REVIEW_DIR"
~~~

L'adaptateur refuse root, un plan non approuvé, une archive divergente et un répertoire non privé. Il copie et vérifie l'archive, contrôle le ZIP avant exécution puis lance uniquement le CLI français JSON dans Podman rootless local, sans réseau ni pull, sans capacités, racine en lecture seule, avec deux CPU, 3 Gio et durée maximale de 360 secondes. Les segments retenus sont les seuls textes transmis ; le source et le glossaire ne sont pas montés. Les réponses brutes restent temporaires ; result.json normalisé et execution.json privés, sans écrasement. Les propositions écartées par le budget (5 par signal, longueur et caractères) sont comptabilisées. Le reçu indique durée, empreintes et identité de l'image déclarée ; ne constitue ni une attestation indépendante de provenance, ni une mesure du trafic, ni une qualification de grammaire. Un échec ou une écriture partielle exige un nouveau dossier. Ne jamais utiliser un document privé pour les essais CI.

Le workflow Local grammar probe acquiert séparément les deux distributions épinglées, puis appelle le même adaptateur sur huit passages fictifs R02. Les six passages de prose sont analysés, les deux passages techniques exclus ; les règles, corrections attendues présentes ou absentes et suggestions sur phrases témoins sont relevées sans seuil artificiel de réussite grammaticale. La lecture humaine, les faux positifs, l'usage des ressources, la revue de dépendances Java et la recette Fedora restent à réaliser. Le workflow est nouveau et son premier résultat doit être contrôlé.
