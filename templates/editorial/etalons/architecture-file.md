# Architecture — séparer réception et traitement d'événements

Étalon fictif de dossier d'architecture. Les choix sont illustratifs et ne décrivent aucune infrastructure déployée.

## Question et contexte

Le producteur doit pouvoir transmettre des événements même lorsque le traitement prend du retard. Il faut distinguer le succès de réception et le succès de traitement, sans promettre de livraison absolue.

## Choix proposé

Intercaler une file entre le point d'entrée et les consommateurs. L'entrée accepte un événement selon les conditions de persistance et d'acquittement configurées. Un consommateur récupère ensuite le message, traite l'événement et confirme son traitement selon le protocole retenu.

## Responsabilités et frontières

| Élément | Responsabilité | Point à vérifier |
| --- | --- | --- |
| Point d'entrée | Authentifier et soumettre | Contrat d'acquittement |
| File | Conserver temporairement | Persistance, rétention, capacité |
| Consommateur | Traiter et confirmer | Idempotence, reprises |

Un diagramme de flux serait utile pour montrer les acquittements et les reprises. Il devrait séparer les frontières réellement retenues, les échanges et leurs sens. Aucune adresse, aucun port et aucun fournisseur ne sont déduits de ce tableau.

## Alternatives et compromis

Un traitement synchrone est plus simple à suivre lorsque le volume et les délais sont faibles. Une file découple les rythmes mais introduit du stockage, des délais et des cas de livraison répétée. Le choix dépend du contrat métier et des mesures réelles.

## Recette et risques

Tester une interruption du consommateur dans une cible autorisée, la reprise, les doublons et la saturation. Distinguer une soumission acceptée d'un traitement terminé. Fixer la stratégie de retour arrière et les critères avant l'essai. Aucun test n'a été exécuté.

## Relecture du modèle

Avant : « La file garantit qu'aucun message n'est perdu. »

Après : « La file peut conserver un événement selon sa configuration ; la persistance, les acquittements et la reprise doivent être vérifiés. »

Le second énoncé conserve le bénéfice sans garantir une propriété non démontrée.
