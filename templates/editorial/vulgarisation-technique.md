# Vulgarisation technique — rendre le mécanisme compréhensible sans le déformer

Ressource à consulter à la demande. Les situations ci-dessous sont fictives ; elles ne constituent ni des preuves ni des exercices imposés.

## Construire une explication

Partir d'une difficulté concrète, dire à quoi sert le mécanisme, nommer ses composants essentiels et suivre le déroulement causal. Introduire les termes techniques au moment où ils deviennent utiles, puis les conserver dans l'approfondissement. Ne pas remplacer un terme précis par une succession de synonymes. Distinguer une propriété, sa condition d'application et ce qui reste à vérifier.

Une première lecture doit être autonome et vraie. L'approfondissement ajoute des mécanismes, des exceptions, des variantes et des références ; il ne corrige pas une approximation fausse dans l'essentiel. Adapter le détail à la demande, sans assigner un niveau au lecteur.

## Encadrer une analogie

Une analogie rend une relation familière. Indiquer explicitement le point commun et la limite, puis revenir aux objets et aux opérations réels. Elle est facultative : un schéma de flux ou un exemple concret peut être plus exact. Ne pas prolonger une comparaison jusqu'à lui faire expliquer ce qu'elle ne représente pas.

### DNS : l'annuaire n'est pas le mécanisme

Avant : « Le DNS est un annuaire qui donne la bonne adresse d'un site. »

Après : « Lorsqu'une application doit résoudre un nom, un résolveur DNS peut répondre depuis son cache ou obtenir des enregistrements à partir de serveurs DNS. La réponse dépend du type de requête et de la durée de vie des données. Obtenir une adresse ne signifie pas que le service répond. »

Le point commun avec un annuaire est la recherche par nom. Les délégations, types d'enregistrement, réponses multiples et caches marquent les limites de cette comparaison. Un exemple avec une adresse réservée à la documentation reste distinct d'une résolution réellement observée.

### Conteneur : distinguer isolation et virtualisation

Avant : « Un conteneur est une petite machine virtuelle. »

Après : « Un conteneur exécute des processus dans un environnement isolé par des mécanismes du système hôte, notamment les namespaces. Les cgroups peuvent limiter ou mesurer l'utilisation de ressources. Les conteneurs partagent généralement le noyau de l'hôte ; une image fournit les fichiers nécessaires à l'environnement d'exécution. »

L'analogie de la machine virtuelle peut évoquer une séparation, mais elle ne décrit pas le mécanisme d'isolation. Une VM possède normalement son propre noyau invité. Ni les namespaces ni les cgroups ne prouvent à eux seuls une isolation suffisante pour une charge hostile.

### TLS : ne pas confondre connexion et confiance métier

Avant : « Le cadenas garantit que le site est sûr. »

Après : « TLS protège les données échangées et permet d'authentifier le serveur si les certificats et contrôles du client sont valides. Une connexion protégée n'atteste pas que le contenu ou les intentions du site sont fiables. »

Distinguer ce que le protocole garantit sous conditions et ce qui relève de l'application ou du choix du service. Ne pas demander de désactiver la vérification des certificats pour simplifier un exemple.

## Relire avant diffusion

Vérifier sur les sources l'exactitude des termes, le lien entre cause et effet, les conditions, exceptions et limites. Repérer les formulations qui transforment un cas normal en garantie. Préserver les commandes, les avertissements, les résultats réellement observés et leur statut. Dans un cours, proposer une vérification ou un transfert seulement lorsque cela sert la demande ; dans une procédure, conserver la cible, les droits et les critères de réussite. Les questions de revue ne remplacent ni les sources ni la réception humaine.
