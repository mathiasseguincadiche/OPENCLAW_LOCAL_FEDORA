# Charte de rédaction — du besoin à une explication utile

Ressource de travail, non gabarit à recopier. Les exemples ci-dessous sont fictifs et ne décrivent aucune exécution réelle.

## Avant d'écrire : savoir ce que le texte doit permettre

Formuler en une phrase la question du document et son résultat utile. Fixer le sujet, la cible, le statut des faits et les sources acceptées. Un README présente et oriente, un cours explique et permet d'approfondir, une procédure permet d'agir sans surprise, un audit permet de comprendre et de décider à partir de constats. Choisir la structure en conséquence.

Le point de départ ne doit pas supposer de connaissances cachées. Expliquer le minimum nécessaire au fil du texte, puis ouvrir l'approfondissement au bon endroit. Respecter les acquis connus et la demande de réalisation ou d'apprentissage ; ne pas attribuer de niveau à la personne.

## Écrire une voix naturelle et précise

Préférer des verbes qui décrivent l'action réelle et des noms qui désignent les objets exacts. Nommer la cause, le mécanisme et l'effet, sans promesse que les sources ne permettent pas. Employer le terme technique lorsqu'il est utile et l'expliquer à sa première apparition. Éviter les adjectifs promotionnels et les annonces répétées de ce que le texte va dire. Varier la longueur des phrases selon l'idée, pas selon une règle arbitraire.

Conserver un registre stable adapté au document : instructions directes pour une procédure, raisonnement explicite pour un cours, constats neutres pour un rapport. Utiliser un français correct, sans traduire les identifiants, commandes, noms d'API, messages d'erreur ni citations exactes.

## Construire un parcours de lecture

Le titre indique le sujet ou le résultat. Un sous-titre annonce une question ou une action identifiable. Des titres conventionnels comme « Prérequis » ou « Limites » peuvent rester les meilleurs repères d'une procédure ; ne pas les remplacer pour faire original.

Le paragraphe développe une idée centrale : poser le contexte utile, expliquer ce qui se produit, puis en tirer la conséquence pertinente. Il ne faut pas imposer trois phrases à chaque paragraphe. Une transition doit relier deux idées (cause, contraste, conséquence, condition ou étape), et non annoncer mécaniquement la section suivante. Relire le dossier entier pour éviter les introductions répétées et les conclusions qui répètent sans synthétiser.

Un tableau sert à comparer ou retrouver des informations ; une liste sert à énumérer ou ordonner des actions. Une explication causale mérite des paragraphes. Un encadré porte une information qui mérite d'être repérée ; un schéma éclaire une relation. Ne pas transformer chaque phrase en puce, chaque section en tableau ni chaque avertissement en décor.

## Titres, sous-titres et repères de navigation

Relire le plan isolément, comme un sommaire. Chaque titre doit annoncer ce qui suit ; deux titres de même niveau doivent représenter des contributions comparables. Un titre principal identifie le document, les sections organisent les grandes questions et les sous-sections précisent leurs mécanismes. Éviter les sauts de niveaux qui ne correspondent pas au contenu. Un parent peut introduire directement des sous-sections ; une rubrique terminale vide exige une explication ou une suppression justifiée.

| Fonction | Titre générique à examiner | Titre situé dans un exemple fictif |
| --- | --- | --- |
| Cours | Fonctionnement | Comment une requête traverse le proxy |
| Architecture | Présentation | Où résident les services et leurs données |
| Audit | Résultats | Écart entre les privilèges requis et accordés |
| Runbook | Intervention | Vérifier le service avant de redémarrer |
| Rapport | Conclusion | Décisions retenues et vérifications restantes |

Les repères « Prérequis », « Vérification » et « Limites » peuvent rester les meilleurs titres d'un runbook. La même rubrique « Vérification » sous deux machines différentes est légitime si la navigation distingue les branches. Privilégier des formulations courtes, mais ne jamais tronquer un identifiant ou inventer un résultat. Le contenu doit répondre à la question annoncée. Après renommage, contrôler sommaire, liens, ancres et références croisées sur le support réel.

Le contrôle R03 de `clawfedora_doc_review` prépare des signaux localisés : profondeur, répétition entre sections sœurs, intitulés génériques ou longs et rubrique terminale sans contenu. Les signaux appellent une relecture, pas un remplacement automatique. Une rubrique courte n'est pas forcément vague ; un titre long peut être indispensable. Aucun score n'en découle.

## Développer les paragraphes et les raccords

Chaque paragraphe contribue à une question du document. Poser l'idée, développer le mécanisme ou la justification, puis relier l'effet à la suite lorsqu'il est utile. Une phrase courte suffit parfois pour une condition d'arrêt ; une explication technique dense peut demander plusieurs paragraphes. Ne pas imposer un nombre de phrases. Éviter les suites de phrases qui énumèrent des propriétés sans expliquer leur relation.

Exemple fictif, deux paragraphes : « Le proxy reçoit la demande du client et la transmet au service amont. Le client n'a donc pas besoin de connaître directement l'adresse du service. »

« Cette séparation introduit toutefois un deuxième trajet réseau. Si le proxy répond 502, contrôler la communication avec l'amont avant de conclure à un défaut du client. Ce symptôme seul ne désigne pas la cause. »

Le second paragraphe exploite le premier : il développe une conséquence, puis sa limite. Éviter de recommencer par une définition du proxy. Une transition de contraste est utile seulement si elle traduit un contraste réel. Une répétition peut être nécessaire dans une procédure autonome ou un avertissement.

Le contrôle R04 localise certains paragraphes longs, répétitions lexicales et ouvertures voisines similaires. Relire les idées, les pronoms, les enchaînements et la portée des affirmations avant de décider d'une correction. Ne pas supprimer mécaniquement une répétition ni ajouter des connecteurs pour satisfaire un indicateur. Relire aussi les passages que le contrôle exclut.

## Architecture documentaire : choisir le parcours selon le but

Un plan sert une finalité, pas une collection de rubriques. Fixer la question, les dépendances entre réponses et les preuves disponibles.

| Famille | Parcours adaptable |
| --- | --- |
| README | Utilité, rôle, démarrage, architecture, preuves et limites |
| Cours | Problème, intuition, mécanisme, exemple, approfondissement volontaire |
| Procédure | Cible, prérequis, risques, actions, vérification, retour arrière |
| Architecture | Contexte, frontières, flux, choix, alternatives, validation |
| ADR | Statut, contexte, options, décision motivée, conséquences |
| Audit | Périmètre, méthode, synthèse, constats et preuves, priorités |
| Incident | Impact, chronologie sourcée, diagnostic, mesures, reprise |
| Référence | Sommaire, domaines, fiches autonomes, index |

Exemples fictifs : dans un audit, résumer le défaut de sauvegarde puis développer une seule fois sa preuve, son impact et l'action proposée. Dans une procédure, placer l'avertissement de perte de données avant la commande concernée. Ne jamais inventer une preuve pour remplir une rubrique.

Relire le plan isolément, puis le texte complet : chaque section apporte-t-elle une réponse au bon moment ? Vérifier les dépendances et renvois. Le plan n'est ni obligatoire ni un verdict automatique.

## Composition : donner une fonction à chaque bloc

La prose explique pourquoi ; une liste non ordonnée rassemble des éléments indépendants, une liste ordonnée décrit une séquence. Un tableau compare des dimensions communes ; éviter les longues cellules de prose. Un encadré attire l'attention sur une condition ou un risque, sans remplacer son explication. Une figure montre une relation : donner son message, sa légende et une alternative textuelle. Préserver les sources, les commandes et les limites lors d'un changement de forme. Vérifier le rendu réel, notamment sur mobile et en impression.

## Vulgariser sans déformer

Partir du besoin, définir les termes utiles, expliquer le mécanisme puis ses limites. Une analogie doit préciser où elle cesse d'être exacte. Conserver les conditions, exceptions et preuves.

## Exemples fictifs de transformation

### Du slogan au mécanisme

Avant : « Notre CI moderne garantit une livraison robuste et optimale. »

Après : « La chaîne d'intégration exécute les contrôles déclarés avant de produire un artefact. Un contrôle en échec bloque l'étape suivante dans ce scénario. Ce mécanisme réduit le risque de livrer une modification non vérifiée ; il ne prouve pas que le service fonctionne sur la cible. »

Apport : le rôle, la condition et la limite sont explicités. Ne conserver les affirmations sur les étapes que si la configuration réelle les confirme.

### Du titre vague à la question utile

Avant : « Fonctionnement ».

Après, pour une fiche HTTP : « Comment la requête atteint-elle l'application ? »

Apport : le titre aide à repérer une relation ; il ne promet pas d'expliquer tous les aspects de HTTP.

### Du paragraphe fragmenté au fil causal

Avant : « Ansible utilise des playbooks. Les playbooks sont en YAML. Ansible automatise la configuration. Ansible peut être idempotent. »

Après : « Pour appliquer une configuration à plusieurs machines, on décrit les tâches dans un playbook Ansible, généralement écrit en YAML. Certains modules comparent l'état demandé à l'état existant avant d'agir. Une tâche conçue pour être idempotente ne doit donc pas provoquer de nouveau changement lorsque l'état attendu est déjà atteint. Ce comportement dépend du module et de la tâche : il faut vérifier le second passage au lieu de supposer l'idempotence. »

Apport : le besoin, le support, le mécanisme et son contrôle sont reliés. La simplification ne transforme pas une propriété conditionnelle en garantie.

### De l'instruction isolée à l'action comprise

Avant : « Vérifier le service avec systemctl. »

Après : « Sur la machine Linux de test autorisée, vérifier d'abord l'état du service désigné. L'état active indique que systemd considère l'unité active ; il ne prouve pas qu'une requête métier aboutit. En cas d'échec, consulter l'état détaillé et les journaux de cette même unité avant toute action de redémarrage. »

Apport : cible, observation, limite et diagnostic. Une procédure prête à exécuter doit encore donner les commandes vérifiées pour l'unité et la version réelles.

## Relire avant collecte

Relire successivement le sens et les faits, le plan et les raccords, les phrases et termes, puis le support final. Repérer au moins le premier passage qui gêne réellement le but, expliquer pourquoi et proposer une correction sans retirer d'information utile. Ne pas imposer une correction lorsque la formulation actuelle est déjà juste et naturelle.

Conserver prérequis, commandes, installations conditionnelles, résultats attendus, erreurs, précautions, exercices et preuves. Distinguer hypothèse, choix, résultat attendu et observation. Une source n'est pas une preuve d'exécution. Un exemple n'est pas un exercice résolu à la place de l'apprenant. Aucun texte amélioré ne valide à lui seul une compétence, une qualification ou une publication.

Les contrôles syntaxiques sont des aides ; le jugement de fond et la réception humaine restent distincts. Pour un support natif, ouvrir la production réelle, ou déclarer ce qui n'a pas été vérifié.
