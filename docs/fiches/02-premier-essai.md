# Premier essai

[← Guide](../GUIDE.md) · [État des preuves](../../STATUS.md)

Les contrôles du dépôt ne sont pas un essai sur la carte graphique : distingue **configuration validée**, **service démarré** et **performance réellement mesurée**.

Les tests automatiques du dépôt vérifient que le logiciel est cohérent. Ils ne peuvent pas vérifier ce qui dépend de ton PC : que la B580 est bien utilisée, que le contexte tient dans ses 12 Go et que la vitesse est confortable. Cette fiche produit ces trois réponses.

## Le seul test nécessaire pour commencer

```bash
./menu.sh --action quick-check
```

Il vérifie le montage secondaire, les services, la B580, l’Atelier natif,
le dossier projets et une courte génération pour chacun des trois modèles
locaux. Si le résultat est `READY_FOR_FIRST_PROJECT`, ouvre
`http://127.0.0.1:18890`, active les actions comme indiqué ci-dessous, puis pose une question dans
**Discussions** et crée un premier projet. Les diagnostics de performance sont facultatifs.

## Activer les actions de l'Atelier

Les pages restent consultables sans authentification. Pour envoyer un message,
créer un projet, préparer ou valider une opération GitHub/Notion :

1. Dans un terminal **de ton compte Fedora**, depuis le dépôt, exécute :

   ```bash
   ./menu.sh --action atelier-key
   ```

2. Sur l'Atelier, clique sur **Activer les actions**. Dans la demande du navigateur,
   saisis le compte `atelier` et, comme mot de passe, la clé affichée par le terminal.
3. Quand la page « Actions activées » apparaît, retrouve ton onglet et effectue
   volontairement l'action. Les confirmations humaines restent obligatoires.

La clé change à chaque démarrage du service Atelier. Si une action est refusée
après un redémarrage, récupère la nouvelle clé et recommence l'activation.
Ne conserve pas cette clé dans le gestionnaire de mots de passe, un projet,
une URL, une conversation ou une capture ; efface aussi le presse-papiers après
usage. Pas de `sudo`. Si le terminal ne trouve pas la clé, contrôle d'abord
`./menu.sh --action atelier-status`.

## Facultatif : mesurer le contexte 32K sur la B580

Le `quick-check` suffit pour commencer, mais **ne certifie pas 32 768 tokens** : sa génération est courte. Si tu souhaites mesurer cette capacité, après l’installation native et la reconnexion GNOME, depuis la racine du dépôt :

```bash
./menu.sh --action acceptance-32k         # plan, pas de génération
./menu.sh --action acceptance-32k --apply # vrai test de génération locale longue
```

Ce test configure 32K, **vise environ 90 % d'entrée** et vérifie le remplissage observé, l'allocation mémoire du modèle, une réponse effective et la part GPU. Le signal de réussite est `ACCEPTANCE_32K=PASS` ; s'il échoue, relever la raison (`CONTEXT_UNDERFILLED`, `CONTEXT_ALLOCATION_UNVERIFIED`, `PROMPT_TRUNCATED`, `PARTIAL_CPU_OFFLOAD`, `EMPTY_MODEL_RESPONSE`) puis comparer avec les tests 16K ci-dessous. Il s'agit d'une preuve matérielle **ponctuelle**, pas d'un score de pertinence. Compléter par de vraies conversations multi-tours et la [grille sur 20](../EVALUATION_PEDAGOGIE.md). Le cloud n'est jamais appelé pendant cette recette.

## Diagnostic facultatif 1. Les services tournent-ils ?

```bash
./menu.sh --action health
```

Chaque ligne commence par `PASS` ou `FAIL`. Un `FAIL` indique le composant en cause : va à [Dépanner](10-depanner.md).

## Diagnostic facultatif 2. La carte graphique est-elle utilisée ?

```bash
./menu.sh --action check-gpu
journalctl -u ollama -b | grep -i -E "vulkan|B580|vram"
```

Attendu : la B580 apparaît comme périphérique Vulkan dans le journal d'Ollama. Si seul le processeur apparaît, arrête-toi ici : sans carte graphique, les réponses seraient trop lentes pour être utilisables.

## Diagnostic facultatif 3. Le contexte tient-il sur la carte, et à quelle vitesse ?

```bash
./menu.sh --action context-probe --apply
```

La commande de diagnostic historique remplit environ 60 % du contexte (et ne suffit pas à la recette 32K ci-dessus), génère une courte réponse et affiche un rapport. Trois lignes comptent :

| Ligne | Lecture |
|---|---|
| `verdict` | `FULL_GPU` : tout tient sur la carte. `PARTIAL_CPU_OFFLOAD` : une partie du modèle est passée sur le processeur. `CPU_ONLY` : la carte n'est pas utilisée. |
| `output_tokens_per_second` | Vitesse d'écriture de la réponse. En dessous d'environ 10, le chat devient pénible. |
| `prompt_tokens_per_second` | Vitesse de lecture du contexte. Elle fixe l'attente avant le premier mot quand la conversation est longue. |

Si le verdict n'est pas `FULL_GPU`, ou si la vitesse ne te convient pas, compare avec un contexte deux fois plus petit :

```bash
./menu.sh --action context-probe --context 16384 --apply
```

Puis applique la valeur retenue comme expliqué dans [Réglages](08-reglages.md#changer-la-taille-du-contexte).

Conserve les chiffres dans un rapport privé, avec le SHA Git, le modèle, le contexte et la date. Ne mettre à jour [STATUS](../../STATUS.md) qu'avec des conclusions vérifiées, sans données personnelles ni journaux bruts.

## 4. Les réponses sont-elles utiles ?

Ouvre `http://127.0.0.1:18890/discussions.html` et pose au mentor une vraie question de ta semaine, puis poursuis sur cinq ou six échanges.

À observer : la réponse est-elle juste ? Est-elle utile ? Le temps d'attente est-il acceptable ? Par défaut, la réponse arrive d'un bloc ; le streaming natif est un canary facultatif, à qualifier séparément selon la [recette SSE](../STREAMING_DISCUSSIONS_NATIVES.md).

Teste aussi la **recherche Web**, qui sert aux informations récentes (version, option, prix, sécurité). Tous les rôles, mentor compris, peuvent chercher (4 résultats, puis lire une page jusqu'à 4 000 caractères) avec le fournisseur gratuit `parallel-free`. Demande par exemple : « Quelle est la dernière version stable d'Ansible ? Cherche sur le Web et donne tes sources. » À observer : la réponse cite-t-elle une page réellement consultée, avec sa date ? Le mentor écrit-il « NON VÉRIFIÉ ACTUELLEMENT » s'il n'a pas pu l'ouvrir ? Cette recherche n'a jamais été essayée sur ta machine : si elle échoue ou renvoie toujours le même résultat, note-le dans [STATUS](../../STATUS.md), c'est un défaut à corriger. Le fournisseur gratuit peut aussi limiter le nombre de requêtes.

## 5. Décider

- Réponses utiles et vitesse correcte : commencer avec un projet fictif ; cela ne vaut pas réception complète. Suivre la [recette globale](../RECETTE_GLOBALE.md) avant des usages importants.
- Réponses trop faibles pour ton besoin : distinguer une limite du modèle, un contexte insuffisant, un défaut d'outil ou une configuration incorrecte avant de conclure. Découper la demande en étapes plus petites aide souvent ; changer de modèle local est décrit dans [Réglages](08-reglages.md#changer-de-modèle).
- Problème matériel ou d'installation : [Dépanner](10-depanner.md).
