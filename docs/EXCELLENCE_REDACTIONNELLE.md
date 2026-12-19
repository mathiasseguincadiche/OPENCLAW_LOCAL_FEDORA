# Excellence rédactionnelle, éditoriale et pédagogique — programme R01 à R14

[Standard transversal](EXCELLENCE_EDITORIALE.md) · [Premium V2](EDITORIAL_PREMIUM_V2.md) · [Pédagogie universelle](PEDAGOGIE_UNIVERSELLE.md) · [Boucle de revue](EDITORIAL_CYCLE.md)

La qualité ne se réduit ni au nombre de rubriques ni à la beauté d'un export. Un texte autonome explique une idée juste, au bon endroit, dans une langue naturelle, et permet de retrouver la preuve ou d'agir. L'objectif est un même parcours accessible à plusieurs profondeurs, sans catégorie de lecteurs et sans exercices imposés.

## R01 — Charte de rédaction applicable

La [charte de rédaction](../templates/editorial/charte-redaction.md) est une ressource locale de travail pour les compétences de rédaction, cours, procédures, README et audit. Elle complète les consignes historiques sans grossir les instructions injectées à chaque session. Le rédacteur choisit les règles pertinentes selon la mission ; l'auditeur vérifie leur effet sur le texte, avec des extraits et une correction ciblée. Les modèles et rôles restent identiques.

## R02 — Français technique et relecture linguistique

La [fiche de français technique](../templates/editorial/francais-technique.md) complète la charte : accords, syntaxe, référents, temps, ponctuation, espaces, nombres, unités et terminologie. Elle est accessible dans les mêmes quatre compétences. Les exemples distinguent les conventions de prose de la syntaxe informatique ; aucune substitution automatique sur les commandes, les sources ou les preuves.

L'[étude R02](validation/RELECTURE_LINGUISTIQUE_R02.md) décrit LanguageTool autonome comme correcteur facultatif, sans service réseau ni installation dans le socle. F03a prépare la prose protégée ; F03b exécute la distribution épinglée dans un conteneur local isolé et a produit des observations synthétiques en CI. F03c ajoute un corpus de confirmation et une mesure des corrections exactes, distincte du jugement humain. F03d a relevé des avis de sécurité sur les composants Java ; F03e suspend l'exécution sur les documents de travail et conserve seulement le corpus public fixe. F03f a comparé Grammalecte en conteneur Fedora 45 sur le même corpus public ; F03g le retient comme candidat privilégié, sans activation sur les documents de travail. F03h a vérifié huit signatures RPM et une construction hors réseau. F03i verrouille les octets et le résultat synthétique observés ; le chantier préinstallation se clôt sur un correcteur externe désactivé par défaut. La recette Fedora physique, la revue des avis et licences, la provenance et les effets sur des textes inédits restent des conditions d'une activation distincte.

## R03 — Titres et sous-titres

La charte approfondit la lecture du sommaire, les titres adaptés à la fonction, la hiérarchie et la préservation des ancres. Le champ `heading_review` de `clawfedora_doc_review` analyse les titres de premier niveau de bloc CommonMark (ATX et Setext), hors code, citations imbriquées et blocs HTML, avec numéros de lignes et parents. Les indicateurs historiques restent inchangés. Le nouveau contrôle distingue les doublons entre sections sœurs des repères identiques sous des parents différents ; il signale un saut de profondeur, une rubrique terminale sans contenu, un titre sans texte lisible, générique ou de plus de 100 caractères. Le rapport est borné et indique sa troncature. Il ne valide ni le sens ni les ancres natives, n'impose pas de longueur maximale, ne modifie aucun texte et ne calcule aucun score. Les titres opérationnels usuels sont préservés ; la revue humaine décide de leur utilité.

## R04 — Paragraphes et transitions

La charte approfondit l'unité d'idée, les raccords de cause, conséquence, contraste et condition, avec un exemple fictif continu. Le champ `paragraph_review` de `clawfedora_doc_review` utilise les blocs CommonMark de prose simple au niveau supérieur. Il fournit les lignes de début et fin, et signale les paragraphes de plus de 120 mots, les répétitions de séquences lexicales d'au moins huit mots et les cinq premiers mots identiques de deux paragraphes adjacents distincts d'au moins huit mots. Les seuils sont des repères de relecture, jamais des normes de qualité. Les blocs de code, listes, citations en bloc, tableaux, HTML et paragraphes comportant un lien, du code en ligne ou certains marqueurs ambigus sont écartés. Cette exclusion est prudente, non exhaustive ; aucun passage n'est automatiquement corrigé. Les contrôles historiques restent inchangés. Le rapport est borné et ne reproduit pas la prose. La cohésion sémantique et la qualité des transitions restent à juger sur le texte complet.

## R05 — Architecture documentaire

La charte distingue huit familles : README, cours, procédure, architecture, ADR, audit, incident et dossier de référence. Elle explique comment ordonner l'information selon le but, les dépendances, les conditions d'arrêt, les preuves et les besoins de consultation. Les exemples fictifs montrent la place du constat et de l'avertissement avant l'action.

Le rapport de revue ajoute des questions manuelles propres aux familles déjà prises en charge, sans ajouter de type d'outil ni modifier les indicateurs existants. ADR, audit et incident disposent de parcours dans la charte ; aucune détection automatique de leur genre n'est revendiquée. Le choix du plan, son adéquation et ses dépendances sémantiques restent à examiner sur le document complet.

## R06 — Composition éditoriale

La charte explicite le choix entre prose, liste, tableau, encadré et figure. Exemple fictif : comparer les ports de trois services dans un tableau court, expliquer ensuite en prose pourquoi un flux est autorisé, puis présenter les vérifications dans une liste ordonnée. Un avertissement de restauration reste avant l'action risquée ; il ne devient pas un simple pictogramme. Les figures portent un message et une alternative ; une légende ne doit pas revendiquer une exécution inexistante.

Le champ `composition_review` recense les blocs Markdown de premier niveau (paragraphes, listes, tableaux, citations, code, HTML non examiné et paragraphes contenant une image directe). Les lignes et les comptes sont bornés dans leur détail, avec troncature explicite. Les contenus imbriqués ne sont pas inventoriés individuellement ; une citation n'est pas assimilée à un encadré. Aucun contenu de bloc n'est reproduit, aucun quota de tableaux ou de listes n'est imposé. Les questions manuelles guident le choix du bloc et sa réception réelle. Notion, GitHub, PDF, DOCX et ODT doivent encore être examinés sur leurs rendus respectifs.

## R07 — Vulgarisation technique exacte

La [fiche à la demande](../templates/editorial/vulgarisation-technique.md) complète la charte dans les quatre compétences existantes. Le parcours commence par une situation compréhensible, nomme le concept, expose ses éléments et leur relation causale, puis distingue le cas normal des conditions et exceptions. Introduire les termes au moment où ils deviennent utiles, les conserver dans l'approfondissement, distinguer une comparaison pédagogique d'une définition. L'essentiel doit être autonome ; l'approfondissement ne doit pas corriger une première explication fausse. Ne pas inventer d'exécution ou de résultat pour rendre l'exemple vivant.

Exemples fictifs :

| Concept | Formulation réductrice à éviter | Explication et limite |
| --- | --- | --- |
| DNS | Un annuaire qui contient toujours la bonne adresse | Le résolveur obtient des enregistrements à partir du cache ou de serveurs DNS. La durée de vie et le type d'enregistrement comptent ; une réponse ne garantit pas la disponibilité du service. |
| Conteneur | Une petite machine virtuelle | Les processus sont isolés par des mécanismes du système hôte, dont les namespaces. Ils partagent généralement son noyau ; l'image n'est pas un système virtuel indépendant. |
| TLS | Le cadenas garantit que le site est sûr | TLS protège les échanges et permet l'authentification selon les certificats et contrôles du client ; il ne valide pas les intentions ni le contenu de l'application. |

Pour une analogie DNS/annuaire, la correspondance est la recherche d'information par nom ; les enregistrements multiples, délégations et caches sont des limites de cette comparaison. Après l'analogie, revenir au mécanisme réel. Dans une procédure, conserver les commandes et conditions vérifiées ; dans un cours, laisser le transfert ou l'exercice volontaire. Ne pas supposer le niveau du lecteur.

Le champ `explanation_review` propose des questions manuelles sur les termes, mécanismes, limites, analogies et préservation de l'information. Il ne détecte pas automatiquement une analogie ou une erreur technique, ne note pas le document et ne prouve pas sa compréhension. La réception comparative R14 reste nécessaire.

## R08 — Profondeur pédagogique

La [fiche de profondeur pédagogique](../templates/pedagogie/profondeur-pedagogique.md) est disponible dans les compétences existantes du mentor, du rédacteur et de l'auditeur, sans injection intégrale. Elle relie essentiel exact, mécanisme, exemple, contre-exemple, approfondissement et transfert volontaire, avec un cas fictif distinguant état systemd et disponibilité métier. Un second exemple change une condition significative ; l'approfondissement n'est pas une correction de l'essentiel. Aucune catégorie de lecteur ni exercice imposé.

Le champ `learning_depth_review` prépare des questions sur les dépendances, les exemples, les limites et le transfert. Aucun verdict, score de qualité ou preuve de compréhension ne découle de ces questions. La [recette universelle](PEDAGOGIE_UNIVERSELLE.md) et la qualification R14 restent distinctes.

## R09 — Documents longs et continuité

La [fiche continuité documentaire](../templates/editorial/continuite-documentaire.md) est une ressource à la demande des quatre compétences existantes. Elle définit le fil narratif, le registre de faits et termes, les dépendances, les reprises et la relecture après assemblage. Les exemples de reverse proxy restent fictifs ; un changement de cible ou de décision se traite avec ses sources, non par remplacement aveugle.

Le paramètre facultatif continuity de `clawfedora_doc_review` compare des déclarations structurées : facts et terms (registres de 12 clés au plus chacun), sections (jusqu'à 16 objets id, sha256, depends_on, facts, terms), reviewed_section (id de la section dont le texte est fourni dans content). Identifiants ASCII minuscules, valeurs de 160 caractères au plus. Les limites existantes de 12000 octets pour content et 24000 pour la requête restent inchangées.

La revue contrôle l'empreinte de la seule section reçue, l'ordre des prérequis déclarés, les clés inconnues et les valeurs divergentes du registre. Elle ne reproduit pas ces valeurs et limite le détail à 20 signaux avec total et troncature. Les autres sections sont NOT_READ ; aucune extraction de faits, vérification de sources, détection sémantique ou preuve de cohérence globale n'est revendiquée. Le registre ne doit pas contenir de secrets. L'audit du document complet, les références croisées et la réception native restent nécessaires.

## R10 — Bibliothèque d'étalons rédactionnels

Le [guide de choix](../templates/editorial/choisir-etalon.md) décrit six textes originaux fictifs : [README](../templates/editorial/etalons/readme-relais.md), [cours](../templates/editorial/etalons/cours-cache-http.md), [procédure](../templates/editorial/etalons/procedure-restauration.md), [architecture](../templates/editorial/etalons/architecture-file.md), [audit](../templates/editorial/etalons/audit-sources.md) et [dossier long](../templates/editorial/etalons/dossier-continuite.md). Chaque texte propose un parcours complet et un passage avant/après commenté. Ils complètent les étalons pédagogiques et Atlas existants.

Déploiement à la demande dans cinq compétences existantes selon leur fonction ; l'auditeur peut consulter les six. Aucun exemple n'est injecté intégralement dans les consignes. Les faits, commandes et résultats restent fictifs ; ne pas les reprendre sans vérifier la cible. La qualification R14 doit utiliser des briefs inédits, non ces étalons. La bibliothèque ne mesure pas la qualité des modèles.

## R11 — Analyse rédactionnelle automatisée

Le module document_language ajoute le champ language_review à la revue existante. Il localise les répétitions immédiates de mots (au moins trois lettres), quelques locutions imprécises et les phrases terminées de plus de 42 mots. Ces seuils conservateurs sont des repères de relecture, pas des exigences de style. Le détail est borné à 16 signaux avec total et troncature ; aucun extrait du texte n'est ajouté par ce champ.

Le parseur CommonMark examine les paragraphes simples de premier niveau et écarte les blocs de code, listes, tableaux, citations, liens, images et passages ambigus (URL, chemins, guillemets, notation technique, abréviations courantes). Les signaux peuvent encore être légitimes ; absence de signal ne signifie pas qualité acquise. Les signaux historiques sont conservés avec leurs périmètres propres.

La [fiche d'interprétation](../templates/editorial/analyse-redactionnelle.md) est distribuée à la demande dans les quatre compétences existantes. Tests de localisation, exclusions, limites et intégration ; pas de correction automatique, nouveau correcteur ou modèle. R12 traitera l'audit indépendant, R14 l'efficacité réelle.

## R12 — Audit rédactionnel avancé

La [fiche d'audit avancé](../templates/editorial/audit-redactionnel-avance.md) complète le skill audit-documentaire : session distincte de l'auteur, revue du mot au dossier, constats sourcés, conservation du fond et des six critères bloquants historiques, relecture après correction et réception réelle. Aucun verdict ou score n'est déduit des signaux.

Le paramètre facultatif baseline de clawfedora_doc_review reçoit la version précédente et content la nouvelle. Chaque version est limitée à 12000 octets et 2000 lignes, dans la limite globale existante de 24000 octets de requête. La comparaison signale les plages modifiées (20 détails maximum, fin exclue) et les occurrences réduites de code Markdown, destinations de liens/images et citations de premier niveau (24 détails maximum). Empreintes des versions, compteurs et troncature sont fournis, jamais les valeurs comparées par ce champ. Les emplacements d'occurrences sont indicatifs en cas de doublons. Les autres contrôles historiques sont inchangés.

Le champ revision_review conserve les six blocages NOT_EVALUATED, un score nul et l'indépendance NOT_VERIFIED. L'auditeur doit examiner le texte complet, les sources, les modifications justifiées, les sections non fournies et les supports réels. Ni l'identité de l'auteur, ni la validité juridique, ni les faits ne sont déduits d'un diff.

## R13 — Excellence multisupport

La [fiche multisupport](../templates/editorial/excellence-multisupport.md) distingue les usages de GitHub, Notion, PDF, DOCX, ODT, XLSX et PPTX, et illustre la transformation d'un même scénario fictif de restauration. Le fond commun, les conditions, les limites et les preuves restent stables ; une source éditable, un support de consultation et un support de décision n'imposent pas les mêmes blocs. La fiche est disponible à la demande dans cinq compétences existantes.

La commande locale `python -m clawfedora.document_support_review --root "$SNAPSHOT" --manifest review.json` réutilise le contrôle H2e sur les livrables et reçus réels sélectionnés. Elle produit une couverture des sept supports (SELECTED ou NOT_SELECTED), l'empreinte du rapport H2e, son état et ses compteurs, puis des questions spécifiques à chaque livrable et des questions transversales. Aucun contenu, chemin de livrable ou valeur de source n'est recopié dans ce nouveau rapport ; les identifiants de sélection restent privés. Le rapport H2e demeure nécessaire pour les constats détaillés. Le contrôle automatique H2f et ses gates ne changent pas.

Tous les verdicts de questions restent NOT_EVALUATED, score null et réception native NOT_RUN. Aucun support non demandé n'est imposé. Les fichiers Office doivent être ouverts, édités et, pour le classeur, recalculés sur une copie de test ; GitHub et Notion demandent leurs parcours natifs autorisés. Les tests de préparation ne démontrent pas ces résultats ; R14 doit mesurer les productions réelles.

## R14 — Qualification comparative

Le [corpus R14](../config/editorial/comparative-briefs.json) comporte six briefs fictifs distincts des étalons, avec faits à préserver. Ajouter des briefs inédits indépendants pour une qualification réelle. La [méthode comparative](../templates/editorial/qualification-comparative.md) fixe les paramètres, recommande revue en aveugle et répétitions, et distingue le jugement du texte, la réception des sept supports et la compréhension réelle.

Dans un dossier privé hors Git, préparer conditions.json (model, generation, sources, collaboration : quatre descriptions non vides), baseline.md et candidate.md (une section par fichier, 12000 octets au maximum). Le fichier pair.json contient schema=1, case (identifiant du corpus), section (1, ou 1 à 3 pour dossier-long), baseline_commit et candidate_commit (SHA Git distincts), brief_sha256 (UTF-8 de la chaîne brief exacte), conditions_sha256, baseline_sha256 et candidate_sha256 (empreintes des fichiers bruts). Les conditions et origines sont déclarées, pas attestées par le moteur.

~~~bash
python -m clawfedora.editorial_comparison --folder "$PAIR_DIR"
python -m clawfedora.editorial_comparison --folder "$PAIR_DIR" --review
~~~

La première commande prépare les signaux R12 et les questions, sans score. Pour la seconde, review.json contient schema=1, pair_sha256 (empreinte brute de pair.json), independent_review_declared (booléen), criteria (six identifiants du rapport), blockers (six identifiants historiques). Chaque entrée contient verdict et evidence. Les critères utilisent BASELINE_BETTER, CANDIDATE_BETTER, EQUIVALENT ou NOT_EVALUATED ; les blocages du candidat PRESENT, NOT_OBSERVED ou NOT_EVALUATED. evidence est null si non évalué, sinon {file,sha256} désignant un fichier privé du même dossier, unique et empreinté. Décrire le passage, les conséquences et la justification dans cette preuve. La commande refuse les preuves altérées et laisse le score null. Une revue déclarée complète n'est pas une qualification indépendante. Un blocage déclaré reste visible ; une revue incomplète ou avec blocage renvoie 1, un contrat refusé 2.

Conserver le rapport dans la campagne Atlas existante. Les six briefs et le protocole sont disponibles ; aucune production des modèles ni mesure de compréhension réelle n'a été exécutée par cette implémentation. La réception native R13, le dossier assemblé et les lecteurs volontaires restent à éprouver.

La [démonstration synthétique G03-5](validation/R14_SYNTHETIC_DEMOS.md) exerce ce comparateur sur huit paires fictives, sans modèle ni revue humaine. Elle produit des rapports `NOT_QUALIFIED` et `DECLARED_REVIEW_INCOMPLETE` : elle ne change pas le statut `NOT_RUN` de la qualification comparative réelle.

## Programme et conditions de sortie

| Lot | Résultat observable |
| --- | --- |
| R01 | Charte opérationnelle, exemples de transformation et relecture ciblée |
| R02 | Règles de français technique, ponctuation, typographie et étude d'un correcteur local non automatique |
| R03 | Titres informatifs, hiérarchie, navigation et tests sur les exceptions légitimes |
| R04 | Paragraphes développant une idée, transitions causales, rythme et redondances |
| R05 | Architectures différenciées selon les fonctions des documents, y compris ADR, audit et incident |
| R06 | Composition éditoriale : choix justifié du texte, liste, tableau, encadré ou schéma |
| R07 | Vulgarisation exacte, définitions utiles, analogies bornées et mécanismes |
| R08 | Approfondissement, exemples distincts, contre-exemples, vérification et transfert volontaire |
| R09 | Dossiers longs : plan, termes, faits, dépendances de sections et revue d'assemblage |
| R10 | Étalons originaux par famille et exemples avant/après, disponibles à la demande |
| R11 | Signaux rédactionnels localisés, prudents, hors code et citations ; tests de faux positifs |
| R12 | Audit indépendant du mot à l'ensemble documentaire, conservation des critères bloquants |
| R13 | Recette de structure et de rendu sur GitHub, Notion, PDF, DOCX et ODT ; réutiliser les moteurs existants |
| R14 | Comparaison avant/après sur des briefs inédits, preuves liées aux révisions et réception humaine |

Ne pas convertir un comptage de mots, de paragraphes ou de titres en verdict éditorial. Ne pas modifier automatiquement les commandes, les citations, les noms de technologie, les résultats ni les preuves. Une amélioration formelle qui retire un prérequis, un risque, un résultat ou une limite est une régression. Toute correction doit préserver l'information et la portée des affirmations.

## Méthode de qualification

Choisir plusieurs briefs fictifs distincts des étalons : README, cours, procédure, architecture, audit, dossier long. Fixer la cible, les références réellement lues, le mode de collaboration et les faits avant la production. Comparer les versions à paramètres et sources comparables ; examiner le texte complet, puis le rendu natif. Conserver les passages observés, le diff, les défauts restants, les critères non évalués. Pour la compréhension, utiliser la recette de pédagogie universelle et une reformulation volontaire. Les signaux automatiques et une revue de modèle ne suffisent pas à établir une qualité humaine.

R01 fournit la charte ; R02 fournit les règles et l'étude de correcteur ; R03 ajoute les règles et signaux de titres ; R04 ajoute les règles et signaux de paragraphes ; R05 ajoute les architectures différenciées et les questions de revue ; R06 ajoute les choix de composition et leur inventaire de revue ; R07 ajoute les règles de vulgarisation et les questions de revue ; R08 ajoute la profondeur pédagogique et les questions de revue ; R09 ajoute les règles de continuité et la comparaison de déclarations ; R10 ajoute six étalons originaux et leurs transformations ; R11 ajoute les signaux linguistiques prudents et leur guide ; R12 ajoute la revue indépendante et les signaux de conservation avant/après ; R13 ajoute l'adaptation par support et la préparation de réception ; R14 fournit le corpus, le protocole et la comparaison de preuves déclarées ; la qualification comparative réelle reste à exécuter. Les objectifs d'excellence ne sont pas des notes acquises. La campagne Atlas existante reste le journal de réception, sans nouveau rôle, nouveau modèle ni nouveau droit de publication. Les préconditions de déploiement sont inchangées.

## F03a — Préparation de relecture grammaticale locale

Le [contrat R02/F03a](validation/RELECTURE_LINGUISTIQUE_R02.md) ajoute la préparation privée de segments de prose, le glossaire protégé et l'import contrôlé de suggestions localisées, sans réécriture automatique. Il complète R11 et R12, ne remplace ni la vérification des faits ni la revue indépendante. La mesure comparative synthétique est disponible ; la qualification de déploiement du correcteur local reste ouverte. Le socle fonctionne sans correcteur externe.
