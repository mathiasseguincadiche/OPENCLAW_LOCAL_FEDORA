# Continuité documentaire — écrire un dossier qui tient ensemble

Ressource à consulter à la demande, pour un cours long, un guide, un wiki ou une documentation technique. Les exemples sont fictifs.

## Préparer avant de découper

Fixer la question centrale, le public, la cible, la diffusion et la preuve attendue. Attribuer une contribution distincte à chaque section. Une section explique ce dont la suivante a besoin, sans recommencer l'introduction. Les annexes gardent les détails consultables sans interrompre le fil principal.

Tenir un registre privé des termes stables, des faits vérifiés, des sources et révisions, des hypothèses et des incertitudes. Un fait conditionnel garde sa condition ; une décision ne devient pas un résultat observé. Ne jamais copier les secrets, les preuves privées ou les solutions d'exercices personnels dans un registre public.

## Produire et reprendre par sections

Pour chaque section, conserver son identifiant, sa contribution, les prérequis, les faits utiles, les termes retenus, les sources et l'empreinte du contenu. Lors d'une reprise, relire les dépendances avant de modifier le texte ; identifier les sections affectées et vérifier les références après correction. Transmettre uniquement les éléments autorisés par le worker existant. Ne pas ajouter de mémoire autonome ni de publication automatique.

### Exemple fictif : un dossier sur un reverse proxy

Le chapitre « Trajet de la requête » définit le rôle du proxy et la cible du flux. Le chapitre « Déploiement » exploite ce trajet pour expliquer la configuration ; le chapitre « Diagnostic » distingue le refus de connexion du retour HTTP du backend. Le port du service, les hypothèses réseau et le nom du composant restent identiques lorsque la cible est identique. Un changement de port oblige à revoir la procédure, le schéma et les exemples, et non à remplacer aveuglément toutes les occurrences.

Le premier chapitre peut expliquer le port une fois ; les autres peuvent le rappeler lorsque cela permet d'exécuter ou de diagnostiquer sans chercher ailleurs. Supprimer une répétition seulement si elle n'a pas de fonction. Une procédure autonome conserve ses avertissements locaux.

## Assembler et relire

Lire le dossier dans l'ordre réel : chaque ouverture annonce la question utile, chaque transition rappelle seulement ce qui est nécessaire. Vérifier les termes, versions, ports, décisions, dates, références croisées, légendes, renvois et limites. Comparer les sources et preuves au contenu complet. Une correction de style ne retire ni condition ni étape indispensable.

Pour un dossier volumineux, utiliser les lots du worker et conserver une trace des sections réellement relues. La revue optionnelle de continuité compare les valeurs déclarées à un registre, vérifie l'ordre des prérequis et lie une section aux octets reçus. Elle n'extrait pas les faits du texte, ne vérifie pas les autres sections et ne démontre ni cohérence complète ni exactitude. Les écarts signalent une relecture nécessaire, pas une correction automatique. En cas de registre incomplet ou de reprise, examiner les sources et mettre à jour les déclarations avant de conclure.

Relire enfin le document assemblé et son support natif. Séparer la qualité du texte, la cohérence des faits, les preuves techniques et la réception humaine. Déclarer ce qui n'a pas été lu ou vérifié.
