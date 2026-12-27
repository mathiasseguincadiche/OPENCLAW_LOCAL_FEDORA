# Installer

[← Guide](../GUIDE.md) · [Architecture expliquée](11-comment-ca-marche.md)

Pour découvrir **ce que tu installes** avant de lancer les scripts, consulte le schéma des composants et le rôle d'OpenClaw/Ollama.

**Premier essai sur le PC, en [dernière phase](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1) :** [Live USB Fedora 45 / GNOME 51](../LIVE_USB_FEDORA45_PREQUALIFICATION.md).
Il vérifie le matériel sans installer l'atelier. Cette fiche s'applique ensuite à Fedora installé,
avec l'[audit historique](../AUDIT_SOURCE_2026_10_27.md) comme contexte et [STATUS](../../STATUS.md) comme état des limites actuelles.

## Ce qu'il faut avant de commencer

| Élément | Attendu | Vérifier |
|---|---|---|
| Système | Fedora 45 Workstation stable publiée, GNOME 51, session Wayland | `cat /etc/fedora-release`, `gnome-shell --version` et `echo "$XDG_SESSION_TYPE"` |
| Carte graphique | Intel Arc B580, pilote `xe` | `lspci \| grep -i vga` et `lsmod \| grep '^xe '` |
| BIOS | Démarrage UEFI, Resizable BAR activé | écran du BIOS |
| SELinux | `Enforcing` | `getenforce` |
| Pare-feu | actif | `systemctl is-active firewalld` |
| Place disque | au moins 50 Gio sur `/data` et 8 Gio sur le SSD système | `findmnt --mountpoint /data && df -h /data /` |

Lance l'installation depuis ton compte utilisateur habituel, jamais en root. Le script demande `sudo` seulement quand c'est nécessaire.

Utiliser une image **stable officiellement publiée** de Fedora 45 Workstation ; ne pas confondre une image bêta et le système hôte cible du dépôt. Une installation réelle sur le PC reste à réceptionner. Fedora 44 et GNOME 50 sont volontairement refusés lors de l'installation ; aucune installation/migration depuis Fedora 44 n'est nécessaire.

> **Parcours court recommandé :** [Fedora installé, stockage `/data/IA/Openclaw`, installation et un seul `quick-check`](../INSTALLATION_SIMPLE_FEDORA45.md). Le reste de cette fiche détaille les étapes facultatives de dépannage.

## Installer

Exécuter chaque étape séparément et s'arrêter au premier échec. Si le montage ou le clonage échoue, ne pas lancer les commandes suivantes. Pour un clone existant, vérifier le vrai montage, le chemin et le SHA plutôt que recloner.

```bash
# Git peut ne pas être présent sur un Fedora tout juste installé.
command -v git >/dev/null 2>&1 || sudo dnf5 install -y git
# Chaque étape dépend du contrôle du vrai volume secondaire.
mountpoint -q /data &&
  test "$(stat -c '%d' /data)" != "$(stat -c '%d' /)" &&
  sudo install -d -m 0750 -o "$(id -un)" -g "$(id -gn)" /data/IA/Openclaw /data/IA/Openclaw/sources &&
  git -C /data/IA/Openclaw/sources clone https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA.git
cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"
command -v curl >/dev/null 2>&1 || sudo dnf5 install -y curl
git rev-parse HEAD
git status --short
./menu.sh --action precheck           # vérifie OS, machine, disque et dépendances sans modification
./menu.sh --action install            # affiche le plan, sans vérification complète
```

Préparer et vérifier le candidat npm/tar selon le [guide court](../INSTALLATION_SIMPLE_FEDORA45.md#2-installer-latelier).
Après réussite de ces vérifications, conserver le SHA et les réglages locaux
pendant la recette ; ne pas faire de `git pull` au milieu des essais.

```bash
./menu.sh --action install --apply    # installe et contrôle les vrais prérequis
./menu.sh --action validate           # après le bootstrap Python et ses dépendances
```

Lancer ces commandes **après** la vérification du montage `/data` dans le [guide court](../INSTALLATION_SIMPLE_FEDORA45.md). Ne pas exécuter `validate` avant le bootstrap sur un Fedora vierge : ce contrôle importe notamment PyYAML, qui n'est pas garanti avant l'installation du venv. Le pré-check refuse les prérequis bloquants, dont `curl` et `sha256sum`, requis avant le bootstrap. Les autres paquets signalés en `REVIEW` seront installés lors du bootstrap. Le même contrôle est imposé par `install --apply` avant toute installation de dépendance. L'aperçu `install` seul ne prouve pas la compatibilité B580 ; le `--apply` et le `quick-check` final la vérifient à des niveaux différents.

Après l'installation, ferme ta session et rouvre-la une fois : tu viens d'être ajouté aux groupes `render` et `video`, et ils ne s'appliquent qu'à une nouvelle session.

**La toute première installation s'arrête donc sur `"b580-vulkan": "FAIL"`, sans `INSTALL_RESULT=PASS`.** C'est normal si c'est le seul `FAIL`. Après reconnexion, relance `./menu.sh --action install --apply` : elle reprend ce qui est déjà là et doit finir par `INSTALL_RESULT=PASS`.

Après reconnexion, vérifie le service Atelier dans un nouveau terminal :

```bash
cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"
./menu.sh --action atelier-status
```

L'interface principale est `http://127.0.0.1:18890` : Discussions,
Projets, GitHub et Notion dans **une seule application**. L'installation
complète active normalement le service. Sur une installation plus ancienne :

```bash
./menu.sh --action atelier-install        # aperçu
./menu.sh --action atelier-install --apply
```

L'Atelier natif est l'interface par défaut ; Open WebUI a été retiré. [OpenClaw seul](09-entretenir.md#utiliser-openclaw-seul-ou-revenir-à-latelier) se met en place après, une fois l'installation reçue : ne l'active pas maintenant.

## Ce que fait l'installation, dans l'ordre

| Étape | Ce qui se passe | Relancer seule |
|---|---|---|
| 1. Préparation | Paquets Fedora (Vulkan, outils de contrôle), dossier `/data/IA/Openclaw`, environnement Python | `./menu.sh --action bootstrap --apply` |
| 2. Ollama | Installation de la version prévue, configuration du service pour utiliser la B580 en Vulkan | — |
| 3. OpenClaw | Installation de la version exacte prévue | — |
| 4. Modèle | Téléchargement des trois modèles Qwen, Ornith et Gemma et contrôle des empreintes | `./menu.sh --action models --apply` |
| 5. Rôles | Dépôt des consignes des sept rôles dans leurs espaces de travail | `./menu.sh --action agents` |
| 6. Configuration | Application de la configuration OpenClaw générée par le dépôt | `./menu.sh --action configure-openclaw --apply` |
| 7. Service | Démarrage du Gateway OpenClaw comme service de ton compte | — |
| 8. Vérification | Contrôle de santé avec une courte génération | `./menu.sh --action quick-check` |
| 9. Atelier natif | Démarrage de l’interface par défaut avec les sept agents | `./menu.sh --action atelier-status` |

Les versions attendues sont écrites dans `config/runtime_versions.yaml`. L'installateur converge vers ces versions après vérification des composants et refuse de poursuivre si la version obtenue diffère. Voir [Réglages](08-reglages.md) et le [contrat de livraison](../validation/NPM_TAR8_DELIVERY.md).

## Où sont rangées les données

```text
/data/IA/Openclaw/
├── sources/      dépôt Git et code source de l'atelier
├── models/       les trois modèles locaux
├── workspaces/   un espace de travail par rôle
├── projects/     tes projets de l'atelier
├── state/        configuration OpenClaw et conversations de l'Atelier
├── backups/      sauvegardes
├── proofs/       rapports des contrôles matériels
└── runtime/      environnement Python et fichiers générés
```

Seul le dépôt dans `sources/OPENCLAW_LOCAL_FEDORA` est suivi par Git. Les modèles,
projets, conversations et autres données du runtime restent en dehors de ce dépôt.

## Ce que l'installation ne fait pas

- Elle ne demande aucune clé d'API : aucun modèle cloud n'existe dans l'atelier, même en repli.
- Elle n'ouvre aucun port sur le réseau : tout écoute sur `127.0.0.1`, donc uniquement depuis ton PC.
- Elle ne désactive ni SELinux ni le pare-feu.
- Elle ne touche pas au noyau.
- Elle ne garde pas les services de ton compte actifs après fermeture de session par défaut. Pour un service actif hors session, le *lingering* est un choix explicite de configuration utilisateur (`sudo loginctl enable-linger "$USER"`), non activé par le parcours court ; inutile pour la première réception.

## Ensuite

Lance **`./menu.sh --action quick-check`**. Si le résultat est `READY_FOR_FIRST_PROJECT`, ouvre l'Atelier natif à `http://127.0.0.1:18890`, [active les actions](02-premier-essai.md#activer-les-actions-de-latelier), pose une question dans Discussions et crée ton premier projet.

Pour mesurer ensuite la capacité 32K de la B580, tu peux lancer **`./menu.sh --action acceptance-32k --apply`** : ce test local, potentiellement long, est **facultatif pour commencer à travailler**. Un `quick-check` réussi ne certifie pas 32 768 tokens. Le protocole 32K et les autres diagnostics sont détaillés dans [Premier essai](02-premier-essai.md).
