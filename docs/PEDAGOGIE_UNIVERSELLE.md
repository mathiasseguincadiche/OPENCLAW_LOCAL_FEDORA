# Pédagogie universelle — lire, comprendre, approfondir

[Standard éditorial](EXCELLENCE_EDITORIALE.md) · [Apprendre](fiches/05-apprendre.md) · [Évaluation pédagogique](EVALUATION_PEDAGOGIE.md)

Un document peut accueillir quelqu'un qui découvre un sujet et rester utile à quelqu'un qui le pratique depuis longtemps. On adapte la profondeur au sujet, au besoin et aux acquis connus, jamais à une étiquette personnelle. L'essentiel doit être immédiatement accessible ; le mécanisme, les exemples et les limites doivent rester disponibles dans le même parcours. Ne pas imposer de cours ou d'exercice lorsqu'une réponse directe suffit.

## Bibliothèque d'étalons rédigés

Les textes ci-dessous sont des exemples originaux, fictifs, non exécutés. Ils montrent une qualité de rédaction recherchée, et non une qualification des modèles. Les commandes et sorties types doivent être vérifiées sur la version et la cible réelles avant pratique.

| Étalon | Angle de transmission |
| --- | --- |
| [Linux : processus et services](../templates/pedagogie/linux-processus-services.md) | Distinguer programme, processus, service et disponibilité |
| [HTTP : suivre une requête](../templates/pedagogie/http-trajet-requete.md) | Raconter un trajet, localiser les symptômes |
| [Ansible : l'idempotence](../templates/pedagogie/ansible-idempotence.md) | Observer un état, comparer deux passages et un contre-exemple |
| [Terraform : configuration et état](../templates/pedagogie/terraform-etat.md) | Relier modèle, état et réalité, comprendre les compromis |

Les étalons vivent sous `templates/pedagogie/` pour utiliser le mécanisme de ressources des skills existant. Le mentor reçoit les deux premiers via `expliquer-et-guider` ; le rédacteur reçoit les quatre via `fiche-cours`. Les fichiers sont copiés sous `modeles/` dans le skill déployé, sans injection intégrale dans les consignes. Lire seulement le texte pertinent, si utile. Ne pas recopier une structure, un exemple ou une hypothèse non applicable. Les documents Atlas restent les fixtures de recette des moteurs, distinctes de ces références.

## Profondeur pédagogique (R08)

La [fiche profondeur pédagogique](../templates/pedagogie/profondeur-pedagogique.md) est une ressource à la demande du mentor, du rédacteur et de l'auditeur. Un exemple distinct change une condition utile ; un contre-exemple explique pourquoi une règle trop générale échoue. Une vérification volontaire distingue reformulation, prédiction et transfert. Le premier niveau reste vrai sans lire la suite. Cette fiche complète la recette existante, sans évaluer une personne ni prescrire des exercices non consentis.

## Écrire un dossier long

Avant rédaction, fixer le besoin, le fil narratif, les décisions, les termes stables, les références et les incertitudes. Découper par question ou contribution cohérente selon le plan approuvé ; transmettre les sorties validées par le worker existant. Ne pas ajouter de système de mémoire, de délégation ou de publication. À l'assemblage, relire les transitions et les références croisées : une section doit exploiter ce qui précède plutôt que recommencer la présentation. Vérifier en particulier que les versions, ports, noms, hypothèses et limites sont identiques dans les documents qui décrivent la même cible. Conserver les détails utiles au bon endroit, sans recopier le journal privé dans GitHub.

La [fiche continuité documentaire](../templates/editorial/continuite-documentaire.md) complète ce parcours (R09) : registre de faits et termes, prérequis des sections, reprise et revue des raccords. La revue de déclarations ne remplace jamais la lecture du dossier.

## Recette de lecture et de continuité

Statut initial : à réaliser. Cette recette humaine complète les dialogues E10 et la campagne Atlas, sans remplacer leurs gates. Aucun résultat de modèle, d'accessibilité ou de compréhension n'est revendiqué.

1. Produire un cours inédit avec les agents locaux (sujet différent des étalons) ; conserver brief, SHA, modèle, sources, version et sortie complète. Si possible comparer avant/après à contexte, paramètres et sujet identiques, avec relecture à l'aveugle de l'ordre des versions.
2. Faire lire **le même document** par au moins trois lecteurs volontaires aux connaissances du sujet différentes. Recueillir seulement les acquis pertinents déclarés, sans assigner d'étiquette globale ; ne pas collecter d'identité inutile. Donner les mêmes tâches de lecture : repérer l'essentiel, expliquer le mécanisme avec ses mots, retrouver une limite, transférer à une situation différente. Aucun exercice imposé dans l'atelier quotidien.
3. Avant de montrer un corrigé, noter les réponses originales, les erreurs, les aides et le temps de recherche si mesuré. Comparer à des réponses attendues fixées avant l'essai. Distinguer compréhension littérale, explication causale et transposition. Une absence de réponse ou de lecteur reste non évaluée, jamais un succès.
4. Produire un dossier inédit sur plusieurs lots avec au moins une reprise : wiki, guide imprimé et document technique partageant des faits. Examiner toutes les sections, la cohérence des décisions et des sources, les raccords, les redondances et les contradictions ; demander une correction ciblée, puis contrôler le diff et relire. Le contrôle multiformat existant complète la revue de fond, il ne la remplace pas.
5. Ouvrir les rendus natifs réellement produits. Vérifier clavier et ordre du focus lorsque applicable, zoom à 200 %, lisibilité mobile, contraste mesuré (4,5:1 pour texte courant), alternatives textuelles, ordre de lecture, titres, tableaux, liens descriptifs et absence d'information transmise uniquement par couleur. Pour PDF/Office, examiner aussi la structure accessible dans un lecteur adapté ; si balisage ou lecteur manque, déclarer la limite, sans prétendre à une conformité WCAG ou PDF/UA.
6. Conserver en privé un rapport daté avec sujet, SHA, formats, lecteurs anonymisés, question, réponse, attente, aide, constat, extrait ou page, action et contrôle après correction. Séparer résultats de lecture, contrôle technique, rendu natif et compétence personnelle.

| Critère | Attendu observable |
| --- | --- |
| Accès au sujet | L'essentiel est reformulé sans prérequis caché |
| Profondeur | Un mécanisme et une limite sont expliqués, pas simplement répétés |
| Exemples | Le lecteur prédit un résultat et justifie un écart |
| Transfert | Une variante est résolue ou expliquée avec les aides déclarées |
| Continuité | Aucune contradiction significative, raccords utiles, pas de section indispensable perdue |
| Accessibilité | Contrôles applicables documentés sur le support réel |

Pour chaque critère : atteint, partiel, non atteint, non évaluable ou sans objet justifié. Une erreur technique majeure, une preuve inventée ou une procédure dangereuse bloque la réception ; corriger puis revoir. Ne pas convertir ces constats en un score automatique ni en un niveau de compétence du lecteur. En l'absence de preuves, conserver le statut à réaliser.
