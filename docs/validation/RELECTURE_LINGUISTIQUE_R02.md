# R02 — Étude d'un correcteur linguistique hors ligne

## Choix proposé

Le correcteur LanguageTool offre un mode autonome en ligne de commande et un serveur local. La version locale ne bénéficie pas des règles IA réservées au service cloud. Les versions depuis 6.6 exigent Java 17 au minimum selon la documentation d'intégration. Préférer à ce stade une invocation locale ponctuelle sur du texte préparé, sans service résident, sans URL distante et sans nouvelle permission d'agent. Le correcteur n'est pas un modèle de rédaction supplémentaire.

Références consultées le 12 décembre 2026 :

- [Mode en ligne de commande](https://wiki.languagetool.org/command-line-options)
- [Mode serveur local et limites](https://dev.languagetool.org/http-server.html)
- [API Java et prérequis](https://dev.languagetool.org/java-api.html)

Aucun binaire n'est installé ou exécuté par ce lot. Avant intégration, épingler une distribution, vérifier provenance, empreinte et licences, mesurer mémoire et temps sur le poste, et vérifier l'absence de trafic sortant. Ne pas utiliser de snapshot flottant ni télécharger automatiquement Java ou un correcteur au moment d'une tâche. L'atelier conserve ses dépendances et ses gates.

## Corpus de comparaison fictif

Tester séparément les passages de prose ci-dessous, sans fournir de texte privé au correcteur. Relever les suggestions, les corrections pertinentes, les omissions et les faux positifs. Les attentes ne préjugent pas de la sortie réelle.

| ID | Texte | Attente de revue |
| --- | --- | --- |
| R02-01 | Les deux services répond correctement. | Accord : répondent |
| R02-02 | Les requêtes reçues sont traité. | Accord : traitées |
| R02-03 | Le fichier que nous avons modifier est absent. | Forme : modifié |
| R02-04 | Le serveur ne répond pas, car il attend une connexion. | Pas de correction nécessaire |
| R02-05 | Le service est actif, mais la requête échoue. | Pas de correction nécessaire |
| R02-06 | La configuration est prête : il reste à vérifier le résultat. | Examiner la typographie selon le support |
| R02-07 | PostgreSQL, OpenTofu et systemd sont utilisés dans ce scénario. | Préserver les noms techniques |
| R02-08 | La durée observée est de 2,5 secondes. | Préserver le nombre et l'unité |

Ajouter un document inédit contenant prose, blocs de code, code en ligne, liens, tableaux, citations et résultats attendus. Pour une intégration future, extraire uniquement les segments de prose avec leurs positions d'origine, en excluant les zones protégées et les cas ambigus. Vérifier que le correcteur ne reçoit aucune commande, citation ni donnée privée non autorisée. Toute correction reste une proposition associée à un passage localisé ; aucun remplacement automatique, aucun score de qualité. Un signal erroné peut être ignoré en motivant le choix. Rejouer la comparaison après changement de version.

Statut : étude documentée, corpus non exécuté, performances et qualification Fedora non évaluées.
