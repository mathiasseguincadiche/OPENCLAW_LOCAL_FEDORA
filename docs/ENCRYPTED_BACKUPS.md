# Copies chiffrées des sauvegardes — age

La sauvegarde locale habituelle reste inchangée, notamment pour la réparation et
la mise à niveau. Le module opérateur ajoute une **copie chiffrée facultative**
sans remplacer ni effacer l'archive source. Aucun agent ne possède cet outil.

## Préparer une identité hors du dépôt

Installer le paquet facultatif `age` depuis Fedora, puis créer une identité
sur un support privé protégé, séparé du support de sauvegarde. Exemple :

```bash
sudo dnf install age
(umask 077; age-keygen -o /chemin/prive/identite.txt)
age-keygen -y /chemin/prive/identite.txt
```

Conserver une seconde copie protégée de la clé : sa perte rend les archives
irrécupérables. Ne jamais copier la clé dans Git, Notion ou le chat. Seule
l'identité age native à clé unique est acceptée ; pas de plugin, clé SSH ou
mot de passe. Le destinataire public peut être conservé séparément.

## Créer et restaurer une copie

Depuis l'environnement Python géré de l'atelier, utiliser une archive déjà
produite par le menu. Le répertoire de sortie doit exister et prendre en
charge les liens physiques (par exemple EXT4). Remplacer les exemples de
chemins et le destinataire par les valeurs réelles.

```bash
python -m clawfedora.encrypted_backup encrypt \
  /chemin/local/backup.tar.gz /support/externe/backup.tar.gz.age \
  --recipient DESTINATAIRE_AGE_PUBLIC
python -m clawfedora.encrypted_backup restore \
  /support/externe/backup.tar.gz.age /chemin/local/recette-restauration \
  --identity /chemin/prive/identite.txt
```

La création vérifie un snapshot privé de l'archive avant chiffrement. La
publication refuse l'écrasement et ne laisse pas de fichier final en cas
d'échec. La restauration déchiffre dans une zone temporaire privée, vérifie
le manifeste et les empreintes, puis publie dans une destination vide.
Une clé incorrecte ou une archive invalide doit échouer sans publication.
Prévoir de l'espace libre pour le snapshot et la restauration temporaire.

## Limites et réception

Les archives habituelles restent en clair ; protéger le volume local, et
ne pas les supprimer automatiquement. Le nettoyage des temporaires n'est
pas un effacement sécurisé des blocs du SSD ; une interruption brutale
peut laisser un répertoire privé temporaire. Employer un volume local
chiffré pour les données sensibles et le déchiffrement. Le chiffrement
protège la confidentialité et l'intégrité cryptographique de la copie,
pas son authenticité vis-à-vis d'un tiers qui connaît la clé publique.
Le contrôle du manifeste ne remplace pas un test de démarrage.
La recette de vérification refuse une archive ne contenant que le marqueur
et le manifeste. Un résultat RESTORE_VERIFIED ne prouve pas la restauration
d'un témoin métier ; cette observation reste distincte et humaine.

La recette C12 doit créer une vraie sauvegarde, une copie chiffrée sur le
support externe, tester une mauvaise clé, restaurer avec la bonne et
vérifier le contenu. Les tests simulés ne démontrent pas le fonctionnement
cryptographique ; le test natif est exécuté seulement si age et age-keygen
sont disponibles. Voir [stockage](STOCKAGE_DATA.md) et
[entretien](fiches/09-entretenir.md).
