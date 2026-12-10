# Décision de modèles — Qwen 3.5 9B, Ornith 1.5 9B et Gemma 4 12B

**Décision active : trois modèles exécutés exclusivement par Ollama en local.** L'ancienne stratégie OpenRouter/DeepSeek est retirée ; elle reste consultable dans l'historique Git.

| Modèle | Rôles | Raison du choix |
| --- | --- | --- |
| **Qwen 3.5 9B Q4_K_M** | Mentor (chef des opérations), vision | Réponses concises, entrée image, contrats complets sur les essais Quartz |
| **Ornith 1.5 9B Q4_K_M** | Ingénieur DevOps | Modèle orienté code et agents ; supériorité sur le code à confirmer sur la B580 |
| **Gemma 4 12B Q4_K_M** | Recherche, architecte, sécurité, rédacteur, auditeur | Sept sondes d'outils sur sept lors des essais Silex |

- **Source de vérité** : [`config/core/agents.yaml`](../config/core/agents.yaml) (modèle de chaque rôle, déclaré une seule fois), [`config/core/model_routing.yaml`](../config/core/model_routing.yaml) (politique : local uniquement, aucun repli) et [`config/model_catalog.yaml`](../config/model_catalog.yaml).
- **Worker** : sélection déterministe des rôles et contrôle des autorisations ; aucun repli vers un modèle cloud.
- **Matériel** : une Intel Arc B580 de 12 Go, un seul modèle en VRAM à la fois (`OLLAMA_MAX_LOADED_MODELS=1`).
- **Vision** : Gemma 4 et Ornith 1.5 acceptent aussi des images selon la bibliothèque Ollama ; l'atelier confie volontairement la vision au seul Qwen.
- **État** : décision de conception fondée sur des essais CPU synthétiques ; débit, VRAM, contexte et qualité par rôle restent à mesurer sur Fedora.

[Analyse détaillée et scénarios OpsDesk](ARCHITECTURE_LOCALE_QWEN_ORNITH.md) · [Consolidation des essais](EXCELLENCE_NATIVE_QUALIFICATION.md)
