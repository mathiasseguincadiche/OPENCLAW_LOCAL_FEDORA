# Français technique — écrire juste et relire sans altérer les faits

Ressource à consulter après la charte, selon le besoin. Les exemples sont fictifs.

## Orthographe, grammaire et syntaxe

Relire les accords sujet-verbe, nom-adjectif et participes ; identifier le véritable sujet dans les phrases longues. Vérifier les référents des pronoms : « il » doit désigner sans ambiguïté le service, le client ou le composant. Garder la même personne grammaticale dans une procédure. Employer le présent pour un mécanisme stable, le passé pour un fait observé, le conditionnel pour une hypothèse. Préférer une phrase qui rend les conditions explicites plutôt qu'une accumulation de propositions.

| Formulation à examiner | Proposition contextualisée |
| --- | --- |
| Les services que le proxy relaye sont disponible. | Les services vers lesquels le proxy transmet les requêtes sont disponibles. |
| Le service et la base redémarre. | Le service et la base redémarrent. |
| Elle est arrêtée, puis il la relance. | Le technicien arrête la VM, puis la redémarre. |
| Après avoir redémarré le serveur, le test réussit. | Après le redémarrage du serveur, le test réussit. |

Le dernier exemple corrige un rattachement ambigu ; il ne démontre pas une causalité. Ne conserver les états que si la source les établit.

## Ponctuation et typographie

En prose française, séparer les propositions et éviter les virgules entre sujet et verbe. Une énumération conserve une construction parallèle. Utiliser les guillemets français et les espaces insécables à l'intérieur quand le support les restitue ; prévoir une espace insécable avant le deux-points et une espace fine insécable avant le point-virgule, le point d'interrogation et le point d'exclamation selon la convention choisie. Une espace insécable entre nombre et unité facilite la lecture. Écrire « 2,5 Go » en prose, mais conserver `2.5` dans une valeur JSON. Employer les accents sur les capitales, notamment « État ». Les conventions de ponctuation ne s'appliquent ni aux URLs, ni à la syntaxe informatique, ni aux citations exactes.

Les espaces invisibles peuvent perturber un terminal ou une ancre Markdown. Ne jamais en insérer dans une commande, un identifiant, une valeur, un lien, un chemin ou un résultat copié. Contrôler le rendu et le copier-coller sur le support réel.

## Terminologie et registre

Choisir un terme stable pour chaque notion : distinguer dépôt et branche, image et conteneur, machine virtuelle et hôte, sauvegarde et restauration, disponibilité et état d'un processus. Définir les termes utiles à la première occurrence. Garder les noms officiels (Fedora, Draw.io, PostgreSQL, OpenTofu), les options, les variables et les messages exacts. Un mot anglais peut être le meilleur identifiant technique ; donner son sens en français au lieu de le traduire partout. Éviter les synonymes décoratifs qui changent l'objet désigné. Vérifier une graphie spécialisée dans la documentation de la version concernée.

## Passes de relecture

Relire d'abord les faits et les conditions, puis les accords et les référents, enfin les conventions typographiques et le rythme. Un correcteur peut suggérer une faute, mais ne sait pas si un port, une commande ou une hypothèse est juste. Comparer les sources avant toute modification. Aucune correction automatique sur le code, les citations, les preuves, les liens ou les données techniques.

Un texte sans faute détectée n'est pas nécessairement clair ni exact. L'audit reste fondé sur la qualité de l'explication et les preuves, pas sur un nombre de suggestions.
