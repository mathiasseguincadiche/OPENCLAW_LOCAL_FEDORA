# Terraform : pourquoi la configuration ne suffit pas

Une équipe veut créer une machine virtuelle, puis modifier sa taille sans recréer toute l'infrastructure. Terraform permet de décrire des ressources et de préparer les changements nécessaires. Comprendre son fonctionnement exige de distinguer trois objets : la configuration, l'état enregistré et les ressources réelles. Cette étude fictive ne provisionne rien et ne demande aucun accès à un fournisseur.

## Trois descriptions d'une même infrastructure

La **configuration** décrit ce que l'équipe souhaite gérer. Une **ressource** représente un objet géré, par exemple une machine virtuelle ou un réseau. Un **provider** est le composant qui dialogue avec le système chargé de ces objets. L'**état** conserve notamment les associations entre les adresses de ressources dans la configuration et les objets gérés, ainsi que des informations sur leurs attributs.

~~~text
Configuration voulue ──┐
État enregistré ───────┼── comparaison et plan ── décision humaine
Ressources observables ┘                         └── application autorisée
~~~

En simplifiant, un plan rapproche ce qui est demandé de ce que Terraform connaît ou peut observer. Cette comparaison dépend notamment du provider, de ses capacités de lecture, de la configuration et des options utilisées. L'état n'est ni une sauvegarde intégrale du serveur, ni un inventaire exhaustif du monde réel.

## Une histoire en trois changements

Imagine une VM de test appelée `atelier-app`. La configuration indique 2 unités de CPU. L'état associe cette ressource à une machine identifiée `vm-17`. Ces valeurs sont fictives, sans syntaxe de provider ni commande à exécuter.

| Situation | Configuration | Réalité supposée | Question à examiner |
| --- | --- | --- | --- |
| Situation initiale | 2 CPU | vm-17 : 2 CPU | L'état décrit-il bien cette ressource ? |
| Changement voulu | 4 CPU | vm-17 : 2 CPU | La modification se fait-elle sur place ou par remplacement ? |
| Changement manuel | 4 CPU | vm-17 : 6 CPU | Le plan révèle-t-il la dérive et comment la traiter ? |

La **dérive** désigne ici un écart entre la configuration et la réalité. Un changement manuel n'est pas forcément une erreur, mais il doit être réconcilié avec la décision de l'équipe. Ne pas conclure automatiquement à un remplacement ou à une mise à jour : cela dépend du provider et de l'attribut.

## Les commandes et ce qu'elles démontrent

Pour ce cours de lecture, aucune installation, aucun compte ni jeton ne sont nécessaires. Pour une future pratique, identifier une version Terraform compatible, un provider vérifié, une cible jetable, les accès autorisés, les coûts éventuels et un emplacement d'état protégé. Consulter la documentation des versions choisies avant toute commande. Les commandes ci-dessous sont expliquées, pas proposées à l'exécution sans ce contexte.

| Commande | Fonction | Limite |
| --- | --- | --- |
| terraform init | Initialise le répertoire et les dépendances nécessaires | Peut accéder au réseau ou au backend |
| terraform validate | Vérifie la cohérence interne de la configuration | Ne prouve ni l'accès ni le résultat d'un plan |
| terraform plan | Prépare les changements envisagés et peut consulter la cible | N'applique pas les changements proposés ; ne garantit pas le futur |
| terraform apply | Exécute les changements autorisés | Peut créer, modifier ou supprimer des ressources |

Un plan doit être lu avant application. Le signe d'un remplacement ou d'une destruction mérite une décision explicite : quel objet, quel impact sur les données, quelle dépendance, quel retour arrière ? Il ne faut pas apprendre à accepter automatiquement un plan.

### Pourquoi protéger l'état ?

L'état peut contenir des valeurs sensibles et des identifiants. Le partager sans contrôle expose ces informations ; le perdre peut compliquer l'association aux ressources. Un backend adapté, des droits restreints, un verrouillage lorsque disponible et des sauvegardes testées répondent à des besoins différents. Aucun de ces mécanismes ne remplace la sauvegarde des données de l'application. Modifier l'état à la main sans procédure maîtrisée est dangereux.

## Une transposition sur papier

Si tu souhaites approfondir, imagine un disque de données attaché à `atelier-app`. Le plan envisage le remplacement de la VM. Que voudrais-tu savoir avant de donner ton accord ? Propose une liste d'observations et une condition d'arrêt, sans écrire ni appliquer de plan réel.

**Indice 1 —** distingue l'objet calcul, le disque et les données qu'il contient.

**Indice 2 —** cherche si le disque a un cycle de vie indépendant et comment il est rattaché.

**Indice 3 —** une sauvegarde présente ne prouve pas une restauration réussie.

## Relier provisionnement et exploitation

Terraform peut préparer les ressources ; Ansible peut ensuite configurer le système, selon l'architecture retenue. La [fiche Ansible](ansible-idempotence.md) explique une autre forme d'état souhaité. Un plan réussi ne démontre ni l'idempotence de la configuration ni la disponibilité de l'application. Les vérifications de service et de données restent distinctes.

Si une pratique réelle est décidée, conserver la version, le plan autorisé et les observations, sans publier l'état ni les secrets. Aucun résultat de déploiement, aucune compétence et aucune garantie de restauration ne découlent de cette étude.
