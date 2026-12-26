# Discuter dans ClawFedora

[← Guide](../GUIDE.md) · [Les sept rôles](07-roles-et-outils.md) · [Atelier natif](../ATELIER_UNIQUE_CHAT_OLLAMA.md)

Ouvre `http://127.0.0.1:18890/discussions.html` après installation.
C'est l'interface par défaut. Aucun compte externe,
abonnement cloud ou choix de fournisseur n'est nécessaire.

## Choisir à qui tu parles

Choisis un projet existant (ou **Sans projet**), un agent et crée le fil.
Le mentor est proposé par défaut lorsqu'il est disponible. L'aide sous le
sélecteur indique le modèle et la mission ; le fil vide montre un exemple
de demande. Rien n'est envoyé à ta place. Le rôle et le projet sont figés :
pour en changer, crée un autre fil.

| Besoin | Rôle / modèle |
| --- | --- |
| Comprendre, pratiquer, débloquer | Mentor / Qwen |
| Vérifier une version, une source | Recherche / Gemma |
| Concevoir, justifier, dessiner | Architecte / Gemma |
| Écrire ou corriger le code | DevOps / Ornith |
| Vérifier risques et accès | Sécurité / Gemma |
| Rédiger un guide | Rédacteur / Gemma |
| Contrôler les preuves | Auditeur / Gemma |

## Bien demander

Donne ton besoin, tes acquis et une contrainte. Par exemple : « Je connais
systemd et SSH. Explique comment Terraform crée une VM libvirt, puis
propose une vérification que je peux effectuer moi-même. »
Demande une réponse directe ou des indices ; aucun exercice n'est imposé.
Pour une information récente, demande les sources officielles et la version.

## Chat ou atelier ?

Une question ou un exemple : reste en discussion. Pour des fichiers à
produire, corriger et valider en plusieurs étapes, crée un projet depuis
le tableau de bord et approuve le plan. L'[atelier Projets](04-atelier-projets.md)
centralise les sources, les tâches et les preuves.
Pour utiliser des documents de référence, ajoute-les au projet : dans sa
conversation OpenClaw, joins-les à un message contenant seulement `/joindre`.
Une question peut porter des images, pas des documents
([détails](06-fichiers-et-schemas.md)).

Dans un fil lié au bon projet, utilise les commandes humaines `!etat`,
`!sources`, `!planifier` pour les opérations documentées par
l'[atelier natif](../ATELIER_UNIQUE_CHAT_OLLAMA.md). Toute approbation
reste séparée et explicite. Un contrôle sandbox exige une tâche DevOps
active et une image locale approuvée : voir la [boucle Ornith](../BOUCLE_ORNITH_EDIT_TEST.md).

## Obtenir un fichier

Les fichiers gérés produits par les outils sont téléchargeables depuis
les réponses qui contiennent des références valides. Voir
[téléchargements natifs](../TELECHARGEMENTS_DISCUSSIONS.md).
Un fichier, un schéma ou un PASS statique ne prouve pas un déploiement.

## Ce qu'il faut savoir

- Une seule génération à la fois ; aucun repli automatique vers un modèle distant.
- Le streaming dépend de l'activation du canary ; voir
  [streaming natif](../STREAMING_DISCUSSIONS_NATIVES.md).
- Si un tour est incertain, vérifier les effets réels avant de l'archiver
  explicitement. Aucune relance automatique.
- L'historique est privé et conservé dans le runtime
  `state/atelier-chats/` ; suivre les [sauvegardes](09-entretenir.md).
- Les modèles peuvent se tromper : demander des sources et vérifier sur la cible.

## Discuter dans OpenClaw

En préparation : dépend du candidat OpenClaw, pas encore déployé ni qualifié sur le poste. Deux entrées, avec les mêmes rôles et les mêmes commandes :

- **le navigateur**, sur `http://10.77.0.2:18790`, une fois le [relais activé](09-entretenir.md#séparer-les-droits-dans-le-navigateur) ;
- **le terminal**, décrit ci-dessous.

Ce qui change par rapport à l'Atelier :

| Dans l'Atelier | Dans OpenClaw |
| --- | --- |
| Commandes en `!` | Commandes en `/` |
| Projet choisi à la création du fil | `/projet identifiant`, avant la première question |
| Boutons d'approbation | Contenu montré en entier, puis `/approuver … CODE` |
| Import par le tableau de bord | Fichiers joints et `/joindre` |

Le navigateur `quotidien` lit les conversations du terminal, mais n'y écrit pas : chacun a les siennes. Dans le navigateur, le bouton « + » ouvre une nouvelle conversation ; `/new` et la suppression y sont réservés à `admin`.

Toutes les commandes : [conduire un projet dans OpenClaw](04-atelier-projets.md#conduire-un-projet-dans-openclaw). Pour n'utiliser qu'OpenClaw, ou revenir : [entretenir](09-entretenir.md#utiliser-openclaw-seul-ou-revenir-à-latelier).

Dans le navigateur, une commande tapée seule, comme `/etat`, demande deux fois Entrée : la première la choisit dans le menu, la seconde l'envoie. Suivie d'un mot, comme `/projet mon-projet`, elle part à la première. `Échap` arrête une réponse. L'interface suit la langue du navigateur et le thème clair ou sombre du bureau.

## Discuter dans un terminal

En préparation, comme ci-dessus.

```bash
./menu.sh --action terminal                              # mentor
scripts/linux/26_terminal.sh open auditeur-qualite       # un autre rôle
```

**La première fois**, le terminal affiche « device pairing required » et n'envoie rien. Dans un second terminal, lis la liste, vérifie que la demande est bien la tienne, puis approuve cet identifiant exact :

```bash
./menu.sh --action terminal-devices
scripts/linux/26_terminal.sh approve IDENTIFIANT
```

Cette approbation donne à ce compte Fedora l'accès d'administration d'OpenClaw. Elle vaut pour les fois suivantes.

- `Échap` arrête la réponse ; ce qui est déjà écrit reste.
- `/new` ouvre une conversation vide.
- `/session agent:auditeur-qualite:terminal` change de rôle, avec son propre contexte. N'utilise pas `/agent` : il ouvre la conversation principale du rôle, et si tu y écris en premier, `quotidien` ne pourra plus y écrire dans le navigateur.
- `/etat` montre l'état du Gateway, d'Ollama, du modèle, du travail en cours et de la dernière sauvegarde, sans interroger de modèle.
- `/compact` résume le début d'une longue conversation pour libérer du contexte. `/compact Garde les ports` précise ce qu'il faut retenir. Les anciens messages restent lisibles, mais le modèle ne voit plus que le résumé et les derniers échanges : garde l'important dans le projet avec `/garder`. En cas d'échec, rien n'est perdu : réessaie, ou ouvre une nouvelle conversation.
- `/projets`, `/projet` et les commandes de mission sont celles de la conversation graphique, avec les mêmes codes d'approbation.
- Fermer le terminal n'arrête pas une réponse en cours : elle est gardée dans la conversation.

## Limites du contexte natif

Le message est limité à 8 000 octets. Le sélecteur d'historique dispose
d'un budget de 20 000 caractères, message courant inclus : jusqu'à six
échanges récents et trois échanges plus anciens pertinents, selon la place
disponible. Le plafond configuré de 32 000 octets de JSON UTF-8 est également appliqué à la sélection, message courant et éventuel marqueur de projet compris. Les échanges omis restent enregistrés localement ; aucun échange sélectionné n'est découpé par le pont. Ces plafonds ne sont pas un nombre de tokens du modèle. Un profil expérimental plus restrictif peut refuser un message trop long.

## Anciennes interfaces

Open WebUI et la route cloud ont été retirés du dépôt : aucun historique
n'est envoyé à un modèle distant.
L'ancienne fiche reste accessible dans l'[historique Git](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/blob/623a4c4ff58db4ce26a6cc6b62969b350e5285fe/docs/fiches/03-discuter.md).
