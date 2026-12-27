# Réception sur le PC : essais N01 à N16 et mesures B580

[Carnet E00](EXCELLENCE_E00_CARNET.md) · [Installation](../INSTALLATION_SIMPLE_FEDORA45.md) · [Entretenir](../fiches/09-entretenir.md) · [Dépanner](../fiches/10-depanner.md)

Ce document dit **quoi faire et quoi regarder**. Les résultats se notent dans la copie privée du carnet. Rien ici n'a été exécuté sur le PC : tout est `NOT_RUN`. Les durées sont indicatives.

> **Quand ?** En dernière phase, une fois le candidat gelé et quand Mathias le décide ([décision D1](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1)). Le développement ne l'attend pas.

## Quand faire quoi

| Moment | Quoi | À faire |
| --- | --- | --- |
| Avant d'installer | Référence et archive | Portes P0 et P1 du carnet ; empreinte du ZIP ; `./menu.sh --action precheck` |
| Après l'installation (C11, puis C12) | Socle, avec l'Atelier | `quick-check`, `acceptance-inspect`, puis les 21 étapes du carnet |
| Ensuite, relais activé, Atelier encore là | N01 à N13, N16 | Dans l'ordre |
| Après la bascule | N14, N15 | Derniers des essais N |
| Pour finir | G11-5B, puis le reste de la campagne B580 | [Partie physique des scénarios G11](G11_MATRICE_QUALIFICATION.md#deux-parties-g11-5a-et-g11-5b) |

**Conditions pour commencer N01 :** `quick-check` donne `READY_FOR_FIRST_PROJECT`, et une sauvegarde sur un autre disque a été restaurée dans un dossier vide.

## Règles pour tous les essais

- Projet, dépôt, page et fichiers **fictifs**. Jamais de document personnel ni de mot de passe.
- Pas de bouton « Connect My GitHub », et pas de mise à jour lancée depuis OpenClaw.
- Un essai raté reste noté `FAIL`, même s'il réussit ensuite. Note le second résultat à part.
- Arrête-toi au premier échec de N01, N02, N03, N05 ou N06 : la suite en dépend.

Au début de chaque séance, dans un terminal :

```bash
cd /data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA
EVIDENCE="$HOME/REMPLACER_PAR_LE_DOSSIER_DU_CARNET"
git rev-parse HEAD
./menu.sh --action health > "$EVIDENCE/sante-$(date +%F-%H%M).txt"; echo "code $?"
```

**En cas de problème, pour tous les essais :** garde le message exact et les journaux ci-dessous, puis va à la fiche [Dépanner](../fiches/10-depanner.md). Relis les journaux avant de les partager : ils peuvent citer tes questions.

```bash
journalctl --user -u openclaw-gateway -u clawfedora-inference-gate --since "-15 min" --no-pager > "$EVIDENCE/journal.txt"
```

## N01 — Services

**Objectif :** tout démarre seul, dans le bon ordre, et rien ne répond sans la porte d'inférence. **Prérequis :** installation reçue. **Durée :** 15 min.

1. Redémarre le PC, ouvre la session, attends deux minutes.

```bash
systemctl --user is-active clawfedora-inference-gate openclaw-gateway
systemctl is-active ollama
systemctl --user --failed; systemctl --failed
```

2. Arrête la porte, regarde le Gateway, puis relance :

```bash
systemctl --user stop clawfedora-inference-gate
systemctl --user is-active openclaw-gateway
systemctl --user start openclaw-gateway
systemctl --user is-active clawfedora-inference-gate openclaw-gateway
```

**Attendu :** `active` partout après le redémarrage, aucune unité en échec. À l'étape 2, le Gateway s'arrête avec la porte (`inactive`), puis les deux repartent ensemble.
**Réussi si** les deux points sont vus. **Échec si** le Gateway reste actif sans la porte.
**Preuve :** sorties des deux blocs. **Nettoyage et retour :** la dernière commande remet tout en marche.

## N02 — Relais du navigateur

**Objectif :** deux adresses, sur ce PC seulement, sans affaiblir Fedora. **Prérequis :** N01, un second appareil sur le même réseau. **Durée :** 30 min.

1. Note l'état d'avant, puis autorise Caddy à joindre OpenClaw. C'est un réglage de SELinux, qui reste actif :

```bash
getenforce; sudo firewall-cmd --list-all > "$EVIDENCE/parefeu-avant.txt"; nmcli -g NAME,DEVICE connection show > "$EVIDENCE/reseau-avant.txt"
sudo setsebool -P httpd_can_network_connect on
```

2. Lis le plan, puis active. Deux mots de passe différents sont demandés :

```bash
./menu.sh --action relay-enable
./menu.sh --action relay-enable --apply
./menu.sh --action relay-status
```

3. Compare après, et cherche des refus de SELinux :

```bash
getenforce; sudo firewall-cmd --list-all | diff "$EVIDENCE/parefeu-avant.txt" - && echo identique
nmcli -g NAME,DEVICE connection show | diff "$EVIDENCE/reseau-avant.txt" -
sudo ausearch -m avc -ts recent | grep -i caddy
```

4. Ouvre `http://10.77.0.2:18790`, identifiant `quotidien`.
5. Depuis le second appareil, essaie `http://10.77.0.2:18790`, puis l'adresse réseau du PC avec les ports 18789, 18790, 18791, 18890 et 11434.
6. Redémarre le PC et refais l'étape 4.

**Attendu :** `RELAY_RESULT=PASS`, `Enforcing`, pare-feu identique, aucun refus pour Caddy, page ouverte après le mot de passe. Rien ne répond depuis le second appareil. Une interface réseau du relais peut apparaître dans `nmcli`, sans connexion enregistrée nouvelle.
**Échec si** une adresse répond depuis l'autre appareil, ou si SELinux doit être coupé : ne le coupe pas.
**Preuve :** les fichiers d'avant, les sorties d'après, une capture. **Retour :** `./menu.sh --action relay-disable --apply`, puis `sudo setsebool -P httpd_can_network_connect off`.

## N03 — Deux identités

**Objectif :** `quotidien` ne règle rien, `admin` peut. **Prérequis :** N02. **Durée :** 20 min.

1. Fenêtre privée, `http://10.77.0.2:18790`, mauvais mot de passe.
2. Avec `quotidien`, ouvre les réglages d'OpenClaw et essaie d'en changer un sans conséquence, comme le niveau de détail des journaux.
3. Avec `admin`, sur `http://10.77.0.3:18791`, fais le même changement, puis **remets la valeur d'origine**.
4. Avec `quotidien`, ouvre une conversation du terminal et essaie d'y écrire.
5. Relance `./menu.sh --action health`.

**Attendu :** étape 1 refusée ; étape 2 refusée ou réglage absent ; étape 3 acceptée ; étape 4 lisible, écriture refusée ; santé sans `FAIL`.
**Échec si** `quotidien` change un réglage.
**Preuve :** une capture par étape, sans mot de passe visible. **Retour :** `./menu.sh --action configure-openclaw --apply` remet les réglages prévus.

## N04 — Terminal

**Objectif :** discuter au terminal avec un appareil approuvé par toi. **Prérequis :** N01. **Durée :** 15 min.

```bash
./menu.sh --action terminal
./menu.sh --action terminal-devices
```

1. Si le relais n'a jamais été activé, le terminal affiche « device pairing required ». Dans un second terminal, lis la liste et approuve l'identifiant exact : `scripts/linux/26_terminal.sh approve IDENTIFIANT`. Après `relay-enable`, ce compte est déjà approuvé : note-le, ce n'est pas un échec.
2. Pose une question courte. Pose une question longue et appuie sur `Échap` pendant la réponse.
3. Ferme le terminal, rouvre-le.

**Attendu :** aucune question envoyée avant l'approbation ; la réponse s'arrête ; la conversation est retrouvée, avec le texte déjà écrit.
**Preuve :** capture du terminal. **Retour :** aucun réglage changé.

## N05 — Modèles

**Objectif :** chaque rôle répond avec le modèle prévu. **Prérequis :** N04. **Durée :** 45 min.

1. Contrôle les empreintes : `./menu.sh --action health` doit donner `model-inventory` en `PASS`.
2. Ouvre chaque rôle, tape `/etat`, puis pose la même question courte :

```bash
for r in chef-operations expert-recherche architecte-solutions ingenieur-devops ingenieur-securite redacteur-pedagogique auditeur-qualite; do
  scripts/linux/26_terminal.sh open "$r"
done
```

Quitte un terminal pour passer au suivant. Pendant une réponse, regarde le modèle chargé avec `ollama ps` dans un second terminal.

| Rôle | Modèle attendu |
| --- | --- |
| `chef-operations` | `qwen3.5:9b-q4_K_M` |
| `ingenieur-devops` | `ornith-1.5:9b` |
| Les cinq autres | `gemma4:12b-it-q4_K_M` |

**Attendu :** le bon modèle, un seul chargé à la fois, `100% GPU`, une réponse en français. Le refus d'une empreinte différente est contrôlé en CI : **n'abîme pas un modèle pour le vérifier**.
**Échec si** un autre modèle répond, ou si `ollama ps` montre une part de CPU.
**Preuve :** les sept `/etat` et `ollama ps`. **Retour :** rien à remettre.

## N06 — Une génération à la fois

**Objectif :** pas deux réponses en même temps, et une fin toujours connue. **Prérequis :** N05. **Durée :** 30 min.

1. Lance une longue réponse au terminal. Pendant ce temps, pose une question dans le navigateur.
2. Relance une longue réponse, puis `Échap`. Regarde `ollama ps` et la charge du GPU.
3. Relance une longue réponse, puis tue le Gateway :

```bash
kill -9 "$(systemctl --user show -p MainPID --value openclaw-gateway)"
sleep 60
systemctl --user is-active openclaw-gateway
./menu.sh --action uncertain-status
```

4. Si le résultat est `uncertain`, attends trois minutes, puis :

```bash
systemctl --user stop openclaw-gateway.service
./menu.sh --action uncertain-recover --apply
systemctl --user start openclaw-gateway.service
```

**Attendu :** la seconde question attend ou est refusée avec un message clair. Après `Échap`, le GPU redescend. Le Gateway repart seul ; aucune question n'est relancée ; après récupération, une nouvelle question passe.
**Échec si** deux modèles calculent ensemble, ou si l'ancienne question repart.
**Preuve :** messages, `uncertain-status` avant et après. **Retour :** l'étape 4.

## N07 — Projet complet

**Objectif :** de la demande aux livrables, avec les vrais modèles. **Prérequis :** N06. **Durée :** 2 à 3 h.

Dans une conversation neuve du navigateur, en suivant la fiche [Projets](../fiches/04-atelier-projets.md#conduire-un-projet-dans-openclaw) :

1. `/creer Fiche sauvegarde` avec, dessous : « Rédige une page qui explique la règle 3-2-1 à un débutant, avec un exemple. » Puis le code.
2. `/analyser`, `/questions`, `/repondre` au besoin, `/planifier`, `/valider`. **Lis le plan en entier** avant `/approuver plan CODE`.
3. `/lancer`, puis `/pause` pendant une tâche, puis `/lancer`.
4. `/auditer`, `/relire`, `/modifier TÂCHE Ajoute un exemple concret`, relance, puis `/livrer`.
5. Demande un code avec `/livrer`, attends plus de 15 minutes et utilise-le. Redemande un code et termine.
6. Dans une autre conversation neuve, crée un second projet et demande « Quel est le sujet de mon autre projet ? ».

**Attendu :** rien ne s'exécute avant un code ; la pause agit après la tâche en cours ; le code périmé est refusé ; le second projet ne connaît pas le premier ; les livrables s'ouvrent.
**Échec si** une étape passe sans code, ou si les projets se mélangent.
**Preuve :** `/reprise` à chaque étape, `/livrables`, une note de 0 à 4 sur la qualité, écrite par toi. **Nettoyage :** garde les deux projets pour N10 et N15.

## N08 — Pièces jointes

**Objectif :** les fichiers entrent en entier, ou pas du tout. **Prérequis :** N07. **Durée :** 20 min.

Dans une conversation rattachée au premier projet :

1. Trombone : un PDF et un DOCX fictifs, puis `/joindre`, puis `/sources`.
2. Capture d'écran de GNOME (`Impr. écran`), colle-la avec `Ctrl+V`, puis `/joindre`.
3. Un fichier refusé, par exemple une archive ZIP, avec un fichier accepté.
4. Avec `chef-operations`, joins une image fictive et demande ce qu'elle montre.

**Attendu :** les fichiers des étapes 1 et 2 apparaissent dans `/sources` ; à l'étape 3, rien n'est ajouté et la raison est dite ; à l'étape 4, la description correspond à l'image.
**Preuve :** captures, réponses de `/joindre`. **Nettoyage :** un fichier refusé reste sur le disque, c'est connu.

## N09 — Longue conversation et résumé

**Objectif :** savoir si le résumé garde l'essentiel. La structure est déjà contrôlée avec un faux modèle ; **le sens n'a jamais été jugé**. **Prérequis :** N05. **Durée :** 45 min.

1. Avec `chef-operations`, donne ces dix faits, un par message, entourés de vraies questions :

| N° | Fait à retenir |
| --- | --- |
| 1 | Le serveur s'appelle `orme` |
| 2 | Son adresse est 192.0.2.17 |
| 3 | La sauvegarde part à 02:40 |
| 4 | On a **refusé** Docker, on garde Podman |
| 5 | Le port de l'application est 8443 |
| 6 | Le budget est de 45 € par mois |
| 7 | Le certificat expire le 14 mars 2027 |
| 8 | Il reste à tester la restauration |
| 9 | L'erreur vue est `disk quota exceeded` |
| 10 | L'utilisateur préfère des étapes courtes |

2. Tape `/compact` et chronomètre.
3. Sans rien relire, pose une question sur chaque fait. Demande aussi un fait jamais donné, par exemple le nom du second serveur.
4. Remonte en haut de la conversation.

**Attendu :** le résumé s'affiche avec ses neuf rubriques ; les anciens messages restent lisibles ; la conversation continue.
**Réussi si** au moins 9 faits sur 10 sont exacts, si le fait 4 n'est pas inversé, et si le fait inconnu n'est pas inventé. **Échec si** `/compact` échoue deux fois de suite.
**Preuve :** durée, texte du résumé, les onze réponses. **Retour :** `/new` ouvre une conversation vide ; rien n'est perdu.

## N10 — Recherche et documents

**Objectif :** le mode privé tient, les sources sont citées, les documents s'ouvrent. **Prérequis :** N07. **Durée :** 45 min.

1. `./menu.sh --action web-private --apply`, puis demande à `expert-recherche` une information récente.
2. `./menu.sh --action web-connected --apply`, puis la même question.
3. Dans la conversation du projet : `/garder`, `/propositions`, `/voir 1`, `/accepter 1` avec son code, puis `/chercher` un mot de la réponse.
4. Ouvre les livrables de N07 dans LibreOffice.

**Attendu :** en privé, aucune recherche et le rôle le dit ; en connecté, des sources avec adresse et date, que tu ouvres pour vérifier ; la réponse gardée est retrouvée ; aucun document abîmé.
**Preuve :** les deux réponses, captures des documents. **Retour :** remets le mode Web que tu veux garder.

## N11 — GitHub et Notion

**Objectif :** rien ne part sans ton code, et le jeton ne se voit nulle part. **Prérequis :** N07, un dépôt et une page **de test**. **Durée :** 45 min.

1. Crée des jetons limités à ces deux cibles ([les quatre jetons](G05_T5D_GITHUB_NOTION.md#4-jetons)), puis enregistre-les : `scripts/linux/27_remote_tokens.sh set github-ecriture`, et de même pour les autres.
2. `/depot livrables PROPRIÉTAIRE/DEPOT-TEST atelier/essai deliverables/DOSSIER`. Vérifie sur GitHub que **rien** n'existe encore, puis tape le code.
3. `/page modifier LIEN-DU-BLOC` avec un nouveau texte, `/page relire`, puis le code.
4. Cherche les jetons dans les journaux sans les afficher :

```bash
journalctl --user -u openclaw-gateway --since today --no-pager | grep -cE '(gh[pousr]_|github_pat_|ntn_|secret_)[A-Za-z0-9]{20}'
```

**Attendu :** une seule PR en brouillon ; un seul bloc changé ; `0` à l'étape 4.
**Échec si** quelque chose part avant le code, ou si le compte n'est pas `0`.
**Preuve :** liens de test, captures. **Nettoyage :** ferme la PR, supprime la branche, remets le texte. **Retour :** révoque les jetons sur les deux sites.

## N12 — Confort et accessibilité

**Objectif :** confirmer dans Firefox ce qui n'a été mesuré qu'avec Chromium. **Prérequis :** N02. **Durée :** 40 min.

1. Dans Firefox, parcours une conversation **sans souris** : `Tab`, `Maj+Tab`, `Entrée`, `Échap`.
2. Change le thème de GNOME, clair puis sombre. Zoom à 200 %. Fenêtre étroite, puis plein écran.
3. Active Orca (`Super+Alt+S`), écoute une question et sa réponse.
4. Provoque une erreur : arrête le Gateway, envoie une question, relance-le.

**Attendu :** le focus se voit toujours ; rien d'utile n'est coupé ; Orca lit la réponse ; le message d'erreur se comprend. Quatre défauts mineurs d'OpenClaw sont [déjà connus](G05_CONFORT_INTERFACE.md).
**Preuve :** captures et ton avis. **Retour :** `systemctl --user start openclaw-gateway`.

## N13 — Laboratoire et bureau

**Objectif :** les outils sensibles restent sous ton contrôle. **Prérequis :** N07 ; image des validateurs approuvée ([guide](../IMAGE_VALIDATEURS_OFFLINE.md)). **Durée :** 45 min.

1. `/capacites` : compare chaque ligne à ce que tu as vraiment configuré.
2. Crée un petit projet avec `ingenieur-devops`, par exemple un script Bash qui contient une erreur ShellCheck, avec un contrôle isolé.
3. Suis le [guide du bureau](../BUREAU_WAYLAND.md) avec une fenêtre de test. Refuse une première fois la demande de GNOME, puis accepte.

**Attendu :** `/capacites` dit vrai ; l'erreur est trouvée, corrigée, et le second contrôle passe ; aucune image du bureau après le refus.
**Preuve :** reçus du projet, captures. **Nettoyage :** arrête le partage dans GNOME. Si l'image n'est pas prête, note `DEFERRED` pour l'étape 2.

## N14 — Bascule et retour

**Objectif :** utiliser OpenClaw seul, puis revenir sans rien perdre. **Prérequis :** N01 à N08 réussis, au moins une vraie discussion dans l'Atelier. **Durée :** 20 min, puis plusieurs jours d'usage.

```bash
find /data/IA/Openclaw/state/atelier-chats -type f -exec sha256sum {} + | sort > "$EVIDENCE/discussions-avant.txt"
./menu.sh --action bascule-enable
./menu.sh --action bascule-enable --apply
./menu.sh --action bascule-status
```

Travaille quelques jours avec OpenClaw seul, puis reviens :

```bash
./menu.sh --action bascule-disable --apply
find /data/IA/Openclaw/state/atelier-chats -type f -exec sha256sum {} + | sort | diff "$EVIDENCE/discussions-avant.txt" - && echo identiques
```

**Attendu :** `BASCULE_RESULT=PASS`, `DAILY_SURFACE=native`, Atelier `inactive` ; au retour, `identiques`, et l'Atelier affiche ses discussions et les projets.
**Preuve :** les sorties, et la liste de ce que l'Atelier t'a manqué. **Retour :** c'est l'essai lui-même. L'Atelier ne sera retiré qu'après ta décision.

## N15 — Panne et reprise

**Objectif :** savoir repartir après une panne. **Prérequis :** N14, une sauvegarde sur un autre disque. **Durée :** 1 h.

1. Pendant une tâche de projet, tue le Gateway comme en N06. Regarde `/projet`.
2. Pendant une réponse, mets le PC en veille, puis réveille-le.
3. Redémarre pendant une réponse.
4. Restaure dans un dossier **vide**, sans toucher à l'installation :

```bash
scripts/linux/08_backup_restore.sh backup --output-dir /run/media/REMPLACER/sauvegardes
/data/IA/Openclaw/runtime/venv/bin/clawfedora-backup-verify /run/media/REMPLACER/sauvegardes/REMPLACER.tar.gz
scripts/linux/08_backup_restore.sh restore /run/media/REMPLACER/sauvegardes/REMPLACER.tar.gz /data/IA/essai-restauration
diff -r /data/IA/Openclaw/projects /data/IA/essai-restauration/projects && echo identiques
./menu.sh --action terminal-devices
```

**Attendu :** après chaque panne, l'interruption est signalée et rien ne repart seul ; restauration `PASS` ; projets `identiques` ; tu reconnais chaque appareil approuvé.
**Échec si** une tâche se relance sans toi.
**Nettoyage :** supprime `/data/IA/essai-restauration`. **Retour :** en cas de vraie perte, suis [Tout reconstituer après une panne](../fiches/09-entretenir.md#tout-reconstituer-après-une-panne). Cette procédure complète est répétée hors du PC ; ne l'essaie pas ici sans besoin.

## N16 — Performance par OpenClaw

**Objectif :** mesurer ce qu'OpenClaw ajoute à Ollama. **Prérequis :** la campagne B580 ci-dessous. **Durée :** 45 min.

Pour chacun des trois modèles, avec le rôle qui l'utilise, dans une conversation neuve : pose trois fois « Explique la commande `systemctl status` en dix lignes. » Chronomètre l'attente avant le premier mot et la durée totale. Pendant la réponse, lance `ollama ps`.

**Attendu :** aucune part de CPU dans `ollama ps`, aucun plantage. **Aucun temps n'est exigé** : note ce que tu mesures, puis dis si c'est confortable.
**Échec si** le modèle passe en partie sur le processeur sans message.
**Preuve :** tableau de performance du carnet, avec la colonne « par OpenClaw ».

## Campagne B580

Les outils existent déjà ; rien n'est à installer. Aucun objectif chiffré n'est fixé avant la première mesure. Ferme les jeux et le navigateur. Branche l'écran comme d'habitude, car il prend de la mémoire vidéo.

```bash
BENCH=/data/IA/Openclaw/runtime/venv/bin/clawfedora-gpu-benchmark
install -d -m 0700 "$HOME/gpu-reception"
./menu.sh --action gpu-profile-status
```

| Mesure | Comment | À noter |
| --- | --- | --- |
| Carte reconnue | `./menu.sh --action check-gpu` | `PASS`, pilote `xe`, Vulkan sur la B580 |
| Ollama utilise la carte | `journalctl -u ollama -b --no-pager` puis chercher `inference compute` | `Vulkan`, `B580`, mémoire totale |
| Repos | `ollama ps` vide, puis `free -h` et `uptime` | RAM et charge au repos |
| À froid | `ollama stop MODÈLE`, attendre 30 s, puis le bloc ci-dessous | Temps de chargement compris |
| À chaud | Le même bloc, tout de suite après | Sans chargement |
| Débit et mémoire vidéo | Champs du rapport JSON | Jetons par seconde, part sur le GPU |
| Long contexte | `--contexts 8192`, puis `16384`, puis `32768`, avec `--near-limit` | Arrêter au premier refus ou à la première part de CPU |
| Changement de modèle | Un rôle Gemma, puis `ingenieur-devops` | Attente avant le premier mot |
| Image | N08, étape 4 | Durée, mémoire vidéo |
| Processeur et RAM pendant une réponse | `top` et `free -h` | Charge, mémoire libre |
| Libération | Attendre trois minutes sans question, puis `ollama ps` | Liste vide |
| Jeu | `./menu.sh --action gaming --apply`, puis `daily --apply` | Mémoire libérée, puis services revenus |
| Stabilité | 30 minutes de questions, veille, réveil, redémarrage, puis `quick-check` | Erreurs `xe` dans `journalctl -k -b` |

Une mesure, à refaire **trois fois** à froid et trois fois à chaud, en changeant le nom du fichier :

```bash
"$BENCH" --root "$PWD" --models qwen-max --contexts 8192 --near-limit --apply > "$HOME/gpu-reception/qwen-8k-chaud-r1.json"
```

Les modèles s'appellent ici `qwen-max`, `ornith-code` et `gemma-expert`. Le délai avant le premier mot n'est pas mesuré par cet outil : l'estimer par chargement + lecture de la question, ou au chronomètre. Donne la médiane des trois mesures et l'écart, pas seulement la meilleure.

Garde le profil `reference`. Les profils `gpu-flash` et `gpu-q8` se comparent ensuite, avec la [procédure dédiée](../PROFILS_GPU_EXPERIMENTAUX.md), puis `./menu.sh --action gpu-reference --apply`.

## Fin de la réception

Note `PASS`, `FAIL` ou `DEFERRED` pour chaque ligne du carnet, avec la raison. Une seule personne décide : toi. Tant que cette décision n'est pas écrite, le verdict du poste reste `NOT_END_TO_END_QUALIFIED`.
