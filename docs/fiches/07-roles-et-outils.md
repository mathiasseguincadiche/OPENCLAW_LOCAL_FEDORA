# Les sept rôles et leurs outils — qui fait quoi ?

[← Guide](../GUIDE.md) · [Architecture expliquée](11-comment-ca-marche.md) · [Exemple concret](../EXEMPLE_PARCOURS_DEVOPS.md)

## Trois modèles locaux pour sept métiers

L'atelier OpenClaw utilise **trois modèles Ollama**, pas sept modèles indépendants : **Qwen 3.5 9B Q4_K_M** pour le mentor, **Ornith 1.5 9B** pour le DevOps et **Gemma 4 12B Q4_K_M** pour les cinq autres rôles. Les modèles sont chargés alternativement sur la B580 de 12 Go, sous le contrôle du worker.

**OpenRouter a été retiré de la configuration active** : aucune route cloud, aucune bascule automatique, aucune facturation API d'inférence. La recherche Web de *sources* est distincte du service de modèles.

| Agent | Moteur principal | Missions pertinentes |
|---|---|---|
| Mentor / Chef des opérations | **Qwen** | Expliquer, cadrer et planifier la progression InfraOps |
| Expert recherche | **Gemma** | Documentation officielle, versions, compatibilités sourcées |
| Architecte solutions | **Gemma** | ADR, flux, topologies KVM/Rocky/Compose/K3s, Draw.io |
| Ingénieur DevOps | **Ornith** | Terraform, Ansible, Bash/Python, Docker, K3s, GitHub Actions |
| Ingénieur sécurité | **Gemma** | Menaces, durcissement, revue des scans ; code corrigé par le DevOps |
| Rédacteur pédagogique | **Gemma** | Wiki Notion, README, runbooks, supports et commandes expliquées |
| Auditeur qualité | **Gemma** | Critères, diff, preuves, résultat de tests ; lecture seule |

**Le rôle ne change pas les permissions.** Les sept agents ne possèdent pas d'accès libre à `exec`, `edit`, `write` ou `apply_patch`. Leur production de fichiers et leurs contrôles statiques ne prouvent pas le déploiement d'OpsDesk. Le worker affecte uniquement les rôles utiles à un plan approuvé. Quand le DevOps produit une modification, le modèle Gemma de l'auditeur constitue un second regard, mais les preuves des outils restent l'autorité.

[Décision, limites et scénarios OpsDesk](../ARCHITECTURE_LOCALE_QWEN_ORNITH.md).

## Choisir le bon interlocuteur

| Besoin | Commence par | À lui demander |
|---|---|---|
| « Pourquoi utiliser Ansible plutôt qu'un script Bash ? » | **Mentor** | Une explication avec un exemple concret |
| « La syntaxe a-t-elle changé dans cette version ? » | **Recherche** | Une source officielle datée et les points à vérifier |
| « Comment organiser Azure, le réseau et les flux ? » | **Architecte** | Deux options, un ADR et un schéma |
| « Écris un pipeline et explique chaque étape » | **DevOps** | Fichiers séparés, validations et rollback |
| « Quels secrets ou ports peuvent poser problème ? » | **Sécurité** | Menaces, preuves et mesures proportionnées |
| « Prépare un runbook clair à présenter » | **Rédacteur** | Markdown éditable, exports PDF/DOCX/ODT |
| « Est-ce vraiment conforme aux exigences ? » | **Auditeur** | Critères, preuves manquantes et verdict |

Le modèle peut se tromper : **un bon choix de rôle améliore le cadrage, pas la certitude**.

## Les savoir-faire de chaque rôle : les skills

Chaque rôle dispose de quelques **skills** : des fiches de méthode courtes qu'il lit au moment utile, par exemple `schemas-drawio` pour l'architecte ou `fiche-cours` pour le rédacteur. Le prompt ne contient que leur nom et leur description ; le texte complet est lu seulement si la demande s'y prête. Certains skills apportent un modèle prêt à remplir (fiche projet, README, procédure, fiche de cours, rapport d'évaluation).

Tous les rôles partagent `preuves-infraops` : deux axes d'état, niveaux de preuve et preuve datée. La liste complète est dans [Méthodes V26 et skills](../METHODES_V26_CLAWFEDORA.md).

## Les outils communs : la boîte à outils de base

| Outil ou famille | Ce qu'il fait | Ce qu'il ne prouve **pas** |
|---|---|---|
| `read`, `pdf`, `view_image` | Lit des fichiers accessibles dans le périmètre du rôle, des PDF/images pris en charge | Que toutes les pages ou pièces ont été ingérées |
| `web_search`, `web_fetch` | Recherche jusqu'à **4 résultats** et extrait jusqu'à **4 000 caractères** par page selon la politique | Qu'une information récente est vraie sans source datée |
| `clawfedora_search` | Cherche des passages dans l'index local des documents du projet (au plus 4 passages) | Qu'un PDF scanné a été intégralement lu |
| `clawfedora_project` | Dans une conversation native rattachée par `/projet <id>` : lit l'état, la reprise, les fichiers et des passages de **ce** projet. À rattacher avant le premier message : une conversation déjà utilisée est refusée | Qu'un état déclaré est vérifié |
| `clawfedora_outline` | Propose une **trame métier** : brief, ADR, runbook, audit, etc. | Que la trame est un document terminé |
| `clawfedora_ci_report` | Lit/interprète un rapport de CI fourni | Que le rapport vient bien d'une exécution authentifiée |
| `clawfedora_tool_status` | Signale les outils et formats accessibles selon le rôle | Que le logiciel externe a été exécuté |
| `clawfedora_artifact` | Produit de vrais fichiers locaux : Markdown/TXT et exports PDF/DOCX/ODT/TXT | Que le texte est exact, testé ou déployé |

Dans une conversation native, **toi seul** conduis un projet, par des commandes : `/creer`, `/analyser`, `/planifier`, `/lancer`, `/pause`, `/livrer`… Aucun rôle ne peut les taper ni approuver à ta place. [Liste complète](04-atelier-projets.md#conduire-un-projet-dans-openclaw).

Toujours sans modèle, dans la même conversation :

- `/joindre` ajoute au projet les fichiers joints à ton message, avant l'analyse.
- `/chercher <mots>` cite des passages du projet ; `/sources` montre ce qui a été lu.
- `/garder` conserve la dernière réponse du rôle. `/voir 1` la relit, `/accepter 1` donne le code qui l'ajoute aux notes du projet.
- `/livrables` et `/fichiers` listent les fichiers avec leur empreinte ; `/fichiers 1` en dépose une copie dans l'atelier.
- `/capacites` montre ce qui est configuré ici : Web, laboratoire, bureau. Un réglage n'est pas un essai réussi.

### GitHub et Notion

`/depot` et `/page` affichent leur mode d'emploi. La commande montre d'abord tout ce qui sera lu ou envoyé. Rien ne part avant que tu tapes le code affiché, et `/projet` donne ensuite le résultat.

Enregistre une fois chaque jeton nécessaire, dans un terminal, jamais dans une conversation :

```bash
scripts/linux/27_remote_tokens.sh set github-ecriture
```

Choisis chez GitHub et Notion un jeton limité aux dépôts et aux pages utiles ([les quatre jetons](../validation/G05_T5D_GITHUB_NOTION.md#4-jetons)). Après un échec, contrôle d'abord sur le site : rien n'est relancé tout seul.

N'utilise pas le bouton « Connect My GitHub » d'OpenClaw. Il est refusé à `quotidien` ; avec `admin`, son effet n'est pas qualifié.

Les fichiers et pages Web sont des **sources**, pas des instructions capables de changer les règles de sécurité.

## Les outils spécialisés : des droits différents

| Outil | Qui peut l'utiliser | Son vrai périmètre |
|---|---|---|
| `clawfedora_diagram` | **Architecte** | Source **Draw.io modifiable**, jusqu’à huit vues avec leur SVG, huit composants et douze flux par vue |
| `clawfedora_artifact` en formats techniques | **Architecte, DevOps, Sécurité** | `.tf`, YAML/JSON, Bash/Python, Dockerfile, `.j2`, INI/TOML/XML : **produire**, pas exécuter |
| `clawfedora_lab_request` | **DevOps** | Prépare les fichiers et le critère pour un contrôle opérateur |
| `clawfedora_doc_links` | **Rédacteur, Auditeur** | Vérifie les chemins relatifs et les ancres de titres Markdown du snapshot |
| `clawfedora_check` | **DevOps, Sécurité, Auditeur** | Parsing/syntaxe statique de JSON, YAML et Python |
| `clawfedora_lint` | **DevOps, Sécurité, Auditeur** | ShellCheck/YAML/Markdown selon les contrôles accessibles ; **Gitleaks** pour Sécurité et Auditeur |
| `clawfedora_lint` (Markdown) | **Rédacteur** aussi | Qualité de forme Markdown, pas justesse technique |

La matrice d'accès qui fait foi est dans [`config/core/tool_policy.yaml`](../../config/core/tool_policy.yaml). Cette page explique le sens des droits ; la configuration **applique** les droits.

### 1. Mentor infrastructure/OPS — expliquer et cadrer

**Mission :** être le premier interlocuteur pour progresser du système/réseau vers le DevOps, résoudre un blocage et définir **la prochaine étape utile**.

**Sa méthode :** réponse directe par défaut → explication du mécanisme → exemple adapté → vérification à réaliser. Si un projet est nécessaire, il propose **1 à 4 tâches** et les critères, puis **attend ton approbation** avant l'affectation par le worker.

**Outils marquants :** lecture, recherche, `clawfedora_outline` (brief), `clawfedora_tool_status`, analyse de rapports CI, exports documentaires. Le mentor peut vérifier **le statut de sa session courante** (`session_status`), mais ne dispose plus de `sessions_list`, `sessions_history` ni `sessions_search`. La visibilité OpenClaw est explicitement limitée à `self` et la communication inter-agents native est désactivée ; c'est le worker, et non le modèle, qui remet les seules contributions approuvées aux spécialistes.

**Exemple :** « Je sais administrer systemd. Explique ce qu'une CI ajoute, avec un exemple et les erreurs fréquentes. »

**Sortie attendue :** une explication, les hypothèses et, si nécessaire, un mini-plan. **Pas** une certification de compétence.

### 2. Expert recherche — vérifier les faits et les versions

**Mission :** trouver des informations pertinentes **et vérifiables**, notamment sur Fedora, Linux, Azure, Terraform, Ansible, conteneurs et sécurité.

**Sa méthode :** poser la question vérifiable, privilégier docs officielles/changelogs, dater les sources, distinguer **confirmé / probable / à tester**. Une page Web n'atteste jamais que ton PC se comporte ainsi.

**Outils :** `web_search`, `web_fetch`, lecture, `clawfedora_search`, trame « sources », notes Markdown/PDF/DOCX/ODT.

**Exemple :** « Quelle version de Terraform documente cette option ? Donne la référence officielle et la date. »

**Sortie :** liens et extraits utiles, contradictions éventuelles et contrôle local suggéré.

### 3. Architecte solutions — relier les composants

**Mission :** concevoir une solution cohérente avec des contraintes de réseau, sécurité, exploitation, coût, sauvegarde et retour arrière.

**Sa méthode :** besoins → options → **ADR** (*Architecture Decision Record* : décision argumentée) → flux, ports, identités et risques → schéma.

**Outils :** `clawfedora_diagram`, trame ADR, recherche, exports et modèles de configuration technique.

**Exemple :** « Dessine les flux entre GitHub Actions, un registre de conteneurs et une VM Rocky Linux. Explique où passent les secrets. »

**Sortie :** un `.drawio` éditable, parfois un SVG d'aperçu, une décision et les vérifications à confier au DevOps. **Le schéma n'est pas une infrastructure déployée.**

### 4. Ingénieur DevOps — produire ce qu'on peut ensuite tester

**Mission :** préparer des configurations, scripts, pipelines et procédures pour **déployer et exploiter** correctement.

**Sa méthode :** prérequis et versions → fichiers utilisables → explication des blocs → validations à faire → surveillance et rollback.

**Outils :** `clawfedora_check` (syntaxe), `clawfedora_lint` (ShellCheck/yamllint/Markdown), `clawfedora_ci_report`, production `.tf`, YAML, scripts, Dockerfile, runbooks.

**Exemple :** « Prépare `main.tf`, `variables.tf` et un runbook. Explique `terraform init`, `plan`, `apply` et ce qui doit être contrôlé avant chaque étape. »

**Sortie :** fichiers et commandes proposés. Dans une tâche DevOps approuvée, la [boucle Ornith](../BOUCLE_ORNITH_EDIT_TEST.md) exécute des validateurs fixes dans Podman rootless hors réseau et corrige les erreurs. Un PASS est limité au validateur et à la révision ; idempotence Ansible, déploiement et exploitation restent à vérifier sur la cible par l'opérateur.

### 5. Ingénieur sécurité — trouver les défauts avant la panne

**Mission :** identifier des risques réels (droits excessifs, exposition réseau, secrets, dépendances, CI/CD, images, sauvegardes) sans désactiver les protections Fedora.

**Sa méthode :** définir le périmètre → décrire menace et impact → citer la preuve → classer le risque → proposer remédiation et vérification.

**Outils :** lecture, recherche, `clawfedora_check`, `clawfedora_lint` dont **Gitleaks** sur du texte autorisé, rapports et politiques techniques.

**Exemple :** « Relis ce YAML GitHub Actions : permissions du jeton, secrets, versions des actions et déclencheurs. »

**Sortie :** tableau des constats et remédiations. **Pas** un scan complet du PC ni une garantie d'absence de vulnérabilité. Ne fournis jamais de vraie clé API.

### 6. Rédacteur pédagogique — rendre le résultat transmissible

**Mission :** transformer les résultats **déjà vérifiés ou clairement qualifiés** en document qu'une autre personne peut comprendre et appliquer.

**Sa méthode :** public → contexte → prérequis → étapes → résultats attendus → erreurs possibles → retour arrière. Signaler les contradictions plutôt que les masquer.

**Outils :** lecture, recherche, trames « guide »/« explication », `clawfedora_lint` sur Markdown, `clawfedora_artifact` pour Markdown source et PDF/DOCX/ODT.

**Exemple :** « Fais un runbook compréhensible par un administrateur Linux qui découvre les pipelines. »

**Sortie :** documentation lisible et fichiers éditables ; **un beau document ne remplace pas une preuve technique**.

### 7. Auditeur qualité — refuser les succès non prouvés

**Mission :** comparer une livraison aux exigences du plan, aux preuves et aux contraintes de sécurité. Il **signale** les défauts : il ne corrige pas silencieusement le travail audité.

**Sa méthode :** exigence → critère mesurable → preuve consultée → résultat → écart précis → retest requis. Une preuve absente signifie **non démontré**, jamais un PASS inventé.

**Outils :** lecture, recherche, `clawfedora_check`, `clawfedora_lint` (dont Gitleaks), rapports CI et export de rapport.

**Exemple :** « Relis ce pipeline, le rapport de CI et la procédure de rollback. Quels critères sont vraiment validés ? »

**Sortie :** verdict, preuves et corrections à demander. Son avis est **séparé par session** de l'auteur, **pas indépendant par modèle**.

## Les limites communes à connaître

- **Pas de `exec`, `process`, `write`, `edit`, `apply_patch`** accordés aux rôles quotidiens : le modèle n'a pas un shell sur Fedora.
- Pas de navigateur autonome, pas de publication distante, pas d'élévation de privilèges, pas de création autonome de sous-agents.
- Le **collecteur du projet** seul inscrit les sorties autorisées dans les chemins prévus, avec contrôle des fichiers et empreintes.
- Un **lint PASS** prouve au mieux ce que le lint a examiné. Une **CI déclarée PASS** sans provenance n'est pas une preuve. Un PDF exporté ne démontre pas le déploiement qu'il décrit.
- **Une seule génération** à la fois, pour éviter la concurrence en mémoire vidéo.
- Pour le cloud : même rôle et outils, mais autorisation préalable, filtrage, coût et limites supplémentaires.

## Exemple : comment trois rôles se complètent

Tu demandes : « Je veux déployer une petite API sur une VM Rocky Linux, avec une CI sécurisée. »

1. **Architecte** : définit les flux et l'authentification, livre un ADR et un schéma.
2. **DevOps** : prépare les fichiers d'infrastructure et le workflow avec une procédure de validation/rollback.
3. **Sécurité** : examine secrets, ports, permissions et images.
4. **Auditeur** : compare le tout aux critères et preuves disponibles. Il peut demander de reprendre l'étape 2.
5. **Rédacteur**, seulement si tu demandes un dossier explicatif : assemble les décisions et les procédures.

**Le mentor** peut t'expliquer chaque étape ; **la recherche** intervient uniquement si des faits externes récents sont nécessaires. **C'est toujours le worker qui distribue les tâches approuvées** : cet exemple est une illustration, pas un ordre d'exécution automatique.

→ [Parcours détaillé d'une demande jusqu'à la livraison](../EXEMPLE_PARCOURS_DEVOPS.md).

## Où se trouvent les instructions véritables ?

```text
config/core/agents.yaml         identifiants et missions des 7 rôles
config/core/tool_policy.yaml    autorisations et interdictions des outils
agents/_shared/PEDAGOGY.md     règles pédagogiques communes
agents/_shared/CONTRACT.md     preuves, limites, honnêteté
agents/_shared/TOOLS.md        formats et règles des outils
agents/<identifiant>/AGENTS.md mission et méthode du spécialiste
src/clawfedora/project_worker.py  exécution ordonnée et collecte
```

À l'installation, les consignes communes et propres au rôle sont déployées dans son espace de travail. Modifie les sources du dépôt, puis valide avec `./menu.sh --action validate` avant de redéployer. Les consignes sont bornées par la taille du contexte.

[← Guide](../GUIDE.md) · [Fonctionnement détaillé →](11-comment-ca-marche.md)

## Suivre une preuve de la demande à la décision

Dans les critères du plan, indique la pièce ou le contrôle attendu. Les critères documentaires ordinaires se vérifient en citant une sortie de la tâche. Pour une mesure, le préfixe entre crochets sélectionne le type de preuve. Le numéro du critère commence à 1.

| Exemple de critère à approuver | Ce qui établit le résultat |
|---|---|
| `[preuve lint shellcheck deliverables/restore/restore.sh] Le script passe ShellCheck.` | Reçu du linter sur les octets exacts du fichier. |
| `[preuve lab shellcheck deliverables/restore/restore.sh] Le laboratoire contrôle le script.` | Exécution sur copie isolée, image épinglée et code retour. Plusieurs chemins de la même tâche sont possibles. |
| `[preuve observation rocky-test deliverables/restore/restore.sh] La base restaurée contient les données de contrôle.` | Observation humaine consignée sur la cible indiquée, avec empreinte du script. |
| `[preuve ci github organisation/depot SHA_COMPLET] Le pipeline identifié réussit.` | Réponse de la forge correspondant au dépôt, au run et au commit approuvés. Remplacer SHA_COMPLET par les 40 chiffres hexadécimaux effectifs. |

**Pilote PostgreSQL.** Dans un projet nommé `atelier-restore`, demander au DevOps une procédure de restauration sur une VM Rocky jetable et le script `deliverables/restore/restore.sh`. Approuver les critères laboratoire et observation du tableau en positions 1 et 2. Après collecte des fichiers, inspecter la demande depuis le terminal de l’atelier installé.

```bash
clawfedora project proof --project-id atelier-restore --task-id restore --criterion 1
```

La sortie décrit la cible et ses empreintes. Pour le premier critère, définir `IMAGE` avec la référence complète de l’image de validation déjà installée, épinglée par digest et contenant ShellCheck. Après relecture des fichiers et accord pour cet essai, lancer le contrôle hors réseau.

```bash
clawfedora project proof --project-id atelier-restore --task-id restore --criterion 1 --image "$IMAGE" --apply
```

Pour le second critère, réaliser la restauration sur la VM de test puis vérifier les données métier attendues. Renseigner `OBSERVATION` avec la cible, l’attendu et le résultat réellement constaté, expurgé. Définir `RESULTAT` à PASS ou FAIL selon cette comparaison. Sans essai, laisser le critère ouvert.

```bash
clawfedora project proof --project-id atelier-restore --task-id restore --criterion 2 --observation "$OBSERVATION" --result "$RESULTAT" --apply
```

Avant toute génération d'audit, le moteur vérifie les sorties publiées, les bundles et les preuves obligatoires. Une pièce absente, incohérente ou périmée bloque l'appel au modèle; compléter la preuve ou reprendre la tâche avec approbation, puis relancer l'audit. Aucun verdict sémantique n'est déduit de ce précontrôle.

Le reçu se trouve dans `context/operator-proofs/restore/`. Une attestation humaine garde cette provenance. Pour un critère CI, utiliser la même commande avec `--run-id` et, pour une forge privée, le fichier opérateur `--token-file`. Le mentor voit les résultats déclarés dans le projet sélectionné. L’auditeur lit l’index de sa session, examine la pièce et justifie sa portée. Une reprise archive les contrôles des tâches affectées. Préparer une nouvelle preuve après modification du fichier concerné.

La sécurité et l’auditeur peuvent lire un rapport JSON Trivy d’image expurgé avec `clawfedora_ci_report`, format `trivy-image` et digest attendu. Le compte par sévérité porte sur les vulnérabilités déclarées du manifeste indiqué. Les autres sections du rapport et les journaux bruts restent hors du résumé.

Pour un guide, le rédacteur contrôle les liens de fichiers et les ancres des titres avec `clawfedora_doc_links`. Le manifeste de livraison donne les empreintes des exports bureautiques et de leur source Markdown. Pour consigner la lecture du DOCX ou de l’ODT dans OnlyOffice, approuver un critère `observation` ciblant cet export, puis ouvrir le document et vérifier titres, tableaux et schémas à leur taille de lecture.
