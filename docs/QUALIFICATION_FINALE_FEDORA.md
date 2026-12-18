# Qualification finale Fedora — résultats réels uniquement

> **Archive de compatibilité :** cette page conserve des étapes historiques.
> **Référence actuelle et seule procédure prioritaire :** [recette globale native](RECETTE_GLOBALE.md).
> Open WebUI et OpenRouter ont été retirés : l'Atelier natif local est la
> seule interface, sans modèle cloud. Le plan et le précontrôle natif sont prioritaires.

> **Parcours retenu :** [préqualification matérielle en Live USB](LIVE_USB_FEDORA45_PREQUALIFICATION.md), puis [installation Fedora 45 + `/data/IA/Openclaw` + contrôle rapide](INSTALLATION_SIMPLE_FEDORA45.md). Les vérifications ci-dessous portent sur l'atelier installé. Le contrôle Live seul ne les remplace pas. Consulter les [défauts ouverts](AUDIT_SOURCE_2026_10_27.md) avant de prononcer la réception.


Ce dossier distingue **précontrôle logiciel** et **réception sur le PC fixe**.
Les tests GitHub ne prouvent ni les performances de la B580, ni la
récupération d'une sauvegarde.

## 1. Précontrôle local sans mutation

Après l'installation, dans le dépôt et son environnement Python :

```bash
clawfedora-fedora-precheck \
  --root "$PWD" \
  --runtime-root "$OPENCLAW_LOCAL_FEDORA_ROOT"
```

Adapter la variable au chemin réel du runtime. Même si le rapport affiche
`READY_FOR_MANUAL_TESTS`, son verdict reste obligatoirement
`NOT_END_TO_END_QUALIFIED`. Il ne lit ni jetons, ni conversations,
ni détails de matériels ; seules les commandes systemd fixes (état **actif et activé au démarrage**)
et les deux sondes HTTP 127.0.0.1 sont consultées. Les sondes refusent toute
redirection, même depuis une URL locale : aucun suivi vers Internet. Ne pas utiliser ce rapport seul comme
preuve de fonctionnement.

## 2. Configuration Fedora et matériel

```bash
bash scripts/linux/07_health.sh
bash scripts/linux/04_check_hardware.sh system
bash scripts/linux/04_check_hardware.sh gpu
```

Noter les résultats réels de la B580, le pilote, l'AV1, la mémoire GPU,
le Wi-Fi, la stabilité de la veille (cinq cycles), les températures, le stockage
et l'affichage. Aucune prétention de validation de la B580 sans mesure locale.

## 2 bis. Benchmark B580 opt-in (aucune modification de configuration)

```bash
clawfedora-gpu-benchmark --root "$PWD" --models all
clawfedora-gpu-benchmark --root "$PWD" --models all --apply
# Réception exigeante uniquement sur la vraie B580, après préqualification :
clawfedora-gpu-benchmark --root "$PWD" --models all --near-limit
clawfedora-gpu-benchmark --root "$PWD" --models all --near-limit --apply
```

Cette commande teste 8K, 16K puis 32K séparément pour Qwen, Ornith et Gemma
via Ollama **exclusivement local** (option explicite `--models all`), enregistre les tokens/s et la part VRAM et
propose le plus grand contexte entièrement sur GPU parmi les mesures,
mais **le profil normal ne remplit que 60 % du contexte : sa recommandation est provisoire**.
Le mode `--near-limit` sollicite environ 90 % du contexte et ne reconnaît
`qualified_near_limit_context` que si le serveur rapporte **au moins 80 % de tokens
entrants**, une allocation exactement égale au contexte demandé et un modèle totalement en VRAM.
Une mesure tronquée, un offload CPU ou une allocation non démontrée ne qualifie pas le contexte correspondant.
Même un rapport favorable exige les tests de stabilité et une réception humaine
sur la vraie machine Fedora 45/B580.
Le benchmark ne change **aucun** réglage. Avant toute inférence, F05e vérifie le tag installé, le digest de référence et la quantification. Après génération, le nom retourné, le digest et l'unicité du modèle résident sont contrôlés. L'export JSON conserve ces observations et les durées disponibles, sans texte du modèle. La résidence rapportée par Ollama ne prouve ni le pic VRAM, ni la stabilité, ni l'activation effective du backend Vulkan. Voir aussi [Optimisations pour projets longs](PERFORMANCE_PROJETS_LONGS.md)
pour la sélection bornée des anciens échanges et les limites de cette première tranche. L'opérateur décide ensuite si 16K
est préférable à 32K ; aucune vitesse ou qualité ne peut être affirmée
sans les mesures sur la vraie B580.

## 3. Réception navigateur de l'Atelier

Ouvrir `http://127.0.0.1:18890` et constater, dans le navigateur Fedora : le chat
des sept rôles, les commandes de projet, l'ajout de sources, les téléchargements
des fichiers produits et les réponses. Un test de CI n'en prouve pas le bon
fonctionnement dans le navigateur du poste Fedora.

Vérifier également C8 **dans Firefox sur Fedora 45**, avant une opération réelle :
ouvrir une session de navigateur neuve et tenter de préparer un dépôt fictif dans GitHub. Attendu : refus 403,
aucun plan ni nouvelle ressource. Suivre ensuite
[l'activation des actions](fiches/02-premier-essai.md#activer-les-actions-de-latelier),
répéter volontairement la préparation (sans publier) et vérifier que l'étape de
confirmation reste exigée. Redémarrer le service, constater le refus de l'ancienne
session et réactiver avec la nouvelle clé. Vérifier les permissions 0700 de
`/run/user/$(id -u)` et 0600 du fichier de clé sans lire son contenu dans le rapport.
Ne joindre aucune capture de la demande d'authentification ni de la clé.
Vérifier que l'arrêt normal du service retire le fichier de clé et que le
redémarrage le renouvelle. Consigner ce parcours Firefox comme à exécuter
sur le PC ; les tests Chromium de CI ne qualifient pas Firefox.

## 4. Streaming et contrôle d'accès

Suivre [la procédure SSE](STREAMING_SSE_PREPARATION.md). Avec le seul Mentor
Qwen local, enregistrer le début de la réponse, le premier fragment, la fin,
puis vérifier l'annulation, le verrou et l'absence de clé Gateway dans le
navigateur. Retirer le marqueur canary et contrôler que l'API opérateur est
de nouveau explicitement désactivée.

## 5. Compréhension réelle des images

Le chat libre conserve le mode métadonnées **par défaut**. La vision
PNG/JPEG/WEBP et PDF scanné sur 1 à 2 pages est désormais intégrée au code,
mais elle exige un marqueur privé d'activation. Lire
[VISION_LOCALE_CANARY.md](VISION_LOCALE_CANARY.md) avant de l'activer.

Pour éprouver les deux formats sans aucune donnée personnelle, lancer
le test **synthétique** en mode aperçu, puis après activation explicite :

```bash
clawfedora-vision-smoke --root "$PWD" --runtime-root /data/IA/Openclaw
clawfedora-vision-smoke --root "$PWD" --runtime-root /data/IA/Openclaw --apply
```

Le test génère localement un carré rouge sur fond blanc, puis un PDF d'une
page contenant la même image. Il utilise uniquement la route de vision
Qwen locale et exige les précontrôles du modèle et du worker. Une réponse
de Qwen **ne certifie pas l'exactitude de sa description** : vérifier
manuellement la forme et la couleur retournées et l'absence de cloud.

## 6. Vérifier les trois modèles Ollama locaux

```bash
./menu.sh --action models
./menu.sh --action health
```

Avant les générations, contrôler le profil systemd durci (voir
[diagnostic Ollama](fiches/10-depanner.md#vérifier-le-durcissement-du-service-ollama)).
Sur la machine installée, relever `getcap -n` sur le binaire système (vide
attendu), les propriétés effectives du service, puis ses capacités réelles :

```bash
pid=$(systemctl show ollama.service -p MainPID --value)
# Exiger un PID vivant ; consulter en lecture seule les capacités du processus.
if [ "$pid" -gt 0 ]; then sudo getpcaps "$pid"; fi
```

Vérifier que `cap_perfmon` appartient au service et non au binaire partagé,
que l'état et les modèles sont accessibles, qu'un modèle peut être téléchargé
et chargé sous SELinux enforcing et que Vulkan voit la B580 avec une mesure de
VRAM. Refaire le contrôle après un passage en mode jeu puis quotidien.
Le résultat des tests de fichier/d'unité en CI ne qualifie pas ces points.

Confirmer que Qwen 3.5 9B, Ornith 1.5 9B et Gemma 4 12B figurent dans l'inventaire, que
l'atelier n'expose que le fournisseur Ollama et que l'ancien service
`clawfedora-cloud-gateway` est désactivé (la reconfiguration s'en charge). Mesurer séparément la VRAM, le contexte,
les réponses et les validations d'outils des trois modèles sur Fedora / B580. Un résultat
syntactiquement correct n'est pas une preuve d'exécution InfraOps.

## 7. Sauvegarde et restauration

```bash
bash scripts/linux/08_backup_restore.sh backup
# Utiliser une archive identifiée et un dossier neuf hors production :
bash scripts/linux/08_backup_restore.sh restore ARCHIVE DESTINATION
```

La destination doit être vide et **différente du runtime actuel**.
Tester les empreintes, les permissions, le contenu et les données
de la copie restaurée. L'archive de l'atelier IA n'est **pas** un
backup de VM ou de disques QCOW2 ; cette validation ne couvre donc pas
les backing-files libvirt.

```bash
clawfedora-backup-verify /chemin/vers/sauvegarde.tar.gz
```

La commande restaure l'archive dans un répertoire temporaire privé, vérifie
les empreintes et les éventuelles bases SQLite (quick_check), puis supprime la
copie. Elle ne modifie pas le runtime actif et ne divulgue aucun nom de fichier
ni contenu. La CI effectue aussi une sauvegarde/restauration d'un runtime factice.

## 8. Qualité des artefacts

Ouvrir un vrai runbook PDF, DOCX et Draw.io : contrôler titres, tableaux,
pagination, blocs de code, accents, diagrammes multi-vues, liens, fichiers
source et manifeste SHA-256. L'inspection visuelle est obligatoire.

| Domaine | État initial |
|---|---|
| Fedora / B580 / veille / AV1 | Non qualifié sur la machine |
| Atelier natif / navigateur | Tests logiciels, essai réel manquant |
| Streaming SSE / annulation | Code intégré, essai réel manquant |
| Vision des images et PDF scannés | Code canary intégré, précision et performances B580 non qualifiées |
| Archive et restauration sur copie | Essai local manquant |
| Inspection PDF / DOCX / Draw.io | Essai visuel manquant |

## 8 bis. Qualité pédagogique en conditions réelles

Lancer `clawfedora-pedagogy --plan` **sans appel API**. Dans le chat réel, tester les quatre scénarios à trois tours sur le mentor (Qwen) et sur les rôles concernés (Ornith, Gemma). Utiliser [la grille /20](EVALUATION_PEDAGOGIE.md) pour noter clarté, profondeur, interactivité et exactitude. Vérifier la mémorisation **volontaire** des préférences via la fiche mentor. La CI ne produit aucune note authentique ni preuve de performance comparative entre les modèles.

## Recette Atelier avec les trois modèles

Après `quick-check`, activer le mode Web privé avec `./menu.sh --action web-private --apply`, puis lancer `./menu.sh --action acceptance-atelier --apply`.
La recette crée trois discussions synthétiques conservées dans l'Atelier et relit les réponses enregistrées. Elle vérifie aussi le contenu d'un fichier texte produit par l'outil local du rédacteur. En cas d'échec, l'identifiant affiché permet de consulter le fil avant toute relance.
Le résultat `ACCEPTANCE_ATELIER=PASS` couvre ces trois parcours nominaux. La qualité des sept rôles, la restauration et la non-sortie réseau font l'objet de vérifications distinctes.

## 8 ter. Vérifier les 32K réellement mesurés

Pour qualifier la capacité 32K après la première réception locale `quick-check`, exécuter volontairement `./menu.sh --action acceptance-32k --apply` (uniquement sur Fedora cible, après l'installation de l'Atelier). Cette mesure est **facultative pour commencer à travailler** ; elle est nécessaire pour déclarer la capacité 32K mesurée sur le PC. Exiger alors `ACCEPTANCE_32K=PASS` et examiner `prompt_tokens`, `allocated_context_tokens`, `resident_vram_gib`, `gpu_share_pct` et les débits. L'ancien diagnostic `context-probe` à 60 % ne prouve pas le 32K proche de la limite. Une réponse du modèle est exigée mais son exactitude n'est pas notée ici : compléter par le protocole pédagogique humain. Aucune génération cloud pendant ce contrôle.

## 9. Réception de Fedora 45 Workstation / GNOME 51

Le **système hôte unique** de la première installation est Fedora 45
Workstation, GNOME Shell 51 sous Wayland. Fedora 44 et GNOME 50 sont
refusés par le bootstrap et le contrôle matériel.

La CI exécute les tests sous un conteneur Fedora 45
(`fedora-45-contract`) et vérifie qu'une installation sous Fedora 44
est refusée (`fedora-44-rejection`). Au **14 octobre 2026**, l'image Fedora
45 disponible est encore une version de développement/bêta. Cette CI
valide le code et la cohérence des dépendances Python dans ce conteneur ;
elle ne simule **ni GNOME Shell graphique, ni SELinux/Podman complets, ni
la B580 et ses pilotes**.

**Attendre la publication Fedora 45 stable**, actuellement visée le
**20 octobre 2026** (date susceptible de report), puis tester sur le
vrai poste le noyau/Mesa, GNOME 51/Wayland, le driver `xe`, Resizable
BAR, les services et la veille/reprise. Ne conclure **QUALIFIÉ** qu'après
des preuves datées pour chaque domaine. Ne jamais stocker de clé,
jeton, conversation privée ou secret dans le dossier de preuves.
