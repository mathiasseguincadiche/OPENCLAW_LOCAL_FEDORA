# Apprendre

[← Guide](../GUIDE.md) · [Parcours concret](../EXEMPLE_PARCOURS_DEVOPS.md) · [Rôles et outils](07-roles-et-outils.md)

Recevoir une réponse claire aide à comprendre. Cela ne suffit pas pour savoir faire. L'atelier t'explique d'abord, sans imposer d'exercice. Si tu choisis de pratiquer, il te laisse agir puis relit ton travail.

## Le mentor

Le mode normal est **une aide directe et pédagogique**, avec une réponse exploitable. Tu ne dois pas accepter un exercice pour obtenir une solution. L'entraînement guidé est disponible uniquement si tu le souhaites.

Le Mentor infrastructure/OPS est ton interlocuteur par défaut. Il part de ce que tu connais du sujet, sans présumer que tu maîtrises Linux ou le réseau. Il explique les termes nécessaires, puis relie la notion à un exemple concret. Le même document permet d'aller à l'essentiel ou d'approfondir les mécanismes et leurs limites, sans te classer.

Ce que tu peux lui demander dans le chat :

| Ton besoin | Ce qu'il fait |
|---|---|
| Comprendre | Une réponse directe et un petit exemple |
| Te débloquer | Une hypothèse et une vérification à faire |
| Pratiquer | Une petite étape, puis des indices si tu bloques |
| Documenter | Une structure adaptée à ton document |

Une bonne façon de l'utiliser : demande un indice plutôt que la solution, partage ton essai, puis demande une correction.

## Trois modèles locaux pour progresser

Qwen 3.5 9B accompagne le mentor et la vision. Ornith 1.5 9B sert l'ingénieur DevOps pour la production et la correction du code. Gemma 4 12B sert les cinq autres rôles : recherche, architecture, sécurité, rédaction pédagogique et audit qualité. Aucune route cloud ni bascule automatique.
Le choix d'un rôle n'est pas une mesure de compétence.

En co-construction, demande une explication, essaie une action, observe
le résultat et diagnostique l'écart. Délègue la mise en forme lorsque
cela aide à te concentrer sur la technique. Termine par une vérification
que tu peux refaire seul, sans transformer l'exercice en examen obligatoire.

→ [Architecture locale](../ARCHITECTURE_LOCALE_QWEN_ORNITH.md).

## Obtenir des explications fiables

Un modèle de 9 milliards de paramètres peut se tromper avec assurance. Le mentor est cadré pour limiter cela, et tu as des moyens de le vérifier.

Ce que les consignes du mentor lui imposent :
- distinguer ce qui est **observé**, **vérifié**, **proposé** et **non vérifié**, au lieu de tout présenter au même niveau de certitude ;
- dire la portée exacte d'un contrôle : `terraform validate` ne vérifie que la cohérence interne (pas un `plan` ni un `apply`), un lint n'est ni un test ni un déploiement, l'idempotence Ansible se prouve par deux exécutions ;
- ne citer que des sources réellement renvoyées par un outil de recherche, avec leur date, et jamais une URL inventée ;
- ne jamais recopier un secret.

Ce que tu peux faire :
1. Pour une version, une commande sensible ou un chiffre, demande « avec quelle source ? » : le mentor cherche, ou dit qu'il ne sait pas.
2. Demande-lui « qu'est-ce qui n'est pas vérifié dans ta réponse ? ».
3. Vérifie toujours dans la documentation officielle avant d'exécuter.
4. Pour une notion complexe, fractionne le problème et demande une contre-vérification sourcée ; confie la production de code à Ornith lorsque nécessaire.

La qualité réelle des explications n'a pas encore été mesurée sur ta machine : voir [STATUS](../../STATUS.md).

## Guidé ou direct

Par défaut, les nouveaux projets sont en mode **direct** : tu reçois l'explication ou la proposition complète, sans exercice bloquant. Le mode guidé est un choix. Les contrats déjà approuvés des anciens projets sont préservés.

Dans un projet, chaque tâche suit l'un de ces modes :

| Mode | Ce qui se passe | Quand |
|---|---|---|
| **Guidé** | Le rôle explique un exemple, te donne une amorce à compléter, puis relit ton travail | Tu découvres une compétence |
| **Direct** | Le rôle propose le résultat complet | Tu veux une réponse ou un livrable complet, quel que soit ton degré de familiarité avec le sujet |
| **Adaptatif** | Aide directe par défaut ; exercice guidé uniquement si tu le sélectionnes pour cette tâche | Si tu veux choisir étape par étape |

## La boucle de pratique

1. **Comprendre.** Le rôle explique le mécanisme sur un exemple différent de ton exercice.
2. **Faire.** Tu complètes les fichiers. Avant d'exécuter, tu prévois ce qui devrait se passer.
3. **Décrire.** Tu indiques ton raisonnement et ce que tu as observé, y compris ce que tu n'as pas testé.
4. **Faire relire.** Tu soumets, puis tu demandes le retour. Le rôle relit le travail réellement soumis.
5. **Corriger ou continuer.** Un critère manquant donne `REVISE` : tu corriges et tu resoumets. Sinon tu passes à la suite, avec moins d'indices.

Tant que ton travail n'est pas relu, les tâches suivantes attendent.

## Adapter ton mentor à ta manière d'apprendre

Dans les notes du mentor sur le tableau de bord, deux champs nouveaux et facultatifs permettent de préciser **ta manière préférée d'apprendre** (profondeur, analogies, exemples) et **les acquis à conserver** d'une session à l'autre. Tu confirmes leur enregistrement ; l'IA ne les sauvegarde pas automatiquement. En cas d'incompréhension, le mentor doit changer d'angle plutôt que répéter. Pour vérifier ce comportement sur de véritables conversations : [évaluation pédagogique /20](../EVALUATION_PEDAGOGIE.md).

## Lire des exemples rédigés

La [bibliothèque d'étalons pédagogiques](../PEDAGOGIE_UNIVERSELLE.md) montre comment un même texte peut partir de l'essentiel, expliquer le mécanisme, puis approfondir les limites. Ces références sont fictives et ne prouvent ni un déploiement ni une compétence. Tu peux choisir de pratiquer ou simplement consulter.

## Tes notes de suivi

Dans un projet, « Mon accompagnement et la continuité du chat » contient **sept champs facultatifs** : cinq notes de suivi (acquis, sujet, difficultés, observations et prochaine étape) ainsi que ta manière préférée d'apprendre et les acquis à conserver des échanges précédents. Tu les écris toi-même ; aucun modèle ne les modifie. Le mentor les reçoit pour reprendre là où tu en étais.

## Relier les outils au métier

Un outil s'apprend plus vite quand on sait à quel besoin il répond.

| Besoin | Outil | Réflexe à exercer |
|---|---|---|
| Versionner un changement | Git | petit changement lisible, historique, retour arrière |
| Vérifier avant de livrer | CI | critères, échec visible, aucun secret en clair |
| Construire une unité déployable | Docker | distinguer image, conteneur, volume, réseau |
| Décrire des ressources | Terraform | état, dépendances, lire le plan avant d'appliquer |
| Configurer des systèmes | Ansible | idempotence, inventaire, vérification |
| Exploiter des applications | Kubernetes | état désiré, sondes, ressources, diagnostic |
| Comprendre un incident | journaux, métriques | observation → hypothèse → test → correction |

Tu n'as pas besoin de tout pour un premier exercice. Commence par un service Linux que tu sais observer, mets-le dans un dépôt avec un contrôle automatique, puis conteneurise. Ajoute le reste quand un besoin concret le justifie.

## Ce que l'atelier ne fait pas

- Il n'exécute pas tes scripts et ne déploie rien : tu le fais dans ton laboratoire ou ta CI.
- Il ne certifie aucune compétence. Un retour positif signifie que les critères ont été relus sur ce que tu as soumis.
- Il ne remplace pas les outils imposés par ta formation : il t'aide à les aborder dans le bon ordre.
