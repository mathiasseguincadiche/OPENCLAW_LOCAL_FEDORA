# Comment ça marche — l'architecture expliquée simplement

[← Guide](../GUIDE.md) · [Les rôles et outils](07-roles-et-outils.md) · [Un exemple complet](../EXEMPLE_PARCOURS_DEVOPS.md)

## L'idée essentielle

Une demande adressée à un agent traverse quatre couches sur le poste Fedora.

1. **L’Atelier natif** reçoit la demande. Les pages de projet et les livrables se consultent dans l’interface.
2. **ClawFedora** contrôle la demande. Le contrôleur de discussion prépare le contexte et le worker orchestre les tâches de projet approuvées.
3. **OpenClaw et ses outils** appliquent les consignes et les permissions du rôle choisi.
4. **Ollama** exécute Qwen 3.5 9B pour le mentor, Ornith 1.5 9B pour le DevOps ou Gemma 4 12B pour les cinq autres rôles.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../diagrams/atelier-architecture-dark.svg">
  <img src="../diagrams/atelier-architecture.svg" alt="Flux local entre Atelier, ClawFedora, OpenClaw et Ollama. Interventions de l’opérateur et connexions possibles vers GitHub, Notion et le Web.">
</picture>

## Lire le schéma en moins d'une minute

- **Turquoise** suit le trajet d’une demande à un agent, du navigateur local jusqu’à Ollama.
- **Bleu** signale ce que fait l’opérateur. Il envoie la demande et valide les étapes sensibles, comme un plan de projet ou une publication.
- **Orange en pointillé** signale les connexions hors du poste. Les opérations GitHub et Notion sont explicites. Les agents accèdent aux outils de recherche et de consultation du Web en mode connecté.

L’inférence reste locale dans les deux modes Web. La réception sur la B580 du PC cible reste à faire. [Recherche Web privée ou connectée](../WEB_ACCESS_PRIVATE_MODE.md).

![Les sept rôles et leurs trois modèles locaux](../diagrams/atelier-roles.svg)

Sources éditables disponibles pour [l’architecture de l’Atelier](../diagrams/atelier-architecture.drawio) et [les sept rôles](../diagrams/atelier-roles.drawio). Les versions claire et sombre du schéma d’architecture présentent le même contenu.

Le [secrétariat documentaire](../SOCLE_EDITORIAL.md#secrétariat-documentaire) décrit le parcours du gabarit prévalidé jusqu’au fichier local, au dépôt GitHub ou à l’espace Notion.

## À quoi servent les composants ?

| Composant | Sa responsabilité | Sa limite importante |
|---|---|---|
| **Atelier natif** — `127.0.0.1:18890` | Discussions, Projets, GitHub et Notion dans une seule interface | Service personnel en boucle locale, pas un portail réseau |
| **Contrôleur de discussion** | Vérifier chaque appel, traiter les commandes `!`, préparer le contexte ; démarré en mémoire, sans jeton exposé au navigateur | Pas de shell, pas de choix arbitraire de modèle ou de projet |
| **Worker / moteur de projets** | Ordonnancer les tâches approuvées, appliquer le verrou, contrôler et collecter les sorties | Une seule génération à la fois |
| **OpenClaw** — Gateway `127.0.0.1:18789` | Charger les consignes et les outils du rôle ; appeler le modèle | `exec`, `write`, `edit`, sous-agents et navigateur refusés aux rôles |
| **Ollama** — `127.0.0.1:11434` | Exécuter Qwen 3.5 9B, Ornith 1.5 9B et Gemma 4 12B, un seul chargé à la fois | Débit, VRAM et contexte à mesurer sur la B580 |
| **Toolkit métier** | Recherche locale, trames, lint, fichiers et schémas Draw.io | Un contrôle statique n'est pas un test de déploiement |
| **Projet central** | Sources, index, plans, preuves, exports et décisions approuvées | Les sources deviennent immuables après l'analyse |

Les ports écoutent **en boucle locale** : ce dépôt n'ouvre aucun accès depuis une autre machine.

### Sans l'Atelier (en préparation)

```text
Toi → navigateur → relais local → Gateway OpenClaw → porte d'inférence → Ollama
Toi → terminal ────────────────→ Gateway OpenClaw → porte d'inférence → Ollama
```

- **Le relais** donne deux adresses au navigateur : `quotidien`, sans droit de réglage, et `admin`.
- **L'admission** contrôle chaque question avant tout calcul : verrou libre, rôle et modèle prévus.
- **La porte** refuse toute génération qui n'a pas été admise. Une seule à la fois.
- **Tes commandes** en `/` ne passent par aucun modèle. Le worker et les projets restent les mêmes.

Démontré avec des données fictives et des réponses de modèle simulées, jamais encore sur le PC : [ce qui est prouvé et ce qui manque](../validation/G05_T7_CONSOLIDATION.md).

## Parcours n° 1 : « Explique-moi ce fichier Terraform »

```text
Opérateur → Atelier natif → Contrôleur → OpenClaw (rôle DevOps)
                                              ↓
                                      Ollama / Ornith 1.5 9B
                                              ↓
                          Explication → Contrôleur → Atelier natif
```

1. Dans l'espace Discussions, choisir **Ingénieur DevOps** et poser la question.
2. Le contrôleur vérifie la demande, limite l'historique et prend le **verrou d'inférence**.
3. OpenClaw ajoute les consignes du rôle et les outils qui lui sont permis.
4. Ornith rédige. Si un outil vérifie un fichier YAML, le résultat reste un **contrôle de syntaxe**, pas un essai sur une infrastructure.
5. La réponse revient dans la discussion. Elle s'affiche en bloc : le streaming natif n'existe qu'en canary, pour le mentor sans projet.

**Important :** lire un code source n'autorise pas son exécution. Un fichier produit reste à relire.

## Parcours n° 2 : « Prépare un petit déploiement complet »

```text
Besoin + sources
    ↓
Création du projet (INTAKE_READY)
    ↓
Analyse → questions si besoin → plan de 1 à 4 tâches
    ↓                   accord humain
Tâche Architecte → Tâche DevOps → Tâche Sécurité / Rédacteur si utiles
    ↓
Validation des critères → Audit indépendant de session
    ↓                      corrections si nécessaire
Paquet de livraison → accord humain → COMPLETE
```

**Pourquoi cet ordre ?** L'architecte décrit les flux, le DevOps fournit les fichiers et la méthode de test, la sécurité examine les risques, puis l'auditeur vérifie **preuves et critères**. Ce n'est **qu'un exemple** : le plan peut attribuer les tâches autrement. Le moteur suit les dépendances approuvées, pas un ordre imposé.

### Où vont les fichiers ?

- **Intake / sources :** documents d'origine reçus et vérifiés. Une fois analysés, ils ne peuvent plus être remplacés silencieusement.
- **Contexte :** analyse, plan, décisions humaines et index local pour retrouver des passages. [Détails et limites](../RECHERCHE_LOCALE_SOURCES.md).
- **Espaces de travail des rôles :** copies et résultats temporaires, distincts de la source de vérité.
- **Collecteur :** vérifie extensions, chemins attendus, limites, empreintes et entrées protégées avant d'accepter une sortie.
- **Livrables et preuves :** fichiers validés ou contrôles consignés dans le projet central. Un PDF n'est pas une preuve de déploiement.

Les états exacts sont configurés dans `config/core/orchestration_policy.yaml` :

```text
INTAKE_READY → ANALYZED ──→ PLANNED → ASSIGNED → IN_PROGRESS
                   │                                 │
                   └→ CLARIFICATION_REQUIRED          ↓
                       → ANALYZED                VALIDATING ↔ IN_PROGRESS
                                                      ↓
                                              REVIEW ↔ IN_PROGRESS
                                                      ↓
                                            PACKAGING → COMPLETE
```

Les retours vers `IN_PROGRESS` sont des corrections, pas une validation forcée. Une livraison nécessite une approbation humaine. Le mode guidé n'est activé **que si l'apprenant l'a choisi**.

## Pourquoi une seule génération à la fois ?

La B580 possède **12 Go de VRAM**. Plusieurs générations simultanées satureraient la carte ou allongeraient fortement les délais. Les discussions, les tâches de projet et les opérations sensibles partagent donc un **verrou d'inférence** : une demande concurrente reçoit « occupé », et les consultations d'état restent accessibles.

Cette règle protège la capacité ; elle ne prouve pas qu'un contexte de 32K tient dans la VRAM. [Mesurer la machine](02-premier-essai.md).

## Les contrôles de sécurité, en langage courant

| Protection | Pourquoi elle existe |
|---|---|
| **SELinux en mode Enforcing** | Limiter ce qu'un processus compromis pourrait toucher |
| **Boucle locale `127.0.0.1`** | Ne pas publier les API sur le réseau domestique |
| **Pas de shell pour les rôles** | Une instruction erronée ou malveillante ne peut pas lancer `rm` ou `terraform apply` sur l'hôte |
| **Approbation indépendante du modèle** | Une phrase cachée dans un PDF ou une réponse ne peut pas signer une étape à la place de l'opérateur |
| **Aucune route cloud** | Aucune conversation ni note n'est envoyée à un modèle distant, même en cas d'échec local |
| **Collecte contrôlée** | Protéger les sources et ne publier que les fichiers attendus |
| **Audit en session distincte** | Distinguer un résultat plausible d'une conformité démontrée |

La recherche Web de sources reste possible ; le [mode Web privé](../WEB_ACCESS_PRIVATE_MODE.md) la coupe. Les tests automatiques mesurent le code et les contrats du dépôt ; ils ne démontrent pas la protection effective du poste contre toutes les attaques.

## Le dépôt : où regarder sans se perdre

```text
README.md                    carte de visite du projet
docs/GUIDE.md                parcours de découverte
docs/fiches/                 modes d'emploi par sujet
docs/diagrams/               schémas : sources Draw.io et aperçus SVG
agents/<rôle>/               consignes propres à chaque rôle
agents/_shared/              pédagogie, outils et règles communes
config/                      modèles, ports, droits, états et limites
plugins/                     outils métiers des rôles (toolkit OpenClaw)
src/clawfedora/              moteur de projets, Atelier natif et intégrations
scripts/linux/               installation et entretien
tests/                       tests du code et des garde-fous
STATUS.md                    vérifié / restant à vérifier
```

### Les fichiers de configuration les plus utiles

| Modifier / consulter | Où |
|---|---|
| Missions et identifiants | `config/core/agents.yaml` |
| Outils autorisés | `config/core/tool_policy.yaml` |
| Modèle de chaque rôle | `config/core/agents.yaml`, `config/model_catalog.yaml` |
| États et dépendances des tâches | `config/core/orchestration_policy.yaml` |
| Recherche Web et documents | `config/core/web_policy.yaml`, `config/core/knowledge_policy.yaml` |

**Ne pas modifier directement la configuration générée d'OpenClaw.** Changer les sources versionnées du dépôt, exécuter `./menu.sh --action validate`, puis appliquer avec les scripts prévus.

## Ce qui est codé ≠ ce qui est qualifié

Les tests automatiques contrôlent le code Python, Ruff, mypy, ShellCheck, des intégrations simulées et la configuration acceptée par OpenClaw. **Ils ne remplacent pas** les essais sur Fedora, sur la B580, dans le navigateur réel, avec le microphone ou sur les comptes GitHub et Notion.

→ [État factuel](../../STATUS.md) · [Recette globale](../RECETTE_GLOBALE.md) · [Décision de modèles](../DECISION_MODELE.md)

[← Guide](../GUIDE.md) · [Rôles et outils →](07-roles-et-outils.md)
