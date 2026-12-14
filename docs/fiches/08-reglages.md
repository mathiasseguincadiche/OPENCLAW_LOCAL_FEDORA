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

Le contexte est ce que le modèle reçoit : consignes, descriptions des outils, historique sélectionné et autres données utiles. La limite de sortie de 4 096 tokens doit aussi tenir dans les 32 768 tokens du contexte.

Ne pas confondre cette limite avec les 8 192 tokens de `compaction_reserve_tokens` : OpenClaw les reçoit comme `compaction.keepRecentTokens`, un réglage de conservation des messages récents lors de la compaction, pas une réservation de 8 192 tokens pour la réponse.

La [CI de la PR #526](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49348572062) a relevé, avec OpenClaw 2026.12.7 et un serveur Ollama factice, des estimations de 9 198 à 14 508 tokens selon le rôle pour « Bonjour », et de 21 356 tokens pour le scénario du mentor avec historique long. Ce sont des estimations du logiciel sur ces entrées, pas des mesures du tokenizer ni des performances GPU. La commande `make native-prompt` reproduit le contrôle de pression du prompt sur le contrat courant.

F05b applique le plafond JSON UTF-8 du pont dès la sélection des échanges natifs, en plus du plafond de 20 000 caractères. Le message courant et, le cas échéant, le marqueur de projet sont comptés avant les échanges ; la taille est bornée avant et après le nettoyage des messages. Un échange est conservé en entier ou omis en entier. Les données privées de métadonnées des livrables ne sont pas incluses. Le transcript complet reste local.

Ce contrôle ne garantit pas que les 32 768 tokens tiennent dans les 12 Gio de VRAM, ni que tout prompt enrichi d'outils ou de documents tient dans le contexte. Suivre la [qualification native](../EXCELLENCE_NATIVE_QUALIFICATION.md) sur le PC.

## Changer la taille du contexte

Le profil 16K ci-dessous est une hypothèse d'essai si la sonde répond `PARTIAL_CPU_OFFLOAD`. Les consignes actuelles peuvent être trop volumineuses : requalifier tous les rôles avec `make native-prompt` avant tout changement du profil actif. Préparer une modification cohérente de ces valeurs :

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

À 16K, la compatibilité des sept rôles n'est pas établie. Le plafond de 3 000 octets inclut le message courant et l'encodage JSON : un message trop long est refusé, même si la limite générale de saisie est de 8 000 octets. Ne pas adopter ce profil si les contrôles de pression du prompt ou les essais par rôle échouent.

## Passer à 64K avec le cache q8_0

Le contexte de 64K est une option, pas le réglage par défaut : personne ne l'a encore mesuré sur la B580. Il augmente la mémoire du cache ; le cache `q8_0` est une piste expérimentale, sans garantie de tenir à côté des poids du modèle et des buffers.

Les valeurs ci-dessous sont une variante expérimentale à soumettre aux contrôles de pression du prompt et à la qualification physique ; l'ancien résultat 64K ne qualifie pas les consignes actuelles :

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

Le niveau nominal est verrouillé par F05a dans `config/model_catalog.yaml` : `low` pour Ornith, `off` ailleurs. Toute modification du niveau exige un essai expérimental et une révision explicite du contrat avant promotion.

Les mesures de référence d'Ornith ont été faites sans raisonnement. Ce réglage reste donc à requalifier sur le PC, avec les cas DevOps du [premier essai](02-premier-essai.md) : si les réponses se coupent avant la fin, comparer un profil expérimental sans réflexion avant toute promotion.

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
