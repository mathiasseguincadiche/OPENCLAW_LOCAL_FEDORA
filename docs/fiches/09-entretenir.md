# Entretenir

[← Guide](../GUIDE.md) · [Source de vérité et collecte](11-comment-ca-marche.md)

Le projet conserve tes sources et tes décisions : **sauvegarder** ne signifie pas encore **avoir testé une restauration**. Toute preuve de restauration doit venir d'un essai réel.

Avant toute opération de cette fiche, attends la fin effective d'une génération et ferme les interfaces. La pause de projet est coopérative : elle n'interrompt pas immédiatement une génération. Les chemins gérés de sauvegarde et de réparation acquièrent désormais le verrou du worker. Les constats de l'[audit du 27 octobre](../AUDIT_SOURCE_2026_10_27.md) sont historiques ; consulter [STATUS](../../STATUS.md) pour les corrections et les limites encore ouvertes. La réception native reste nécessaire.

## Sauvegarder

```bash
./menu.sh --action backup
```

La sauvegarde est rangée dans `/data/IA/Openclaw/backups`. Elle contient l'état, les projets, les espaces de travail des rôles et tes conversations. Elle ne contient ni les modèles, ni l’environnement Python, ni les sources Git, ni les images Podman : ces composants se réinstallent. Conserve la référence Git utilisée.

Pour éviter les écritures pendant la sauvegarde, arrête d’abord l’**Atelier** (chat et projets). Cela n’arrête pas le Gateway OpenClaw ni Ollama ; la sauvegarde refuse de toute façon de démarrer pendant une génération :

```bash
systemctl --user stop clawfedora-dashboard.service
./menu.sh --action backup
systemctl --user start clawfedora-dashboard.service
```

Vers un autre disque :

```bash
scripts/linux/08_backup_restore.sh backup --output-dir /chemin/vers/le/disque
```

Choisis un dossier de sortie distinct des arbres sauvegardés (état, projets, preuves, espaces de travail et runtime/generated), même sur le disque de données. Le programme refuse une destination qui pourrait inclure l'archive en cours de création dans sa propre sauvegarde. Un fichier spécial non sauvegardable est signalé, pas silencieusement omis.

Les sauvegardes locales habituelles **ne sont pas chiffrées** : elles peuvent contenir tes conversations et les documents du projet. Protège l'archive comme des données confidentielles. Elles excluent les anciens secrets OpenRouter et Open WebUI éventuels ainsi que les codes d'approbation encore en attente. Après une récupération opérateur effectivement autorisée, vérifier la configuration de l'Atelier natif et les trois modèles Ollama Qwen, Ornith et Gemma ; une simple restauration isolée ne demande aucun redéploiement. La route OpenRouter ne doit pas être réactivée ; les anciens journaux de facturation restent des archives.

Pour une copie externe chiffrée, suivre la [procédure age](../ENCRYPTED_BACKUPS.md). Le chiffrement est facultatif et ne remplace pas les sauvegardes locales.

## Restaurer

```bash
scripts/linux/08_backup_restore.sh restore ARCHIVE DESTINATION
```

La destination doit être un dossier vide, privé et distinct du runtime actif, sans lien symbolique dans son chemin. Le manifeste, les empreintes et le périmètre des données autorisées sont vérifiés avant publication. Une archive dont les empreintes sont cohérentes mais qui contient des modèles, le venv ou les anciens secrets et approbations explicitement exclus est refusée ; la restauration ne remplace jamais le runtime actif. Depuis le venv géré, `clawfedora-backup-verify ARCHIVE` teste aussi une extraction temporaire et les bases SQLite. Prévoir assez de place et un emplacement temporaire protégé.

Pour la réception, vérifier séparément un projet, une discussion et un reçu de fichier restaurés, ainsi que les permissions. Ne pas déplacer la copie restaurée à la place de `/data/IA/Openclaw` : les sources, les modèles et le runtime Python n'y figurent pas. Pour repartir après une panne, suivre la procédure ci-dessous. Voir la [recette de restauration](../RECETTE_GLOBALE.md#6-sauvegarde-et-restauration).

## Tout reconstituer après une panne

À utiliser si le disque, Fedora ou l'installation est perdu. Il faut une sauvegarde gardée sur un autre support. Procédure répétée en entier hors du poste, avec des données fictives ; pas encore sur le PC.

1. Réinstalle avec le [guide](../INSTALLATION_SIMPLE_FEDORA45.md), à la même référence Git, jusqu'à `INSTALL_RESULT=PASS`.
2. Arrête les deux services, puis restaure l'archive à part :

```bash
cd /data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA
systemctl --user stop clawfedora-dashboard.service openclaw-gateway.service
scripts/linux/08_backup_restore.sh restore /chemin/vers/l-archive.tar.gz /data/IA/Openclaw/recuperation
```

3. Seulement après `RESTORE_RESULT=PASS`, échange les données. Celles de l'installation neuve sont mises de côté, rien n'est supprimé :

```bash
mkdir -m 0700 /data/IA/Openclaw/avant-recuperation &&
for d in state projects proofs workspaces; do
  if [ -d "/data/IA/Openclaw/recuperation/$d" ]; then
    { [ ! -e "/data/IA/Openclaw/$d" ] || mv -T "/data/IA/Openclaw/$d" "/data/IA/Openclaw/avant-recuperation/$d"; } &&
      mv -T "/data/IA/Openclaw/recuperation/$d" "/data/IA/Openclaw/$d" || break
  fi
done
```

4. Remets le Gateway à son jeton, réapplique la configuration et vérifie. `REPAIR_RESULT=PASS` est attendu :

```bash
./menu.sh --action relay-disable --apply
./menu.sh --action repair --apply
./menu.sh --action quick-check
```

5. Si tu utilisais le relais, réactive-le : il demande de nouveaux mots de passe. Les jetons GitHub et Notion et les codes d'approbation en attente ne sont pas dans la sauvegarde : à refaire. La veille de nuit aussi est à réinstaller.
6. Relis les appareils approuvés avec `./menu.sh --action terminal-devices` : un appareil retiré après la sauvegarde serait de nouveau accepté.
7. Ouvre un projet et une discussion. Quand tout est vérifié, tu peux supprimer `recuperation` et `avant-recuperation`.

Si une étape échoue, arrête-toi : les données neuves sont dans `avant-recuperation` et l'archive n'a pas changé.

## Séparer les droits dans le navigateur

Répété hors du poste, pas encore essayé dessus. Facultatif et désactivé par défaut.

Sur Fedora, un réglage de SELinux doit d'abord permettre à Caddy de joindre OpenClaw. La commande d'activation le vérifie et ne le change pas elle-même :

```bash
sudo setsebool -P httpd_can_network_connect on
```

```bash
./menu.sh --action relay-enable            # plan, sans rien changer
./menu.sh --action relay-enable --apply    # demande deux mots de passe
./menu.sh --action relay-status
./menu.sh --action relay-disable --apply   # retour à l'état précédent
```

| Adresse | Identifiant | Pour |
| --- | --- | --- |
| `http://10.77.0.2:18790` | `quotidien` | Discuter, conduire les projets, approuver |
| `http://10.77.0.3:18791` | `admin` | Régler OpenClaw, seulement au besoin |

Ces adresses n'existent que sur ce poste. Le terminal et le worker gardent les droits d'administration : la séparation concerne le navigateur. Pour changer les mots de passe : `scripts/linux/28_relay.sh passwords --apply`.

Une mise à niveau du dépôt ne remplace pas les fichiers du relais déjà installés. Si `config/relay` a changé, lance `relay-disable --apply`, puis `relay-enable --apply`.

## Utiliser OpenClaw seul, ou revenir à l'Atelier

Le relais doit être actif. L'Atelier reste l'interface par défaut.

```bash
./menu.sh --action bascule-enable            # plan, sans rien changer
./menu.sh --action bascule-enable --apply    # archive les discussions, puis arrête l'Atelier
```

Le navigateur (`http://10.77.0.2:18790`) et `./menu.sh --action terminal` deviennent les seules interfaces. Rien n'est supprimé, et un échec remet l'état précédent. Pour retrouver l'Atelier et ses discussions :

```bash
./menu.sh --action bascule-disable --apply
```

Seul l'Atelier permet encore de modifier ton profil d'accompagnement, de reprendre une revue d'image et de mettre en forme une page Notion : reviens-y au besoin.

## Archiver les discussions de l'Atelier

La bascule ci-dessus le fait elle-même. Pour le faire à part :

```bash
./menu.sh --action atelier-history-export
./menu.sh --action backup
clawfedora-ops atelier-history check --backup /chemin/vers/l-archive.tar.gz   # depuis le venv géré
```

Chaque discussion est copiée à l'identique dans `state/atelier-archive`, avec une version lisible (`.md`). La commande peut être relancée : elle n'ajoute que ce qui manque, et ne remplace jamais une discussion par une version plus courte ou différente. Les originaux ne sont ni modifiés ni supprimés. Pendant l'export ou le contrôle, l'Atelier refuse les nouvelles questions : réessaie ensuite.

`READY` signifie que la sauvegarde a été restaurée à part et contient exactement cette archive, à jour, avec tous les fichiers cités par les discussions. Tout autre résultat interdit de supprimer l'original. Les fichiers produits par une discussion sont nommés avec leur empreinte, pas copiés. Rien n'est importé dans OpenClaw, et aucune approbation n'est transférée.

## Mettre à niveau

Quand une nouvelle référence est approuvée, hors recette en cours, conserver le SHA et les réglages locaux, contrôler la copie externe et sa restauration, puis examiner les changements du dépôt et sélectionner le commit qualifié. Préparer le candidat npm/tar approuvé correspondant, selon le [contrat de livraison](../validation/NPM_TAR8_DELIVERY.md), avant toute mise à niveau.

```bash
./menu.sh --action upgrade            # aperçu
./menu.sh --action upgrade --apply
```

La commande arrête les services, fait une sauvegarde, installe les versions prévues, réapplique la configuration, redémarre et vérifie avec une courte génération.

Si un précontrôle échoue, le script s'arrête avant la phase d'arrêt des services. Après entrée dans la phase de mutation, il tente d'arrêter les services en cas d'échec ; vérifier leur état réel et la présence de l'archive, car la sauvegarde ou l'arrêt peut lui-même échouer. Conserver les journaux, le SHA et les preuves. Le retour arrière n'est pas automatique : ne pas restaurer un ancien arbre npm ni écraser le runtime actif. Une référence antérieure n'est utilisable que si elle satisfait encore la politique de quarantaine et les contrôles d'intégrité. Préparer une restauration isolée et examiner le plan de récupération avant de relancer une installation.

La mise à niveau ne remplace pas les fichiers du relais déjà installés. Si tu utilises le relais et que `config/relay` a changé, renouvelle-le ensuite ; il demande de nouveaux mots de passe :

```bash
./menu.sh --action relay-disable --apply
./menu.sh --action relay-enable --apply
```

Refais ensuite la mesure du [premier essai](02-premier-essai.md) : une nouvelle version peut changer la vitesse.

Les mises à jour de Fedora (noyau, Mesa) passent par `dnf` comme d'habitude. Après une mise à jour de Mesa ou du noyau, lance `./menu.sh --action check-gpu`.

## Réparer

Si quelque chose est incohérent après une manipulation :

```bash
./menu.sh --action repair             # aperçu
./menu.sh --action repair --apply
```

La réparation acquiert le verrou du worker, sauvegarde, réinstalle le candidat OpenClaw approuvé (qui doit être disponible et passer les contrôles d'intégrité et l'audit), valide les contrats, exécute le diagnostic, redépose les consignes, réapplique la configuration, redémarre OpenClaw et vérifie la santé. Elle ne constitue pas une restauration des données ni une réception matérielle. Si le problème persiste, ne la relance pas en boucle : va à [Dépanner](10-depanner.md).

## Surveiller la place

```bash
df -h /data/IA/Openclaw
du -sh /data/IA/Openclaw/* | sort -h
```

Ce qui grossit : `backups/` et `projects/`. Avant toute suppression, vérifier que les copies externes nécessaires sont présentes et restaurables.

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
./menu.sh --action uninstall --apply               # garde projets, modèles et sauvegardes
./menu.sh --action uninstall --apply --purge-data  # supprime aussi les données
```

La commande vérifie d'abord que le service OpenClaw de ton compte est bien celui de ClawFedora. Sinon, elle s'arrête avant de toucher à quoi que ce soit : voir [Un autre service OpenClaw existe déjà](#un-autre-service-openclaw-existe-déjà).

Elle retire ensuite, dans cet ordre : l'Atelier (et d'anciens services Open WebUI s'ils existent encore), le relais, le Gateway, la veille de nuit et la porte d'inférence. Le Gateway est retiré seulement quand son service est inactif et que son port ne répond plus. Si une étape échoue, elle s'interrompt avec `UNINSTALL_RESULT=FAIL` : l'Atelier et le relais sont peut-être déjà retirés, mais tes données sont intactes. Corrige la cause, puis relance la même commande.

La purge cible les données gérées sous `/data/IA/Openclaw` : projets, preuves, état et modèles. Elle se déroule en trois temps :

1. vérification de tous les droits, sans rien supprimer ;
2. arrêt vérifié d'Ollama, puis suppression du seul dossier `models/ollama` avec `sudo`, puisqu'il appartient au compte `ollama` ;
3. suppression du reste.

Si un droit manque, rien n'est effacé. Ce n'est pas une suppression complète du dossier : les sources (dépôt cloné), `backups/`, `runtime/` hors environnement Python, le marqueur du runtime, Ollama (binaire, service, compte `ollama`, complément `openclaw-daily.conf`) et les paquets Fedora restent en place. La commande l'affiche dans `CLEANUP_KEEPS`. Le programme OpenClaw reste aussi dans `~/.openclaw` : une réinstallation le reprend.

## Un autre service OpenClaw existe déjà

Un compte Fedora n'a qu'un seul service `openclaw-gateway`. ClawFedora reconnaît le sien à la première ligne du fichier, `# Géré par ClawFedora (11_daily_profile.sh)`. Si le service vient d'ailleurs, toute commande qui devrait l'arrêter, le démarrer ou le remplacer s'arrête avec « n'a pas été écrit par ClawFedora ». Rien n'est changé : il continue de tourner, reste activé et garde ses fichiers.

Regarde d'abord d'où il vient :

```bash
systemctl --user cat openclaw-gateway.service
```

- **Tu utilises cette autre installation :** ne fais rien. Les deux ne peuvent pas vivre dans le même compte ; installe ClawFedora dans un autre compte Fedora, sans faire tourner les deux en même temps, car le port est le même.
- **Tu n'en veux plus**, ou elle vient d'un essai de ClawFedora antérieur au 26 décembre 2026, quand OpenClaw devait écrire ce fichier lui-même : arrête-la, puis mets ses fichiers de côté.

```bash
systemctl --user disable --now openclaw-gateway.service
```

```bash
mkdir ~/ancien-openclaw
mv ~/.config/systemd/user/openclaw-gateway.service* ~/ancien-openclaw/
systemctl --user daemon-reload
```

Si `systemctl --user cat` montre un fichier hors de `~/.config/systemd/user`, ne le déplace pas : il appartient à un paquet, à retirer avec l'outil qui l'a installé.

Relance ensuite l'installation ou la désinstallation voulue. Si ClawFedora est déjà installé et doit le rester, fais d'abord réécrire son service :

```bash
bash scripts/linux/11_daily_profile.sh configure-gateway --apply
systemctl --user enable --now openclaw-gateway.service
```
