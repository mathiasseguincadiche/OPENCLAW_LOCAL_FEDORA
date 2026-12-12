# Relais — comprendre un service de collecte de journaux

Étalon fictif, non déployé. Ce README illustre une présentation publique ; aucune capture, CI ou preuve réelle n'est revendiquée.

## Le besoin

Quand plusieurs applications écrivent leurs journaux séparément, retrouver une erreur oblige à connaître chaque emplacement. Relais propose de réunir les événements dans un point de consultation commun, sans promettre de résoudre automatiquement les incidents.

## Ce que le service apporte

Le collecteur reçoit les événements, les normalise et les transmet au stockage. Une interface permet ensuite de retrouver les événements par service et période. La conservation et les droits de lecture sont des décisions d'exploitation, pas des propriétés acquises par l'installation.

## Architecture de principe

| Composant | Responsabilité | Limite |
| --- | --- | --- |
| Collecteur | Recevoir et préparer les événements | Ne garantit pas leur livraison |
| Stockage | Conserver les événements | Dépend de la rétention configurée |
| Consultation | Chercher et filtrer | Ne remplace pas l'analyse d'incident |

La frontière entre collecte et stockage mérite une vue détaillée si l'on doit expliquer une panne. Le tableau suffit à présenter les responsabilités ; aucun schéma fictif n'est exigé ici.

## Démarrage et vérification

Le projet est au stade de conception fictive. Avant de fournir une procédure d'installation, il faut fixer la version, les prérequis, la cible et les droits. La recette attendue est l'émission d'un événement de test, son arrivée dans le stockage puis sa consultation ; aucun résultat n'a été observé.

## Limites et suite

La reprise après interruption, les doublons et la suppression à l'expiration de la rétention restent à éprouver. Une version publiée devrait relier la procédure, l'architecture et les preuves publiques expurgées aux révisions exactes.

## Relecture du modèle

Avant : « Solution complète et performante pour tous les logs. »

Après : « Relais réunit les événements dans un point de consultation commun. La livraison et la rétention restent à éprouver. »

Le second passage expose le bénéfice et sa limite sans inventer de performance ni d'état opérationnel. Dans un vrai README, remplacer le scénario par les faits vérifiés, pas par ce texte.
