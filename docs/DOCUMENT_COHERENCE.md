# Cohérence documentaire multiformat — H2e

Revue locale en lecture seule des livrables issus du collecteur
géré H1/H2. Sélection explicite de deux à douze livrables,
sur au moins deux supports parmi github, notion, docx, pdf, odt,
pptx, xlsx. Aucun appel réseau, aucune modification.

## Sélection opérateur

Dans un snapshot privé du projet, créer review.json :

~~~json
{
  "schema": 1,
  "artifacts": [
    {"id": "readme", "support": "github", "task": "docs", "output": "deliverables/docs/atlas.md"},
    {"id": "guide", "support": "pdf", "task": "office", "output": "deliverables/office/atlas.pdf"}
  ],
  "current_sources": [
    {"project": "Atlas", "declared_path": "docs/adr.md", "local_path": "sources/current/adr.md"}
  ]
}
~~~

La liste current_sources peut être vide. Elle est définie par
l'opérateur, jamais résolue implicitement depuis un texte du modèle.

~~~bash
python -m clawfedora.document_coherence --root /chemin/prive/projet --manifest review.json
~~~

Le contrôle vérifie les reçus context/document-sources, les empreintes
de la source et du dérivé, puis régénère le fichier en mémoire.
Les paquets média gérés sont réutilisés si présents. Il compare
les versions d'un même document (projet et document_id identiques),
les blocs identifiés et les empreintes déclarées d'un même chemin.
Une source actuelle explicitement fournie peut révéler une déclaration
obsolète. Le rapport contient des codes et identifiants sélectionnés,
pas les textes, chemins privés ou valeurs divergentes.

Code de retour 0 : aucune divergence détectée ; 1 : divergences ;
2 : contrôle refusé ou incomplet. Le rapport reste privé.
Une modification légitime ou un changement de moteur peut expliquer
une différence : examiner avant de corriger.

La comparaison est exacte, non sémantique. Des documents ayant
des identifiants différents peuvent être complémentaires ou
contradictoires : les contradictions de fond nécessitent une revue.
Les fichiers Office natifs, la mise en page, les faits techniques,
le recalcul réel et l'état distant restent à vérifier.
Les bundles opérateur historiques sans reçu du collecteur ne sont
pas acceptés par cette commande. Le contrôle GitHub/Notion existant
sur snapshots demeure complémentaire. H2e ne publie rien de lui-même.

## H2f — Raccordement à la validation et à la revue indépendante

Le worker sélectionne automatiquement les dérivés V1 des reçus des
tâches approuvées, dans un ordre stable, sans requête réseau. À partir
de deux supports distincts, il fournit à auditeur-qualite la sélection
et le rapport H2e dans le snapshot privé en lecture seule
context/audit-document-coherence.json. Aucune observation de source
actuelle n'est inférée : la commande H2e explicite reste complémentaire.
Les anciens exports depuis Markdown et les missions sur un seul support
ne déclenchent pas ce contrôle multiformat. Au-delà de douze dérivés,
la revue est refusée : pas d'échantillonnage silencieux.

Le moteur recalculant le rapport interdit un PASS en présence de
divergences ou sans empreinte du snapshot indépendant. Un FAIL motivé
reste possible. Le verdict conserve l'empreinte du rapport privé ; les
transitions existantes vérifient son actualité ainsi que l'inventaire
scellé. Les anciens audits multiformats sans empreinte doivent être
refaits avant livraison. Corriger via le circuit de reprise approuvé,
puis refaire les audits. Les identifiants de sélection restent privés.

Le contrôle ne remplace ni l'audit du fond, ni la recette graphique,
ni l'approbation humaine finale. Il ne valide aucun rendu natif et ne
déclenche aucune publication. Les tests simulent l'auditeur ; C11/C12
restent à exécuter.

## R13 — Revue éditoriale par support

La commande `python -m clawfedora.document_support_review --root "$SNAPSHOT" --manifest review.json` relance H2e puis prépare les questions propres aux supports sélectionnés, avec empreinte du rapport H2e et couverture explicite des sept supports. Les codes de retour restent 0/1/2 ; 0 ne signifie pas réception éditoriale. Les questions restent non évaluées, le rapport privé ; H2f n'est pas modifié. Voir [la fiche multisupport](../templates/editorial/excellence-multisupport.md).
