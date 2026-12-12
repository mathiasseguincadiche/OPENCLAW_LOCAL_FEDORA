# Ansible : décrire un état que l'on peut retrouver

Deux administrateurs doivent obtenir la même configuration sur plusieurs machines. Le premier installe un fichier en suivant une suite de commandes ; le second décrit le fichier que la machine doit posséder. Ansible automatise notamment cette deuxième démarche. Cette fiche explique l'idempotence sans présumer de connaissances préalables en Ansible. Les résultats sont des sorties types fictives, non exécutées.

## L'état plutôt que la répétition du geste

Une tâche **idempotente** peut être rejouée sans provoquer de changement supplémentaire lorsque son état souhaité est déjà satisfait. Fermer une porte déjà fermée donne une image simple de ce principe, mais un module informatique doit savoir observer la situation et comparer les propriétés qu'il gère.

Ansible organise les tâches dans un **playbook**, un fichier de description. Un **module** est le composant qui réalise une tâche précise. L'**inventaire** indique les cibles. Le module de copie, par exemple, peut comparer le contenu et certaines propriétés d'un fichier avec ce qui est demandé.

## Exemple complet : un fichier local de démonstration

Cet essai facultatif ne touche aucun serveur distant. Il suppose ansible-playbook installé sur Linux, un environnement de test, Python compatible et un compte non privilégié. Vérifier la présence de l'outil :

~~~bash
ansible-playbook --version
~~~

S'il est absent, consulter la procédure d'installation correspondant à la distribution et à la version retenue ; ne pas poursuivre l'essai avant d'avoir vérifié les prérequis. Créer un dossier temporaire dédié :

~~~bash
DEMO_DIR=$(mktemp -d) || exit 1
cd "$DEMO_DIR" || exit 1
~~~

Enregistrer dans ce répertoire un fichier nommé `exemple.yml` :

~~~yaml
- name: Décrire un fichier de démonstration
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Conserver le contenu attendu
      ansible.builtin.copy:
        content: "environnement=essai\n"
        dest: "{{ playbook_dir }}/etat.txt"
        mode: "0600"
~~~

`hosts` et `connection` limitent cette démonstration à la machine locale. `playbook_dir` désigne le répertoire du playbook. Le mode 0600 autorise la lecture et l'écriture au propriétaire ; aucun privilège administrateur n'est requis. Lancer les deux commandes séparément et examiner le premier résultat avant le second :

~~~bash
ansible-playbook -i localhost, exemple.yml
~~~

~~~bash
ansible-playbook -i localhost, exemple.yml
~~~

| Passage | Sortie type du récapitulatif | Explication |
| --- | --- | --- |
| Premier, fichier absent | changed=1, failed=0 | Le fichier est créé |
| Second, état identique | changed=0, failed=0 | La tâche ne nécessite plus de changement |

Ces nombres supposent le répertoire neuf et la tâche réussie ; ce ne sont pas des mesures. Vérifier indépendamment le contenu avec `cat etat.txt` dans le dossier dédié. Il devrait contenir `environnement=essai`. Examiner aussi les permissions si elles font partie du résultat attendu.

## Un contre-exemple qui éclaire le mécanisme

Une commande qui ajoute une ligne à un fichier à chaque exécution peut dupliquer cette ligne. Même si la commande réussit les deux fois, l'état final n'est pas identique. Un module qui décrit le contenu voulu est plus approprié pour notre exemple. À l'inverse, certaines opérations doivent volontairement produire un résultat nouveau, par exemple générer un rapport daté : l'idempotence n'est pas un objectif universel.

### Sous le capot

Un module compare les attributs qu'il sait gérer ; il ne valide pas toute l'infrastructure. Le compte rendu `changed` dépend du module et de la configuration de la tâche. Déclarer artificiellement qu'une commande n'a rien modifié ne rend pas ses effets idempotents. Un second passage ne démontre que le comportement observé dans les conditions testées. Un contrôle de syntaxe ne démontre pas ce comportement.

## À toi de jouer, si tu le souhaites

Dans un autre répertoire temporaire, décris un fichier de démonstration portant un autre nom et une autre valeur. Observe deux passages, puis modifie manuellement le contenu de ce seul fichier d'essai et prédis ce que fera le prochain passage.

**Indice 1 —** distingue la valeur déclarée et la valeur réellement présente.

**Indice 2 —** utilise une cible et un répertoire réservés à l'exercice.

**Indice 3 —** compare le résultat du module et le contenu du fichier ; ils répondent à deux questions différentes.

## Vérifier, diagnostiquer, transposer

Si Ansible ne trouve pas le module, vérifier la version et l'installation ; si l'accès au fichier échoue, vérifier le propriétaire et le répertoire plutôt que d'ajouter sudo. Si le second passage annonce un changement, comparer les propriétés effectives avant et après. Arrêter en cas de cible inattendue. Le répertoire de démonstration peut être conservé puis nettoyé manuellement après identification ; aucune configuration système n'a à être restaurée.

Dans un projet réel, un playbook qui configure un serveur HTTP peut être idempotent sans que la page réponde. La vérification métier reste nécessaire : voir le [trajet HTTP](http-trajet-requete.md). Pour une future séance, noter la cible, la version, les deux résultats réellement obtenus, le contrôle du fichier et l'aide reçue. Le texte ne valide aucun niveau personnel.
