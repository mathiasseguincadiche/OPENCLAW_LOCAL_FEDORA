# Dossier technique — suivre un événement de l'entrée à la consultation

Étalon fictif de document assemblé. Aucun essai ni résultat réel ; les décisions sont proposées, non validées.

## Objet et fil directeur

Le dossier explique comment un événement est reçu, traité puis consulté, et comment distinguer les points de défaillance. Le vocabulaire stable est collecteur, file et consommateur. L'objectif est une trace consultable, pas une promesse de livraison.

## Réception

Le collecteur reçoit l'événement et le transmet à la file. Un acquittement de soumission dépend du contrat du système choisi ; il ne signifie pas que le consommateur a traité l'événement. Cette distinction prépare le chapitre suivant.

## Traitement

Le consommateur récupère un événement de la file et le traite. Une interruption après traitement mais avant acquittement peut entraîner une livraison répétée selon le protocole. Une opération idempotente est conçue pour que la répétition ne produise pas un effet supplémentaire indésirable. Le dossier ne suppose pas cette propriété acquise.

## Consultation et diagnostic

La consultation permet de vérifier qu'une représentation de l'événement est disponible. Si elle manque, examiner successivement la réception, l'état de la file puis le traitement ; ne pas conclure automatiquement à une panne de stockage. Le trajet décrit dans les deux sections précédentes guide le diagnostic.

## Vérification transversale

| Fait ou terme stable | Où le vérifier | Limite |
| --- | --- | --- |
| Acquittement de soumission | Réception, diagnostic | Ne prouve pas le traitement |
| Consommateur | Traitement, diagnostic | Reprise dépend du contrat |
| Trace consultable | Consultation | Ne prouve pas l'absence de doublons |

## Révision du dossier

Si le contrat d'acquittement change, relire la réception, le traitement, le diagnostic et la preuve attendue. Garder les formulations conditionnelles et mettre à jour les références à la source. Une fois les chapitres assemblés, lire dans l'ordre et vérifier que les renvois servent la progression. Ce dossier ne contient pas les preuves nécessaires à une qualification réelle.

## Relecture du modèle

Avant : « Le message est envoyé, donc traité. »

Après : « L'acquittement de soumission décrit la réception selon le contrat ; le traitement et la consultation demandent des observations distinctes. »

La correction doit apparaître dans tous les chapitres concernés, pas uniquement dans la conclusion.
