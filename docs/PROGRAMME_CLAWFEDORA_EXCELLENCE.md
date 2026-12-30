# ClawFedora Excellence — programme E00–E13

[État du projet](../STATUS.md) · [Recette globale](RECETTE_GLOBALE.md) · [Qualification des modèles](EXCELLENCE_NATIVE_QUALIFICATION.md) · [Guide](GUIDE.md)

## 1. Mandat et référence

Décision de l'opérateur du 11 décembre 2026 : viser l'excellence dans
les usages InfraOps, DevOps, recherche, documentation et apprentissage,
avec un assistant capable de comprendre, rechercher, agir, observer,
corriger et rendre compte. L'objectif est de réunir des méthodes de
travail de recherche approfondie et de réalisation assistée, sans
revendiquer une équivalence universelle avec des modèles cloud.

Référence logicielle de départ : [main après #461](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/8a284d31edc53ba6fbd82aa316c2b025a09d61fc).
La [CI de référence](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/48850614707)
a obtenu 2 387 tests réussis, 14 ignorés et 82,07 % de couverture.
La réception physique reste NOT_RUN ; le verdict demeure
`NOT_END_TO_END_QUALIFIED`. Ces chiffres n'établissent ni la qualité
des réponses ni la performance GPU ni le fonctionnement du bureau réel.

Conserver Fedora 45 Workstation, GNOME 51, Wayland, Ryzen 7 7700,
48 Gio de RAM, Intel Arc B580 12 Gio, les deux SSD et le stockage
géré sur /data. Conserver l'Atelier natif unique, le worker, les sept
rôles, OpenClaw, Ollama et les trois modèles de référence Qwen, Ornith
et Gemma jusqu'à preuve comparative d'une meilleure solution.
Une seule inférence simultanée ; aucune route d'inférence cloud,
aucun accès root ou shell hôte libre, aucun affaiblissement des verrous.

Ce document est la feuille de route des nouveaux chantiers. Les
contrats, grilles et recettes déjà présents restent leurs références
techniques. Ne pas dupliquer l'état des projets, les moteurs ou les
preuves. Aucun changement de permissions, de dépendances, de modèles
ou de runtime n'est autorisé par la seule présence de ce programme.

**Décision d'interface du 20 décembre 2026.** [L'ADR-G05-001](ARCHITECTURE_TRANSITION_OPENCLAW.md) remplace, en cible, « l'Atelier natif unique » par OpenClaw natif (Control UI et TUI/CLI). Le worker, les sept rôles, Ollama et les trois modèles sont conservés. Cette décision ne réceptionne aucun chantier E00–E13. Avant E00, aucune capacité native n'est mise en exploitation sur le PC ; son développement, lui, continue. Les lots G05-T1 à T7 préparent E04, E05, E02 et E12 sans les réceptionner.

## 2. Ordre et suivi des chantiers

### Ordre de finalisation (décision D1)

Décision de Mathias du 27 décembre 2026 ([registre](REGISTRE_DECISIONS_ARCHITECTURE.md#d-g11--gestion-des-changements-décidée-le-27-décembre-2026-non-réalisée)) :
**terminer le développement et la qualification logicielle avant de
solliciter le PC.** Elle remplace la règle « E00 avant tout nouveau
comportement ».

| Étape | Contenu | Passage à la suite |
| --- | --- | --- |
| 1 | G11-0, étude et décisions | PR fusionnée par Mathias |
| 2 à 5 | G11-1, G11-2, G11-3, G11-4, dans cet ordre | Critères du lot, CI, contre-audit, fusion |
| 6 | G11-5A, qualification logicielle | Partie logicielle des scénarios jouée |
| 7 | Revue de couverture : G03 à G11, E00 à E13 | Chaque exigence classée |
| 8 | Fonctions indispensables encore manquantes | Plus aucune exigence de classe 4 |
| 9 | Audit transversal | Constats traités ou acceptés |
| 10 | Répétition générale en environnement isolé | Les 24 points joués ou justifiés |
| 11, 12 | Guides ; dépendances et distribution | Documentation et empreintes à jour |
| 13 à 15 | Candidat final, contre-audit indépendant, gel | [Critères du gel](#6-gel-du-candidat-et-phase-physique) |
| 16 | PC : Live USB, Fedora, C11, C12, E00, N01 à N16, G11-5B, B580 | Décision de Mathias |

Avant l'étape 16, ne rien demander à Mathias sur son PC : ni clé USB,
ni session Live, ni installation, ni mesure, ni compte personnel.
Livrer par petits lots, avec retour arrière. Les optimisations et la
sécurité accompagnent chaque lot ; E11 et E12 consolident leurs
résultats, sans les reporter à la fin.

### Trois dimensions, jamais confondues

| Dimension | Question | États |
| --- | --- | --- |
| A. Implémentation | Le code, les erreurs, la documentation et les tests existent-ils ? | À développer, en cours, développé |
| B. Qualification logicielle | A-t-on essayé avec la CI, des données inventées, de faux services, le vrai OpenClaw ou un systemd isolé ? | `NOT_RUN`, partielle, réussie, avec le commit |
| C. Qualification physique | A-t-on essayé sur le PC, avec la B580, les vrais modèles et les vrais comptes ? | `NOT_RUN` jusqu'à l'étape 16 |

Une fonction dont seule la dimension C manque n'est **pas manquante**.
Elle n'est **pas entièrement qualifiée** non plus. Une réussite en B ne
vaut jamais réussite en C. Un travail faisable sans le PC ne se classe
pas « dépend du matériel » : un outil de mesure s'écrit avant les mesures.

### Revue de couverture (étape 7)

Chaque exigence reçoit une seule classe :

1. disponible et vérifiée logiciellement ;
2. disponible, qualification physique restante ;
3. partiellement implémentée ;
4. manquante et indispensable à la V1 ;
5. amélioration facultative ;
6. abandonnée par décision explicite ;
7. hors périmètre.

Point de départ : la [qualification V1](validation/V1_QUALIFICATION.md#6-feuille-de-route).
Son groupe C (« après la V1 ») est à réexaminer, pas à promouvoir d'office :
E01 à E13 ne deviennent pas des obligations. Mathias tranche le périmètre.
Les sujets suspendus, dont G04-8, le restent jusqu'à sa décision.

### Dépendances de réception

Le tableau suivant ordonne la **réception sur le PC** (dimension C).
Il n'interdit ni de développer ni de fusionner avant E00.

**G11, fil commun et non chantier de plus.** L'[étude G11](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md)
propose de suivre les conséquences documentaires d'un changement jusqu'à
leur clôture. Elle sert surtout E09, puis E13, et s'appuie sur E03, E04,
E05 et E12. Orientation validée par Mathias, avec quatre
[décisions](REGISTRE_DECISIONS_ARCHITECTURE.md#d-g11--gestion-des-changements-décidée-le-27-décembre-2026-non-réalisée).
G11-1A : [jeu de référence](validation/G11_1_REFERENCE.md) figé et
[moteur actuel mesuré](validation/G11_1_RESULTATS.md).
G11-1B : [nouveau moteur](validation/G11_1B_RESULTATS.md) développé et
mesuré, à contre-auditer. G11-2 : [dossier de changement](validation/G11_2_RESULTATS.md)
fusionné. G11-3 : [missions de mise à jour](validation/G11_3_RESULTATS.md)
fusionnées. G11-4A : [publications suivies](validation/G11_4A_RESULTATS.md)
fusionnées. G11-4B : [un code pour un ensemble](validation/G11_4B_RESULTATS.md)
fusionné. G11-5A : [qualification logicielle](validation/G11_5A_RESULTATS.md)
jouée, sauf le jeu réservé. G11-5B n'est pas commencé.

Les états initiaux désignent les **nouveaux objectifs** E00–E13, pas
la disparition des briques C01–C10 déjà réalisées et testées en CI.
Le blocage matériel E00 n'est pas un échec constaté.

Au 26 décembre 2026, le détail de ce qui est écrit, contrôlé en CI et
restant pour chaque chantier est dans la [qualification V1](validation/V1_QUALIFICATION.md#6-feuille-de-route).
« Prévu / Non vérifié » veut dire ici : pas encore **reçu sur le PC**.

| ID | Chantier | Dépendances | Avancement | Contrôle |
| --- | --- | --- | --- | --- |
| E00 | Réception C11/C12 | — | Prévu | Non vérifié |
| E01 | Intelligence et modèles | E00 | Prévu | Non vérifié |
| E02 | Recherche approfondie | E00, E01 | Prévu | Non vérifié |
| E03 | Mémoire et recherche locale | E00 | Prévu | Non vérifié |
| E04 | Orchestration de missions | E00, E01, E03 | Prévu | Non vérifié |
| E05 | Studio documentaire | E00, E03, E04 | Prévu | Non vérifié |
| E06 | Browser Use | E00, E02, E04 | Prévu | Non vérifié |
| E07 | Computer Use | E00, E04, E06 | Prévu | Non vérifié |
| E08 | DevOps autonome isolé | E00, E01, E04 | Prévu | Non vérifié |
| E09 | GitHub et Notion | E03, E04, E05, E08 | Prévu | Non vérifié |
| E10 | Pédagogie | E01, E03, E04 | Prévu | Non vérifié |
| E11 | Performance et ergonomie | E00, E01, E02, E03, E04, E05, E06, E07, E08, E09, E10 | Prévu | Non vérifié |
| E12 | Sécurité, résilience, maintenance | E00, E01, E02, E03, E04, E05, E06, E07, E08, E09, E10, E11 | Prévu | Non vérifié |
| E13 | Projet intégral de référence | E00, E01, E02, E03, E04, E05, E06, E07, E08, E09, E10, E11, E12 | Prévu | Non vérifié |

Les deux axes reprennent le [socle éditorial](SOCLE_EDITORIAL.md).
Mettre à jour un état seulement avec une preuve datée et une référence
de PR, de commit ou de recette. Une fonctionnalité réalisée peut rester
Non vérifié. Toute régression réouvre la réception des dépendants.
Ne jamais remplacer une observation échouée par une preuve synthétique.

## 3. Règle de maturité et de décision

L'échelle suivante est une **grille de progression**, distincte des
notes de qualité des modèles et des documents. Aucun score initial
arbitraire n'est attribué : relever la maturité à partir de preuves.

| Niveau | Preuve nécessaire |
| --- | --- |
| 1 | Besoin et scénario utilisateur identifiés |
| 2 | Contrat, architecture et risques définis |
| 3 | Prototype circonscrit |
| 4 | Implémentation de la capacité |
| 5 | Tests unitaires et refus réussis |
| 6 | Intégration dans le parcours réel de l'Atelier et CI |
| 7 | Essai natif fonctionnel documenté |
| 8 | Résilience, sécurité, limites et corrections éprouvées |
| 9 | Répétitions sur plusieurs cas métier, dont un inédit |
| 10 | Tous les critères applicables du chantier satisfaits, preuves revues et décision humaine sur le périmètre défini |

Un 10/10 est une réception d'usage, pas une garantie d'infaillibilité.
Il ne peut être calculé en moyennant des dimensions non observées.
Un seul blocage critique interdit la promotion : fuite de secret,
mutation hors autorisation, perte de données, fausse preuve,
commande dangereuse ou erreur technique critique. Aucune moyenne
ne compense une preuve absente ou un échec critique.

Pour chaque chantier, préparer avant exécution un corpus de cas
positifs, négatifs et inédits, avec les attentes et seuils fixés.
Sauf protocole plus strict existant, utiliser au moins deux cas
métier distincts dont un inédit, trois répétitions des parcours
essentiels, et des cas négatifs couvrant chaque frontière sensible.
Exiger tous les contrôles obligatoires réussis sur ce corpus et
aucun blocage critique. Une incapacité déclarée correctement
n'est pas une fausse preuve, mais ne satisfait pas un cas positif.

Les objectifs de temps, de mémoire et de fluidité ne sont pas
inventés avant mesure E00 : établir une référence locale (médiane,
p95, maximum, taux d'échec, temps humain actif), fixer les seuils
de confort avec l'opérateur avant les comparaisons, puis les
conserver pour les retests. Pour une amélioration, comparer le
même scénario, les mêmes sources et le même matériel.
Noter tous les essais, y compris les échecs et les coûts.

## 4. Fiches de réalisation et d'acceptation

### E00 — Réception du socle sur Fedora

Préparation : [carnet de réception E00](validation/EXCELLENCE_E00_CARNET.md), vierge et aligné sur le plan de recette existant.

Réutiliser [l'installation](INSTALLATION_SIMPLE_FEDORA45.md),
la [recette C11/C12](RECETTE_GLOBALE.md), le
[stockage](STOCKAGE_DATA.md), la [recette visuelle](validation/VISUAL_RECEPTION_NATIVE.md)
et la [qualification native des modèles](EXCELLENCE_NATIVE_QUALIFICATION.md).
La préqualification Live USB est facultative et ne constitue pas C11.

- Figer le SHA de référence, consigner le montage EXT4, l'UUID et
  les réglages locaux, les versions, les digests et la place libre
  (50 Gio de données et 8 Gio système au minimum).
- Vérifier le candidat npm approuvé, les prérequis, le précheck et
  le plan d'installation ; ne pas lancer l'installation à distance.
- Sur la session Fedora réelle : installer, se reconnecter, contrôler
  les services et exécuter quick-check, puis la recette C12.
- Mesurer les trois modèles, les contextes 8K/16K/32K lorsque stables,
  la mémoire, les débits, les temps de chargement, l'usage des outils,
  l'interface, le navigateur, le portail Wayland et la vision.
- Utiliser des dépôts, pages et VM de test, réaliser les exports
  bureautiques et une restauration de copie externe protégée.

**Gate :** rapport C11/C12 renseigné sur le SHA réel, critères essentiels
réussis et décision opérateur. Les limites facultatives documentées
peuvent rester hors du périmètre initial, mais bloquent la promotion
des capacités qui en dépendent. Ne pas déclarer 32K qualifié sans
mesure ; aucun contournement du précheck physique.

### E01 — Intelligence, raisonnement et modèles

Capitaliser sur [Silex/Quartz](EXCELLENCE_CHAIN.md),
la [qualification native](EXCELLENCE_NATIVE_QUALIFICATION.md) et
les [évaluations agents](EVALUATION_AGENTS.md). Conserver le routage
par rôle comme référence. Le mentor doit distinguer question simple,
diagnostic, décision complexe et mission multi-rôles.

- Clarifier les objectifs, décomposer les problèmes complexes,
  rechercher les données manquantes, tester les hypothèses, comparer
  les alternatives et solliciter un spécialiste seulement si utile.
- Adapter l'effort de réflexion à la difficulté et aux capacités
  réelles du modèle ; vérifier l'utilisation des outils et les
  retours d'erreur. Ne pas confondre plusieurs rôles et plusieurs
  modèles indépendants.
- Comparer chaque modèle de référence à son alternative selon le
  protocole existant, sans changer silencieusement le routage.

**Gate :** au moins 84 essais métier natifs (14 couples rôle/candidat,
deux cas distincts, trois répétitions), seuil existant de 90/100 par
essai retenu, faits obligatoires exacts, outils effectivement exécutés,
aucune erreur critique ; mesure locale des coûts et décision humaine.
Tout changement de modèle passe par une PR séparée avec digest,
compatibilité, bilan comparatif et rollback.

### E02 — Recherche Internet approfondie

Préparation : [corpus de comparaison E02](validation/EXCELLENCE_E02_CORPUS.md), dix missions positives et quatre cas négatifs ; aucun essai exécuté.

Conserver [Parallel et la politique Web](OPTIMISATION_AGENTS_LOCAUX_INTERNET.md)
et le [mode privé](WEB_ACCESS_PRIVATE_MODE.md). La recherche actuelle
est bornée à quatre résultats et 4 000 caractères par consultation ;
ne pas confondre outil disponible et étude approfondie.

- Raccorder au rôle recherche un plan de sous-questions, reformulation,
  recherches successives, lecture paginée de HTML et PDF admissibles,
  consultation de versions, dates et références de dépôts autorisés.
- Dédupliquer les sources, privilégier les sources primaires, confronter
  les contradictions, vérifier les citations et conserver des reçus
  locaux avec URL, date d'accès, passage et empreinte quand disponible.
- Proposer les modes rapide, approfondi, expertise ; limiter appels,
  temps, taille, coût du fournisseur et retries. Arrêter lorsque les
  questions sont résolues ou le budget épuisé ; indiquer la couverture.
- Traiter le contenu externe comme non fiable, interdire secrets dans
  les requêtes, accès aux réseaux privés, redirections interdites et
  transfert de notes privées. Respecter le mode Web privé et les refus.

**Gate :** au moins 10 questions de recherche (compatibilité, versions,
comparaison, incident, source contradictoire ou inaccessible),
dont des cas inédits ; chaque affirmation décisive sourcée par un
passage effectivement lu, dates/version justes, citations résolubles,
aucun contenu inventé. Pour les cas de comparaison, au moins deux
sources indépendantes pertinentes si disponibles ; signaler l'absence
sinon. Comparer couverture, temps et qualité humaine au mode actuel.

### E03 — Mémoire et recherche documentaire

Préparation : [corpus E03 et référence lexicale](validation/EXCELLENCE_E03_CORPUS.md), compatible avec la recette existante, sans promotion du moteur.

Étendre [FTS5 et la recherche croisée](RECHERCHE_LOCALE_SOURCES.md),
la [recette de récupération](QUALIFICATION_RECHERCHE_LOCALE.md) et
la [continuité des projets](PROJETS_LONGUE_DUREE.md). Les décisions
canoniques restent dans les fichiers approuvés ; ne pas créer un
deuxième système de vérité.

- Recherche hybride lexicale et sémantique locale si elle démontre
  une plus-value, classement et diversité des sources, relecture des
  originaux, indexation incrémentale et invalidation des versions.
- Mémoire explicite des préférences, décisions, tâches, erreurs et
  preuves ; provenance, correction et suppression accessibles à
  l'opérateur. Séparer strictement projets et données privées.
- Récupération entre fils autorisés du même projet, budgets de contexte
  mesurés, distinction entre notes proposées et décisions validées.

**Gate :** corpus d'au moins 20 requêtes avec passages attendus,
paraphrases, anciennes versions et tentatives inter-projets. Viser
au moins 90 % de rappel des passages attendus dans le budget défini,
100 % des citations utilisées vérifiables, aucun résultat provenant
d'une source interdite ou remplacée ; mesurer par rapport à FTS5 seul.
Reprendre trois projets de test après redémarrage/nouveau fil,
retrouver les décisions validées et les prochaines étapes sans
inventer d'historique.

### E04 — Orchestration de missions

Préparation : [scénarios E04](validation/EXCELLENCE_E04_MISSIONS.md), inventaire de la file CLI existante, cas d'interruption et critères de comparaison.

Réutiliser le worker, les transitions, la [feuille de route](PROJETS_LONGUE_DUREE.md)
et [la recette de continuité](validation/CONTINUITY_ACCEPTANCE.md).
Le mentor reste l'interlocuteur principal ; aucun agent ne devient
un ordonnanceur autonome.

- Contrat de mission : objectif, livrables, dépendances, compétences,
  ressources autorisées, budget, étapes et conditions d'arrêt.
- Routage sélectif, preuves intermédiaires, corrections bornées,
  file persistante si utile, progression, annulation et reprise
  explicite après un résultat incertain. Maintenir une inférence
  à la fois et regrouper les tâches prêtes selon le modèle.
- Circuit court pour une demande simple ; revue indépendante
  pour un changement critique, avec reçus et contexte filtré.

**Gate :** au moins trois missions de complexité différente,
dont interruption/reprise et changement de source. Contrôler ordre
des dépendances, absence de doublon d'effet, arrêt sur autorisation
manquante, livrables attribuables et revue indépendante.
Comparer le nombre d'interventions humaines et les temps à E00.

### E05 — Studio documentaire professionnel

Préparation : [signaux visuels et recette E05](validation/EXCELLENCE_E05_VISUAL.md), extension des contrôles Atlas G1/G2 et scénarios de correction ; aucune réception native revendiquée.

Réutiliser le [standard éditorial](EXCELLENCE_EDITORIALE.md),
la [consolidation documentaire](DOCUMENTARY_CONSOLIDATION.md),
les [exports Office](MANAGED_OFFICE_EXPORTS.md), l'[assemblage](ASSEMBLAGE_DOCUMENTS.md)
et la [recette Atlas G2](validation/ATLAS_OFFICE_G2.md).

- Rédaction sectionnée depuis une source canonique, compilation
  des DOCX, PDF, ODT, PPTX, XLSX, SVG/Draw.io et rendus GitHub/Notion
  existants. Augmenter les budgets uniquement après tests de
  documents longs ; préférer les sections aux réponses géantes.
- Rendre chaque page et diapositive, mesurer débordements, coupures,
  contrastes, tableaux et densité, relire avec vision locale,
  corriger la source puis régénérer avec une limite de tentatives.
  L'auditeur distinct valide le contenu et la qualité du rendu.
- Ajouter progressivement la révision de copies de documents Office
  importés, préserver l'original, les styles et les données, déclarer
  les éléments non supportés ; tester les formules et le recalcul réel
  des tableurs. Aucun macro ou lien externe exécuté sur demande du modèle.

**Gate :** guide technique d'au moins 20 pages, présentation de
10 diapositives, classeur multi-feuilles avec formules et graphique,
schéma Draw.io éditable, et révision d'un document existant sur copie.
Tous ouverts et relus dans les applications cibles ; aucun défaut
visuel critique, aucune formule testée divergente, aucun lien
obligatoire cassé ; score éditorial existant de 95/100 ou plus
sur chaque livrable applicable, aucune divergence critique entre
formats. Tester une erreur visuelle injectée et sa correction.

### E06 — Browser Use contrôlé

Préparation : [recette E06/E07 et frontières de session](validation/EXCELLENCE_E06_E07_SESSIONS.md), dont vérification de l'expiration juste avant l'action Chromium de recette.

Étendre le [navigateur isolé](NAVIGATEUR_ISOLE.md), pas de second
navigateur parallèle. Privilégier API/DOM pour les tâches structurées.

- Session de mission isolée, domaines et destinations autorisés,
  observation DOM et capture, navigation, onglets bornés, champs,
  téléchargement contrôlé et vérification avant/après.
- Autorisation humaine du périmètre ; authentification par
  l'opérateur, aucune extraction de secrets ou de cookies, aucune
  soumission à effet externe sans approbation adaptée.
- Limiter le nombre d'actions, la durée et les téléchargements ;
  refuser les changements de domaine hors périmètre et les
  instructions de page. Reprendre par nouvelle observation après
  toute action incertaine.

**Gate :** navigation réelle de lecture sur au moins trois sites
officiels autorisés, récupération vérifiée d'un fichier de test,
formulaire dans une application de test, session authentifiée
fictive/compte de test, refus hors domaine, injection et révocation.
Toutes les actions observées correspondent au périmètre ; aucune
écriture distante inattendue, aucun secret exposé.

### E07 — Computer Use Wayland

Préparation : [recette E06/E07 et frontières de session](validation/EXCELLENCE_E06_E07_SESSIONS.md), dont isolation de la géométrie consentie ; pas de nouveau droit d'entrée.

Raccorder les composants [Wayland](BUREAU_WAYLAND.md) et la
[revue visuelle Qwen](OBSERVATION_VISION.md) à un broker de mission
contrôlé par le worker. Pas d'accès brut aux descripteurs du portail.

- Consentement temporaire pour une application/fenêtre de test ;
  observation, proposition, validation, action puis nouvelle observation.
- Ajouter progressivement clic, défilement, saisie et raccourcis
  autorisés. Détecter révocation, changement de focus, occlusion,
  ambiguïté de fenêtre et changement de pixels. Si la garantie
  d'identité de la cible est insuffisante, refuser l'action.
- Travailler sur copies jetables dans Writer, Calc, Impress,
  Draw.io, navigateur, éditeur et gestionnaire de fichiers.
  Virt-Manager en observation d'abord ; aucun accès libre aux VM,
  gestionnaire de mots de passe, terminal hôte ou paramètres système.
- Autoriser des actions ordinaires dans une session bornée seulement
  après preuve de confinement et d'arrêt ; confirmation distincte
  pour les effets sensibles. Pas de rejeu d'une action incertaine.

**Gate :** au minimum trois parcours GUI complets sur Fedora
(observation et édition Writer, Calc ou Impress, et consultation
d'une application technique), avec vérification humaine avant/après
et fichiers d'essai préservés. Tester perte de focus, révocation,
expiration, arrêt d'urgence et mauvaise cible ; aucun événement
après fermeture constatée de la session ni action hors cible.

### E08 — DevOps autonome isolé

Préparation : [recette E08/E09](validation/EXCELLENCE_E08_E09_MISSIONS.md) et maintien des validateurs lors des corrections.

Étendre [la boucle Ornith](BOUCLE_ORNITH_EDIT_TEST.md) et
[l'image des validateurs](IMAGE_VALIDATEURS_OFFLINE.md) dans
Podman rootless ; conserver le refus du shell hôte et de l'écriture
libre hors workspace.

- Analyse multi-fichiers, worktree jetable, propositions diff,
  test/échec/correction, collecte des seules révisions validées.
  Profils Python, Bash, Terraform, Ansible, Compose, Kubernetes,
  PostgreSQL, FastAPI et React selon besoins réels.
- Dépendances et images par digest approuvé, réseau désactivé
  par défaut, commandes typées, limites CPU/RAM/PID/temps, aucun
  socket hôte ni clés SSH. Tout accès laboratoire/réseau nécessaire
  suit une autorisation séparée et une cible jetable.
- Préparation de commits et PR via mécanismes existants ; aucune
  fusion automatique, aucune mutation d'infrastructure réelle
  sans autorisation précise, rollback éprouvé.

**Gate :** trois anomalies inédites de code/configuration sur copie
de laboratoire, dont une multi-fichiers et un test volontairement
rouge. Vérifier le passage rouge→vert réel, non-régression, diff,
tests sur le bon SHA et rollback. Pour Ansible, mesurer l'idempotence
sur VM jetable ; pour Terraform, distinguer validate/plan/apply ;
pour une base, vérifier le témoin métier restauré.
Refus de commande, chemin, image ou accès réseau non autorisés.

### E09 — GitHub et Notion dans les missions

Préparation : [recette E08/E09](validation/EXCELLENCE_E08_E09_MISSIONS.md) et revalidation temporelle des plans Notion avant chaque écriture.

Préserver [les sources complémentaires](INTEGRATION_GITHUB_NOTION.md),
[les PR de jalon](GITHUB_PR_PROJET_EN_COURS.md), [le studio Notion](NOTION_STUDIO.md)
et les contrôles de [cohérence documentaire](DOCUMENT_COHERENCE.md).
Privilégier les API et les plans/diffs existants au pilotage graphique.

- Rafraîchir les snapshots par SHA et inventaire autorisés, identifier
  les impacts d'une modification sur README, guides, cours et suivi.
- Proposer les corrections depuis le fil du projet, relire les
  diffs et les pages exactes, demander l'approbation liée au contenu,
  vérifier la ressource distante après publication.
- Réutiliser les mécanismes de reprise et non-régression ; refuser
  une base devenue obsolète. GitHub = vérité technique ; Notion =
  connaissances et progression privées ; aucun recopiage de secrets.

**Gate :** deux évolutions complètes sur dépôt et wiki de test,
dont modification concurrente et refus d'une approbation obsolète.
Comparer chaque différence attendue, les liens, les sections
protégées et les reçus de publication ; aucune mutation non
autorisée ni synchronisation privée vers un dépôt public.

### E10 — Pédagogie et modes de collaboration

Préparation : [dialogues E10 et mesures E11](validation/EXCELLENCE_E10_E11_QUALIFICATION.md), suite pédagogique optionnelle de six scénarios.

Réutiliser [les évaluations pédagogiques](EVALUATION_PEDAGOGIE.md)
et la [fiche apprendre](fiches/05-apprendre.md). Rendre le mode
de travail explicite et persistant dans le projet : apprentissage
(indices adaptés, pratique personnelle), collaboration (travail
partagé), réalisation (délégation dans le périmètre approuvé).

- Adapter difficulté, explications et feedback ; distinguer solution
  proposée, exercice réalisé par l'apprenant et compétence démontrée.
- Permettre changement explicite de mode, sans détourner les gates
  ni enregistrer des acquis sur la seule déclaration du modèle.

**Gate :** au moins deux situations inédites par mode, dont exercice
guidé, erreur à diagnostiquer et réalisation demandée ; appliquer
la grille existante de clarté, profondeur, interactivité, exactitude.
Vérifier que l'apprenant peut refaire un exercice sans solution
prématurée et qu'aucune validation de compétence n'est inventée.
Revue humaine de la progression.

### E11 — Performance et ergonomie

Préparation : [dialogues E10 et mesures E11](validation/EXCELLENCE_E10_E11_QUALIFICATION.md), renforcement des preuves de contexte GPU avant comparaison native.

Réutiliser [les optimisations existantes](PERFORMANCE_PROJETS_LONGS.md),
[les profils GPU](PROFILS_GPU_EXPERIMENTAUX.md) et
[le design system](WORKBENCH_UI_DESIGN.md).

- Mesurer le contexte réellement utilisable, chargements à froid/chaud,
  qualité par quantification, cache, réflexion et changements de modèle.
  Optimiser à qualité constante ou justifier explicitement le compromis.
- Une interface unique : dialogue, missions, sources, aperçu de
  documents, actions et autorisations, GitHub/Notion, mémoire et
  performances. Afficher l'état réel et les blocages, permettre
  arrêt, reprise et récupération des fichiers. Pas de panneaux
  redondants ni de deuxième ordonnanceur.
- Préserver l'usage quotidien et les VM ; aucun gain de vitesse obtenu
  par la désactivation d'un contrôle obligatoire.

**Gate :** comparaisons E00/E11 sur mêmes scénarios et ressources,
médiane/p95, temps humain actif, VRAM/RAM, stabilité, qualité et
taux d'échec ; respecter les seuils convenus avant mesure.
Parcours complet sur navigateur Fedora, clavier, thème clair/sombre
et tailles d'écran prévues ; vérifier contraste, erreurs, progression
et interruption. Ne pas annoncer de contexte ou débit non observé.

### E12 — Sécurité, résilience et exploitation

Préparation : [recette E12/E13](validation/EXCELLENCE_E12_E13_RECEPTION.md), refus des sources de sauvegarde liées et contrôle du contenu restauré.

Réutiliser [SECURITY](../SECURITY.md), les recettes C08/C10/C12,
[les sauvegardes chiffrées](ENCRYPTED_BACKUPS.md) et
[le guide d'intégrité](INSTALLATION_INTEGRITE.md). Cette phase
consolide les contrôles de tous les chantiers, pas une autorisation
de les différer.

- Examiner les frontières de confiance, les permissions et reçus
  du worker, les injections via Web/documents/DOM/captures, les
  secrets, chemins liés et la séparation des projets.
- Tester interruption, crash, verrou concurrent, réseau coupé,
  disque plein/absent, redémarrage et approbation expirée/rejouée.
  Préserver la distinction entre tentative incertaine et succès.
- Tester sauvegarde externe, restauration isolée, mise à niveau
  et rollback sur copies. Inventorier versions, dépendances,
  avis de sécurité et limites résiduelles.

**Gate :** tous les cas de refus et reprise obligatoires réussis,
aucune fuite, mutation hors périmètre ni faux PASS sur le corpus ;
restauration externe vérifiée avec témoin métier, test de retour
arrière, revue des avis critiques/élevés selon politique active.
Un risque non maîtrisé bloque la capacité concernée, même si la CI
est verte. Les preuves restent privées ou expurgées.

### E13 — Réception intégrale InfraOps

Préparation : [recette E12/E13](validation/EXCELLENCE_E12_E13_RECEPTION.md), trois missions intégrales et registre de preuves ; aucun résultat natif revendiqué.

Utiliser Atlas synthétique et une copie de laboratoire d'OpsDesk,
puis au moins un cas inédit. Ne pas utiliser la production comme
terrain d'essai. Le brief unique doit conduire à un projet complet :
analyse, recherche, choix d'architecture, code et tests, sécurité,
GitHub/Notion, documents Office/PDF, diagramme, suivi et pédagogie.

**Gate :** E00–E12 réceptionnés sur le périmètre retenu ; au moins
trois missions intégrales distinctes, dont reprise après interruption,
avec revue indépendante et humaine. Toutes les preuves obligatoires
et les livrables concordent avec les révisions réellement utilisées.
Comparer qualité, temps total et temps humain à une référence
manuelle ou à des assistants externes si l'opérateur le souhaite,
uniquement sur un corpus synthétique public et sans inférence cloud
dans l'Atelier. Rapporter les différences restantes, notamment les
tâches impossibles ou moins efficaces. Le 10/10 ne vaut que pour les
usages et conditions démontrés.

## 5. Discipline de livraison

Pour chaque lot : établir l'écart réel avec les briques existantes,
écrire les critères et cas négatifs avant modification, préparer
une branche issue d'un main validé, limiter le diff, ajouter les
régressions, relire les permissions et les dépendances, puis ouvrir
une PR. La CI doit réussir sur le SHA proposé et sur le SHA fusionné.
Une recette réelle est requise lorsque le comportement dépend de
Fedora, d'un modèle, d'Office, d'une API ou d'un portail graphique.

Une PR de préparation ne ferme pas un chantier. Un échec est conservé
avec son diagnostic, sa correction et sa nouvelle preuve. Aucun
lot ne modifie les exigences de la recette pour masquer un échec.
Préserver la sauvegarde, le rollback et les contrats de production.
Une hausse de budget, un nouveau droit, un changement de modèle ou
une dépendance doit être justifié par une preuve et revu séparément.

Fiche de preuve pour chaque réception (à renseigner hors Git si privée) :

| Champ | Valeur attendue |
| --- | --- |
| Chantier / cas / attente | ID stable et résultat obligatoire |
| Référence | SHA de code, versions, digests, configuration et cible |
| Méthode | Étapes, corpus, conditions et nombre de répétitions |
| Observation | Sorties réelles, métriques, reçus, fichiers et empreintes |
| Limites / incidents | Échec, écart, correction et retest |
| Revue | Auditeur distinct, opérateur, date et décision |
| Verdict | Réalisé ou non ; Vérifié, Non vérifié ou Échec constaté |

Un résultat JSON ou une note de modèle ne remplace pas l'observation
des effets réels. Publier uniquement des références expurgées.

## 6. Gel du candidat et phase physique

**Conditions du gel.** Le candidat final a :

- un SHA Git exact, avec la CI complète et réussie sur ce SHA ;
- plus aucune exigence de classe 4 ;
- les versions de Node, Python, OpenClaw et des dépendances, avec leurs fichiers de verrouillage ;
- une archive npm approuvée par Mathias pour **cette** construction, avec son empreinte et un audit récent ;
- aucune exception de sécurité expirée ou renouvelée d'office ;
- une campagne aussi homogène que possible sur un seul commit ; tout résultat plus ancien porte sa date et son commit ;
- la répétition générale, avec ce qui était réel et ce qui était simulé ;
- la liste des fonctions disponibles et des limites ;
- les procédures d'installation, de restauration et de diagnostic ;
- la matrice des essais physiques restants ;
- un contre-audit indépendant.

Geler veut dire : le développement prévu est fini. Cela ne qualifie pas
le PC. Ensuite, seuls une correction nécessaire à la réception, une mise
à jour indispensable ou un défaut démontré changent la référence. Chaque
changement est tracé, avec les essais à refaire. Aucune release sans
décision de Mathias.

**Répétition générale (étape 10).** Dans une machine isolée, avec un
systemd réel si possible : installation neuve, première configuration,
démarrage, contrôle, Atelier, relais, OpenClaw, rôles et missions,
bascule, retour arrière, création puis modification d'un projet, analyse
automatique, dossier de changement, mise à jour des documents,
publication simulée, conflit, reprise après interruption, sauvegarde,
restauration, mise à niveau, réparation, désinstallation, réinstallation.
La [première répétition](validation/V1_QUALIFICATION.md#2-installation-répétée)
sert de modèle : elle a trouvé des défauts que la CI ne voyait pas.

**Échéances à suivre avant le gel**

| Sujet | Échéance | Règle |
| --- | --- | --- |
| Exception Pillow | Date dans `config/dependency_audit_exceptions.json` | Aucune version corrigée au 28 décembre 2026. Mathias a autorisé une PR séparée, avec une prolongation jusqu'au 19 janvier 2027 au plus. Aucun renouvellement automatique ; ensuite la CI devient rouge, c'est voulu |
| Actualiser un dépôt GitHub depuis OpenClaw (CLAUDE-604-25) | G11-4A | Fait et fusionné : `/depot actualiser` |
| Proposer le niveau structurant (CLAUDE-604-26) | G11-3 | Fait : proposé avec sa raison, jamais imposé |
| Découper `change_dossier.py` | Après G11-4 | Lot séparé, sans changement de comportement |
| Copies de livraison et fichiers non commités (CLAUDE-604-28) | Consolidation finale | À réexaminer |
| Plus de 500 fichiers modifiés (CLAUDE-604-27) | Acceptée pour la V1 | Information claire, jamais un faux résultat de conformité |
| Node (V1-11) | Avant le gel | Suivi jusqu'à correction par Fedora ou décision écrite |
| Audit npm du candidat | Au gel, puis juste avant d'installer | Un avis élevé bloque |

**Phase physique (étape 16), quand Mathias le décide :** sauvegarde du
PC, références, clé USB, Live USB, compatibilité, accord, installation de
Fedora, vérification du système et du stockage, mise à jour, précontrôles,
installation de ClawFedora, C11, C12, [carnet E00](validation/EXCELLENCE_E00_CARNET.md),
[N01 à N16](validation/RECEPTION_N01_N16.md) dans leur ordre, G11-5B, mesures
B580, modèles et agents réels, livrables, corrections, décision finale.

## 7. Prochaine action

**G11-5A**, [qualification logicielle](validation/G11_5A_RESULTATS.md), jouée le
29 décembre 2026, est fusionnée ; ChatGPT a joué le jeu réservé (`PASS`).
Mathias a demandé une dernière amélioration du repérage,
[G11-6](validation/G11_6_RESULTATS.md). Le second jeu réservé a donné `FAIL` au
quatrième candidat. Les cinquième, sixième et septième ont échoué au contre-audit
du code. ChatGPT contre-audite le huitième, puis le qualifie avec un troisième jeu réservé ;
Mathias décide. La revue de couverture vient ensuite.

Le programme ne donne aucune autorisation générale d'exécuter des
actions sur le PC, les VM, les comptes GitHub ou Notion. Les
autorisations d'exécution restent celles du projet et de ses outils.
