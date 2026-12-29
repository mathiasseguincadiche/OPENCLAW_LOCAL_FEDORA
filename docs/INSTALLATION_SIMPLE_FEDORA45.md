# Installation simple — Fedora 45 et atelier IA

> **Quand ?** En dernière phase, une fois le candidat gelé et quand Mathias le décide ([décision D1](PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1)). Le développement ne l'attend pas.

## Choix retenu

**Avant cette installation, consulter le [bilan F06f](audits/2026-12-14/F06F.md) et ouvrir le [carnet E00](validation/EXCELLENCE_E00_CARNET.md).** Un essai recommandé en
[Live USB Fedora 45 / GNOME 51](LIVE_USB_FEDORA45_PREQUALIFICATION.md)
préqualifie le matériel ; il ne teste pas l'atelier complet. Pour la réception
pas à pas sur le PC, suivre la [recette globale native](RECETTE_GLOBALE.md). Lire aussi
l'[audit historique](AUDIT_SOURCE_2026_10_27.md) pour le contexte et [STATUS](../STATUS.md) pour les limites actuelles avant la réception.

Fedora 45 Workstation / GNOME 51 est installé **normalement sur le SSD système**.
Le Python 3.15 du système n'est pas modifié : l'atelier utilise un venv isolé
en **Python 3.13** (fourni par Fedora), dont les dépendances sont verrouillées par empreinte.
Le deuxième disque, formaté en EXT4, est
monté au démarrage sous **`/data`**. L'atelier utilise **`/data/IA/Openclaw/`**.
La clé Live est recommandée avant installation physique ; elle reste facultative et ne qualifie pas l'atelier. Les benchmarks longs restent facultatifs pour le premier usage.

## 1. Préparer le deuxième disque une seule fois

Ouvrir **Disques (GNOME Disks)** et identifier le deuxième disque par
sa **capacité et son modèle**, pas uniquement par `/dev/nvme...` (l'ordre change).
S'il contient des données, les sauvegarder : **ne pas reformater**.
Dans les options de montage, configurer le volume par **UUID** pour qu'il
soit monté automatiquement sur `/data` à chaque démarrage. Créer le dossier
`/data` si nécessaire ; un montage déjà présent ailleurs devra être ajusté
manuellement dans GNOME Disks. Ne pas copier de commande de formatage.

Contrôle impératif avant installation :

```bash
findmnt --mountpoint /data
df -h /data
```

Le résultat doit décrire le **deuxième disque** et pas `/`.
Prévoir au moins **50 Gio libres sur `/data`** et **8 Gio sur le SSD système**.
Le budget de données couvre les trois modèles (environ 19,85 Gio) et une marge
pour le runtime et les téléchargements ; ce n'est pas une garantie de capacité
pour les futurs projets ou sauvegardes.
Le programme refuse de poursuivre si `/data` n'est pas monté ou si le
point de montage correspond au même système de fichiers que `/`.
Il refuse également les chemins avec traversée `..` ou liens symboliques,
ainsi que les redirections par liens dans les répertoires sensibles
(`models`, `projects`, `state`, `runtime`, `backups`, etc.). **Ne pas utiliser
un lien symbolique pour déplacer une partie des données hors de `/data`.**
On ne lance aucun script d'installation avant ce contrôle.

## 2. Installer l'atelier

Dans un terminal de la session **GNOME 51 Wayland**, avant le clonage :

```bash
cat /etc/fedora-release
gnome-shell --version
printf 'Session : %s\n' "${XDG_SESSION_TYPE:-inconnue}"
getenforce
```

Attendus : Fedora 45 Workstation stable, GNOME Shell 51, session `wayland`, SELinux `Enforcing`. Si l'un manque, corriger l'environnement avant de lancer le script. Le contrôle du montage `/data` de l'étape 1 est obligatoire ; l'aperçu d'installation seul **ne vérifie pas le GPU ni tous les prérequis**.

Dans le terminal Fedora (compte normal, pas root), installer `git` **seulement s'il est absent**, puis cloner le dépôt dans le dossier des sources du SSD secondaire. Exécuter chaque étape séparément et **s'arrêter au premier échec**, y compris si le montage ou le clonage échoue. Ne poursuivre dans un dépôt existant qu'après avoir confirmé son chemin, le montage et sa référence Git :

```bash
command -v git >/dev/null 2>&1 || sudo dnf5 install -y git
# Chaque étape dépend du contrôle du vrai volume secondaire.
mountpoint -q /data &&
  test "$(stat -c '%d' /data)" != "$(stat -c '%d' /)" &&
  sudo install -d -m 0750 -o "$(id -un)" -g "$(id -gn)" /data/IA/Openclaw /data/IA/Openclaw/sources &&
  git -C /data/IA/Openclaw/sources clone https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA.git
cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"
command -v curl >/dev/null 2>&1 || sudo dnf5 install -y curl
# Vérifier la référence du dépôt avant tout précontrôle.
git rev-parse HEAD
git status --short
```

Comparer le SHA au SHA complet retenu en P0 dans le carnet E00.
Si le clone neuf pointe sur un autre commit, sélectionner explicitement le
SHA déjà vérifié, uniquement dans ce clone propre et avant toute configuration
ou installation. Ne pas réinitialiser un dépôt existant modifié. Si le SHA
n'est pas disponible ou si le dépôt ne correspond pas au carnet, arrêter
et résoudre l'écart avant de continuer.

```bash
SHA='REMPLACER_PAR_LE_SHA_COMPLET_VERIFIE'
# Seulement si un clone neuf et propre doit être placé au SHA retenu :
# git checkout --detach "$SHA"
test -n "$SHA" && test "$(git rev-parse HEAD)" = "$SHA" &&
  ./menu.sh --action precheck
```

Après un précontrôle réussi, consulter le plan sans mutation :

```bash
./menu.sh --action install        # plan seulement ; ne certifie pas la compatibilité matérielle
```

Pendant la recette, conserver le SHA contrôlé en CI et ne pas changer de
branche, faire de `git pull` ou modifier le code des services. Consigner
séparément les réglages locaux nécessaires (par exemple l'UUID du disque).
Vérifier de nouveau le SHA et les réglages avant `install --apply`.
Un changement de référence impose la revue d'impact décrite dans le carnet E00.
Le pré-check exige aussi `curl` et `sha256sum` avant le bootstrap.
Une VM sans B580 et sans les caractéristiques matérielles requises ne peut pas
valider ce parcours ; utiliser les contrats Fedora en conteneur pour les essais
logiciels, sans désactiver les gardes du poste cible.

**Préparer le runtime npm/tar qualifié avant `--apply`.** Depuis le 29 décembre 2026, un nouveau candidat attend l'approbation de Mathias : `deployment_approved` vaut `false` et l'installation est refusée. Le brouillon et l'empreinte ci-dessous sont ceux du candidat précédent ; ils seront remplacés par la PR d'approbation. Vérifier que `deployment_approved`
vaut `true` dans `config/npm-tar8-candidate/policy.json` et que les contrôles du commit courant sont verts. Télécharger
`npm-tar8-candidate.zip` depuis les [Releases du dépôt](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/releases),
avec le compte propriétaire. Ouvrir le brouillon privé du candidat désigné par
`release.draft` dans `config/npm-tar8-candidate/policy.json` (ne pas choisir
simplement la dernière release). La dernière preuve approuvée identifiait le
brouillon `untagged-6e555e54750b7cd35ad9` ; ce n'est pas un lien de navigation. Si le brouillon n'est pas accessible ou si son
empreinte diffère, arrêter ; ne pas substituer une autre archive.
Depuis le dépôt cloné, après le contrôle
obligatoire du montage `/data`, exécuter les commandes suivantes en adaptant
`ZIP` au chemin réellement téléchargé (un répertoire neuf est obligatoire) :

```bash
ZIP="$HOME/Téléchargements/npm-tar8-candidate.zip"
CANDIDATE=/data/IA/Openclaw/runtime/downloads/npm-tar8-candidate
printf '%s  %s\n' 'e38953ea95371e0ed281137178322824bfb60b0c92ce5cff422b03b05cc04ea1' "$ZIP" | sha256sum -c - &&
  python3 -I scripts/validation/pack_npm_tar8_delivery.py verify "$ZIP" &&
  mountpoint -q /data && test "$(stat -c '%d' /data)" != "$(stat -c '%d' /)" &&
  sudo install -d -m 0700 -o "$(id -un)" -g "$(id -gn)" /data/IA/Openclaw/runtime /data/IA/Openclaw/runtime/downloads &&
  mkdir -m 0700 "$CANDIDATE" &&
  python3 -m zipfile -e "$ZIP" "$CANDIDATE" &&
  bash scripts/linux/18_npm_closure.sh --verify-candidate "$CANDIDATE"
```

Arrêter si une commande échoue ; ne pas écraser un candidat existant ni
utiliser le verrou npm historique. L'audit frais nécessite `curl` et Internet.
Le [contrat de livraison](validation/NPM_TAR8_DELIVERY.md) détaille les preuves.
Seulement après réussite du pré-check, de la vérification du candidat et
revue des réglages locaux, dans la même session (sinon renseigner de nouveau
`SHA` depuis le carnet) :

```bash
test -n "$SHA" && test "$(git rev-parse HEAD)" = "$SHA" &&
  ./menu.sh --action install --apply
```

**Lire le verdict du pré-check :** `PRECHECK=READY_TO_INSTALL` autorise la suite, `PRECHECK=BLOCKED` impose de corriger les `FAIL` (Fedora/GNOME, matériel B580/xe, UEFI, SELinux, `/data`, RAM ou session) avant tout déploiement ; les `REVIEW` portent sur les paquets que le bootstrap installera, Internet, ReBAR et les mesures GPU encore à effectuer. Les outils de vérification préalables manquants sont des `FAIL`, pas des `REVIEW`. **Le même pré-check est exécuté à nouveau dans `install --apply` avant toute installation de paquets**, pour éviter un oubli accidentel.

**Privilégier le lanceur `menu.sh` pour l'installation et la maintenance :** il sélectionne la procédure et propage `--apply` au bon script. Les seuls appels directs à des scripts sont les opérations explicitement documentées (par exemple la vérification du candidat npm/tar ou la restauration isolée). Ne pas recopier `git clone` si le dépôt existe déjà ; ouvrir son dossier. Les opérations de préparation peuvent demander le mot de passe `sudo`, télécharger plusieurs Go et nécessitent une connexion Internet. L'installateur conserve le format du disque et le Python système.

Le bootstrap vérifie le second disque avant d'installer des paquets.
Il crée `/data/IA/Openclaw` et ses répertoires, installe les versions épinglées
d'Ollama/OpenClaw, les trois modèles locaux Qwen, Ornith et Gemma, les sept agents et le Gateway.
Le téléchargement du modèle et des logiciels demande Internet.
La configuration GPU du service Ollama accorde explicitement les groupes
`render` et `video` à **son compte système dans l'unité systemd** ; les groupes
de ta session utilisateur ne remplacent pas ceux du service. La réception
`quick-check` doit encore confirmer l'utilisation de la B580 réelle.
Le parcours exige l'unité système `ollama.service` gérée, les modèles sur
un montage compatible avec `ProtectHome` et `PrivateTmp` (par défaut `/data`),
et une réponse HTTP 200 de l'API locale après configuration. Une unité absente,
incompatible ou indisponible bloque l'installation ; voir la
[fiche de dépannage](fiches/10-depanner.md#vérifier-le-durcissement-du-service-ollama).
Podman est contrôlé à titre informatif avant installation ; il n'est pas requis
pour le parcours natif.

**Déconnecter puis reconnecter la session GNOME** pour prendre en compte
les groupes GPU `render` et `video`. Avant cela, la toute première installation
s'arrête sur `"b580-vulkan": "FAIL"`, sans `INSTALL_RESULT=PASS`. C'est normal si c'est le seul `FAIL`.

Après reconnexion, le nouveau terminal revient normalement dans ton dossier personnel. **Revenir explicitement dans le dépôt** avant d'appeler `./menu.sh` :

```bash
cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"
./menu.sh --action install --apply     # reprend et doit finir par INSTALL_RESULT=PASS
./menu.sh --action atelier-status
```

L'installation principale a créé le service utilisateur de l'Atelier. Si son statut est conforme, ouvrir **`http://127.0.0.1:18890`**,
puis utiliser la section **Discussions** pour les sept agents et les projets.
Si nécessaire après une installation plus ancienne :

```bash
./menu.sh --action atelier-install             # prévisualisation
./menu.sh --action atelier-install --apply     # installer/démarrer
```

L'Atelier natif est l'interface par défaut ; Open WebUI a été retiré. L'usage d'[OpenClaw seul](fiches/09-entretenir.md#utiliser-openclaw-seul-ou-revenir-à-latelier) se met en place après, une fois l'installation reçue : ne pas l'activer maintenant.

## 3. Un seul contrôle rapide

```bash
./menu.sh --action quick-check
```

Ce contrôle lance une **petite génération locale pour chacun des trois modèles**, vérifie
que la B580 utilise de la VRAM, la version du modèle, OpenClaw, Ollama,
le réseau local de l'Atelier et de ses discussions natives, SELinux et le répertoire projets.
Il affiche les composants en `PASS` ou `FAIL` puis un verdict final.

Si `RECEPTION=READY_FOR_FIRST_PROJECT`, ouvrir
**`http://127.0.0.1:18890`** : toutes les sections sont dans ce même
Atelier. Les conversations se trouvent sous **Discussions**.

Poser une question réelle sur Terraform ou Ansible ; créer un petit projet
de test, puis ouvrir un **nouveau fil** pour sélectionner un autre projet.
Ne pas modifier silencieusement le projet d'un historique existant.
Il n'est **pas nécessaire** de lancer immédiatement des essais 32K,
cinq veilles/réveils ou les sept scénarios d'évaluation.
Ces tests complémentaires sont disponibles **si une anomalie apparaît** ou
si l'on veut mesurer des performances plus finement.

L'inférence est exclusivement locale (Qwen, Ornith et Gemma). La recherche Web et
les intégrations GitHub/Notion sont distinctes d'un fournisseur de modèles
cloud. Pour poursuivre avec les sept agents, les projets et les preuves
matérielles, suivre la [recette globale native](RECETTE_GLOBALE.md).

## 4. Facultatif : qualifier le contexte 32K sur la B580

Un `quick-check` réussi suffit pour commencer à travailler. Pour mesurer ensuite la capacité 32K de la B580, lancer cette recette **facultative, avec accord explicite**, toujours depuis le dépôt :

```bash
./menu.sh --action acceptance-32k         # plan sans génération
./menu.sh --action acceptance-32k --apply # test long local, aucune requête cloud
```

La commande refait le contrôle court puis demande à Qwen une réponse sur un contexte `32768` **proche de sa limite** (cible 90 %). Pour réussir, elle exige notamment des tokens d'entrée effectivement comptabilisés (au moins 75 % du contexte), un contexte alloué confirmé, une sortie non vide, aucune troncature et un modèle intégralement en VRAM. Le rapport donne les débits d'entrée/sortie, les tokens et la part GPU. **Un `ACCEPTANCE_32K=PASS` confirme cette mesure matérielle ponctuelle**, pas la qualité des explications en français ni la stabilité sur de longues sessions. Un échec 32K n'annule pas automatiquement le succès du `quick-check` : diagnostiquer la VRAM et éventuellement essayer 16K, sans déclarer 32K acquis. Voir [Premier essai](fiches/02-premier-essai.md) et [évaluation pédagogique](EVALUATION_PEDAGOGIE.md).

## Stockage exact

```text
/data/IA/Openclaw/
├── sources/OPENCLAW_LOCAL_FEDORA/ Dépôt Git et code source de l'atelier
├── models/ollama/     Trois modèles Ollama : Qwen, Ornith et Gemma
├── projects/          Projet 1, Projet 2, Projet 3, Projet 4…
├── workspaces/        Espace de travail de chaque agent
├── state/openclaw/    Configuration et état OpenClaw
├── state/cloud/       Ancienne passerelle cloud (plus lue, exclue des sauvegardes)
├── runtime/venv/      Python isolé du projet
├── runtime/generated/ Configurations générées
├── proofs/            Rapports
└── backups/           Archives de sauvegarde
```

**Exceptions légères et normales :** Fedora conserve les unités systemd,
Ollama `/usr/local/bin/ollama`, le lanceur npm OpenClaw dans
`~/.openclaw/` et la configuration du compte dans son dossier personnel.
Les fichiers volumineux et données de projets restent sur le second disque.
Le code Git est cloné dans `/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA`.
Conserver ce chemin stable : l'environnement Python utilise ces sources en mode
éditable. Voir [stockage, permissions et sauvegarde](STOCKAGE_DATA.md).

Les unités systemd gérées empêchent le démarrage si `/data` n'est plus un
point de montage. Ne pas le démonter pendant un projet ou une génération.
Les sauvegardes du dossier `backups/` sont **sur le même disque** :
avant d'utiliser des données importantes, créer une copie sur un support externe
protégé et réussir une restauration isolée selon la [recette de sauvegarde](RECETTE_GLOBALE.md#6-sauvegarde-et-restauration).
Ne pas remplacer le runtime actif pendant cet essai.

## En cas d'échec

Un `FAIL` permet de cibler la correction. **Ne pas tout réinstaller**.
Contrôler d'abord `findmnt --mountpoint /data`, puis
`./menu.sh --action health` pour le rapport détaillé.
Le protocole complet reste disponible dans
`docs/QUALIFICATION_FINALE_FEDORA.md`, sans être obligatoire au premier usage.
