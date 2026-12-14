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


## F05a — Contrat du parc nominal

Les trois références restent inchangées. Le contrôle du dépôt refuse désormais un modèle nominal supplémentaire ou non requis, un identifiant sans tag explicite, un identifiant dupliqué (sans distinction de casse), un digest de référence mal formé ou réutilisé, une quantification hors Q4_K_M, un poids non numérique ou hors borne matérielle et des modalités ou capacités incompatibles avec la politique nominale. La cible VRAM du catalogue doit correspondre au contrat matériel ; le poids des fichiers ne garantit pas la place du cache de contexte.

| Modèle | Poids indicatif (Gio) | Entrées autorisées | Réflexion par défaut |
| --- | ---: | --- | --- |
| Qwen | 6,15 | Texte, image | off |
| Ornith | 6,2 | Texte | low |
| Gemma | 7,5 | Texte | off |

Total indicatif : 19,85 Gio sur disque, hors autres composants. Un seul modèle résident est prévu ; la VRAM réelle et les capacités effectives doivent être vérifiées sur la cible. Une capacité déclarée n'est pas une preuve de qualité ni de compatibilité native.

La vérification de l'inventaire Ollama refuse désormais les entrées dupliquées et les noms contradictoires au lieu de choisir silencieusement la dernière entrée. La comparaison des digests de référence reste obligatoire lors de la vérification de provisionnement. Une nouvelle référence exige une revue explicite du contrat et des preuves ; les candidats expérimentaux restent hors du parc nominal. Aucun changement de modèle, d'empreinte, de routage, de contexte ou de permission dans F05a.
