# Fichiers et schémas

[← Guide](../GUIDE.md) · [Rôles et outils](07-roles-et-outils.md) · [Exemple DevOps](../EXEMPLE_PARCOURS_DEVOPS.md)

Demander un document ou une configuration produit un vrai fichier, téléchargeable et modifiable. Le modèle rédige le contenu ; un outil local fabrique le fichier. La conversion tourne sur le processeur, sans service ni abonnement supplémentaire.

## Quels fichiers, par quel rôle

| Rôle | Fichiers |
|---|---|
| Tous | Markdown, texte, PDF, DOCX et ODT |
| Architecte | En plus : schémas Draw.io et SVG, ébauches YAML, JSON, Terraform |
| DevOps | En plus : YAML (Ansible, CI, Compose, Kubernetes), Terraform, scripts shell et Python, Dockerfile, modèles Jinja, unités systemd |
| Sécurité | En plus : configurations de droits et de politiques |
| Auditeur | Son propre rapport ; il ne modifie pas les fichiers qu'il relit |

## Dans le chat

Demande le format : « Explique-moi les artefacts d'une CI, puis fournis une fiche en Markdown, PDF,
DOCX et ODT. » Les liens de téléchargement s'ajoutent à la réponse. Ils sont valables 24 heures.

Dans l'ancien Open WebUI (historique), le chat local acceptait jusqu'à quatre pièces jointes, avec un budget de texte extrait de 12 000 octets au total. Les textes et petits fichiers de code sont lus directement ; PDF, DOCX, PPTX, XLSX et **ODT** disposent d'une extraction textuelle bornée (2 Mio par document). Pour ODT, seuls les textes sont lus : la mise en page et les images ne sont pas analysées, aucun objet externe ni macro n'est exécuté. Les archives restent exclues de cette voie courte, et les images sont limitées aux métadonnées hors canary vision. Les pièces jointes de chat libre sont toujours refusées en cloud. Elles restent dans le stockage Open WebUI jusqu'à leur suppression ou selon sa politique de conservation.

Dans un projet, les sources DOCX, PPTX et XLSX sont lues avec le même lecteur XML durci que le chat et l'ODT : un document contenant une DTD, des entités ou des références externes est marqué illisible avec sa raison, et la taille de ses parties XML est contrôlée avant décompression. Une partie XML abîmée est ignorée mais signalée dans l'index des sources.

Pour **apporter des sources** à un projet dans l'atelier natif, utilise les imports du tableau de bord avant l'analyse. Les sources sont figées après le début de l'analyse.

Dans une conversation OpenClaw rattachée au projet (`/projet <id>`) :

1. Ajoute les fichiers avec le trombone, ou colle une capture.
2. Écris seulement `/joindre`, puis envoie.
3. Lis la réponse : elle nomme chaque fichier reçu, ou la raison du refus. Un seul refus, et rien n'est ajouté.

Formats : texte, PDF, DOCX, PPTX, XLSX, ODT, PNG, JPEG, WebP ; 10 fichiers, 20 Mio chacun, 40 Mio en tout. Une question peut aussi porter jusqu'à quatre images, avec un rôle dont le modèle les lit. Ne joins jamais un mot de passe ou un jeton : même refusé, le fichier reste sur ton disque.

Plan B : copie le fichier dans
`/data/IA/Openclaw/state/chat-import/inbox/<projet>/` puis tape `!importer`.

## Dans un projet

Précise les formats dans ta demande. Le plan liste alors les fichiers attendus, par exemple :

```text
deliverables/guide/guide.md
deliverables/guide/guide.pdf
deliverables/guide/guide.docx
deliverables/guide/guide.odt
```

Le Markdown est la source ; le PDF, le DOCX et l’ODT en sont tirés. Pour modifier le document, modifie le Markdown dans le projet : changer le DOCX dans Word ou l’ODT dans LibreOffice ne met pas à jour les autres formats.

## Travail guidé depuis le chat

Quand une tâche guidée attend ta pratique, `!pratique <tâche>` rappelle la consigne. Joins les
fichiers **portant les noms attendus**, puis envoie
`!soumettre <tâche> <ce que tu as fait>`. Ces fichiers sont une soumission humaine, pas de
nouvelles sources : ils passent au spécialiste pour retour, puis aux audits globaux seulement si
les critères sont remplis.

## Importer un ODT dans un projet

Un fichier `.odt` joint à la création du projet ou ajouté aux sources passe par
l’ingestion canonique. L’original est conservé et son texte alimente le contexte ;
la mise en page, les images, les objets et les macros ne sont pas interprétés.
Un document illisible ou hors limites est signalé **UNREADABLE**, sans prétendre
avoir été analysé. Pour l’ODT : 8 Mio par fichier, 100 membres ZIP, 4 Mio au total
après décompression, 1 Mio pour chaque XML lu et ratio de compression maximal 100.
La création depuis le navigateur impose aussi son plafond de 8 Mo de pièces
jointes au total ; le chat libre conserve sa limite plus basse de 2 Mio.
Les documents chiffrés et les répétitions de cellules ne sont pas pris en charge.

## Limites

- Un appel produit au plus 12 000 octets de contenu et quatre exports. Pour un document long, demande-le section par section.
- Le rendu gère titres hiérarchisés, paragraphes, citations, listes, tableaux simples et blocs de code ; les DOCX et ODT comprennent un pied de page. Les images ne sont pas intégrées. Le rendu est plus lisible mais ne remplace pas une inspection visuelle avant remise.
- Un fichier généré n'est pas un fichier testé. Les fichiers JSON, YAML, Python, TOML et XML sont vérifiés sur leur syntaxe. Terraform, Dockerfile, shell et Jinja sont produits comme du texte : vérifie-les avec leurs propres outils.
- L'inférence reste locale ; aucun modèle DeepSeek ni route cloud active. La vision réelle reste à qualifier.

## Contrôles disponibles

Les rôles DevOps, sécurité et auditeur peuvent passer un texte dans ShellCheck (Bash), yamllint (YAML), PyMarkdown (Markdown) et Gitleaks (secrets). Ces contrôles regardent la forme. Un YAML valide peut décrire une mauvaise configuration.

Tous les rôles peuvent aussi lire un résumé de résultats de ta CI que tu leur fournis. Ils l'interprètent sans pouvoir vérifier qu'il vient bien de ton pipeline.

## Schémas Draw.io

**À retenir :** le fichier `.drawio` est la **source éditable** du schéma. L'aperçu `.svg` sert à le regarder dans une documentation : changer le SVG ne modifie pas le Draw.io. De la même façon qu'un `.tf` décrit une infrastructure sans l'avoir créée, le diagramme décrit des flux sans prouver qu'ils fonctionnent.

L'architecte génère un fichier `.drawio` que tu ouvres et modifies dans Draw.io : les blocs, les textes et les flèches sont de vrais objets. Un fichier SVG séparé sert d'aperçu pour la documentation.

Un appel produit désormais **une source Draw.io éditable jusqu'à huit vues** : une vue principale et jusqu'à sept vues nommées (par exemple Ensemble, Réseau et Déploiement). Chaque vue garde une limite de **8 blocs et 12 flèches**, pour éviter un graphe illisible. Chaque vue possède son SVG, exporté à partir des cellules et des points de liaison de la source par le moteur interne `clawfedora-svg/1`. L’architecte peut nommer chaque flux et regrouper ses composants dans une frontière éditable. Les liens de téléchargement du chat et les références du worker donnent accès aux vues individuelles. Les ancrages des flèches sont partagés entre Draw.io et SVG ; les rangées de zones tiennent compte de la hauteur maximale. Le SVG porte un titre visible. Vérifier dans Draw.io puis dans le support de destination les libellés, les croisements et la taille du texte : ce moteur ne garantit pas l'absence de tous les croisements.

### Modifier un schéma dans un projet

1. Dans l'étape guidée, clique **Télécharger …drawio**.
2. Ouvre le fichier dans Draw.io, modifie, enregistre.
3. Clique **Remettre le fichier modifié**.
4. Si le plan attend aussi un SVG, réexporte-le depuis Draw.io et remets-le : les deux fichiers ne se synchronisent pas seuls.
5. Explique tes choix, puis soumets pour le retour de l'architecte.

Un [exemple de pipeline](../diagrams/exemple-pipeline.drawio) et son [aperçu](../diagrams/exemple-pipeline.svg) montrent le format produit.
