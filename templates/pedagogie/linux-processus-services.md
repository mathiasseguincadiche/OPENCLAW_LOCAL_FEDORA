# Linux : du programme au service disponible

**Ce que tu vas comprendre.** Pourquoi un programme installé n'est pas forcément lancé, et pourquoi un service démarré n'est pas nécessairement utilisable. Aucun acquis Linux n'est indispensable pour lire cette fiche. Pour essayer les commandes, il faut une machine Linux de test utilisant systemd et un compte autorisé. Les observations ci-dessous sont fictives ; rien n'a été exécuté.

## Une application qui ne répond plus

Le service de tickets de ton équipe ne répond pas. Quelqu'un affirme pourtant que le logiciel est installé. Ces deux constats peuvent être vrais : installer un logiciel consiste à rendre ses fichiers disponibles, pas à garantir qu'il travaille.

Un **programme** est un ensemble d'instructions, souvent stocké dans un fichier. Un **processus** est une instance en cours d'exécution de ce programme, identifiée notamment par un numéro, le PID. Un **service** est un travail que le système organise dans la durée, par exemple maintenir un serveur disponible. Sur une distribution utilisant systemd, une unité de service décrit comment ce travail doit être lancé et surveillé.

Imagine une recette de cuisine, le cuisinier qui la réalise et le restaurant qui organise le service. La recette peut rester dans un tiroir alors que le restaurant est fermé. Cette analogie ne signifie pas qu'un service correspond toujours à un seul processus : plusieurs processus peuvent participer, et certains services accomplissent une tâche ponctuelle puis se terminent.

## Trois questions, trois observations

| Question | Ce qu'on examine | Limite |
| --- | --- | --- |
| Le logiciel existe-t-il ? | Fichiers ou gestionnaire de paquets | Ne dit pas s'il tourne |
| Le service tourne-t-il ? | État systemd, processus, journaux | Ne prouve pas l'accès au service |
| Le service rend-il le résultat attendu ? | Requête représentative d'un usage | Ne couvre pas tous les cas de panne |

Ces questions se complètent. Si la dernière échoue, revenir vers les deux premières permet de situer le problème.

## Exemple commenté : un service de journalisation

Sur une VM Linux de test utilisant systemd, observer le service de journalisation existant, sans démarrer ni arrêter quoi que ce soit. Il collecte des messages d'activité du système. Vérifier que les outils sont présents ; aucune installation n'est nécessaire pour lire la fiche.

~~~bash
command -v systemctl
command -v journalctl
~~~

Les chemins des commandes devraient apparaître. S'ils sont absents, vérifier la distribution et l'environnement avec la documentation de la version utilisée ; ne pas installer systemd dans un conteneur ou une machine qui utilise un autre système d'initialisation simplement pour suivre l'exemple.

~~~bash
systemctl status systemd-journald.service --no-pager
journalctl -u systemd-journald.service -n 10 --no-pager
~~~

La première commande demande à systemd l'état de cette unité. La seconde consulte ses derniers messages disponibles ; les permissions peuvent limiter les résultats. Ces commandes sont en lecture seule. **Sortie type, raccourcie et fictive :**

~~~text
Active: active (running)
Main PID: 421 (systemd-journal)
~~~

`active (running)` signifie ici que systemd considère le service comme actif et en cours d'exécution. Le PID identifie son processus principal à cet instant ; il peut changer. Un journal vide, inaccessible ou ancien n'autorise pas à conclure que tout fonctionne.

### Sous le capot

systemd suit les unités et leurs dépendances. Selon le type d'unité et sa configuration, il détermine différemment quand le démarrage est terminé. Une unité active peut attendre une dépendance métier, ne pas écouter sur le bon port ou avoir terminé une tâche ponctuelle avec succès. Une configuration de redémarrage peut relancer un processus qui échoue, mais ne résout pas la cause de l'échec.

## À toi de jouer, si tu souhaites pratiquer

Choisis une autre unité existante sur ta VM autorisée. Sans modifier le système, identifie son rôle, son état et une observation qui permettrait de vérifier son utilité métier. Ne copie pas l'état de l'exemple.

**Indice 1 —** commence par distinguer le nom du logiciel et le nom de l'unité.

**Indice 2 —** examine son état et les messages correspondant à l'unité, en tenant compte des droits.

**Indice 3 —** un processus actif n'est pas une réponse à la question « le service est-il utilisable ? ». Choisis un contrôle adapté à sa fonction, sans mutation non autorisée.

## Vérifier et diagnostiquer

| Observation | Hypothèse à vérifier | Action sûre |
| --- | --- | --- |
| Unité introuvable | Nom différent ou service absent | Vérifier les unités et la distribution |
| État failed | Démarrage ou exécution en échec | Lire les messages pertinents avant correction |
| Accès au journal refusé | Droits insuffisants | Consulter l'administrateur, ne pas élargir les droits à l'aveugle |
| Actif mais usage indisponible | Dépendance ou écoute incorrecte | Vérifier la fonction métier séparément |

Aucun changement n'a été demandé : aucun retour arrière n'est nécessaire pour ces observations. Si une correction devient nécessaire, identifier l'état initial, l'impact, l'autorisation et la méthode de retour avant d'agir.

## Et ailleurs ?

Dans un conteneur, le logiciel et son processus existent toujours, mais leur gestion n'est pas nécessairement confiée à systemd. La distinction reste valable. Saurais-tu expliquer pourquoi un processus présent ne garantit pas une réponse HTTP ? Le [trajet d'une requête](http-trajet-requete.md) prolonge cette question.

Les exemples ne sont pas des preuves d'exécution. Si tu pratiques, garde la cible, la date, les commandes réellement utilisées, les observations et l'aide reçue ; aucune compétence n'est attribuée par cette fiche.
