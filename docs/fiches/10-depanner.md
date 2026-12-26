# Dépanner

[← Guide](../GUIDE.md) · [Carte des composants](11-comment-ca-marche.md)

Commence par identifier la **couche** en panne : Atelier, moteur de projets, OpenClaw, Ollama ou matériel. Le diagramme te montre les dépendances pour éviter de corriger le mauvais service.

## La méthode

Observer, isoler la couche en cause, corriger le minimum, vérifier. Commence toujours par :

```bash
./menu.sh --action health
```

Les couches, de bas en haut : matériel et pilote → Vulkan → Ollama → modèle → OpenClaw → chat et atelier. Une couche ne peut pas fonctionner si celle du dessous est en panne : remonte dans cet ordre.

Deux choses à ne jamais faire pour « que ça passe » : désactiver SELinux (`setenforce 0`) ou ouvrir le pare-feu. Les services gérés écoutent sur `127.0.0.1`. Vérifier leur état et les journaux ; une panne DNS, réseau ou fournisseur peut toutefois affecter les téléchargements et la recherche Web.

## La carte graphique n'est pas vue

```bash
lspci -Dnn | grep -Ei 'vga|display'      # la carte est-elle présente ?
lsmod | grep '^xe '                      # le pilote est-il chargé ?
ls -l /dev/dri                           # y a-t-il un renderD* ?
vulkaninfo --summary                     # Vulkan la voit-il ?
./menu.sh --action check-gpu
```

| Constat | Piste |
|---|---|
| Absente de `lspci` | Matériel ou BIOS : alimentation, port PCIe, Resizable BAR |
| `xe` non chargé | `journalctl -k -b \| grep -Ei 'xe\|drm'` |
| Pas de `renderD*` accessible | Tu n'as pas rouvert ta session depuis l'installation (groupes `render` et `video`) |
| Vulkan ne la voit pas | `rpm -q mesa-vulkan-drivers` |

### Ollama voit la B580, mais ne peut pas ouvrir les périphériques GPU

Le service Ollama tourne avec un **compte système différent** de ta session GNOME. Le script `configure-ollama` lui attribue les groupes `render` et `video` **uniquement dans son unité systemd**, sans modifier durablement le compte. En cas d'accès refusé à `/dev/dri/renderD*`, examiner :

```bash
systemctl show ollama.service -p SupplementaryGroups
ls -l /dev/dri/renderD*
journalctl -u ollama.service -b --no-pager | grep -Ei 'permission|vulkan|render|device'
```

Si l'unité ne contient pas les groupes attendus, après le montage de `/data` et la vérification des journaux, relancer l'installation gérée (`./menu.sh --action install --apply`) depuis le dépôt local qualifié, après les précontrôles et la vérification du candidat npm/tar, plutôt que d'ouvrir les permissions GPU à tous les comptes (`chmod 666`). Une CI verte ne garantit pas encore ce comportement sur la B580 réelle.

### Vérifier le durcissement du service Ollama

Le service géré porte `CAP_PERFMON` pour sa mesure GPU ; le binaire Ollama
ne porte plus cette capacité de fichier. Le profil quotidien limite aussi
les écritures du service à `/usr/share/ollama` (son état) et au répertoire
des modèles sur `/data`, plus ses temporaires privés. Les périphériques
GPU restent visibles, et SELinux reste actif.

```bash
getcap -n "$(readlink -f "$(command -v ollama)")"  # aucune sortie attendue
systemctl show ollama.service -p User -p AmbientCapabilities -p CapabilityBoundingSet \
  -p NoNewPrivileges -p ProtectSystem -p ProtectHome -p PrivateTmp -p PrivateDevices -p ReadWritePaths
```

Attendu : `User=ollama`, les deux ensembles de capacités limités à
`cap_perfmon`, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=yes`,
`PrivateTmp=yes`, `PrivateDevices=no` et uniquement les deux chemins d'écriture
attendus. La migration retire exactement l'ancien `cap_perfmon=ep` du binaire
système exécuté par le service ; une autre capacité ou une unité personnalisée
incompatible provoque un refus explicite, sans écrasement de l'unité de base.
Le compte géré doit avoir son répertoire personnel dans `/usr/share/ollama`.
Seule l'unité système `ollama.service` qui lance le binaire système attendu avec
`serve` est prise en charge : une unité absente, masquée ou personnalisée
incompatible fait échouer l'installation ou la mise à niveau. Si l'unité
est en échec ou en transition, consulter son journal et la ramener à un état
stable actif ou arrêté avant de réappliquer le profil. Les modèles sous
`/home`, `/root`, `/run/user`, `/tmp` et `/var/tmp`, y compris un chemin résolu
vers ces emplacements, sont refusés ; utiliser le montage dédié `/data`.
Une unité nouvellement créée attend le complément quotidien avant de démarrer.

Le profil vérifie le durcissement chargé puis attend une réponse HTTP 200 de
`/api/version` sur la boucle locale (essais bornés à environ 44 secondes).
En cas d'échec, il tente de restaurer le drop-in antérieur (ou son absence),
les capacités de fichier initiales et l'état actif/arrêté du service. Une
unité laissée « failed » par le démarrage refusé est remise à zéro
(`reset-failed`) avant restauration ; un nouveau Ctrl-C ou SIGTERM pendant le
retour arrière est ignoré jusqu'à sa fin (attente bornée). Le code de sortie
reste 130/143 après une interruption, 2 sinon. La
préparation du stockage et les ACL de traversée sont conservées. Si le
retour arrière est incomplet, le chemin de sauvegarde est indiqué : ne pas
relancer à l'aveugle. Une interruption non récupérable (coupure électrique
ou SIGKILL) n'est pas couverte.

En cas de refus, inspecter `systemctl cat ollama.service` et le diagnostic ;
ne pas réattribuer une capacité globale ni affaiblir SELinux.

Ces propriétés décrivent l'unité chargée, pas encore l'accès GPU du processus
réel. La recette Fedora doit vérifier les capacités du processus, le premier
chargement de modèle, un téléchargement, la mesure VRAM Vulkan et les passages
jeu/quotidien. Voir [Qualification finale](../QUALIFICATION_FINALE_FEDORA.md).

## Ollama ne répond pas

```bash
systemctl status ollama.service --no-pager
journalctl -u ollama.service -n 200 --no-pager
sudo systemctl restart ollama.service
```

Si le mode jeu est actif, Ollama est arrêté volontairement : `./menu.sh --action daily --apply`.

## Les réponses sont très lentes

Un chargement CPU ou un offload partiel est une hypothèse ; vérifier avant de conclure. Le contexte, le chargement à froid et les outils peuvent aussi expliquer le délai.

```bash
./menu.sh --action context-probe --apply
journalctl -u ollama -b | grep -i -E "vulkan|B580|vram"
```

- `CPU_ONLY` : Ollama n'utilise pas la carte. Vérifie la section précédente, puis `./menu.sh --action install --apply` pour réappliquer la configuration du service.
- `PARTIAL_CPU_OFFLOAD` : le contexte est trop grand pour la mémoire vidéo disponible. Ferme les applications qui utilisent la carte, ou réduis le contexte : [Réglages](08-reglages.md#changer-la-taille-du-contexte).

## Le modèle manque ou a changé

```bash
ollama list
./menu.sh --action models --apply
```

Message « digest déjà adopté divergent » ou « digest de référence divergent » : l'identité observée ne correspond pas au verrou local ou au catalogue de référence. **Ne pas supprimer `state/model-identities.json` pour contourner ce refus.** Conserver le verrou, le SHA Git et l'inventaire `ollama list` ; comparer les empreintes avec le catalogue et les preuves de téléchargement. Si le tag a évolué, examiner le candidat selon la [qualification des modèles](../EXCELLENCE_NATIVE_QUALIFICATION.md) avant toute adoption explicite. Une réinstallation ne constitue pas une autorisation de changer d'identité.

## OpenClaw ne démarre pas

```bash
systemctl --user status openclaw-gateway.service --no-pager
journalctl --user -u openclaw-gateway.service -n 200 --no-pager
./menu.sh --action configure-openclaw          # aperçu de la configuration
./menu.sh --action repair --apply
```

## « OpenClaw divergent » ou « Ollama divergent »

La version installée n'est pas celle attendue dans `config/runtime_versions.yaml`. Vérifier l'origine de l'écart avant de muter le runtime. Préparer la [mise à niveau contrôlée](09-entretenir.md#mettre-à-niveau), y compris le candidat npm/tar et la sauvegarde.

```bash
openclaw --version
ollama --version
./menu.sh --action upgrade            # aperçu, puis --apply seulement après les vérifications
```

## Le chat répond « occupé » ou une erreur

- Une génération est déjà en cours, dans le chat ou l'atelier : attends sa fin.
- Le mode jeu est actif : `./menu.sh --action daily --apply`.
- Sinon : `./menu.sh --action health`, puis `journalctl --user -u clawfedora-dashboard.service -n 100 --no-pager`.

## Fin incertaine

Une génération s'est arrêtée sans que sa fin soit attestée, par exemple après un plantage du Gateway. ClawFedora refuse alors toute nouvelle question, car l'ancienne génération peut encore tourner dans Ollama. Dans une conversation OpenClaw, `/etat` le signale.

Pendant une génération normale, ce signal peut apparaître un instant. S'il dure plus de deux minutes :

```bash
./menu.sh --action uncertain-status
```

`settled` : rien à faire. `uncertain` : arrête le Gateway, puis récupère.

```bash
systemctl --user stop openclaw-gateway.service
./menu.sh --action uncertain-recover --apply
systemctl --user start openclaw-gateway.service
```

La récupération est refusée tant que le Gateway fautif vit, ou tant qu'Ollama garde un modèle chargé : attends environ trois minutes et recommence. **Rien n'est relancé.** La trace est archivée dans `state/admission/recovered.jsonl`. Vérifie ensuite le projet concerné avant de reprendre. Ne supprime pas les fichiers de `state/admission/` à la main.

## Le terminal demande une approbation

« device pairing required » : ce terminal n'a pas encore été autorisé. Voir [Discuter dans un terminal](03-discuter.md#discuter-dans-un-terminal). Si tu n'as rien ouvert, n'approuve pas.

## « Réponse incomplète » ou « Réponse interrompue »

- **Incomplète** : le modèle a atteint sa limite de longueur. Demande la suite, ou une question plus étroite.
- **Interrompue** : la génération a échoué avant la fin. OpenClaw réessaie seul, de plus en plus lentement, et chaque essai laisse son début de réponse. Seule une réponse sans mention est complète. Pour arrêter les essais : `Échap` dans le terminal, ou le bouton d'arrêt. Puis voir [Ollama ne répond pas](#ollama-ne-répond-pas).

## La page OpenClaw ne s'ouvre pas

`http://10.77.0.2:18790` n'existe que si le relais est actif :

```bash
./menu.sh --action relay-status
./menu.sh --action bascule-status
```

- **« This Gateway expects its token »** : la clé gardée par ce navigateur n'est plus valable. Recharge la page une fois ; elle se reconnecte avec ton mot de passe. Ne colle aucun jeton.
- **Mot de passe refusé** : l'identifiant est `quotidien` ou `admin`, selon l'adresse. Pour changer les mots de passe : `scripts/linux/28_relay.sh passwords --apply`.
- **Besoin de continuer tout de suite** : `./menu.sh --action terminal`, ou reviens à l'Atelier avec `./menu.sh --action bascule-disable --apply`.

## Une commande `/` est refusée

- **« ouvrez une nouvelle conversation »** : ouvre une conversation neuve, puis `/projet identifiant` avant toute question.
- **Code refusé** : il a servi, il a plus de 15 minutes, ou le contenu a changé. Redemande-le ; rien n'a été modifié.
- **Atelier occupé** : attends la fin du travail en cours, que montre `/etat`. Le code reste valable.

## Le chat ne s'ouvre pas

```bash
./menu.sh --action health
systemctl --user status clawfedora-dashboard.service --no-pager
journalctl --user -u clawfedora-dashboard.service -n 100 --no-pager
```

## SELinux bloque quelque chose

```bash
getenforce                                   # doit rester Enforcing
sudo ausearch -m AVC,USER_AVC -ts recent     # ce qui a été refusé
```

Corrige le chemin ou le contexte du fichier concerné. Pour le dossier de l'atelier : `sudo restorecon -RF /data/IA/Openclaw`.

## Permission refusée sous `/data/IA/Openclaw`

```bash
namei -l /data/IA/Openclaw
ls -ldZ /data/IA/Openclaw
```

Le dossier doit t'appartenir. Ne règle pas le problème avec `chmod -R 777`.

## Plus de place

```bash
du -sh /data/IA/Openclaw/* | sort -h
```

Identifier les fichiers volumineux avant toute suppression. Conserver au moins une copie externe protégée et dont la restauration est vérifiée ; ne supprimer une ancienne archive qu'après examen de sa nécessité et avec accord explicite.

## L'ancienne route OpenRouter apparaît encore

Le contrat actif impose les trois modèles locaux Qwen, Ornith et Gemma ; aucun modèle cloud n'est autorisé. Un ancien service peut néanmoins rester sur une installation existante : la reconfiguration ci-dessous le désactive et retire `cloudgw` de la configuration OpenClaw. D'anciens fichiers `state/cloud/*.key` éventuels ne sont plus lus ; tu peux les effacer à la main.

```bash
./menu.sh --action configure-openclaw --apply
./menu.sh --action health
```

Si un ancien projet présente une approbation cloud, ses données ne doivent pas être perdues : la politique locale ignore cette autorisation et impose l'inférence Ollama. Vérifier l'état du projet et le journal avant toute suppression manuelle.

## Demander de l'aide

Rassemble ces informations, sans mot de passe ni contenu privé :

```bash
cat /etc/fedora-release; uname -r; getenforce
openclaw --version; ollama --version; ollama list
./menu.sh --action health
vulkaninfo --summary
```

Ajoute les lignes de journal qui entourent l'erreur.
