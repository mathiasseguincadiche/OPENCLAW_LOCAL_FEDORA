# Restaurer une configuration dans un espace de test

Étalon fictif de procédure. Il ne prescrit aucune action sur un service réel ; les chemins et résultats sont illustratifs.

## Objectif et périmètre

Vérifier qu'une copie de configuration peut être restaurée dans un répertoire temporaire privé, sans écraser la configuration en service. Ce test contrôle la copie et son intégrité, pas la reprise complète d'un service.

## Préparer

Disposer d'une copie autorisée et de son empreinte SHA-256 obtenue depuis une source de confiance. Vérifier l'espace disponible, les droits et l'absence de secrets non nécessaires. Ne jamais utiliser un répertoire de production comme destination.

## Exécuter dans un terminal Linux

Créer un répertoire temporaire privé, puis copier la sauvegarde autorisée sans préserver des propriétaires privilégiés. Remplacer la variable BACKUP par le chemin réel contrôlé avant toute exécution. La commande suivante est un exemple, non exécuté dans cet étalon.

~~~bash
test -f "$BACKUP" && test -r "$BACKUP" || exit 1
work=$(mktemp -d) || exit 1
cp -- "$BACKUP" "$work/config.conf" || exit 1
sha256sum -- "$work/config.conf"
~~~

Comparer l'empreinte affichée à celle attendue, sans recopier la configuration dans un journal public. Un écart bloque la suite. Ne pas démarrer un service avec cette copie : la validation de syntaxe et la restauration métier demandent des contrôles spécifiques.

## Résultat attendu et arrêt

| Contrôle | Attendu | Si différent |
| --- | --- | --- |
| Copie | Fichier présent dans le répertoire temporaire | Arrêter, examiner les droits et l'espace |
| Empreinte | Identique à la référence fiable | Arrêter, rechercher une copie intègre |
| Production | Aucun fichier de service modifié | Traiter tout écart comme incident |

## Clôture et preuve

Conserver le résultat, la cible, la date et la référence de sauvegarde dans un rapport privé. Supprimer le répertoire temporaire seulement après avoir identifié son chemin exact et obtenu l'accord applicable. La recette de redémarrage et de disponibilité reste distincte.

## Relecture du modèle

Avant : « Restaurer la sauvegarde, puis redémarrer. »

Après : « Restaurer d'abord dans un espace de test et comparer l'empreinte à la référence fiable ; un écart interdit de poursuivre. »

Le second texte rend la précaution exécutable et place le critère bloquant avant le geste risqué.
