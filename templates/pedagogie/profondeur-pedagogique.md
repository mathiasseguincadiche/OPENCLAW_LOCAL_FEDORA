# Profondeur pédagogique — un parcours, plusieurs profondeurs

Ressource à consulter à la demande. Les situations ci-dessous sont fictives ; aucune pratique, mesure ou qualification n'est revendiquée.

## Construire un parcours continu

Commencer par l'essentiel exact : besoin, résultat, idée centrale. Développer ensuite le mécanisme causal et un exemple commenté. Placer l'approfondissement là où une question naît naturellement : détail interne, variante, exception ou compromis. Le lecteur peut s'arrêter après l'essentiel sans emporter une idée fausse. Ne pas assigner de niveau global à une personne.

Un second exemple doit changer un aspect utile du problème, pas seulement les noms. Un contre-exemple révèle une limite ou réfute une généralisation, avec la raison de l'écart. Une vérification aide à distinguer reconnaissance, explication et transfert ; elle n'est pas une note et reste facultative hors exercice consenti.

## Exemple fictif : disponibilité et état d'un service

**Essentiel.** Un service déclaré actif par le gestionnaire de services n'est pas nécessairement disponible pour son utilisateur. Il faut distinguer l'état de l'unité et le résultat d'une requête.

**Mécanisme.** Dans un scénario Linux avec systemd, le gestionnaire suit l'état de l'unité d'un service selon son type et sa configuration. Une application peut être en cours d'exécution mais échouer à ouvrir une connexion à une base de données. Le contrôle métier ajoute une observation distincte, sur la cible autorisée.

**Exemple commenté.** Supposons un service HTTP actif et une requête qui aboutit : les deux observations sont compatibles, mais ne couvrent pas toutes les fonctionnalités. Ne pas les présenter comme des preuves collectées.

**Contre-exemple.** Supposons maintenant l'unité active et une requête renvoyant une erreur serveur. Le contrôle d'état seul ne détecte pas nécessairement l'échec métier. L'erreur HTTP ne prouve pas à elle seule une panne de base de données.

**Sous le capot.** Le type d'unité et les mécanismes de readiness changent ce que signifie l'état actif. Une vérification locale ne prouve pas que le parcours depuis un autre réseau fonctionne. Vérifier la configuration et la version réelles avant de proposer une commande.

**Transfert volontaire.** Une application répond à sa sonde locale mais pas depuis un client autorisé. Quels contrôles permettraient de distinguer disponibilité de l'application et problème de trajet réseau ? Ne pas résoudre l'exercice personnel à la place du lecteur.

## Préparer une relecture utile

Vérifier que l'essentiel, le mécanisme et l'approfondissement utilisent les mêmes faits et termes. Chaque exemple doit éclairer une relation différente ; expliquer pourquoi le contre-exemple contredit une règle trop générale. Prévoir une question de reformulation, de prédiction ou de transfert si la personne souhaite s'entraîner. Pour un exercice consenti, conserver le cas distinct, les indices gradués, les critères attendus et les aides déclarées. Ne pas attribuer une compétence sans preuve personnelle. Les résultats de lecture restent distincts des tests techniques et de la qualité rédactionnelle.
