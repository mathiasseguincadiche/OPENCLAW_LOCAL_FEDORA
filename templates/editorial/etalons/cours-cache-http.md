# Cache HTTP — pourquoi une réponse peut être réutilisée

Étalon fictif de cours, sans exécution ni exercice personnel imposé.

## En bref

Un cache HTTP peut réutiliser une réponse stockée si les règles de cache et la requête le permettent. L'objectif est de réduire certains échanges avec le serveur d'origine. Une réponse stockée n'est pas nécessairement fraîche ni réutilisable pour toutes les requêtes.

## Le problème

Un client consulte plusieurs fois une ressource qui change rarement. Si chaque consultation exige un transfert complet, le serveur et le réseau travaillent davantage. Le cache introduit une décision : réutiliser la réponse, la revalider ou demander une nouvelle réponse.

## Comment ça marche

Le client ou un intermédiaire peut stocker une réponse admissible. Les directives de cache déterminent notamment si elle peut être stockée et combien de temps elle reste fraîche. Lors d'une nouvelle requête compatible, une réponse fraîche peut être servie sans contacter l'origine. Une réponse périmée peut nécessiter une validation ; un validateur comme un ETag permet de demander si la représentation a changé.

## Exemple commenté

Supposons une ressource publique avec une directive max-age de 60 secondes. Dans un scénario simple, une consultation compatible après dix secondes peut réutiliser la réponse fraîche. À l'expiration, le cache doit appliquer les règles pertinentes ; une requête conditionnelle peut permettre au serveur de répondre 304 sans renvoyer le corps. Ce sont des résultats attendus fictifs, pas des traces collectées.

## Contre-exemple et approfondissement

Une réponse marquée no-store ne doit pas être stockée par un cache conforme. La directive no-cache n'est pas identique : elle exige une validation avant réutilisation, sous les conditions du protocole. Les réponses privées, Vary et les directives de requête modifient aussi les possibilités de réutilisation. Vérifier la configuration et les règles HTTP applicables à la cible.

## Vérification volontaire

Pourquoi une réponse 304 ne prouve-t-elle pas que le serveur a renvoyé un nouveau corps ? Dans un autre scénario, deux clients demandent une représentation différente selon un en-tête : quelle information permet d'éviter de confondre les variantes ?

## Relecture du modèle

Avant : « Le cache enregistre les pages et les affiche plus vite. »

Après : « Un cache réutilise certaines réponses sous conditions ; la fraîcheur, la validation et la variante déterminent la réponse réutilisable. »

La reformulation introduit le mécanisme et évite de transformer un bénéfice possible en garantie.
