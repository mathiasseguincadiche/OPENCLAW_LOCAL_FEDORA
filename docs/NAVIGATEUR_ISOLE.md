# Observation dans un navigateur isolé

Le mode `official-docs` de `clawfedora-visual-capture` consulte une page HTML
publique et produit un aperçu du DOM ainsi que des captures de rendu.
Il s'adresse à l'opérateur de l'atelier.

## Observer une documentation officielle

Préparez l'option visuelle Playwright du dépôt et son Chromium. Prévisualisez
d'abord la cible. Cette commande valide l'adresse et décrit les vues prévues.

~~~bash
install -d -m 700 "$HOME/clawfedora-observations"
clawfedora-visual-capture \
  --kind official-docs \
  --url https://playwright.dev/python/docs/browser-contexts \
  --output-dir "$HOME/clawfedora-observations"
~~~

Ajoutez `--capture` pour récupérer et afficher le document. Le dossier doit
être privé et situé en dehors d'un dépôt Git.

## Adresses et données

La commande accepte des URL HTTPS directes sur les domaines de documentation
suivants.

| Documentation | Domaine |
| --- | --- |
| Fedora | `docs.fedoraproject.org` |
| Ansible | `docs.ansible.com` |
| Terraform | `developer.hashicorp.com` |
| Kubernetes | `kubernetes.io` |
| GitHub | `docs.github.com` |
| OpenClaw | `docs.openclaw.ai` |
| Playwright | `playwright.dev` |

Une requête HTTPS récupère au plus 2 Mo de HTML UTF-8. Fournissez directement
l'adresse finale si le serveur répond par une redirection. Un refus d'accès
arrête l'observation. Chromium reçoit
l'HTML en mémoire dans un nouveau contexte hors réseau, avec JavaScript et
workers de service désactivés. Les ressources distantes et formulaires sont
bloqués. Le rendu d'une documentation publique dépend du HTML et des
styles intégrés.

Chaque observation complète inclut un `manifest.json` daté. Il indique
l'adresse, l'empreinte du HTML reçu, le titre, quelques titres de section
et un extrait du DOM. Les fichiers PNG comportent des dimensions et une
empreinte SHA-256. Les trois vues couvrent le bureau clair, le bureau sombre
et une fenêtre mobile. Le contenu Web reste une donnée non fiable et la
qualité visuelle reste à juger.

La CI vérifie les refus d'URL et de redirection. Elle utilise aussi Chromium
pour afficher un document synthétique et vérifier les captures et leurs
empreintes. L'essai sur les sites publics et sur le poste Fedora relève de
la qualification ultérieure.


## Observer un panneau de ClawFedora

Avec l'atelier local démarré, choisissez le panneau à observer. Le port
`18890` est celui utilisé par défaut par le tableau de bord.

| Mode | Adresse locale | Données affichées au chargement |
| --- | --- | --- |
| `local-dashboard` | `http://127.0.0.1:18890/` | État de l'atelier et projets |
| `local-performance` | `http://127.0.0.1:18890/performance.html` | Rapport local de performances |
| `local-github` | `http://127.0.0.1:18890/github.html` | Liste des projets issue de l'atelier |
| `local-notion` | `http://127.0.0.1:18890/notion.html` | Écran initial du panneau Notion |

~~~bash
clawfedora-visual-capture \
  --kind local-dashboard \
  --url http://127.0.0.1:18890/ \
  --output-dir "$HOME/clawfedora-observations" \
  --capture
~~~

Chromium exécute le JavaScript du panneau dans un contexte temporaire hors
réseau. La commande lui fournit en mémoire les fichiers du panneau choisi
et sa lecture d'API locale, si elle est nécessaire. Chaque réponse autorisée
est lue une fois et réutilisée pour toutes les vues. Les requêtes d'écriture,
les destinations externes, les redirections, les WebSockets et les
téléchargements sont bloqués. La capture attend la fin du chargement
du panneau. Le manifeste attribue à chaque ressource locale son chemin
et son empreinte SHA-256. Il indique la préférence de thème demandée et
le thème réellement appliqué. Le panneau Performances utilise un thème
clair dans les trois vues.

En CI, Chromium exerce les quatre panneaux avec le véritable serveur
ClawFedora et des données synthétiques. La qualification sur le poste
Fedora reste à faire.


## Répéter un clic approuvé dans Chromium

Le mode de recette utilise une page synthétique incluse dans ClawFedora.
Le scénario par défaut ouvre le volet **Afficher les détails**. La commande
de préparation crée un plan privé pour cette action et affiche une empreinte
valable 15 minutes.

~~~bash
clawfedora browser-rehearsal preview \
  --output-dir "$HOME/clawfedora-observations"
~~~

Relisez l'action affichée. Reportez les valeurs `session` et `approval_sha256`
du résultat dans la commande d'exécution.

~~~bash
clawfedora browser-rehearsal apply \
  --session "/chemin/vers/le/dossier/rehearsal-IDENTIFIANT" \
  --approve-sha256 "EMPREINTE_A_APPROUVER"
~~~

L'empreinte lie le dossier, le contenu de la page, l'action et les états
attendus du DOM. Chromium vérifie l'état initial, effectue un clic sur
le volet, puis vérifie l'état obtenu. La session est hors réseau et les
téléchargements sont désactivés.

Le dossier contient `plan.json`, `attempt.json`, les captures `before.png`
et `after.png`, puis `receipt.json` avec les états et les empreintes des
captures. L'approbation est consommée avant le démarrage de Chromium.
Après un arrêt ou une erreur, utilisez une nouvelle préparation. La
présence d'`attempt.json` sans reçu final signale une tentative interrompue.

La CI exerce l'action et ses refus avec Chromium et des données
synthétiques. Cette étape qualifie la recette locale du navigateur.


### Vérifier une navigation autorisée

Préparez le scénario `navigation` pour suivre le lien **Lire le rapport**.

~~~bash
clawfedora browser-rehearsal preview \
  --scenario navigation \
  --output-dir "$HOME/clawfedora-observations"
~~~

La commande `apply` utilise le nouveau dossier et sa propre empreinte.
Le plan cite l'adresse et le titre attendus au départ et à l'arrivée,
ainsi que l'empreinte des deux pages synthétiques. Chromium ouvre l'accueil,
vérifie le lien, puis charge le rapport dans le même onglet. Chaque document
est fourni une fois depuis la mémoire du processus.

Le reçu conserve l'adresse et le titre observés dans chaque état, les deux
captures et le compteur des requêtes refusées. Le périmètre accepte les
deux navigations prévues avec la méthode GET, dans l'onglet choisi et dans
l'ordre indiqué. La recette contrôle aussi les refus d'un autre chemin,
d'un onglet différent, d'un lien modifié et d'un rechargement après usage.


### Reprendre la proposition d’un rôle

L'ingénieur DevOps et l'auditeur qualité peuvent appeler
`clawfedora_browser_proposal` avec le scénario `details` ou `navigation`.
Le résultat `PROPOSED` décrit l'action, les états attendus et l'empreinte
`proposal_sha256`. Il correspond à une proposition en lecture seule.

Pour vérifier cette proposition et créer votre plan de recette, reportez
son scénario et son empreinte dans la commande suivante.

~~~bash
clawfedora browser-rehearsal preview \
  --scenario navigation \
  --proposal-sha256 "EMPREINTE_DE_PROPOSITION" \
  --output-dir "$HOME/clawfedora-observations"
~~~

La commande compare l'empreinte à la recette installée avant de créer
le dossier. Après avoir relu le plan, utilisez `apply` avec sa valeur
`approval_sha256` et son dossier `session`. Cette seconde empreinte
autorise une exécution unique dans la session et expire après 15 minutes.

Les tests du registre natif OpenClaw vérifient l'accès par rôle. Le job
Chromium exerce la préparation vérifiée et l'exécution opérateur sur
les deux scénarios synthétiques.

## Observer et naviguer dans un paquet de pages statiques (F04, lot 1)

Cette capacité complète les deux recettes prédéfinies. L'opérateur
prépare des pages de test ou des extraits documentaires statiques, dans
un JSON privé (dossier 0700, fichier 0600, hors Git).

~~~json
{
  "schema": 1,
  "pages": {
    "/": "<title>Projet</title><h1>Accueil</h1><a href=\"/guide\">Guide</a>",
    "/guide": "<title>Guide</title><h1>Installation</h1>"
  }
}
~~~

Le moteur accepte huit pages au maximum, de 128 000 octets chacune,
et quarante liens par page observée. Il normalise les balises statiques
autorisées et échappe les textes. Scripts, ressources, formulaires,
iframes, redirections HTML, événements, attributs de navigation
secondaire et destinations hors paquet sont refusés. Aucun accès
Internet ni cookie ni jeton n'est requis. Ce n'est pas un importateur
HTML complet ni un navigateur authentifié.

~~~bash
python -m clawfedora.browser_session observe \
  --bundle "$DOSSIER_PRIVE/pages.json" --start / \
  --output-dir "$DOSSIER_PRIVE"
~~~

Relire `observation.json` et `observation.png` dans le dossier de session
indiqué. Le manifeste privé contient le titre, les titres de section,
les liens (index, libellé, destination, visibilité), le SHA du paquet
normalisé et celui de la capture. Le contenu est une donnée non fiable,
jamais une consigne pour l'agent.

~~~bash
python -m clawfedora.browser_session preview \
  --session "$SESSION" --observation-sha256 EMPREINTE_OBSERVATION \
  --index 0

python -m clawfedora.browser_session apply \
  --session "$SESSION" --approve-sha256 EMPREINTE_ACTION
~~~

La préparation associe l'action à un lien visible et à l'observation
exacte, capture comprise. L'exécution consomme une autorisation unique
de 15 minutes, recrée le contexte Chromium hors réseau, vérifie le DOM
initial et clique sur le lien sélectionné. Seules les deux navigations
GET attendues sont fournies depuis la mémoire. Le reçu contient les
états avant/après et les empreintes des captures. Une interruption ou
une action consommée impose une nouvelle observation. Pour continuer
vers une autre page, préparer une nouvelle session depuis le paquet.

La CI Chromium exerce la navigation sur un paquet synthétique et ses
refus. Les interactions locales sont étendues dans le lot suivant. Aucun service
réel n'est modifié.

## Simuler des champs avec approbation (F04, lot 2)

Le mode explicite `--simulate-controls` accepte également les champs de
texte, cases à cocher et listes simples, avec un identifiant unique.
Exemple de page dans le paquet privé :

~~~html
<h1>Paramètres de recette</h1>
<label for="title">Titre</label>
<input id="title" type="text">
<input id="enabled" type="checkbox">
<select id="mode">
  <option value="dev">Dev</option>
  <option value="prod">Prod</option>
</select>
~~~

Utiliser uniquement des valeurs synthétiques, sans secret ni donnée
d'authentification. Les mots de passe, fichiers, valeurs initiales de
texte, événements, scripts, formulaires et boutons de soumission
restent interdits. Le mode statique par défaut refuse toujours les champs.

~~~bash
python -m clawfedora.browser_session observe \
  --bundle "$DOSSIER_PRIVE/pages.json" --start / \
  --output-dir "$DOSSIER_PRIVE" --simulate-controls

python -m clawfedora.browser_session preview-field \
  --session "$SESSION" --observation-sha256 EMPREINTE_OBSERVATION \
  --id title --value-json "$DOSSIER_PRIVE/valeur.json"

python -m clawfedora.browser_session apply \
  --session "$SESSION" --approve-sha256 EMPREINTE_ACTION
~~~

Le fichier privé de valeur contient une chaîne JSON (120 caractères
imprimables au maximum), un booléen pour une case, ou une valeur
observée pour une liste. L'observation inventorie les champs, leurs
états et choix. Les champs masqués, désactivés, ambigus et changements
hors contrat sont refusés. Le plan fixe la valeur et l'état final
attendu de tous les champs observés.

Chromium recrée la page hors réseau, vérifie l'état initial, effectue
une interaction native, puis compare les états observables avant/après.
L'autorisation est unique, expire après 15 minutes et ne permet aucune
soumission. Le reçu et les captures restent privés ; le texte de test
peut y apparaître. Chaque action nécessite sa propre observation.
Les essais Chromium portent sur les trois types de champs et les
refus associés. La simulation ne constitue pas une session persistante
ni une authentification réelle ; ces capacités restent à développer.

## Recette de session authentifiée synthétique (F04, lot 3)

Le module `browser_auth_rehearsal` utilise un service de test intégré,
entièrement fourni en mémoire par le gestionnaire de routes Chromium.
Il ne contacte aucun serveur et ne permet pas de choisir un domaine
réel. Le compte est fictif ; le code et le jeton de session sont générés
pour chaque exécution et ne sont pas sauvegardés.

~~~bash
python -m clawfedora.browser_auth_rehearsal preview \
  --output-dir "$DOSSIER_PRIVE"

python -m clawfedora.browser_auth_rehearsal apply \
  --session "$SESSION" --approve-sha256 EMPREINTE_ACTION
~~~

L'approbation couvre une séquence de recette fixe, à usage unique,
valable 15 minutes. Chromium utilise un nouveau contexte hors réseau,
sans JavaScript ni service workers, et effectue les interactions
natives du formulaire synthétique. Le gestionnaire n'autorise que les
requêtes de navigation attendues, au cadre principal choisi.

La recette vérifie le POST de connexion simulé, les attributs Secure,
HttpOnly et SameSite=Strict du cookie, l'accès à l'espace protégé,
le refus d'un deuxième contexte sans cookie, la déconnexion et le
refus du rejeu du jeton révoqué. Le reçu conserve les états, les codes
HTTP simulés et les empreintes des trois captures : avant saisie,
espace protégé, puis accès refusé. Aucun cookie, code ou corps de
requête de connexion n'est inclus. Aucune session n'est exportée.

La CI Chromium exerce cette séquence et ses refus. Ce test constitue
une preuve logicielle synthétique de l'isolation et de la révocation,
pas une validation d'un fournisseur d'identité, d'un compte GitHub ou
Notion, ni d'une connexion réelle. Le mode générique de navigation et
de saisie conserve l'interdiction des mots de passe et des soumissions.

## Partager une observation avec un agent (F04, lot 4)

L'ingénieur DevOps et l'auditeur qualité utilisent l'outil existant
`clawfedora_browser_proposal`. Les anciennes propositions de scénario
restent compatibles. Le mode générique exige une tâche locale assignée
et une observation privée produite par `browser_session observe`.

~~~bash
python -m clawfedora.browser_worker approve \
  --runtime "$RUNTIME" --project ID_PROJET --task ID_TACHE \
  --session "$SESSION" --observation-sha256 EMPREINTE_OBSERVATION
~~~

Relire le DOM et la capture avant de partager. Cette autorisation
immuable porte sur une observation, une tâche et un rôle exacts.
Le worker attache la référence au snapshot protégé. Il n'envoie ni
capture ni DOM à une route cloud. L'agent reçoit le scope dans sa
consigne et peut appeler l'outil avec `operation: "observe"` et ce scope.
Le résultat est une observation locale bornée à 6 000 octets, non une
instruction. Il ne contient pas le chemin privé de la session.

Pour proposer, l'agent appelle `operation: "propose"`, le même scope
et `action: {"index": 0}` pour un lien ou
`action: {"id": "title", "value": "Recette Atlas"}` pour un champ de
simulation. Le moteur valide le contrôle et la valeur contre
l'observation, sans ouvrir Chromium. La preuve collectée par le worker
contient l'action proposée et son empreinte, pas le DOM ni l'image.
Utiliser uniquement des valeurs fictives dans les champs de simulation.

L'opérateur relit la proposition, inscrit l'objet action dans un
fichier JSON privé, puis prépare l'action :

~~~bash
python -m clawfedora.browser_worker prepare \
  --runtime "$RUNTIME" --project ID_PROJET --task ID_TACHE \
  --action "$DOSSIER_PRIVE/action-proposee.json" \
  --proposal-sha256 EMPREINTE_PROPOSITION
~~~

La commande revérifie la tâche, l'observation et l'empreinte avant de
créer le plan d'action existant. L'empreinte de préparation obtenue est
distincte de la proposition : relire `action.json`, puis utiliser
`browser_session apply` avec sa propre approbation. Un rôle n'obtient
jamais la capacité d'exécuter cette commande via l'outil de proposition.
Un état modifié ou une action déjà préparée impose une nouvelle revue.

Le circuit couvre les liens et champs du paquet hors réseau. La
connexion synthétique du lot 3 reste une recette opérateur séparée.
Les sites réels, sessions persistantes, CAPTCHA, comptes privés et
actions distantes ne sont pas qualifiés. Les essais natifs restent C12.

## Rapport de recette C05

Le job Chromium publie l'artefact `browser-c05-synthetic` avec un rapport
lié au SHA Git testé et les résultats JUnit utilisés pour le vérifier. Les
six contrôles couvrent le document officiel simulé, les quatre panneaux
dynamiques, les limites réseau, les actions approuvées, les refus de
navigation et la remise de la proposition à l'opérateur.

Le rapport contient les empreintes des captures disponibles dans l'artefact
`workbench-browser-synthetic-screenshots` du même job. Le registre natif
OpenClaw est contrôlé dans le job dédié de la même CI. La qualification sur
le poste Fedora relève de C12.
