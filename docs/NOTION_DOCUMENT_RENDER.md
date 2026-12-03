# Notion Premium — H2d

Le compilateur wiki V1 transforme six documents du contrat commun
en une spécification du studio Notion déjà présent. Il ne contacte
pas Notion et ne modifie aucun wiki existant.

## Contrat et production

Objet JSON avec schema_version "1.0.0", classification
"private_local_only", home (document V1), spaces (cinq documents V1),
tracker, navigation et curriculum facultatif. Les clés des espaces
sont comprendre, preparer, pratiquer, suivre, ressources ; les titres
sont Comprendre, Préparer, Pratiquer, Suivre, Ressources.
Le projet, la palette et la langue sont communs ; les document_id
sont distincts. La section Installation des outils est obligatoire
dans Préparer. Le studio impose un seul suivi, simple ou relationnel,
et refuse les champs de progression non prévus.

Appel de clawfedora_artifact par l'architecte ou le rédacteur :
format notion-wiki, content le JSON ci-dessus, filename
atlas.notion-source.json, exports ["notion"].
Prévoir dans la tâche atlas.notion-source.json et atlas.notion.json,
dans le même dossier autorisé. Le collecteur reconstruit le studio
et conserve les deux empreintes. Ces fichiers restent privés.
Le publieur GitHub refuse leurs suffixes réservés ; cela ne détecte
pas toute copie manuelle ou renommée de données privées.

## Rendu et limites

Le compilateur utilise les blocs natifs du studio : encadrés,
titres, texte, listes, tableaux et code. Les références restent
déclaratives. La prévalidation existante contrôle la structure
et les limites (8000 octets, 30 blocs directs par page).
Une source trop grande ou un bloc non représentable est refusé,
sans troncature. Le budget source géré est de 12000 octets.
Les couvertures, médias, liens natifs complexes et bases avancées
restent dans le parcours studio opérateur, sans ajout automatique.
Les activités sont des objectifs, pas des preuves d'autonomie.

Le rendu produit est une proposition privée, pas une autorisation.
Le studio existant conserve ses aperçus, contrôle du parent,
empreinte du plan et approbation explicite. H2f étendra la
revue éditoriale indépendante aux paires source/dérivé ; le circuit
historique de revue d'une spécification unique n'est pas modifié.
La qualification visuelle native Notion et la véracité des sources
restent à effectuer. Le wiki OpsDesk n'est pas un banc d'essai.
