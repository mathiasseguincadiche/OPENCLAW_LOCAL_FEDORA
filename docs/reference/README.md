# Références techniques

Cette section s’adresse à une personne souhaitant vérifier **pourquoi** l’atelier est construit ainsi et **comment** ses protections fonctionnent. Pour l’installation quotidienne, préférer [le guide court](../INSTALLATION_SIMPLE_FEDORA45.md).

| Sujet | Document et source de vérité |
| --- | --- |
| Choix des trois modèles locaux | [Décision de modèles](../DECISION_MODELE.md) · [Modèles des rôles](../../config/core/agents.yaml) · [Politique d'inférence](../../config/core/model_routing.yaml) |
| OpenClaw et Ollama | [Intégrité de l’installation](../INSTALLATION_INTEGRITE.md) · [Versions déclarées](../../config/runtime_versions.yaml) |
| Dépendances Python | [Verrou des versions de production](../PYTHON_RUNTIME_LOCK.md) |
| Ancienne passerelle cloud (retirée) | [Archive de la passerelle](../archives/2026/PASSERELLE_CLOUD.md) · [Garde local uniquement](../../config/model_catalog.yaml) |
| Recherche Web privée | [Mode Web privé](../WEB_ACCESS_PRIVATE_MODE.md) |
| Recherche, preuves et citations | [Recherche locale et sources](../RECHERCHE_LOCALE_SOURCES.md) |
| Taille des prompts et outils | [Prompts](../PROMPTS.md) · [Sept rôles](../../config/core/agents.yaml) |
| Préférences d’apprentissage approuvées | [Guide Apprendre](../fiches/05-apprendre.md) · [Fiche mentor dans le code](../../src/clawfedora/mentor.py) |
| Contrats d’évaluation (technique et pédagogique) | [Sept scénarios techniques](../EVALUATION_AGENTS.md) · [Dialogues pédagogiques /20](../EVALUATION_PEDAGOGIE.md) · [Jeux de tests](../../config/evals) |
| Streaming expérimental | [SSE canary](../STREAMING_SSE_PREPARATION.md) |
| Justification des modèles | [Décision de modèle](../DECISION_MODELE.md) |
| Fichiers et responsabilités | [Architecture expliquée](../fiches/11-comment-ca-marche.md) · [Sécurité](../../SECURITY.md) |

Pour les constats actuels, lire [l'audit du code source du 27 octobre 2026](../AUDIT_SOURCE_2026_10_27.md).
La [revue documentaire du 20 octobre](../archives/2026/AUDIT_DOCUMENTATION_2026_10.md) conserve son périmètre historique.

Les fichiers YAML/JSON du dossier `config/` et le code de `src/` font foi lorsqu’une version, un plafond ou un chemin change. La documentation doit suivre **la même PR**.

[← Sommaire de la documentation](../README.md)
