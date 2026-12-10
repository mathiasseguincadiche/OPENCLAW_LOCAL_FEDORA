---
name: supervision-alertes
description: "Superviser un service avec Prometheus, Grafana et Alertmanager : cibles, règles d'alerte testées, envoi de courriel, accès par port-forward et preuves."
---
# Supervision et alertes

## Mettre en place

- Prometheus, Alertmanager et Grafana dans un namespace dédié (`supervision`), par un chart Helm à version épinglée (kube-prometheus-stack ou équivalent) et un `values.yaml` relu.
- Rétention et volume de Prometheus dimensionnés et écrits ; sans volume persistant, l'historique disparaît au redémarrage du pod.
- Cibles déclarées par `ServiceMonitor` ou `PodMonitor` ; l'application expose `/metrics`.
- Mot de passe administrateur Grafana dans un `Secret`, changé dès le premier accès ; jamais dans un `values.yaml` versionné.

## Accès

- Pas d'exposition publique par défaut : `kubectl port-forward -n supervision svc/<grafana> 3000:80`, puis `http://127.0.0.1:3000`. Le tunnel s'arrête avec la commande.
- Une exposition durable passe par un ingress HTTPS avec authentification, sur décision écrite.

## Vérifier la collecte

- Page Status → Targets : chaque cible `UP`. Une cible absente ne déclenche aucune alerte : c'est un angle mort, pas un service sain.
- Une requête PromQL simple (`up{namespace="<namespace>"}`) rend une valeur par cible.

## Règles d'alerte

- `PrometheusRule` versionnée : expression, `for:` (durée avant déclenchement), étiquette `severity`, annotations `summary` et `description` qui disent quoi vérifier.
- Commencer par peu d'alertes utiles : service injoignable (`up == 0`), taux d'erreurs HTTP, latence, disque bientôt plein, redémarrages répétés.
- `promtool check rules` valide la syntaxe ; `promtool test rules` rejoue des séries fictives et prouve qu'une règle se déclenche, ce que la syntaxe seule ne montre pas.

## Envoi de courriel

- Alertmanager : récepteur `email_configs` (`to`, `from`, `smarthost`, `auth_username`) ; le mot de passe SMTP vient d'un fichier monté depuis un `Secret` (`auth_password_file`), jamais en clair dans la configuration.
- `route` : regroupement (`group_by`), délais (`group_wait`, `repeat_interval`) ; une règle d'inhibition évite dix courriels pour une seule panne.
- `amtool check-config` valide le fichier ; il ne prouve pas la remise du courriel.
- Essai de bout en bout : provoquer une alerte sur la cible d'essai (arrêt d'un pod, seuil abaissé), constater l'état `firing`, la réception du courriel, puis la résolution. Noter date, alerte, heure de réception.

## Ce que chaque résultat prouve

- Tableau de bord affiché : la collecte marche, pas l'alerte.
- Alerte `firing` dans Alertmanager : la règle marche, pas l'envoi.
- Courriel reçu : la chaîne complète marche, sur cette cible et à cette date.
- Dans un document public, adresses de courriel, hôtes et réseaux internes sont remplacés par des exemples.
