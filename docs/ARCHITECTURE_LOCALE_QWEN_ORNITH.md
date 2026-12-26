# Architecture locale — Qwen 3.5 9B + Ornith 1.5 9B + Gemma 4 12B

> **Décision de migration, non preuve d'exploitation Fedora.** Ce document remplace la stratégie OpenRouter active. Les archives hybrides décrivent un état historique du projet, non un mode encore autorisé.

## Objectif

Un seul atelier graphique natif, sept agents OpenClaw spécialisés, une inférence locale Ollama **sans fournisseur API distant et sans facture de tokens**. Référence de cas réel : [OpsDesk](https://github.com/mathiasseguincadiche/OpsDesk), application FastAPI/React/PostgreSQL exploitée dans un laboratoire Fedora/KVM et trois VM Rocky.

La qualité visée est celle de **missions terminées avec des preuves**, pas une équivalence annoncée avec les grands modèles cloud.

## Affectation contractuelle

| Agent | Modèle principal | Mission | Outils et contrôles |
|---|---|---|---|
| `chef-operations` — mentor | **Qwen 3.5 9B** | Comprendre, expliquer, planifier, choisir les spécialistes strictement utiles | Lecture, recherche, trame, historique autorisé du projet ; worker décide de l'affectation |
| `expert-recherche` | **Gemma 4 12B** | Sources officielles datées, compatibilités, versions installées / annoncées | `web_search`, `web_fetch`, index local, citations |
| `architecte-solutions` | **Gemma 4 12B** | Topologies, réseau, choix techniques, ADR, schémas | `clawfedora_diagram` Draw.io/SVG, sources, critères de réception |
| `ingenieur-devops` | **Ornith 1.5 9B** | Terraform/libvirt, Ansible/Rocky, Docker, K3s, Bash/Python, CI, débogage | Artefacts de code, analyse de CI, lint et demandes de laboratoire |
| `ingenieur-securite` | **Gemma 4 12B** | Menaces, droits, secrets, SELinux, firewalld, chaîne de livraison | Contrôles statiques, Gitleaks, rapports Trivy, preuves, aucun verdict de sécurité fictif |
| `redacteur-pedagogique` | **Gemma 4 12B** | Guides, cours, runbooks, README, documentation GitHub et Notion | Sources approuvées, liens Markdown, exports modifiables et lisibilité |
| `auditeur-qualite` | **Gemma 4 12B** | Contrôler critères et résultats, sans corriger silencieusement | Lecture seule, SHA, reçus, CI, tests et provenance |

**Pourquoi trois modèles ?** Les évaluations Boréal, Silex et Quartz motivent la référence : Qwen pour le mentor et la vision, Gemma pour cinq rôles (7/7 sondes d'outils Silex), Ornith pour le DevOps. La supériorité code d'Ornith et les performances B580 restent à vérifier. Voir [consolidation](EXCELLENCE_NATIVE_QUALIFICATION.md).

**Pas de délégation native libre entre agents** : le worker orchestre. Le modèle principal de l'agent n'est pas remplacé silencieusement selon la longueur d'un prompt. Quand une étude architecturale exige du code, l'architecte transmet des exigences au DevOps ; quand un script est à corriger pour raisons de sécurité, la sécurité décrit le risque et le DevOps prépare la remédiation ; l'auditeur exige ensuite les sorties des validateurs.

## Exemples OpsDesk et preuves nécessaires

| Travail | Modèle de réalisation | Critère de réussite |
|---|---|---|
| Comprendre les frontières hôte / `srv-admin` / `srv-app` / `srv-k3s` | Gemma architecte / Qwen mentor | ADR avec flux, ports, secrets et incertitudes |
| Terraform + provider libvirt | Ornith DevOps | `fmt`, `validate`, plan enregistré et relu ; `apply` uniquement autorisé |
| Ansible / Rocky 10.2 | Ornith DevOps | lint, run sur VM de test, second passage `changed=0`, SELinux et firewalld vérifiés |
| Conteneurs / Compose | Ornith DevOps | sondes, ticket témoin, persistance, reboot sans confusion avec K3s |
| GH Actions / GHCR | Ornith DevOps | CI réelle, scan, diff, digest de l'image effectivement déployée |
| K3s | Ornith DevOps | copie de l'application, rollout/rollback sur la cible d'essai |
| Sauvegarde / reprise PostgreSQL | Ornith DevOps + Gemma auditeur | restauration isolée, ticket témoin, RPO/RTO observés |
| Wiki Notion et README | Gemma rédacteur + Gemma auditeur séparé | liens et chemins réels, fidélité aux preuves, rendu inspecté |

Les résultats de la CI d'OpsDesk ne sont pas des preuves d'un déploiement sur les VM. L'IA peut proposer des configurations ; les compétences personnelles se démontrent séparément.

## Matériel et chargement

- Hôte : Fedora 45 / GNOME 51, Ryzen 7 7700, 48 Gio RAM, Intel Arc B580 **12 Gio VRAM**.
- Ollama en **loopback** (`127.0.0.1:11434`), `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1` : Qwen, Ornith et Gemma sont chargés **alternativement**, jamais comme sept processus GPU indépendants.
- Catalogue : `qwen3.5:9b-q4_K_M` (texte + images) `ornith-1.5:9b` (texte/code) et `gemma4:12b-it-q4_K_M` (texte/outils). Les identités exactes doivent être adoptées et vérifiées par SHA-256 après téléchargement explicite.
- Contexte cible `32768` tokens : dépend de la VRAM réellement disponible et du cache KV. Aucune performance native B580 n'est attestée par une CI sur Ubuntu.
- Une exécution locale évite la facturation *d'inférence*, mais pas l'électricité ou les ressources consommées par tes VM.

## Sécurité et retrait d'OpenRouter

Le catalogue ne déclare **que** Ollama ; le routage local est obligatoire ; le cloud est retiré dans le contrat. Le code cloud (passerelle, budget, accord par projet) est supprimé : `build_openclaw_patch` ne génère que le fournisseur Ollama, retire `cloudgw` d'une ancienne configuration, et la validation échoue si `config/core/cloud_policy.yaml` réapparaît (`tests/test_local_only_contracts.py`).

Pour une ancienne installation gérée, après sauvegarde vérifiée :

```bash
./menu.sh --action models
./menu.sh --action models --apply
./menu.sh --action configure-openclaw --apply
./menu.sh --action health
```

Le retrait arrête l'ancien service de passerelle et efface **uniquement** la clé locale, le jeton de passerelle et l'activation après les vérifications de chemin. Les journaux de facturation historiques sont conservés. Cela n'annule ni abonnement Anthropic ni recharge automatique éventuellement activée chez un fournisseur : ces opérations restent à faire sur leurs sites respectifs.

**Important :** `exec`, `edit`, `write`, `apply_patch` et l'administration privilégiée restent interdits en profil quotidien. La [boucle DevOps édition → tests → correction](BOUCLE_ORNITH_EDIT_TEST.md) est intégrée pour les tâches approuvées, dans un espace de travail privé et avec des validateurs prédéfinis en conteneurs rootless sans réseau. Elle ne donne pas accès à un shell arbitraire, au dépôt source en écriture ou à la machine hôte. Son exécution native et l'image de validateurs restent à recevoir sur Fedora ; les autres rôles ne bénéficient pas de cette autorisation.

## F06a — Frontières d'orchestration vérifiées

Le [contrat YAML](../config/core/orchestration_policy.yaml) décrit la machine d'états, les huit chemins internes de preuves et les limites de fonctionnement. Le validateur partagé `orchestration_contract.py` contrôle les transitions exactes et les chemins canoniques, pas seulement la présence des dix états. Les lecteurs du moteur, du worker, des échanges d'artefacts et du tableau de bord refusent une configuration divergente. Le moteur conserve ses propres contrôles de validation, de revue et d'approbation finale ; la validation statique ne remplace pas ces contrôles ni l'isolation des fichiers.

Les déclarations de verrou global, de délégation native interdite, de propriétaire du traitement, des quatre portes humaines et des limites d'exécution sont vérifiées avant utilisation. Le nombre de tâches simultanées reste un ; les deux tentatives par tâche et les trois essais du bac à sable DevOps sont des limites distinctes. La préférence d'affinité entre tâches indépendantes reste une option booléenne. Les valeurs d'architecture nominales n'ont pas changé ; les déclarations seules ne prouvent pas le fonctionnement du verrou ou la capacité matérielle.

## Réception et refus de faux succès

1. Contrats, Ruff, Mypy, ShellCheck, tests Python et schéma OpenClaw natif sur le commit de la PR.
2. Trois modèles réellement téléchargés, identités Q4 et digests conformes au verrou.
3. Chaque rôle reçoit exclusivement le modèle contractuel ; aucun provider `cloudgw` n'est exposé ; `route=cloud` et CLI héritée refusées.
4. Test d'inférence sur chaque modèle, saturation 8K/16K/32K, cache et charge GPU de la B580 mesurés sur Fedora.
5. Tests fonctionnels InfraOps réels et reçus : les fichiers valides ne prouvent ni infrastructure déployée ni travail personnel.
6. Historique des discussions, projets GitHub/Notion et permissions conservés.

**Statut : architecture de référence intégrée ; réception Fedora, performances, et workflows agentiques complets non vérifiés sur le PC.**

## Fin de génération démontrée et reprise après interruption

Un tour d'agent n'est accepté que si l'enveloppe OpenClaw démontre une fin normale cohérente (`stop`). Le contrôle `scripts/validation/check_termination_contract.py` le vérifie en CI sur le binaire épinglé. Les autres fins sont traitées ainsi :

| Fin observée | Travail structuré | Reprise |
|---|---|---|
| `length` démontrée | refusée, jamais réparée | tâche `STOPPED_NO_PROGRESS` |
| coupure, délai, erreur, métadonnées absentes ou contradictoires | refusée | tâche `STOPPED_UNCERTAIN` : un outil a pu agir avant l'interruption |
| erreur démontrée sans exécution incertaine (lancement impossible, réponse complète invalide, identité de modèle refusée) | refusée | politique bornée de deux tentatives, inchangée |

Une tâche `STOPPED_NO_PROGRESS` ou `STOPPED_UNCERTAIN` n'est relancée ni par un nouveau passage du worker, ni par la file, ni par « Reprendre ». Seule une révision approuvée (`project_revision.revise`, mécanisme existant) la rend de nouveau exécutable. Pour une exécution incertaine, l'opérateur vérifie d'abord les effets du tour interrompu : le résumé indique combien de nouveaux reçus d'outils ont été observés. Un reçu prouve qu'un outil a agi. Son absence ne prouve rien, car un outil interrompu peut n'avoir rien écrit.

**Risque résiduel connu.** OpenClaw (2026.12.7 comme 2026.12.21) transforme un `done_reason` Ollama absent, nul ou inconnu en `stop`. ClawFedora ne peut donc pas distinguer ce cas d'une fin normale ; aucune protection n'est revendiquée ici. Ollama est censé renvoyer `done_reason: "length"` quand la limite `num_predict` est atteinte ; ce cas est bien remonté par OpenClaw (vérifié en CI avec un Ollama simulé, pas encore avec le vrai Ollama). Le risque porte sur un Ollama qui omettrait ce champ ou en changerait la valeur.

**Vérification possible sur Fedora.**
1. Interroger directement Ollama avec une petite limite et contrôler le champ :

   ```bash
   curl -s http://127.0.0.1:11434/api/chat -d '{"model":"qwen3.5:9b-q4_K_M","stream":false,"messages":[{"role":"user","content":"Décris Fedora en détail."}],"options":{"num_predict":16}}' | jq '{done_reason, eval_count}'
   ```

   Le résultat attendu est `"length"` et `16`.
2. Surveiller les tours enregistrés (`RUNTIME` désigne le dossier runtime de l'installation) : chaque `state/model-runs/<session>.json` contient `stop_reason` et `usage.output`, sans contenu. Un tour `stop` dont la sortie atteint la limite contractuelle (4096 jetons) est suspect :

   ```bash
   jq -r 'select(.stop_reason == "stop" and (.usage.output // 0) >= 4096) | .session_id' "$RUNTIME"/state/model-runs/*.json
   ```

## Transmission du prompt au CLI OpenClaw

Le worker ne passe plus le prompt dans les arguments du processus (`--message`). Ces arguments apparaissaient dans la commande que Python garde en mémoire et dans les exceptions de délai. Ils étaient aussi lisibles dans `/proc` jusqu'à ce que le CLI réécrive son titre de processus, et ils étaient limités par le noyau à 128 Kio. Le prompt passe désormais par `--message-file`, l'option native du binaire épinglé (`prompt_transport.py`) :

- **Emplacement.** Aucune variable d'environnement n'est crue : ni `XDG_RUNTIME_DIR` ni `TMPDIR`. Le parent est le répertoire runtime standard `/run/user/<uid>`, seulement s'il est un point de montage tmpfs (mémoire seule, créé par systemd-logind, vidé à la fermeture de la dernière session ou au redémarrage) appartenant à l'utilisateur et fermé aux autres. À défaut, le parent est `/tmp`, avec bit sticky : tmpfs sous Fedora, privé par service sous le `PrivateTmp=true` de l'unité atelier, purgé par systemd-tmpfiles. Sinon, refus. Le chemin est ouvert composant par composant depuis `/`, sans suivre aucun lien. Chaque composant doit appartenir à root ou à l'utilisateur et n'être modifiable par aucun autre compte, sauf s'il a le bit sticky. Un lien symbolique intermédiaire, un parent modifiable par un autre compte ou un répertoire runtime qui n'est pas un tmpfs entraîne le repli ou le refus. Aucun de ces emplacements n'est dans les sauvegardes, qui couvrent `state/`.
- **Création.** Sous ce parent, un dossier est réservé au transport : `clawfedora-prompts` (sous `/tmp` : `clawfedora-prompts-<uid>`), appartenant à l'utilisateur, en `0700`. S'il a été pris ou affaibli par un autre compte (lien, autre propriétaire, droits ouverts), l'appel est refusé sans rien écrire. Ce serait un déni de service, jamais une divulgation. Chaque appel y crée son dossier, au nom aléatoire et par `mkdir` exclusif, en `0700`, puis le fichier `message.txt` avec `O_EXCL | O_NOFOLLOW`, en `0600` indépendamment de l'umask. Toutes les opérations suivantes passent par des descripteurs de dossier, jamais par un chemin résolu de nouveau. Aucune variable d'environnement ne porte le prompt.
- Le fichier contient exactement le prompt en UTF-8. OpenClaw le lit une seule fois dans le processus CLI, avant d'envoyer le tour au Gateway, et le Gateway le transmet au modèle exactement comme avec `--message`. Dans les deux cas, le Gateway retire les espaces extérieurs et ajoute son propre contexte (horodatage, session). Cette équivalence est vérifiée sur le binaire réel. Sont refusés avant tout lancement les prompts qu'OpenClaw altérerait ou refuserait : vide, U+FEFF initial (retiré par OpenClaw), texte non encodable, plus de 4 Mio. Les budgets ne changent pas : un prompt qui dépasse le contexte de 32K jetons reste refusé par le Gateway, sans appel au modèle.
- Si le fichier ne peut pas être préparé, aucun processus n'est lancé et il n'y a pas de repli vers `--message` : c'est une erreur ordinaire avant lancement, avec la politique bornée de deux tentatives. Une fois le tour lancé, les règles ci-dessus s'appliquent sans changement (délai : `STOPPED_UNCERTAIN`).
- Le dossier de l'appel est supprimé dès que le CLI a rendu la main : fin normale, troncature, erreur, délai, exception ou interruption Python. Il l'est aussi quand la préparation elle-même est interrompue, `KeyboardInterrupt` compris ; l'interruption est alors relancée telle quelle. Un échec de suppression est journalisé sans contenu ; il ne remplace jamais l'erreur du tour et ne fait pas rejouer un tour réussi.
- Un arrêt non intercepté (SIGKILL, SIGTERM du service sans gestionnaire, coupure de courant) peut laisser un dossier privé dans le dossier réservé. L'appel suivant le supprime, **uniquement dans le dossier réservé** et sous toutes ces conditions : nom d'appel, propriétaire, mode `0700`, contenu limité à `message.txt`, plus d'une minute d'existence, aucun verrou actif. Le verrou est libéré par le noyau à la mort de son détenteur : un dossier encore utilisé par une autre invocation n'est jamais supprimé. Rien n'est supprimé hors de ce dossier, et un lien qui s'y trouverait n'est jamais suivi. Sous `/run/user/<uid>` ou un `/tmp` en tmpfs, tout disparaît de toute façon au redémarrage.

**Limites.** Un processus du même utilisateur ou root peut lire le fichier pendant le tour : la protection supprime l'exposition supplémentaire liée au transport, pas toute observation locale. OpenClaw conserve normalement la conversation dans ses propres fichiers de session ; ce mécanisme ne la supprime pas. Les discussions en flux et le préflight SSE passent par HTTP et ne sont pas concernés.

## Références de modèles

- [Qwen 3.5 9B sur Ollama](https://ollama.com/library/qwen3.5)
- [Ornith 1.5 9B sur Ollama](https://ollama.com/library/ornith-1.5)
- [Ornith 1.5 9B — fiche et benchmarks de l'éditeur](https://huggingface.co/ornith-ai/Ornith-1.5-9B)
