# GitHub documentaire — H2c

Le nouveau format github-document de clawfedora_artifact transforme
un document V1 **public** en Markdown natif. Il conserve la source JSON
et les références du même reçu pour la collecte et la reproduction.
Le rendu convient à un README, ADR, guide d'installation, runbook ou
rapport. Le plan de la tâche définit le contenu : le moteur n'invente
ni installation, ni test réussi, ni statut, ni preuve.

Exemple : format github-document, content issu du contrat
[documentaire V1](DOCUMENT_SPEC_V1.md), filename README.json et
exports ["md"]. Prévoir README.json et README.md dans le même dossier
autorisé de la mission. Le collecteur régénère le Markdown et vérifie
les empreintes avant la collecte locale.

Les titres, listes, tableaux, blocs de code et liens internes sont
structurés ; le texte libre est échappé. En V1.1, une cellule de tableau
garde toutes ses colonnes : un `|` dans du code en ligne est écrit `\|`
(GFM le rétablit avant de lire le code) et un code qui contient `\|` est
écrit en `<code>` avec ses caractères encodés. Le Markdown produit est
relu par un analyseur de tableaux dans les tests. Les références déclarées sont
affichées comme telles, sans prétendre avoir vérifié leur contenu.
Un document privé, une source classée privée, un chemin protégé ou
un motif de secret connu est refusé. Ce contrôle ne remplace pas une
revue de confidentialité : les déclarations du modèle ne prouvent pas
la classification réelle, ni l'absence de secrets.

Les images ne sont pas rendues par ce parcours ; conserver les sources
Draw.io/SVG dans le circuit graphique existant et faire vérifier les
liens, les octets et le rendu dans une proposition séparée. Le moteur
ne lit pas le dépôt, ne crée aucune branche et ne contacte pas GitHub.

Le JSON source reste local, à moins d'une décision de publication
explicite. Le Markdown doit être relu, comparé aux sources vérifiées
et soumis au circuit existant de PR brouillon, inventaire et
approbation humaine. Aucun accès supplémentaire ni publication
automatique. La recette visuelle GitHub réelle reste distincte.
