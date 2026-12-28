<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" alt="Atelier IA local — Infrastructure & Ops : sept agents OpenClaw, trois modèles Ollama, aucun modèle cloud. Fedora 45, Intel Arc B580 12 Go, qualification sur le PC à venir." width="100%">
</picture>

# Atelier IA local — Infrastructure & Ops

**Un atelier IA personnel pour préparer, auditer et documenter des projets d'infrastructure sur Fedora, sans envoyer de données à un modèle distant.**

[En une minute](#en-une-minute) · [Architecture](#architecture) · [Secrétariat documentaire](#secrétariat-documentaire) · [Démarrage](#démarrage-rapide) · [État et preuves](#état-et-preuves) · [Documentation](#documentation)

[![CI](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/ci.yml)
[![CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/codeql.yml)

> [!IMPORTANT]
> **Qualification en cours : le PC cible reste à valider.** Le code est testé en CI, mais l'atelier n'a pas encore tourné sur le PC. Statut actuel : `NOT_END_TO_END_QUALIFIED`.

## En une minute

- **Besoin** : apprendre et pratiquer l'InfraOps avec une IA, sans payer d'API ni exposer ses notes.
- **Réponse** : sept rôles OpenClaw (mentor, recherche, architecte, DevOps, sécurité, rédacteur, auditeur) servis par trois modèles locaux. Un worker impose un plan approuvé, des permissions par rôle et des preuves.
- **Compétences mises en œuvre** : Linux Fedora, systemd, Podman, Python, GitHub Actions, dépendances verrouillées par empreintes SHA-256, moindre privilège.

**Ce que l'atelier permet**

- Discuter et apprendre : poser une question ou analyser de petits fichiers sans créer de projet.
- Préparer une infrastructure : architectures, configurations, scripts, runbooks et points de contrôle.
- Mener un projet : sources, plan, tâches, approbations humaines et livrables conservés.
- Produire et vérifier des livrables Word, OpenDocument, PDF, PowerPoint, Excel et Draw.io, ainsi que de la documentation pour GitHub et Notion.

## Architecture

Pour une demande à un agent, l’Atelier natif passe par les contrôles de ClawFedora, puis OpenClaw appelle le modèle local dans Ollama. Les projets et les livrables se consultent directement dans l’Atelier. L’opérateur approuve les étapes qui le nécessitent.

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/atelier-architecture-dark.svg"><img src="docs/diagrams/atelier-architecture.svg" alt="Sur Fedora, l’Atelier, ClawFedora, OpenClaw et Ollama traitent les demandes aux agents. Les approbations de l’opérateur sont indiquées séparément. Des flèches en pointillé signalent les connexions possibles vers GitHub, Notion et les outils Web." width="100%"></picture></p>

| Rôle | Modèle local | Mission |
| --- | --- | --- |
| Mentor infrastructure/OPS | Qwen 3.5 9B | Expliquer, cadrer, planifier |
| Ingénieur DevOps | Ornith 1.5 9B | Terraform, Ansible, conteneurs, CI/CD, scripts |
| Expert recherche | Gemma 4 12B | Sources officielles, versions, compatibilités |
| Architecte solutions | Gemma 4 12B | Flux, ADR, schémas |
| Ingénieur sécurité | Gemma 4 12B | Risques, durcissement, revue des scans |
| Rédacteur pédagogique | Gemma 4 12B | README, wiki Notion, runbooks |
| Auditeur qualité | Gemma 4 12B | Critères, preuves, lecture seule |

Un seul modèle est chargé à la fois sur les 12 Go de la carte. Détail des composants, des ports et des permissions : [comment ça marche](docs/fiches/11-comment-ca-marche.md). Choix des modèles : [décision de modèles](docs/DECISION_MODELE.md). Source éditable du schéma : [`atelier-architecture.drawio`](docs/diagrams/atelier-architecture.drawio).

## Secrétariat documentaire

L’Atelier part du besoin, du public et du support pour choisir un gabarit prévalidé par l’opérateur. Il applique les règles du support à la rédaction, à la structure et au rendu. Les fichiers sont produits sur le poste. Les opérations de création ou de publication en ligne passent par l’approbation de l’opérateur.

![Parcours documentaire pour les fichiers Word, OpenDocument, PDF, PowerPoint et Excel, ainsi que les dépôts GitHub et les espaces Notion](docs/diagrams/secretariat-documentaire.svg)

Le [socle éditorial](docs/SOCLE_EDITORIAL.md#secrétariat-documentaire) détaille les gabarits et les règles par support. [Source éditable du schéma](docs/diagrams/secretariat-documentaire.drawio).

## Démarrage rapide

**Prérequis** : Fedora 45 Workstation, Intel Arc B580 12 Go, 48 Go de RAM, un second disque EXT4 monté sur `/data`. Fedora est le système hôte du projet IA ; l'Atelier natif se lance comme service utilisateur. Aucune installation de Rocky Linux n'est nécessaire. Les données vivent dans `/data/IA/Openclaw/`.

```bash
# 1. Facultatif, depuis une session Live USB : observe le matériel sans rien installer
bash scripts/linux/16_live_usb_preflight.sh

# 2. Sur Fedora installé : suivre le guide d'installation (lien ci-dessous)

# 3. Après installation, depuis le dossier du dépôt : contrôle rapide des trois modèles
./menu.sh --action quick-check
```

**Résultat attendu** : chaque contrôle affiche `PASS`, puis la ligne `RECEPTION=READY_FOR_FIRST_PROJECT` apparaît. L'Atelier s'ouvre alors sur `http://127.0.0.1:18890`.

Guides : [installation sur Fedora 45](docs/INSTALLATION_SIMPLE_FEDORA45.md) · [essai en Live USB](docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md) · [découverte](docs/GUIDE.md).

L'Atelier natif est l'interface par défaut : chat et projets. L'usage quotidien d'[OpenClaw seul](docs/fiches/03-discuter.md#discuter-dans-openclaw) est facultatif : développé et répété, pas encore essayé sur le PC.

## État et preuves

**Programme de préparation et de réception : [ClawFedora Excellence](docs/PROGRAMME_CLAWFEDORA_EXCELLENCE.md).** Le programme E00–E13 vise une autonomie utile, une recherche approfondie et des livrables vérifiés pour l'InfraOps. Les objectifs ne sont pas des capacités déjà réceptionnées. Le logiciel est terminé et qualifié d'abord ; E00 reprend ensuite C11/C12 sur le PC, en dernière phase.

| Élément | Avancement | Contrôle | Preuve |
| --- | --- | --- | --- |
| Agents, worker et contrôles | Réalisé | Vérifié en CI sur données synthétiques | [Recette globale](docs/RECETTE_GLOBALE.md) |
| Recette logicielle globale | Réalisé | Vérifié en CI sur la référence datée | [STATUS : SHA testé, résultats et limites](STATUS.md) |
| Installation sur Fedora 45 | Procédure et scripts intégrés ; installation physique à faire | Non vérifié sur le PC | [Guide](docs/INSTALLATION_SIMPLE_FEDORA45.md) |
| Mesures sur la B580 (VRAM, débit, contexte) | Prévu | Non vérifié | [Qualification](docs/EXCELLENCE_NATIVE_QUALIFICATION.md) |
| Qualité des réponses par rôle | Prévu | Non vérifié | [Évaluation](docs/EVALUATION_PEDAGOGIE.md) |

Une CI réussie prouve le code sur la révision testée ; elle ne prouve ni le fonctionnement sur le PC, ni la qualité des réponses.

Les treize défauts relevés par l'[audit du 27 octobre](docs/AUDIT_SOURCE_2026_10_27.md) sont corrigés et couverts par des tests de régression.

## Sécurité en bref

- Le Gateway OpenClaw et Ollama écoutent uniquement en local (`127.0.0.1`).
- Aucun agent ne dispose d'un shell, d'une écriture libre ou d'un droit d'administration.
- Aucun repli vers un modèle cloud, même en cas d'échec.
- SELinux reste en mode Enforcing.

Les outils de recherche Web consultent Internet pour récupérer des sources ; le [mode Web privé](docs/WEB_ACCESS_PRIVATE_MODE.md) les désactive dans la configuration ; l'absence de trafic réel reste à vérifier. Signaler une faille : [SECURITY.md](SECURITY.md).

## Documentation

| Besoin | Document |
| --- | --- |
| Prendre en main | [Guide de découverte](docs/GUIDE.md) |
| Discuter et lancer un projet | [Discussions](docs/fiches/03-discuter.md) · [Projets](docs/fiches/04-atelier-projets.md) |
| Suivre les conséquences d’un changement | [Dossier de changement, missions de mise à jour et publications suivies](docs/G11_CHANGEMENT.md) |
| Comprendre les rôles | [Rôles et outils](docs/fiches/07-roles-et-outils.md) |
| Dépanner | [Dépannage](docs/fiches/10-depanner.md) |
| Rédiger un livrable | [Socle éditorial](docs/SOCLE_EDITORIAL.md) |
| Versions, contrats et outils | [Références techniques](docs/reference/README.md) |
| Vérifier et réceptionner | [Validation et preuves](docs/validation/README.md) |
| Trouver un document | [Sommaire complet](docs/README.md) |

## Limites connues

- Pas encore réceptionné sur le PC cible : aucune mesure GPU réelle.
- Les fichiers proposés par les agents ne prouvent pas qu'un déploiement a réussi.
- Usage prévu : une personne, sur son propre poste, non exposé au réseau.
- Sauvegardes locales non chiffrées ; une copie chiffrée facultative existe.

---

Licence [MIT](LICENSE) · Mathias SEGUIN-CADICHE — DevOps / InfraOps · [Historique](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md)
