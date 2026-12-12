# HTTP : suivre une requête jusqu'à sa réponse

Une page ne s'affiche pas. Avant de redémarrer le serveur, il faut savoir à quel endroit la conversation entre le navigateur et l'application s'interrompt. HTTP est le langage de requêtes et de réponses utilisé par de nombreux services Web. Cette fiche suit une seule requête, puis montre comment la diagnostiquer. Les exemples sont fictifs, non exécutés ; les commandes proposées concernent une boucle locale de test.

## Le film du trajet

Le navigateur est un **client** : il demande une ressource. Le serveur est le programme qui reçoit cette demande et y répond. Une adresse IP désigne une interface réseau dans ce contexte ; un port identifie un point de communication au sein d'une machine.

~~~text
Client → résolution du nom (si nécessaire) → connexion au port
       → requête HTTP → serveur → réponse HTTP → client
~~~

Dans un déploiement HTTPS, TLS établit une communication protégée avant l'échange HTTP. Un intermédiaire comme un reverse proxy peut recevoir la requête et la relayer à une application. Un serveur peut aussi répondre lui-même. Une base de données peut intervenir ensuite, mais ce n'est pas une étape obligatoire de toute requête.

## Observer une demande sans Internet

Pour lire la fiche, aucun outil n'est nécessaire. Pour l'essai facultatif, il faut Python 3 et curl sur une machine de test Linux, deux terminaux et le port local 8765 libre. Ne pas utiliser un dossier contenant des fichiers privés : le serveur de démonstration expose les fichiers de son dossier. Les options doivent être confirmées sur les versions locales. Vérifier leur présence :

~~~bash
command -v python3
command -v curl
~~~

Si un outil manque, consulter les instructions d'installation de la distribution ou rester en lecture seule. Ne pas lancer un service public pour reproduire cet essai.

Dans le premier terminal, créer un répertoire temporaire dédié avec un fichier sans donnée privée, puis démarrer un serveur HTTP de démonstration uniquement sur l'adresse de boucle locale. Il n'est pas destiné à la production.

~~~bash
DEMO_DIR=$(mktemp -d) || exit 1
printf 'Bonjour HTTP\n' > "$DEMO_DIR/index.html"
python3 -m http.server 8765 --bind 127.0.0.1 --directory "$DEMO_DIR"
~~~

Le terminal reste occupé tant que le serveur fonctionne. Si le port est déjà utilisé, arrêter la démarche et choisir un autre port libre dans les deux commandes ; ne pas arrêter le processus existant. Dans le second terminal :

~~~bash
curl -i --max-time 5 http://127.0.0.1:8765/
~~~

`-i` affiche les en-têtes HTTP avec le corps ; `--max-time 5` borne l'attente. Comme l'adresse est numérique et locale, l'exemple ne nécessite pas de résolution DNS. **Sortie type fictive, raccourcie :**

~~~text
HTTP/1.0 200 OK
Content-type: text/html

Bonjour HTTP
~~~

Le code 200 décrit la réussite de cette requête. Le corps est le contenu retourné. Cela ne prouve ni disponibilité depuis une autre machine, ni sécurité TLS, ni fonctionnement d'une base de données.

## Pourquoi les symptômes diffèrent

| Symptôme | Où chercher d'abord | Ce qu'il ne prouve pas |
| --- | --- | --- |
| Nom introuvable | Résolution du nom | Que le serveur est éteint |
| Connexion refusée | Adresse, port et écoute | Que le code applicatif est faux |
| Réponse 404 | Chemin et routage HTTP | Que la connexion réseau a échoué |
| Réponse 502 d'un proxy | Communication avec le service amont | Quelle dépendance est fautive |
| Réponse 200 | Contenu et résultat métier attendus | Que tous les parcours fonctionnent |

Le tableau fournit des pistes, pas des diagnostics automatiques. Un délai dépassé peut avoir plusieurs causes : filtrage, congestion, attente de l'application ou intermédiaire indisponible.

### Approfondissement : le proxy et les délais

Un proxy inverse présente une entrée au client et transmet certaines demandes vers un service amont. Le client et le proxy peuvent employer un port, un protocole ou un délai différents de ceux utilisés entre le proxy et l'application. Un 502 peut donc provenir d'un problème entre proxy et service amont alors que la connexion du client a réussi. Pour comprendre un incident, associer chaque observation au maillon qui la produit et comparer les journaux à la même période.

## Une variante à explorer

Si tu souhaites pratiquer, demande une ressource inexistante sur le serveur de démonstration et prédis la famille de réponse. Puis observe ce qui change dans les en-têtes et le corps. Ne touche pas à un service réel.

**Indice 1 —** la connexion et la recherche d'une ressource sont deux opérations différentes.

**Indice 2 —** conserve l'adresse et le port, change seulement le chemin.

**Indice 3 —** un code HTTP reçu est déjà une réponse du serveur ; examine sa signification.

À la fin, arrêter uniquement le serveur de démonstration avec Ctrl+C dans son terminal. Vérifier que le terminal revient à son invite ; le répertoire temporaire créé peut être conservé pour inspection puis supprimé manuellement après identification. Aucun service existant n'a à être modifié.

## Ce qui reste valable ailleurs

La même démarche s'applique à une API de tickets derrière un proxy et une base de données. Le [cours Linux](linux-processus-services.md) explique pourquoi un processus actif ne suffit pas. Pour une procédure réelle, fixer la cible, les versions, les autorisations et les signes de réussite ; ne jamais transformer cette sortie type en preuve. Si tu peux expliquer à quel maillon correspond un refus de connexion et pourquoi une réponse HTTP n'est pas un test complet du métier, tu disposes d'un raisonnement réutilisable, à confronter à une observation réelle.
