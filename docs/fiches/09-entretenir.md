# Entretenir

[← Guide](../GUIDE.md) · [Source de vérité et collecte](11-comment-ca-marche.md)

Le projet conserve tes sources et tes décisions : **sauvegarder** ne signifie pas encore **avoir testé une restauration**. Toute preuve de restauration doit venir d'un essai réel.

Avant toute opération de cette fiche, attends la fin effective d'une génération et ferme les interfaces. La pause de projet est coopérative : elle n'interrompt pas immédiatement une génération. Les chemins gérés de sauvegarde et de réparation acquièrent désormais le verrou du worker. Les constats de l'[audit du 27 octobre](../AUDIT_SOURCE_2026_10_27.md) sont historiques ; consulter [STATUS](../../STATUS.md) pour les corrections et les limites encore ouvertes. La réception native reste nécessaire.

## Sauvegarder

```bash
./menu.sh --action backup
```

La sauvegarde est rangée dans `/data/IA/Openclaw/backups`. Elle contient l'état, les projets, les espaces de travail des rôles et tes conversations. Elle ne contient ni les modèles, ni l’environnement Python, ni les sources Git, ni les images Podman : ces composants se réinstallent. Conserve la référence Git utilisée.

Pour éviter les écritures pendant la sauvegarde, arrête d’abord les **quatre services de l’interface** : Open WebUI, son pont, la voix et le tableau de projets. Cette commande n’arrête pas à elle seule le Gateway OpenClaw ou Ollama ; vérifie qu’aucune génération n’est en cours :

```bash
./menu.sh --action webui-stop --apply
./menu.sh --action backup
./menu.sh --action webui-start --apply
```

Vers un autre disque :

```bash
scripts/linux/08_backup_restore.sh backup --output-dir /chemin/vers/le/disque
```

Les sauvegardes locales habituelles **ne sont pas chiffrées** : elles peuvent contenir tes conversations et les documents du projet. Protège l'archive comme des données confidentielles. Elles excluent la clé OpenRouter, le jeton de passerelle cloud, les jetons et la clé de session WebUI, le fichier `webui.env` ainsi que les codes d'approbation encore en attente. Après restauration, reconfigure l'Atelier natif et vérifie les trois modèles Ollama Qwen, Ornith et Gemma. La route OpenRouter ne doit pas être réactivée ; les anciens journaux de facturation restent des archives.

Pour une copie externe chiffrée, suivre la [procédure age](../ENCRYPTED_BACKUPS.md). Le chiffrement est facultatif et ne remplace pas les sauvegardes locales.

## Restaurer

```bash
scripts/linux/08_backup_restore.sh restore ARCHIVE DESTINATION
```

La destination doit être un dossier vide : la restauration n'écrase jamais des données existantes. Vérifie le contenu restauré avant de le mettre à la place de `/data/IA/Openclaw`, puis relance `./menu.sh --action install --apply` et `./menu.sh --action health`.

## Vérification isolée facultative d'Open WebUI 0.12.3

Open WebUI 0.12.3 est facultatif pour la reprise des anciens fils. Le
parcours natif n'en dépend pas. Si l'installation optionnelle est choisie,
l'image est épinglée par digest ; aucune migration de 0.11.4 ni canary
n'est nécessaire sur une machine vierge.

Pour examiner la version en conteneur jetable et hors réseau :

```bash
bash scripts/linux/14_webui_canary.sh --apply
```

La commande `--with-db-copy` est réservée à l'étude d'une base SQLite
**déjà existante** et n'a aucun intérêt au premier déploiement. L'essai
automatisé ne remplace pas les tests navigateur, fichiers, fonctions et voix
sur le véritable PC Fedora.

## Mettre à niveau

Quand le dépôt passe à de nouvelles versions d'OpenClaw ou d'Ollama :

```bash
git pull
./menu.sh --action upgrade            # aperçu
./menu.sh --action upgrade --apply
```

La commande arrête les services, fait une sauvegarde, installe les versions prévues, réapplique la configuration, redémarre et vérifie avec une courte génération.

Si elle échoue, les services restent arrêtés et la sauvegarde est intacte. Pour revenir en arrière : reviens au commit précédent du dépôt (`git checkout <commit>`), restaure la sauvegarde dans un dossier vide, puis relance l'installation.

Refais ensuite la mesure du [premier essai](02-premier-essai.md) : une nouvelle version peut changer la vitesse.

Les mises à jour de Fedora (noyau, Mesa) passent par `dnf` comme d'habitude. Après une mise à jour de Mesa ou du noyau, lance `./menu.sh --action check-gpu`.

## Réparer

Si quelque chose est incohérent après une manipulation :

```bash
./menu.sh --action repair             # aperçu
./menu.sh --action repair --apply
```

La réparation sauvegarde, redépose les consignes des rôles, réapplique la configuration, redémarre OpenClaw et vérifie. Si le problème persiste, ne la relance pas en boucle : va à [Dépanner](10-depanner.md).

## Surveiller la place

```bash
df -h /data/IA/Openclaw
du -sh /data/IA/Openclaw/* | sort -h
```

Ce qui grossit : `backups/` (supprime les anciennes sauvegardes dont tu n'as plus besoin) et `projects/`.

## La veille de nuit

Chaque nuit, une veille peut faire trois relevés sans rien modifier : les versions figées d'OpenClaw, de son extension de recherche et d'Ollama comparées aux dernières publiées, la place libre sur le disque des données, et les preuves de jalons de tes projets qui sont à requalifier parce que le dépôt ou le plan a changé depuis.

```bash
./menu.sh --action night-watch                  # relevé immédiat, affiché seulement
./menu.sh --action night-watch-install          # aperçu du minuteur
./menu.sh --action night-watch-install --apply  # chaque nuit à 03:30
./menu.sh --action night-watch-status           # prochaine exécution
./menu.sh --action night-watch-remove --apply   # retirer le minuteur
```

Le rapport du matin est dans `/data/IA/Openclaw/state/night-watch/latest.json` ; les quatorze derniers jours sont gardés. Une ligne `NIGHT_WATCH=ATTENTION` liste ce qui demande ton regard : une mise à jour disponible, une version installée qui ne correspond plus au dépôt, moins de 15 % de disque libre, ou un projet dont des preuves sont à requalifier.

La veille ne met jamais rien à jour et ne lance aucun agent. Le planificateur intégré d'OpenClaw reste désactivé (`cron.enabled: false`) : une tâche de nuit lancée par lui démarrerait un rôle avec ses outils pendant que personne ne regarde. La veille est un simple minuteur de ta session Fedora, qui rattrape la nuit manquée au démarrage suivant si le PC était éteint. Une mise à jour signalée suit ensuite la procédure de la fiche [Réglages](08-reglages.md).

## Désinstaller

```bash
./menu.sh --action uninstall                       # aperçu
./menu.sh --action uninstall --apply               # garde projets, modèle et sauvegardes
./menu.sh --action uninstall --apply --purge-data  # supprime aussi les données
```

Avant toute suppression, la désinstallation arrête les services WebUI, bridge, voix et tableau de bord, puis le Gateway OpenClaw géré (CLI installé et état `/data/IA/Openclaw/state/openclaw`, même depuis un terminal neuf). Elle vérifie que le service est inactif et que son port ne répond plus. Si l'arrêt n'est pas confirmé, elle s'interrompt avec `UNINSTALL_RESULT=FAIL` sans rien effacer.

La purge cible les données gérées sous `/data/IA/Openclaw` : projets, preuves, état et modèles. Elle se déroule en trois temps :

1. vérification de tous les droits, sans rien supprimer ;
2. arrêt vérifié d'Ollama, puis suppression du seul dossier `models/ollama` avec `sudo`, puisqu'il appartient au compte `ollama` ;
3. suppression du reste.

Si un droit manque, rien n'est effacé. Ce n'est pas une suppression complète du dossier : les sources (dépôt cloné), `backups/`, `runtime/` hors environnement Python, le marqueur du runtime, Ollama (binaire, service, compte `ollama`, complément `openclaw-daily.conf`) et les paquets Fedora restent en place. La commande l'affiche dans `CLEANUP_KEEPS`.
