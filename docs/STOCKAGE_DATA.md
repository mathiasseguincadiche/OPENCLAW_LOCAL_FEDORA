# Stockage sur le SSD secondaire `/data`

La configuration de référence est [config/storage.json](../config/storage.json) :
montage **EXT4** sous `/data`, données sous `/data/IA/Openclaw`.
Le deuxième Crucial T705 peut conserver simultanément :

```text
/data/
├── Documents/
├── Projets/
├── ISO/
├── Jeux/
├── IA/Openclaw/
│   ├── sources/OPENCLAW_LOCAL_FEDORA/
│   ├── models/                 # modèles Ollama
│   ├── projects/               # projets internes de l’atelier
│   ├── workspaces/             # espaces des sept rôles
│   ├── state/                  # OpenClaw et conversations de l'Atelier
│   ├── runtime/venv/
│   ├── proofs/
│   └── backups/
└── libvirt/
```

Les scripts ne déplacent pas les autres dossiers de `/data` et ne préparent pas
le partitionnement. **Ne pas reformater un volume contenant des données.**
Le dossier `/data/Projets` reste disponible pour tes dépôts Git et travaux DevOps ;
les projets internes de l’atelier et leurs copies importées ont leur propre dossier.

## Avant la première installation

Configurer le montage permanent par UUID dans GNOME Disks, puis contrôler :

```bash
findmnt --mountpoint /data -o TARGET,SOURCE,FSTYPE,OPTIONS,UUID
df -h /data /
```

Vérifier qu’il s’agit du deuxième SSD, en EXT4, accessible en lecture/écriture,
avec exécution autorisée. Le pré-check refuse le même système de fichiers que `/`,
les liens symboliques dans les parents et dossiers sensibles, un montage `ro`
ou `noexec`, et les dossiers gérés redirigés vers un autre volume.
Il vérifie au moins **50 Gio libres sur `/data`** et **8 Gio sur le SSD système**.
Les trois modèles requis représentent environ 19,85 Gio : le seuil de données
réserve au moins 30 Gio supplémentaires pour le runtime et les téléchargements.
Prévoir encore de la marge pour les projets, mises à jour et sauvegardes.
Ce contrôle s'applique aussi aux relances de l'installation.

Pour vérifier aussi l’identité du disque, recopier son UUID observé et confirmé
dans le champ `volume_uuid` de `config/storage.json`. Un champ vide vérifie le
montage et ses propriétés, mais ne prouve pas l’identité physique du SSD.
Le contrôle ne formate, ne monte et ne modifie jamais le volume.

Les valeurs par défaut fonctionnent sans fichier `.env`. `.env.example` est un
exemple documentaire, **pas un fichier exécuté ou chargé automatiquement**.
Un autre montage nécessite deux valeurs cohérentes, exportées dans le terminal :

```bash
export OPENCLAW_LOCAL_FEDORA_MOUNT=/autre-volume
export OPENCLAW_LOCAL_FEDORA_ROOT=/autre-volume/IA/Openclaw
```

La racine doit être strictement sous le montage déclaré. Les services générés
conservent ces deux valeurs. Changer de chemin n’effectue aucune migration des
données existantes ; préparer une sauvegarde et examiner l’ancienne installation
avant de modifier sa configuration.

## Permissions et SELinux

Le bootstrap crée uniquement la racine de l’atelier et ses sous-dossiers, avec
des permissions privées. Il ne change pas récursivement les propriétaires de
`/data`, `Documents`, `Jeux` ou `libvirt`.

Le compte de service Ollama reçoit une ACL de traversée sur les parents de son
dossier de modèles, jusqu’au montage déclaré. Cette permission lui permet
d’atteindre `models/ollama` sans lui donner la lecture des projets ni des secrets.
Son répertoire de modèles appartient au compte Ollama ; son service reçoit les
groupes GPU `render` et `video`.

SELinux doit rester **Enforcing**. La réception sur le vrai Fedora doit encore
vérifier les accès et les éventuels refus SELinux.

L'atelier ne gère plus de stockage Podman dédié : Open WebUI a été retiré et
l'Atelier natif tourne comme service utilisateur. La configuration personnelle
`~/.config/containers/storage.conf` et les autres conteneurs ne sont pas touchés.

Les paquets système et le binaire Ollama restent sur le SSD système ; OpenClaw
et Parallel restent sous `~/.openclaw`. Les scripts ne déplacent pas les logiciels
Fedora. Le dépôt Git doit rester à un chemin stable car Python est installé en
mode éditable depuis ses sources. Pendant la qualification, conserver le SHA
contrôlé en CI et noter les réglages locaux ; ne pas modifier le code ni faire
de mise à jour sans reprendre les tests concernés. Un paquet non éditable ne
supprimerait pas à lui seul la dépendance des services aux contrats du dépôt.

## Sauvegarde et restauration

Pour une copie externe chiffrée, suivre la [procédure age](ENCRYPTED_BACKUPS.md), distincte de la sauvegarde locale habituelle.

Une restauration est préparée dans un dossier temporaire privé sur le même volume que la destination. Le manifeste et les empreintes sont vérifiés avant publication dans la destination vide. Une archive invalide ne doit pas laisser de restauration partielle. Les fichiers restaurés sont privés, avec le droit d'exécution propriétaire conservé si présent. Les archives locales restent non chiffrées : conserver une copie sur un volume externe chiffré, distinct du SSD, et vérifier la restauration avant de considérer la copie comme exploitable.

La commande de sauvegarde habituelle utilise `backups/`, sur le même SSD. Elle
protège contre certaines erreurs de manipulation, pas contre la perte du disque.
Copier régulièrement une archive sur un support externe protégé, puis tester sa
restauration dans un dossier vide. Voir [la procédure complète](fiches/09-entretenir.md).

Conserver aussi les réglages locaux (UUID et chemins) avant de réinstaller.

Les modèles, l’environnement Python, et les sources Git ne
font pas partie de la sauvegarde des données : conserver la référence Git et
réinstaller les composants prévus. Les sauvegardes ne sont pas chiffrées et
certains secrets sont exclus ; suivre la procédure de régénération des secrets.

Après installation, exécuter `quick-check`, essayer réellement le chat de l'Atelier et
effectuer une restauration isolée. La réception près de 32K reste un contrôle
distinct sur la B580 ; aucun de ces essais ne dépense de crédit cloud.
