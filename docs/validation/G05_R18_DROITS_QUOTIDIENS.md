# G05-R18 — Ce que `quotidien` peut faire dans OpenClaw

Lot séparé, demandé après [T7](G05_T7_CONSOLIDATION.md). Il mesure les méthodes d'OpenClaw que l'identité de tous les jours pouvait appeler, et retire celles dont elle n'a pas besoin.

**Résultat : démontré sur le candidat OpenClaw 2026.12.7, avec des données fictives et des réponses de modèle simulées. Poste : `NOT_RUN`.** Le candidat 2026.12.21, approuvé depuis, a rejoué ces contrôles : [qualification V1](V1_QUALIFICATION.md).

## 1. Le problème

`quotidien` avait les droits OpenClaw `operator.read` et `operator.write`. Il pouvait joindre 149 méthodes d'écriture, dont beaucoup sans rapport avec une conversation : lancer un outil, partager une session, importer une compétence, connecter un compte. OpenClaw n'a aucun réglage pour refuser une méthode précise.

## 2. La correction

OpenClaw propose deux droits plus étroits, limités aux conversations de la personne. `quotidien` reçoit ceux-là à la place :

| Avant | Après |
| --- | --- |
| `operator.read` | `operator.sessions.read` |
| `operator.write` | `operator.sessions.write` |
| `operator.approvals`, `operator.questions` | Inchangés |

- Le relais annonce ces droits, et la configuration du Gateway les fixe. `admin` ne change pas.
- Les commandes du toolkit demandent ces nouveaux droits : OpenClaw compare les noms exactement.
- Le terminal ouvre désormais la conversation `terminal` du rôle, et non plus `main`. La première identité qui écrit dans une conversation en devient propriétaire. Une conversation `main` ouverte au terminal aurait bloqué le navigateur.

Une variante gardant `operator.read` a été essayée. L'écran de discussion et les commandes y étaient les mêmes. D'après le code d'OpenClaw, elle aurait laissé possible la connexion d'un compte GitHub personnel. Elle est écartée.

## 3. Ce qui est mesuré

`scripts/validation/check_native_rights.py` appelle chaque méthode par le vrai relais, avec `quotidien`. Pour l'écriture, un témoin garde les anciens droits : un refus ne prouve quelque chose que si le témoin, lui, passe. 14 verdicts, tous `PASS` ([rapport](evidence-g05-r18/rights-report.json)).

| Question | Résultat |
| --- | --- |
| Écriture : 165 méthodes | 133 refusées, dont 117 que l'ancien `quotidien` pouvait joindre. 32 restent joignables, toutes nommées une par une dans le contrôle |
| Administration : 177 méthodes | 176 refusées ; `worktrees.restore` reste joignable, pour ses propres conversations |
| Lecture : 196 méthodes | 132 refusées, dont journaux, réglages, mémoire, fichiers des rôles et comptes |
| Méthodes annoncées par le Gateway mais absentes de sa table : 34 | Seules les approbations et les questions répondent. Secrets et atelier de compétences refusés |
| Demander plus par une méthode restée ouverte : 14 essais | Rien obtenu : ni droits complets, ni autre dossier, ni publication GitHub, ni portail |
| Un administrateur approuve par erreur une demande de droits du navigateur | Aucun effet : le relais plafonne toujours les droits |
| Discuter, commandes de projet, navigateur | Fonctionnent |

Le changement touche aussi les autres lots. Leurs contrôles sur le candidat ont été rejoués sur ce code : voir §5.

## 4. Ce qui change pour toi

- Tu ne peux plus écrire dans une conversation ouverte par `admin` ou par le terminal. Tu peux la lire.
- Supprimer une conversation et `/new` sont refusés à `quotidien`. Dans le navigateur, utilise le bouton « + » pour une nouvelle conversation. Renommer et `/compact` fonctionnent.
- Dans le terminal, change de rôle avec `/session agent:RÔLE:terminal`, pas avec `/agent`. Celui-ci ouvre la conversation `main` du rôle : y écrire en premier la ferme à `quotidien`. Même effet si `admin` écrit le premier dans `main` depuis le navigateur. Dans ce cas, le bouton « + » reste disponible.
- Les pages des statistiques, des journaux et des automatisations affichent « Ask an admin to grant read access ». La page des compétences s'ouvre, vide.
- Au chargement, l'écran de discussion peut afficher une seconde « You need permission to send messages in this session ». Le message disparaît seul.

## 5. Contrôles rejoués

| Contrôle | Verdicts `PASS` |
| --- | --- |
| Relais (T6a), remplace le rapport de T6a pour les tests | 21 sur 21 |
| Bascule (T6b) | 9 sur 9 |
| Projets (T3) | 27 sur 27 |
| Missions (T4a) | 27 sur 27 |
| Dialogues au terminal (T4b) | 33 sur 33 |
| Recherche et documents (T5a) | 27 sur 27 |
| Pièces jointes (T5b) | 38 sur 38 |
| Compaction (T5c) | 32 sur 32 |
| GitHub et Notion (T5d) | 44 sur 44 |

Pour les pièces jointes et la compaction, T7 annonçait 42 et 36 : il additionnait des étapes qui partagent des verdicts. Aucun verdict n'a disparu.

Les rapports du relais et de la bascule sont versionnés dans [`evidence-g05-r18`](evidence-g05-r18/). Les sept derniers contrôles passent par la connexion locale, pas par le relais : ils montrent que les commandes marchent toujours, pas les droits de `quotidien`.

## 6. Limites

- Une méthode est comptée refusée quand OpenClaw répond qu'il manque un droit. Les 32 autres n'ont pas été essayées avec toutes leurs options.
- `quotidien` peut toujours répondre aux demandes d'approbation d'OpenClaw. C'est le rôle d'une personne.
- `admin`, le terminal, la CLI et le worker gardent tous les droits. Le compte Fedora lui-même n'est pas séparé.
- **R07** : `quotidien` ne peut plus connecter de compte GitHub personnel. Avec `admin`, l'effet du bouton « Connect My GitHub » n'est toujours pas qualifié : ne pas l'utiliser.
- Le greffon amont `skill-workshop` et la lecture du catalogue ClawHub au démarrage ne changent pas : décisions à prendre.

## 7. Rejouer

```bash
sudo scripts/validation/run_relay_netns.sh UTILISATEUR /chemin/caddy /chemin/venv/bin/python \
  /chemin/venv/bin/python scripts/validation/check_native_rights.py \
  --playwright /chemin/playwright --output rapport.json
```

## 7. Auto-audit

Fait par Claude, auteur du lot : **il n'est pas indépendant**. Mathias a choisi de le retenir, sans attendre celui de ChatGPT. Les scripts d'audit ne sont pas versionnés.

| Point | Résultat |
| --- | --- |
| Contrôles des autres lots passés par la connexion locale, pas par `quotidien` | Comblé pour les missions et les fichiers joints : mission complète, de la création à la livraison, par le vrai relais (25 verdicts sur 25 ; un 26e, sur un droit de lecture seule, n'a pas été joué ; l'approbation par `/tools/invoke` est refusée par un code 401 au lieu de 404) ; `/joindre` 9 sur 9 ; refus de lecture 7 sur 8, le huitième refusé plus tôt par OpenClaw, faute de droit |
| Outils offerts aux rôles | Identiques entre `quotidien` et `admin`, pour deux rôles |
| Image dans le navigateur | Envoyée, affichée, toujours là après rechargement. Sa description par un vrai modèle : `NOT_RUN` |
| **Défaut** : `/agent`, conseillé par le guide du terminal, pouvait fermer une conversation à `quotidien` | Guide corrigé ; la commande de remplacement a été essayée |
| **Défaut** : aucun test n'exigeait que le terminal évite `main` | Test ajouté ; il échoue si on remet `main` |

Compaction, recherche web, GitHub et Notion n'ont pas été rejoués avec `quotidien`.
