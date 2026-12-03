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
sur snapshots demeure complémentaire. H2f raccordera la revue au
circuit indépendant ; H2e ne bloque ni ne publie de lui-même.
