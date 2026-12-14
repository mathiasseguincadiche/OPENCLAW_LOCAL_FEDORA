# R02 — Étude d'un correcteur linguistique hors ligne

## Choix proposé

Le correcteur LanguageTool offre un mode autonome en ligne de commande et un serveur local. La version locale ne bénéficie pas des règles IA réservées au service cloud. Les versions depuis 6.6 exigent Java 17 au minimum selon la documentation d'intégration. Préférer à ce stade une invocation locale ponctuelle sur du texte préparé, sans service résident, sans URL distante et sans nouvelle permission d'agent. Le correcteur n'est pas un modèle de rédaction supplémentaire.

Références consultées le 12 décembre 2026 :

- [Mode en ligne de commande](https://wiki.languagetool.org/command-line-options)
- [Mode serveur local et limites](https://dev.languagetool.org/http-server.html)
- [API Java et prérequis](https://dev.languagetool.org/java-api.html)

Aucun binaire n'était installé ou exécuté pendant cette étude initiale. Avant intégration, épingler une distribution, vérifier provenance, empreinte et licences, mesurer mémoire et temps sur le poste, et vérifier l'absence de trafic sortant. Ne pas utiliser de snapshot flottant ni télécharger automatiquement Java ou un correcteur au moment d'une tâche. L'atelier conserve ses dépendances et ses gates.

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

Statut de l'étude initiale : corpus alors non exécuté. Voir F03b et F03c ci-dessous pour les observations ultérieures ; la qualification Fedora reste ouverte.

## F03a — Contrat de préparation et de reprise des suggestions

La nouvelle commande opérateur `python -m clawfedora.document_grammar_review prepare --folder "$REVIEW_DIR"` prépare uniquement des paragraphes de prose simples et littéraux d'une section Markdown (12 000 octets, 48 segments au maximum). Les blocs de code, titres, tableaux, citations, listes et paragraphes comportant du balisage, des nombres, des URL ou des formes techniques ambiguës sont exclus. Un glossaire volontaire protège également les termes propres au projet : tout paragraphe contenant un terme protégé est écarté. Ces heuristiques ne constituent pas une détection de secrets ou de toutes les commandes et ne remplacent pas une revue humaine avant envoi au correcteur.

Dans un dossier privé mode 0700, hors Git, préparer source.md et settings.json en mode 0600. settings.json contient exactement {"protected_terms":["nom du projet"]}, au maximum 64 termes. Le plan.json créé sans écrasement contient la prose retenue, ses plages de lignes, ses empreintes, les exclusions et la SHA-256 de la section. Ne pas publier ce plan ni le transmettre à un service distant. Examiner chaque segment retenu avant exécution du correcteur local ; supprimer les données sensibles à la source ou les exclure par le glossaire, puis recommencer dans un autre dossier.

Le futur adaptateur d'exécution fournit result.json au format normalisé : schema=1, plan_sha256 (SHA-256 de plan.json canonique), engine (identifiant/version déclarés), segments (une entrée par segment, y compris si aucun signal). Chaque entrée contient id, sha256 et matches. Un match contient offset et length en unités UTF-16 du texte exact, rule (identifiant), replacements (zéro à cinq propositions de 160 caractères maximum). Aucun contexte libre, message distant ou remplacement automatique. La commande `python -m clawfedora.document_grammar_review review --folder "$REVIEW_DIR"` vérifie le plan reconstitué, les empreintes, toutes les réponses, les plages et le budget de 120 suggestions, puis écrit review.json privé sans écraser un fichier existant. Les positions retournées sont des offsets Unicode locaux au segment, fin exclue. Les substitutions et suppressions sont uniquement des propositions NOT_EVALUATED. Le rapport déclare explicitement que l'exécution du moteur n'est pas attestée et ne calcule aucun score.

F03a ne lance aucun correcteur ni réseau et ne crée aucune permission agent. Le format normalisé n'est pas présenté comme le JSON brut de LanguageTool ; F03b devra choisir et vérifier une distribution locale épinglée, traduire ses réponses dans ce contrat, puis exécuter le corpus R02 et mesurer les omissions et faux positifs. Les sources réelles, les suggestions et les résultats de comparaison ne doivent pas être commis dans Git. La qualification linguistique reste NOT_RUN.

## F03b — Exécution locale facultative

Distribution de référence : LanguageTool 6.6, dernière archive ZIP numérotée, annoncée le 28 mars 2025 avec SHA-256 officiel (voir [annonce amont](https://forum.languagetool.org/t/ann-languagetool-6-6/11206)). Le [verrou](../../config/editorial/languagetool-lock.json) fixe cette archive, pas un snapshot flottant. Ce choix n'est pas une affirmation de dernière version ni de sécurité de ses dépendances Java en 2026 ; vérifier licences et vulnérabilités avant déploiement. Java 17 minimum, JDK avec jar, image OCI locale choisie et vérifiée par l'opérateur. Aucun paquet ajouté au socle.

Procédure historique F03b, suspendue depuis F03e : ne pas exécuter sur un document de travail. Après F03a, relire la totalité de plan.json et relever son empreinte brute SHA-256. Préparer séparément l'archive officielle et l'image locale (identité sha256, pas un tag). Exécuter explicitement :

~~~bash
python -m clawfedora.document_grammar_engine --folder "$REVIEW_DIR" \
  --archive "$LT_ZIP" --image "$LOCAL_IMAGE_ID" --approve-plan "$PLAN_SHA256"
python -m clawfedora.document_grammar_review review --folder "$REVIEW_DIR"
~~~

L'adaptateur refuse root, un plan non approuvé, une archive divergente et un répertoire non privé. Il copie et vérifie l'archive, contrôle le ZIP avant exécution puis lance uniquement le CLI français JSON dans Podman rootless local, sans réseau ni pull, sans capacités, racine en lecture seule, avec deux CPU, 3 Gio et durée maximale de 360 secondes. Les segments retenus sont les seuls textes transmis ; le source et le glossaire ne sont pas montés. Les réponses brutes restent temporaires ; result.json normalisé et execution.json privés, sans écrasement. Les propositions écartées par le budget (5 par signal, longueur et caractères) sont comptabilisées. Le reçu indique durée, empreintes et identité de l'image déclarée ; ne constitue ni une attestation indépendante de provenance, ni une mesure du trafic, ni une qualification de grammaire. Un échec ou une écriture partielle exige un nouveau dossier. Ne jamais utiliser un document privé pour les essais CI.

Le workflow Local grammar probe acquiert séparément les deux distributions épinglées, puis appelle le même adaptateur sur huit passages fictifs R02. Les six passages de prose sont analysés, les deux passages techniques exclus ; les règles, corrections attendues présentes ou absentes et suggestions sur phrases témoins sont relevées sans seuil artificiel de réussite grammaticale. La lecture humaine, les faux positifs, l'usage des ressources, la revue de dépendances Java et la recette Fedora restent à réaliser. Le premier résultat du workflow est consigné ci-dessous.

## F03c — Observation réelle et corpus de confirmation

### Résultat archivé de F03b

Le [journal CI de la PR 513](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49159422430/job/151224550480) atteste le premier passage réussi sur Ubuntu le 13 décembre 2026 (commit 877c742595b863a50df137cec12d13464516f95e). Les observations ci-dessous sont celles du rapport historique, dont le contrôle cherchait la présence d'une proposition attendue sans vérifier l'effet exact du remplacement.

| Indicateur | Observation historique |
| --- | --- |
| Passages analysés | 6 |
| Passages protégés | 2 |
| Cas fautifs avec proposition attendue présente | 3 sur 3 |
| Cas témoins avec signal | 0 sur 3 |
| Signaux normalisés | 4 |
| Alternatives omises | 0 |
| Durée du conteneur, nettoyage compris | 34,649 s |

R02-01 : ACCORD_SUJET_VERBE ; R02-02 : ETRE_VPPA_OU_ADJ ; R02-03 : AUX_AVOIR_VCONJ et R_VAVOIR_VINF. Les trois phrases témoins n'ont reçu aucun signal. Les deux passages techniques ont été exclus. Ce résultat porte sur un petit corpus fictif : il ne mesure ni la précision générale, ni la mémoire réelle, ni le trafic observé, ni les performances du poste Fedora.

### Protocole de confirmation

Le [script de validation](../../scripts/validation/grammar_local_probe.py) conserve les huit cas R02 et ajoute dix-huit cas F03c fixés avant leur première exécution. Le rapport sépare les deux populations : ne pas agréger les résultats pour masquer une omission ou un signal sur un témoin. Le corpus entier est public et fictif ; aucun document de travail n'est accepté en entrée.

| Population | R02 | F03c |
| --- | --- | --- |
| Erreurs avec correction de référence | 3 | 6 |
| Témoins de prose | 3 | 4 |
| Cas à protéger | 2 | 8 |
| Total | 8 | 18 |

Les erreurs couvrent les accords sujet-verbe, adjectif, participe passé et infinitif. Les témoins incluent une proposition conditionnelle et un paragraphe sur deux lignes. Les exclusions F03c couvrent code en ligne, bloc de code, lien, citation, tableau, glossaire, nombre et liste. L'éligibilité est vérifiée par ligne de départ et égalité exacte du texte, avant l'exécution du moteur. Une sélection inattendue arrête la recette.

La mesure d'une correction attendue exige que l'application hypothétique d'une seule alternative, à la plage Unicode validée, produise exactement le paragraphe de référence. Elle n'écrit rien dans la source. Une alternative correcte au mauvais endroit ne compte pas ; plusieurs signaux équivalents ne font compter le cas qu'une seule fois. Le rapport conserve aussi le nombre de signaux exacts et les autres signaux à examiner.

Le rapport synthétique de schéma 2 distingue les cas attendus trouvés, les témoins avec signal et les signaux non classés. Ces derniers ne sont pas assimilés automatiquement à des faux positifs ; seule une revue du texte et du sens permet de le décider. Une correction absente ne fait pas échouer la CI technique : elle reste visible comme omission. Les erreurs de sélection, d'intégrité ou d'exécution restent bloquantes. La revue humaine reste NOT_RUN, la cible Fedora NOT_TESTED et aucun score éditorial n'est calculé.

Le moteur, son verrou, l'isolation et les permissions demeurent inchangés. Pour la réception locale, reprendre le corpus sur Fedora avec les mêmes identités, consigner le temps et la mémoire observés, vérifier les signaux non classés, examiner les licences et vulnérabilités des composants Java et la provenance de l'image. Le corpus fixe ne remplace ni des textes inédits de modèles ni la revue indépendante R14. La qualification de déploiement reste ouverte.

### Résultat de confirmation F03c

La [CI de la PR 514](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49163068206/job/151236275015), sur le commit 44988764d61c68ab39b707e6ada67726d423d017, a confirmé le corpus le 13 décembre 2026. La première population obtient trois corrections exactes sur trois ; la seconde cinq sur six. Les sept témoins sont sans signal et les dix exclusions sont respectées. Treize signaux, aucune alternative omise, un signal non classé (F03C-02, PEUT_ETRE_VPPA_OU_ADJ). Le cas F03C-06, « Le service a été arrêter avant la sauvegarde. », n'a produit aucun signal. Ne pas modifier le corpus pour effacer cette omission. Durée du conteneur : 96,202 s sur Ubuntu CI (77,011 s au premier passage de la PR). Ces durées ne constituent pas un benchmark Fedora. Aucune revue humaine indépendante n'est attestée.

## F03d — Chaîne d'approvisionnement du correcteur facultatif

### Licences et provenance

Le cœur de LanguageTool est annoncé sous LGPL 2.1 ou ultérieure ; le [POM de la version 6.6](https://central.sonatype.com/artifact/org.languagetool/languagetool-parent/6.6) distingue le code source des ressources soumises à d'autres licences. Le [README amont des licences tierces](https://github.com/languagetool-org/languagetool/blob/f13e71a7fe85a122290826fd691d267d64e97c33/languagetool-standalone/src/main/resources/third-party-licenses/README.txt) et les notices effectivement présentes dans le ZIP doivent être confrontés aux composants distribués. Ne pas considérer la licence du cœur comme couvrant l'ensemble des bibliothèques et dictionnaires. Aucun binaire ni dictionnaire supplémentaire n'est redistribué par cette PR ; toute redistribution future exige sa propre revue.

L'archive et le digest OCI de CI restent ceux du verrou F03b. Le SHA-256 du ZIP établit l'identité des octets comparés à l'empreinte publiée, pas une signature vérifiée. Le digest OCI fixe une référence de récupération ; l'identité locale observée n'est pas une attestation indépendante de provenance. Consulter les [pratiques de sécurité Adoptium](https://adoptium.net/docs/secure-software) et les [sources de construction des images](https://github.com/adoptium/containers). L'attestation du JDK exact, la correspondance avec l'image cible et les vulnérabilités de l'OS de base et du JDK ne sont pas établies par cet inventaire.

### Inventaire statique et recherche de vulnérabilités connues

Après acquisition séparée du ZIP public, exécuter :

~~~bash
python scripts/validation/grammar_supply_chain.py --archive "$LT_ZIP"
python scripts/validation/grammar_supply_chain.py --archive "$LT_ZIP" --query-osv
~~~

Le script réutilise la vérification d'intégrité et de structure de F03b, n'exécute aucun JAR et ne décompresse rien dans le système de fichiers au-delà de la copie temporaire vérifiée. Il recense les JAR de premier niveau du ZIP, leurs empreintes, les coordonnées Maven littérales découvertes dans les fichiers pom.properties et les chemins et empreintes des notices reconnues. Les JAR sans coordonnées, non lisibles, hors budget, les métadonnées invalides et les JAR imbriqués non inspectés restent visibles. Il ne déduit pas de version d'un nom de fichier. Ce n'est pas une nomenclature logicielle exhaustive : les composants embarqués sans métadonnées, les ressources non identifiées et les licences héritées restent à examiner.

Par défaut aucun réseau. L'option explicite --query-osv transmet uniquement les coordonnées Maven de la distribution publique à l'[API OSV querybatch](https://google.github.io/osv.dev/post-v1-querybatch/), par lots bornés, hors du correcteur isolé. Le rapport date la recherche, distingue les coordonnées découvertes et interrogées, conserve les identifiants d'avis et marque toute réponse incomplète ou paginée comme INCOMPLETE_QUERY_FAILED. Une absence d'avis ne vaut pas absence de vulnérabilité. Les identifiants ne sont pas des verdicts d'exploitabilité ; examiner leurs plages, correctifs et pertinence. Le workflow publie un artefact séparé contenant uniquement ces métadonnées publiques, sans texte utilisateur. Une indisponibilité OSV reste visible dans le rapport mais ne transforme pas le contrôle technique du correcteur en échec réseau. Aucun seuil d'acceptation de déploiement n'est ajouté.

### Conditions restantes avant déploiement

- Lire et rapprocher les licences tierces et les notices des composants et ressources réels ; traiter les entrées non résolues.
- Examiner chaque avis retourné, avec version affectée, correctif et décision motivée ; compléter par un inventaire et une recherche indépendants pour les composants non identifiés.
- Vérifier la provenance du JDK et de l'image OCI sélectionnée, leurs composants et les avis de sécurité correspondants.
- Archiver les preuves datées de cette revue, puis répéter après changement de ZIP, d'image ou d'avis de sécurité.

La PR prépare et collecte des preuves ; elle ne prononce aucune autorisation de déploiement. La CI F03d a fourni son premier inventaire et les résultats OSV, consignés dans F03e ci-dessous. Les restrictions d'exécution locale F03b, le contrat de relecture et les gates du socle restent identiques.

## F03e — Résultat de la recherche et suspension du déploiement

La [CI de la PR 515](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49165190150/job/151242965946) du 13 décembre 2026 a terminé la recherche pour toutes les coordonnées Maven découvertes. Les résultats sont conservés dans le [relevé daté](../../config/editorial/languagetool-observations-49165190150.json), avec les identifiants des avis et les composants non identifiés. Il s'agit d'une observation historique, non d'une base de vulnérabilités actualisée.

| Indicateur | Observation |
| --- | ---: |
| JAR inspectés | 141 |
| Coordonnées Maven distinctes interrogées | 113 |
| JAR sans coordonnées Maven | 42 |
| Coordonnées associées à des avis | 11 |
| Identifiants d'avis distincts | 47 |
| Notices externes recensées | 20 |
| JAR imbriqués détectés et non inspectés | 0 |

Les familles concernées comprennent Logback, Jackson, Guava, Netty, OGNL, Commons Lang, OpenNLP, JSON et MariaDB JDBC. Les avis exigent une revue de leur portée et des versions corrigées ; le nombre d'avis ne mesure pas leur gravité ni leur exploitabilité dans le CLI isolé. Les JAR sans coordonnées, les licences des ressources, le JDK et l'OS restent à examiner.

**Décision conservatoire : BLOCKED_PENDING_SUPPLY_CHAIN_REVIEW.** La distribution numérotée épinglée ne doit pas recevoir de documents de travail, même après approbation d'un plan. La commande opérateur historique refuse désormais toute exécution avec un code de sortie 2. La préparation F03a et la revue rédactionnelle sans moteur restent utilisables. Le runner CI conserve uniquement l'exécution du corpus public fixe R02/F03c : le plan exact et son empreinte sont contrôlés, aucun argument ne permet de lui fournir un texte arbitraire. Il reste possible de rejouer ce corpus sur Fedora pour la recette technique, en conservant le confinement existant. Ce contrôle dans le code de l'atelier n'est pas une barrière contre un opérateur qui modifie lui-même les sources ou lance Java hors du projet.

Ne pas contourner le refus, ne pas mettre à jour des JAR isolément dans le ZIP et ne pas activer un snapshot flottant. Une distribution de remplacement éventuelle devra être épinglée, accompagnée de preuves de provenance, inventoriée et évaluée sur les mêmes cas, y compris les omissions, puis qualifiée sur Fedora. L'examen des avis, des licences et de l'image doit précéder une décision de réactivation distincte et revue. La fonctionnalité demeure facultative : elle ne bloque pas l'installation du socle et n'ajoute aucun droit aux agents.

## F03f — Comparer une autre voie sans réactiver LanguageTool

Recherche du 13 décembre 2026 : la [feuille de route LanguageTool](https://dev.languagetool.org/roadmap) confirme la fin des ZIP numérotés après 6.6. Des artefacts Java [6.8 existent dans Maven Central](https://central.sonatype.com/artifact/org.languagetool/languagetool-standalone/6.8), mais ce POM n'est ni un ZIP autonome qualifié ni la preuve de résolution des avis F03d. Un build Java récent ou un snapshot figé nécessiterait de nouvelles preuves d'intégrité, d'inventaire et de sécurité ; aucun n'est retenu automatiquement.

Le [projet Grammalecte](https://www.grammalecte.net/) fournit un correcteur français local en Python. Le [paquet Fedora 45](https://packages.fedoraproject.org/pkgs/grammalecte/python3-grammalecte/fedora-45.html) annonce python3-grammalecte-2.3.0-4.fc45.noarch, avec Python système et Bottle. Les [licences déclarées par Fedora](https://packages.fedoraproject.org/pkgs/grammalecte/python3-grammalecte/) sont GPL-3.0-only, MPL-2.0 et LGPL-2.1-or-later. Le français est notre priorité rédactionnelle ; cette piste évite d'introduire la pile Java de LanguageTool, sans présumer une absence de vulnérabilité ou une qualité supérieure. Les dépendances et licences de Grammalecte restent à examiner.

Le nouveau job exploratoire utilise un conteneur Fedora 45 jetable. Il acquiert le paquet RPM de version exacte par DNF avec vérification GPG demandée, relève l'identité de l'image de base et de l'image construite et l'inventaire des RPM. L'image de base est sélectionnée par tag pour cette expérience, puis son ID local est utilisé ; ni le digest amont ni la fermeture des dépendances RPM ne sont encore épinglés pour une distribution de production. Aucun paquet supplémentaire n'est installé sur le poste ou dans le socle ClawFedora.

La comparaison utilise les mêmes 26 cas et la même empreinte du plan public que F03c. Le processus rootless est sans réseau, sans montage de projet, non privilégié et limité à un Gio, deux CPU et 180 secondes. Seuls les 16 segments admissibles sont envoyés en entrée standard. Le code de comparaison appelle le moteur grammatical, sans suggestions orthographiques distinctes, sans serveur et sans formateur de texte. Les positions Unicode sont converties vers le contrat UTF-16 commun, puis vérifiées par la revue F03a. Les identifiants de règle non compatibles avec le contrat ASCII sont représentés par un alias SHA-256 préfixé GLHASH, avec une table de correspondance vers le nom original dans le rapport public ; les identifiants ASCII ordinaires restent inchangés. Le rapport sépare erreurs attendues, témoins, exclusions et autres signaux ; les omissions de propositions sont comptées. Il n'autorise aucun remplacement et n'accepte aucun fichier de travail.

Ce premier passage doit établir la disponibilité réelle du RPM, la compatibilité de l'API Python et les observations linguistiques. Les mesures de durée incluent des coûts différents de LanguageTool (initialisation unique contre plusieurs JVM) et ne prouvent pas les performances sur le poste. Une comparaison favorable ne suffira pas à autoriser le déploiement : revue des composants RPM, signatures et licences, sources de l'image, faux positifs, textes inédits et recette Fedora physique restent nécessaires. Le blocage F03e de LanguageTool reste inchangé et aucun moteur alternatif n'est activé pour les documents personnels.

## F03g — Sélection provisoire et preuves RPM

La [CI de la PR 517](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49169274903) du 13 décembre 2026 a exécuté les deux moteurs. Le [relevé comparatif daté](../../config/editorial/grammar-comparison-49169274903.json) conserve les deux rapports synthétiques et leurs identités, sans ajouter de verdict humain.

| Indicateur | LanguageTool 6.6 | Grammalecte 2.3.0 |
| --- | ---: | ---: |
| Corrections exactes R02 | 3/3 | 3/3 |
| Corrections exactes F03c | 5/6 | 5/6 |
| Témoins sans signal | 7/7 | 6/7 |
| Exclusions respectées | 10/10 | 10/10 |
| Signaux normalisés | 13 | 11 |
| Signaux non classés | 1 | 3 |
| Alternatives omises | 0 | 1 |
| Durée du passage isolé | 95,103 s | 0,389 s |

Grammalecte corrige F03C-06, omis par LanguageTool, mais ne propose pas la correction exacte de F03C-02, que LanguageTool trouve. Le témoin R02-06 reçoit un signal typographique (espace insécable avant deux-points), pas un faux positif grammatical démontré. Les deux moteurs couvrent ensemble les neuf corrections attendues ; cette union n'est pas une stratégie de production, car elle ne résout ni les divergences ni la sécurité. Les durées incluent des initialisations différentes et sont issues de jobs distincts ; elles ne sont pas un benchmark matériel comparable.

Décision : Grammalecte devient le candidat privilégié pour le français, sans autorisation de déploiement. La distribution LanguageTool reste suspendue. La préférence repose sur une qualité comparable sur ce petit corpus, l'intégration RPM Fedora et la suppression de la pile Java pour cette voie. Elle ne constitue pas une preuve de sécurité de Grammalecte.

F03g enrichit le job de qualification par deux inventaires RPM complets, avant et après installation, avec nom, epoch, version, release, architecture, licence déclarée et RPM source. Le rapport sépare ajouts, suppressions et changements, refuse les identités ambiguës et confirme le paquet exact attendu. Les clés GPG enregistrées comme pseudo-paquets restent visibles séparément. Les données sont extraites hors réseau des images jetables déjà acquises, sans document utilisateur. Les métadonnées de licence ne remplacent pas la lecture des notices ni la revue des obligations. La vérification GPG demandée à DNF ne constitue pas une attestation indépendante de la provenance de l'image ni une preuve archivée de signature de chaque RPM.

Avant toute autorisation, examiner les avis Fedora et les composants de base, archiver les RPM et leur vérification de signature, verrouiller l'image et les dépendances, qualifier les licences, puis rejouer sur des textes inédits et sur le poste physique. Le premier inventaire F03g est confirmé et conservé dans F03h ci-dessous. Les agents continuent à utiliser les signaux internes et leur relecture rédactionnelle sans correcteur externe sur les documents de travail.

## F03h — Fermeture RPM expérimentale et contrôle de signatures

La [CI de la PR 518](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49170460605/job/151259811789) du 13 décembre 2026 a mesuré 149 entrées RPM dans la base et 157 après installation, sans retrait ni modification de paquet. Le passage grammatical a reproduit la même empreinte de résultat que F03f en 0,357 s. Le [verrou expérimental](../../config/editorial/grammalecte-rpm-lock.json) conserve le delta réel, les huit identités exactes et l'identité de configuration de la base.

| Paquet ajouté | Version et release observées |
| --- | --- |
| expat | 2.11.0-1.fc45 |
| mpdecimal | 4.0.1-4.fc45 |
| python-pip-wheel | 26.1.2-5.fc45 |
| python-unversioned-command | 3.15.2-1.fc45 |
| python3 | 3.15.2-1.fc45 |
| python3-libs | 3.15.2-1.fc45 |
| python3-bottle | 0.13.4-7.fc45 |
| python3-grammalecte | 2.3.0-4.fc45 |

La licence déclarée du correcteur est GPL-3.0-only AND MPL-2.0 AND LGPL-2.1-or-later. Les autres expressions et les RPM sources sont conservés sans interprétation juridique. L'expérience ne redistribue ni image ni RPM ; un éventuel déploiement ou une redistribution nécessite une revue séparée des notices et obligations.

Le job acquiert exclusivement la fermeture RPM exacte dans un dossier jetable. Il refuse un changement d'ID de configuration Fedora, un fichier manquant ou supplémentaire, un lien symbolique ou une variation du delta installé. Les octets sont hachés avant construction et comparés après. La construction sans réseau vérifie les signatures RPM avec rpmkeys et une politique de signature explicite, puis impose localpkg_gpgcheck=1 et désactive les dépôts pendant l'installation. Le premier passage de la [PR 519](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49173766669/job/151270411980) a téléchargé et haché les huit RPM mais a échoué avant leur vérification : le chemin historique sous /etc/pki/rpm-gpg ne contenait pas la clé demandée. Le chemin corrigé sous /usr/share/pki/rpm-gpg correspond à l'[inventaire Fedora 45](https://packages.fedoraproject.org/pkgs/fedora-repos/fedora-gpg-keys/fedora-45.html). Avant construction, la clé de la base doit présenter l'empreinte primaire 4F50A6114CD5C6976A7F1179655A4B02F577861E publiée sur la [page de sécurité Fedora](https://fedoraproject.org/security/), sinon le job refuse de poursuivre. La CI suivante a confirmé la réussite des huit contrôles de signature (voir F03i). Voir les [options DNF5](https://dnf5.readthedocs.io/en/latest/dnf5.conf.5.html) et la [politique rpmkeys](https://rpm.org/docs/6.1.x/man/rpmkeys.8). Les journaux, les empreintes et le delta sont publiés, pas les binaires.

F03h fixait les identités expérimentales ; F03i ajoute les empreintes des huit RPM observés et vérifiés. Le tag Fedora est encore utilisé pour retrouver la base, dont l'identité doit correspondre ; si le tag évolue ou si les RPM exacts disparaissent, réexaminer les entrées au lieu de contourner le refus. L'ID de configuration et la comparaison de l'empreinte primaire avec celle publiée par Fedora ne remplacent ni un digest de manifeste amont épinglé, ni une attestation indépendante de provenance de l'image. Les contrôles de signature et d'octets F03h ont réussi ; la comparaison stricte aux octets historiques est ajoutée en F03i.

Une étape distincte interroge les avis Fedora de type sécurité disponibles pour les paquets installés, y compris ceux de base, avec DNF dans un conteneur jetable sans texte utilisateur. La date, le résultat et l'état de la requête sont archivés. Une indisponibilité n'est pas assimilée à une absence d'avis. Même une requête réussie sans résultat ne prouve pas l'absence de vulnérabilité connue ou exploitable ; les avis sans correctif et les données manquantes doivent être examinés séparément. La correction linguistique demeure hors réseau.

Décision inchangée : Grammalecte est un candidat facultatif non autorisé sur les documents de travail. Aucune réactivation automatique, même si les tests sont verts. Les preuves de sécurité, la revue des licences et la recette physique restent ouvertes ; elles ne bloquent pas le socle ClawFedora.

## F03i — Décision de fin de chantier avant installation

La [CI corrigée de la PR 519](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49183692827/job/151302291503) du 14 décembre 2026 (UTC) a confirmé l'empreinte primaire Fedora, huit signatures RPM valides, la construction hors réseau, la conformité du delta installé et l'identité des huit fichiers avant et après construction. Grammalecte a reproduit la même empreinte du résultat normalisé en 0,314 s. En revanche, la requête DNF des avis de sécurité a échoué sur un sélecteur de dépôts mal cité ; ce résultat n'est pas une preuve d'absence d'avis.

Le [verrou expérimental](../../config/editorial/grammalecte-rpm-lock.json) conserve désormais les tailles et SHA-256 des huit RPM réellement observés et vérifiés, le lien vers la CI et le résultat synthétique attendu. Toute nouvelle construction doit correspondre aux octets historiques, en plus de la vérification des signatures existante. Toute exécution du corpus public doit retrouver l'empreinte exacte du plan et du résultat ; une durée différente n'est pas une régression. La commande de collecte des avis utilise explicitement les dépôts fedora et updates, sans autoriser l'ignorance des dépôts indisponibles. La [CI de la PR 520](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49224323790/job/151432969687) du 14 décembre 2026 a terminé cette requête sur les deux dépôts sans ligne d'avis affichée et a confirmé le rejeu strict du corpus public (471 ms observées). Ce résultat est borné aux avis disponibles interrogés à cet instant ; les métadonnées d'avis ne sont jamais une autorisation de déploiement.

**Décision préinstallation : SYNTHETIC_ONLY_DEFERRED_TO_POST_INSTALLATION.** Le correcteur externe par défaut est absent (NONE). Grammalecte 2.3.0 est le candidat privilégié, strictement réservé au corpus public fixe. LanguageTool 6.6 reste bloqué. La préparation et la revue F03a, l'intelligence rédactionnelle, l'audit indépendant et les contrôles internes restent disponibles. Aucun ajout aux dépendances du socle, aux services, aux permissions ni aux commandes offertes aux agents. Les identités expérimentales ne doivent pas devenir un gel des mises à jour de sécurité du poste.

La qualification de déploiement reste ouverte. Avant une éventuelle activation, les conditions suivantes sont cumulatives :

| Condition | Preuve attendue |
| --- | --- |
| Sécurité des composants | Examiner les avis Fedora, y compris les composants sans correctif et ceux de la base ; documenter les décisions et les versions retenues. |
| Licences et notices | Lire les notices effectives et examiner les obligations d'usage et de redistribution. |
| Provenance | Établir le digest du manifeste amont et la provenance de l'image ; vérifier signatures, octets et inventaire du candidat réellement retenu. |
| Qualité linguistique | Rejouer sur des textes français inédits avec jugement humain, distinguer vrais défauts, typographie et faux positifs, mesurer les omissions. |
| Réception physique | Rejouer le corpus public sur Fedora 45 / GNOME 51, vérifier le confinement, la mémoire et les performances réelles. |
| Autorisation | Décision distincte et revue, avec tests de non-régression et limites d'usage. |

La recette doit d'abord utiliser des textes fictifs ; aucun document de travail n'est transmis à un correcteur externe tant que ces conditions ne sont pas levées. Une CI verte ou une simple signature valide ne déclenche pas l'activation. Si les composants historiques ne sont plus disponibles, revoir le verrou et l'ensemble des preuves avant toute mise à jour ; ne pas relâcher les refus. La fermeture de F03 concerne la préparation préinstallation, pas la qualification finale du correcteur. Les travaux F04–F06 peuvent se poursuivre sans cette fonctionnalité facultative.
