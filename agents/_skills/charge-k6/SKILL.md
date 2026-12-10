---
name: charge-k6
description: "Tester la tenue d'un service sous charge avec k6 : paliers bornés, seuil p95 écrit d'avance, arrêt automatique si le service se dégrade, et preuves."
---
# Tests de charge avec k6

## Avant d'écrire le script

- Une question précise : « le service tient-il 20 utilisateurs simultanés avec un p95 sous 500 ms ? ». Pas de test « pour voir ».
- Cible d'essai uniquement : la VM ou le namespace de test, jamais un service partagé, un site tiers ou une production sans accord écrit.
- Limites écrites avant le premier lancement : nombre maximal d'utilisateurs virtuels, durée totale, débit plafond. Le script ne les dépasse pas.
- Pas de test pendant une longue génération du modèle local ou une autre mesure : les deux se faussent mutuellement.

## Le script

- Rangé sous `k6/` (ou `load/`, `charge/`), versionné avec le projet.
- `options.stages` en paliers : montée progressive, plateau, descente. Jamais un pic immédiat au maximum.
- `options.thresholds` écrits d'avance, par exemple `http_req_duration: ['p(95)<500']` et `http_req_failed: ['rate<0.01']`.
- `abortOnFail: true` sur les seuils qui signalent une dégradation (erreurs, latence), avec `delayAbortEval` court : le test s'arrête de lui-même au lieu d'aggraver la panne.
- `check()` sur chaque réponse (statut, contenu attendu) ; un `200` vide n'est pas un succès.
- Aucun jeton ni mot de passe dans le script : variables d'environnement (`__ENV.API_TOKEN`), compte d'essai dédié.

## Vérifier sans envoyer de charge

- Le validateur `k6-inspect` du bac à sable lit le script, ses options, ses seuils et ses scénarios, hors réseau ; il n'envoie aucune requête.
- Relire les paliers : la somme des durées et le plafond d'utilisateurs correspondent aux limites écrites.

## Pendant le test

- Lancement par l'opérateur, jamais par l'agent : `k6 run k6/<script>.js --summary-export resultats.json`.
- Surveiller le service principal en parallèle (tableau de bord, `up`, erreurs). S'il se dégrade, arrêter (Ctrl+C) même si k6 n'a pas encore coupé.
- Un seul test à la fois sur la même cible.

## Lire le résultat

- Seuils verts : le service a tenu cette charge, sur cette cible, à cette date, avec cette version.
- Seuil rouge ou arrêt automatique : noter le palier atteint et la première métrique qui a cédé ; c'est le résultat utile, pas un échec du test.
- Le p95 mesuré depuis le poste de test inclut le réseau entre les deux ; le préciser.
- Joindre le résumé exporté, la version du service et la configuration de la cible. Dans un document public, hôtes et adresses internes sont remplacés par des exemples.
