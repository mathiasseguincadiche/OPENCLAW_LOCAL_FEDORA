# Réglages

[← Guide](../GUIDE.md) · [Composants et flux](11-comment-ca-marche.md)

Chaque réglage appartient à une couche précise (interface, pont, moteur de projets, OpenClaw, modèle) : regarde le diagramme avant de modifier un port, un rôle ou une limite.

## Trois modèles locaux, une seule politique de sécurité

Qwen 3.5 9B sert le mentor, Ornith 1.5 9B l'ingénieur DevOps et Gemma 4 12B les cinq autres rôles. Le modèle utilisé ne change **pas** les outils autorisés au rôle. Aucune route d'inférence OpenRouter n'est active.

Le choix des modèles est fixé dans `config/model_catalog.yaml` (les trois modèles) et `config/core/agents.yaml` (le modèle de chaque rôle) ; `config/core/model_routing.yaml` ne garde que la politique. Le catalogue déclare `local_only: true` et `cloud_models_supported: false` : aucune route cloud ne peut être réactivée. [Décision de modèles](../DECISION_MODELE.md).

## Les valeurs en place

| Réglage | Valeur | Fichier |
|---|---|---|
| Modèles | Qwen 3.5 9B (6,15 Gio), Ornith 1.5 9B (6,2 Gio), Gemma 4 12B (7,5 Gio) ; Q4_K_M, poids approximatifs des fichiers | `config/model_catalog.yaml` |
| Contexte | 32 768 tokens | `config/core/openclaw_policy.yaml` |
| Longueur maximale d'une réponse | 4 096 tokens | `config/core/openclaw_policy.yaml` |
| Plafond configuré d'historique | 32 000 octets | `config/core/openclaw_policy.yaml` (`chat`) |
| Sélection native des échanges | 20 000 caractères, message courant inclus ; jusqu'à six échanges récents et trois anciens pertinents | `src/clawfedora/chat_context.py` |
| Générations simultanées | une seule | service Ollama et verrou de l'atelier |
| Déchargement du modèle | après 3 minutes d'inactivité | `config/core/openclaw_policy.yaml` |
| Raisonnement (« thinking ») | court (`low`) pour l'ingénieur DevOps sur Ornith, désactivé pour les six autres rôles | `config/model_catalog.yaml` (`thinking_default`) |
| Recherche Web | 4 résultats, 4 000 caractères par page | `config/core/web_policy.yaml` |
| Versions d'OpenClaw et d'Ollama | exactes, sans mise à jour automatique | `config/runtime_versions.yaml` |

Un token est un fragment de mot. En français, compte environ 3 caractères par token.

## Pourquoi 32 768 tokens de contexte

Le contexte est tout ce que le modèle a sous les yeux pour répondre. À chaque message, OpenClaw y place d'abord ses propres consignes, celles du rôle et la description des outils : entre 8 700 et 10 700 tokens selon le rôle. Vient ensuite ta conversation, et il faut garder de la place pour la réponse.

OpenClaw réserve un quart du contexte à la réponse. Avec 8 192 tokens, il ne restait donc rien pour toi. À 32 768, il reste 24 576 tokens pour les consignes et la conversation, et une conversation à son maximum en occupe environ 20 200.

Ces chiffres sont mesurés avec le vrai OpenClaw, par la commande `make native-prompt` du dépôt, qui tourne aussi à chaque modification sur GitHub.

Ce que cette mesure ne dit pas : si 32 768 tokens tiennent dans les 12 Go de ta carte. C'est le rôle de la sonde du [premier essai](02-premier-essai.md).

## Changer la taille du contexte

Si la sonde répond `PARTIAL_CPU_OFFLOAD`, réduis à 16 384. Modifie ces valeurs :

| Fichier | Clé | 32K | 16K |
|---|---|---|---|
| `config/core/openclaw_policy.yaml` | `context_tokens` | 32768 | 16384 |
| `config/core/openclaw_policy.yaml` | `compaction_reserve_tokens` | 8192 | 4096 |
| `config/model_catalog.yaml` | `openclaw_agent_context_tokens` | 32768 | 16384 |
| `config/core/openclaw_policy.yaml` | `chat.max_history_bytes` | 32000 | 3000 |

Puis :

```bash
./menu.sh --action validate          # refuse des valeurs incohérentes entre elles
./menu.sh --action install --apply   # réapplique partout
./menu.sh --action context-probe --apply
```

Toutes les générations utilisent le même contexte. C'est voulu : Ollama recharge le modèle à chaque fois que cette valeur change, ce qui prend plusieurs secondes.

À 16K, l'atelier reste utilisable mais le chat a la mémoire courte : il ne transmet plus que 3 000 octets d'historique, environ 500 mots. La raison : OpenClaw réserve un quart du contexte à la réponse, et les consignes fixes occupent déjà environ 10 000 des 12 000 tokens restants. Ces valeurs sont vérifiées avec le vrai OpenClaw ; `make native-prompt` échoue si tu en choisis de trop grandes.

## Passer à 64K avec le cache q8_0

Le contexte de 64K est une option, pas le réglage par défaut : personne ne l'a encore mesuré sur la B580. Il double la mémoire du cache, et seul un cache compressé en `q8_0` peut le faire tenir à côté d'un modèle de 6 à 7,5 Go.

Les valeurs ci-dessous passent déjà les contrôles avec le vrai OpenClaw 2026.12.7 (`PROMPT_SIZE=PASS context=65536`, rôle le plus chargé à environ 31 000 tokens avec l'historique au maximum) :

| Fichier | Clé | 32K | 64K |
|---|---|---|---|
| `config/core/openclaw_policy.yaml` | `context_tokens` | 32768 | 65536 |
| `config/core/openclaw_policy.yaml` | `compaction_reserve_tokens` | 8192 | 16384 |
| `config/model_catalog.yaml` | `openclaw_agent_context_tokens` | 32768 | 65536 |
| `config/core/openclaw_policy.yaml` | `chat.max_history_bytes` | 32000 | 64000 |

Puis, dans cet ordre :

```bash
./menu.sh --action validate
./menu.sh --action install --apply        # réapplique le contexte 64K partout
./menu.sh --action gpu-q8                 # aperçu : doit annoncer context=65536
./menu.sh --action gpu-q8 --apply         # cache q8_0 et Flash Attention
./menu.sh --action context-probe --apply
```

Si la sonde répond autre chose qu'un chargement complet sur la carte, reviens aux valeurs 32K : le modèle déborderait sur le processeur et chaque réponse deviendrait plusieurs fois plus lente. Le profil GPU lit désormais le contexte attendu dans le contrat : une bascule documentée n'est plus refusée comme une divergence.

## Le raisonnement, réservé à Ornith

Qwen et Ornith déclarent la capacité `thinking` dans le catalogue. Seul Ornith active explicitement ce mode par défaut (`low`) pour l'ingénieur DevOps. Les six autres rôles restent à `off`, comme la valeur globale d'OpenClaw. Un niveau long consommerait le budget de 4 096 tokens de réponse avant le code lui-même.

Le niveau se change dans `config/model_catalog.yaml`, clé `thinking_default` (`off`, `minimal`, `low`, `medium` ou `high`). La validation refuse un niveau sur un modèle qui n'a pas la capacité `thinking`, et le même niveau sert à la configuration d'OpenClaw et aux tâches lancées par l'atelier.

Les mesures de référence d'Ornith ont été faites sans raisonnement. Ce réglage reste donc à requalifier sur le PC, avec les cas DevOps du [premier essai](02-premier-essai.md) : si les réponses se coupent avant la fin, remets `off`.

## Modèles locaux et retrait de la passerelle

`config/model_catalog.yaml` définit les trois modèles obligatoires et leur quantification. `config/core/agents.yaml` définit le modèle de chaque agent, sans modèle de repli. Ils sont chargés alternativement par Ollama ; ne pas forcer plusieurs modèles sur la B580 de 12 Go.

`./menu.sh --action configure-openclaw --apply` désactive un ancien service OpenRouter éventuel. Le code cloud et ses commandes n'existent plus.

[Architecture et critères de qualification](../ARCHITECTURE_LOCALE_QWEN_ORNITH.md).

## Préférences d'apprentissage et mémoire approuvée

Dans l'Atelier Projets, **Mon accompagnement et la continuité du chat** comporte cinq notes de suivi et deux champs de pédagogie : `explanation_style` (manière souhaitée d'apprendre) et `learning_summary` (acquis qu'on veut conserver). Les sept champs sont facultatifs, chacun limité à 500 caractères ; seul l'utilisateur peut valider leur enregistrement. La fiche est injectée au mentor comme donnée de contexte, sans certifier d'acquis et sans création automatique d'une mémoire par l'IA. Voir [Apprendre](05-apprendre.md) et [qualification pédagogique /20](../EVALUATION_PEDAGOGIE.md).

## Mode jeu

```bash
./menu.sh --action gaming --apply   # arrête Ollama et OpenClaw, libère la carte
./menu.sh --action daily --apply    # les redémarre
```

Le mode jeu refuse de démarrer si une génération est en cours. Mets d'abord ton projet en pause dans l'atelier.

## Changer de modèle

Le contrat de référence impose trois modèles locaux, avec leurs identités SHA-256, leur quantification, leurs capacités et leurs affectations. Un modèle à tester reste un candidat expérimental ; un simple changement de tag ne suffit pas à modifier le contrat.

Suivre la [qualification comparative et les règles de promotion](../EXCELLENCE_NATIVE_QUALIFICATION.md) : mesurer les résultats par rôle et la mémoire sur la B580, puis préparer une PR distincte qui aligne le catalogue, le routage, les budgets et les preuves, avec une procédure de retour à la référence. Vérifier la compatibilité des outils et de la vision. Ne pas modifier le socle actif pour un essai non qualifié.

La taille des fichiers ne suffit pas à prédire la VRAM : il faut aussi compter le cache de contexte, les buffers et la mémoire utilisée par le système. Les contextes 32K et 64K restent à mesurer sur le PC.

## Changer de version d'OpenClaw ou d'Ollama

Les versions sont écrites dans `config/runtime_versions.yaml`. L'installation et chaque message vérifient que la version installée est exactement celle-là. C'est une protection : une mise à jour d'OpenClaw peut changer le format de sa configuration.

Pour changer :

1. Sauvegarde : `./menu.sh --action backup`.
2. Modifie la version dans `config/runtime_versions.yaml`, et pour OpenClaw aussi dans `config/core/openclaw_policy.yaml` (deux endroits : `required_version` et le plugin `parallel_search`).
3. `./menu.sh --action validate`.
4. `./menu.sh --action upgrade --apply`.

Si tu proposes ce changement par une pull request, GitHub vérifie automatiquement que la nouvelle version d'OpenClaw accepte la configuration et que le contexte suffit toujours.

## Garder les services actifs sans session ouverte

Par défaut, OpenClaw et le chat s'arrêtent quand tu fermes ta session. Pour les garder actifs :

```bash
scripts/linux/06_install.sh --apply --enable-linger
```

## Recherche Web : mode privé ou connecté

L'inférence des trois modèles reste locale même si les outils Web consultent Internet. Pour interdire les outils Web des **sept rôles** après installation, lancer `./menu.sh --action web-private --apply`. La procédure applique le nouveau contrat et vérifie que le Gateway redémarre ; les modèles Ollama restent locaux, même quand un outil Web consulte des sources publiques. Voir [la procédure et ses limites](../WEB_ACCESS_PRIVATE_MODE.md).
