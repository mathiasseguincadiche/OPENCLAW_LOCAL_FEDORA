# Médias documentaires gérés — H2b

Le paquet approuvé par l'opérateur donne aux agents d'une mission
locale en mode direct un accès strictement borné aux images et aux
sources Draw.io/SVG d'un livrable. Aucun accès libre au disque.
Le chat personnel et le mode guidé ne reçoivent pas cette capacité.

## Autoriser un lot

Préparer hors Git, dans un dossier privé (0700), un manifeste JSON
de mode 0600 contenant une liste d'objets path, sha256, visibility.
Les chemins relatifs désignent les fichiers du répertoire média
choisi par l'opérateur. SHA-256 exact de chaque fichier et classification
public ou private sont requis. Le budget total est de 120 000 octets
(24 fichiers maximum), adapté aux petites illustrations synthétiques.
Les fichiers volumineux restent dans le parcours bundle opérateur.

~~~bash
python -m clawfedora.managed_document_media \
  --runtime /data/IA/Openclaw --project atlas --task office approve \
  --media-dir /chemin/prive/medias --manifest /chemin/prive/inventaire.json
~~~

Le registre privé est lié au projet, à la tâche, au rôle et à l'empreinte
de la tâche approuvée. Le worker ne copie dans le snapshot que
l'inventaire, jamais les octets. L'outil vérifie le scope actif, la
garde du snapshot et l'approbation. Le document doit déclarer
exactement les médias du paquet et leur classification réelle.
Un fichier privé ne peut pas être requalifié public par le modèle.

Prévoir des sorties de même nom : guide.json, guide.pdf (ou DOCX,
ODT, PPTX) et guide.media.json. Retourner les références du même
appel. Le dernier fichier contient les originaux en Base64, leurs
empreintes et classifications ; c'est une source éditable, à conserver
hors Git sauf revue de la confidentialité. Il permet une reproduction
sans accès à l'ancien répertoire. Aucun SVG actif dans le document :
seul le raster nettoyé est intégré. Les paires Draw.io/SVG sont
vérifiées par le contrôle F existant. La correspondance visuelle
du raster avec le schéma vectoriel n'est pas certifiée.

Révoquer une autorisation avec l'empreinte exacte :

~~~bash
python -m clawfedora.managed_document_media \
  --runtime /data/IA/Openclaw --project atlas --task office revoke \
  --approval-sha256 EMPREINTE_APPROUVEE
~~~

La révocation ne détruit pas les livrables déjà produits. Aucun upload,
aucune publication GitHub/Notion, aucune génération d'image distante,
aucune qualification graphique automatique. Il s'agit d'une frontière
applicative, pas d'une isolation contre un opérateur système hostile.
