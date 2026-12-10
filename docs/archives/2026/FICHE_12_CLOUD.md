[← Archives 2026](README.md)

> **Archive de conception 2026.** Ancienne fiche 12 du guide. Le code cloud a été supprimé ; cette page ne décrit plus rien d'actif.

# OpenRouter — route retirée de l'Atelier Fedora

> **Ne pas utiliser les anciennes commandes d'activation.** Cette page remplace l'ancien guide DeepSeek/OpenRouter du dépôt : le routage cloud n'est plus disponible.

L'atelier utilise dorénavant seulement Qwen 3.5 9B (mentor), Ornith 1.5 9B (ingénieur DevOps) et Gemma 4 12B (cinq autres rôles) via Ollama local, avec des règles de permissions inchangées.

[Architecture locale complète](../../ARCHITECTURE_LOCALE_QWEN_ORNITH.md) · [Sept agents](../../fiches/07-roles-et-outils.md).

## Retirer une ancienne configuration OpenRouter

Sur une installation Fedora **déjà gérée**, après une sauvegarde vérifiée :

```bash
./menu.sh --action models --apply
./menu.sh --action configure-openclaw --apply
```

La reconfiguration désactive l'ancienne passerelle et retire `cloudgw` de la configuration OpenClaw. Le code cloud n'existe plus dans le dépôt ; d'anciens fichiers `state/cloud/*.key` ne sont plus lus et peuvent être effacés à la main (ils sont déjà exclus des sauvegardes). L'historique des dépenses n'est pas touché. Cette opération ne résilie pas un abonnement externe, ne supprime pas automatiquement les crédits OpenRouter sur son site, et ne modifie pas les données personnelles GitHub/Notion.

## Ce que le local permet — et ses limites

**Zéro facturation API pour les inférences exécutées localement**, pas de garantie d'équivalence avec les meilleurs modèles cloud. Les performances et la mémoire réelle des trois modèles doivent être réceptionnées sur la B580. Les permissions système restent strictes, l'exécution autonome générale n'est pas encore activée.

L'historique Git conserve la description de l'ancien mode hybride. Les commandes `cloud-enable`, `cloud-set-key` et `local-retire-cloud` ne font plus partie du menu actuel.

Pour évaluer l'accompagnement pédagogique, utiliser [EVALUATION_PEDAGOGIE.md](../../EVALUATION_PEDAGOGIE.md), une grille humaine et non un score attribué automatiquement par le modèle.
