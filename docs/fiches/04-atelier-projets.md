# Atelier Projets

[← Guide](../GUIDE.md) · [Exemple de projet de bout en bout](../EXEMPLE_PARCOURS_DEVOPS.md)

L'atelier, à l'adresse `http://127.0.0.1:18890`, sert aux travaux qui dépassent une simple conversation : plusieurs documents en entrée, plusieurs étapes, des fichiers à livrer et une trace de ce qui a été décidé.

L'Atelier natif est l'interface par défaut ([OpenClaw seul](09-entretenir.md#utiliser-openclaw-seul-ou-revenir-à-latelier) est facultatif). Si son service est installé mais arrêté, relance-le avec `./menu.sh --action atelier-start --apply`.

## Se repérer dans l’atelier

Le sélecteur **Projet ouvert dans cet atelier** et les boutons **Ouvrir le projet**
affichent le même dossier. Les recherches et les décisions concernent ce projet.
Un changement de projet efface les anciens résultats de recherche affichés ;
une réponse de recherche tardive provenant d’un autre projet est ignorée.

La prochaine étape apparaît sur la carte et dans le dossier. Le suivi en haut
indique l’activité partagée et le temps écoulé connu ; une action indisponible
explique la condition à remplir. Le formulaire de création est replié lorsque
des projets existent ; **Créer un projet** l’ouvre et le conserve pendant la saisie.

## Piloter les dépôts GitHub

L'atelier propose désormais l'espace local [GitHub — dépôts et PR](../GITHUB_CHAT_DASHBOARD.md) : audits, plans, protections et PR brouillon sous approbation explicite. Les actions de cet espace sont exécutées par le code de l'Atelier après validation humaine. Les tokens restent locaux et les fusions se font manuellement.

## Le parcours d'un projet

**Une façon de s'y retrouver :** le mentor **cadre**, l'architecte **conçoit**, le DevOps **prépare**, la sécurité **relit les risques**, le rédacteur **explique** et l'auditeur **vérifie les preuves**. Ces spécialistes ne sont appelés que si la tâche le justifie ; ce sont des rôles du même modèle, pas sept IA simultanées. [Le détail des rôles](07-roles-et-outils.md).

La différence fondamentale avec une simple discussion est la **traçabilité** : sources d'entrée, plan approuvé, fichiers attendus, contrôles et décisions restent attachés au projet.

1. **Créer le projet.** Donne un titre, un objectif précis et jusqu'à trois documents (8 Mo au total).
2. **Demander le cadrage.** Le mentor lit les documents et propose son analyse : contraintes, informations manquantes, questions. Relis, corrige, puis approuve. Rien n'avance tant que tu n'as pas approuvé.
3. **Approuver un plan court.** Le mentor propose une à quatre tâches. Vérifie la justification du rôle, les fichiers attendus et les critères pour chacune. Tu peux changer de rôle ou retirer une tâche avant l'approbation. Mets à jour les dépendances des tâches qui restent.
4. **Préparer une étape.** Le rôle concerné travaille. En mode guidé, il t'explique et te laisse une amorce à compléter ; en mode direct, il propose le résultat complet. Voir [Apprendre](05-apprendre.md).
5. **Soumettre et demander le retour.** En mode guidé, tu complètes les fichiers, tu expliques tes choix, puis le rôle relit ton travail.
6. **Valider et relire.** L'auditeur vérifie les critères, puis relit l'ensemble.
7. **Approuver la livraison.** C'est toujours toi qui la déclares terminée.

Les états par lesquels passe un projet :

```text
INTAKE_READY → ANALYZED → PLANNED → ASSIGNED → IN_PROGRESS
             → VALIDATING → REVIEW → PACKAGING → COMPLETE
```

## Conduire un projet dans OpenClaw

Développé et répété, pas encore essayé sur le poste. Le moteur est le même que dans l'Atelier ; seules les commandes changent. Tape-les toi-même, dans le navigateur ou le [terminal](03-discuter.md#discuter-dans-un-terminal). Aucun modèle ne peut les lancer ni approuver à ta place.

**1. Ouvre une conversation neuve**, puis crée ou rattache un projet. Une conversation ne sert qu'un projet.

| Commande | Effet |
| --- | --- |
| `/creer Titre`, puis ta demande sur les lignes suivantes | Montre la demande et un code |
| `/projets` | Liste les projets |
| `/projet identifiant` | Rattache un projet ; seul, `/projet` affiche son état |

**2. Ajoute tes documents, avant l'analyse.**

| Commande | Effet |
| --- | --- |
| `/joindre` avec des fichiers | Les ajoute, tous ou aucun ([formats](06-fichiers-et-schemas.md)) |
| `/importer` | Ajoute ceux déposés dans le dossier d'import |
| `/sources` | Montre ce qui a été reçu et lu |

**3. Cadre et approuve.**

| Commande | Effet |
| --- | --- |
| `/analyser`, puis `/planifier` | Demande un brouillon au mentor |
| `/questions`, `/repondre 1 ta réponse` | Précise ce qui manque |
| `/valider` | Montre le brouillon entier, puis un code |
| `/approuver plan CODE` | Approuve ce contenu exact, une seule fois, dans les 15 minutes |

**4. Exécute et contrôle.**

| Commande | Effet |
| --- | --- |
| `/lancer`, `/pause` | Démarre ou reprend ; arrête après la tâche en cours |
| `/reprise`, `/etat` | Où en est le projet ; état de l'atelier |
| `/pratique` | Montre l'étape guidée qui t'attend |
| `/auditer`, puis `/relire` | Audit, puis relecture indépendante |
| `/modifier tâche raison` | Reprend une tâche, après un code |
| `/livrer` | Montre les fichiers et leurs empreintes, puis un code |

**5. Garde et retrouve.**

| Commande | Effet |
| --- | --- |
| `/chercher mots` | Cite des passages du projet |
| `/garder`, `/propositions`, `/voir 1` | Garde la dernière réponse, liste et relit |
| `/accepter 1`, `/refuser 1` | Ajoute aux notes du projet après un code, ou écarte |
| `/livrables`, `/fichiers` | Liste les livrables et les fichiers de la conversation |
| `/capacites` | Ce qui est configuré sur ce poste |
| `/changement` | Dossier de changement, décisions et clôture ([guide](../G11_CHANGEMENT.md)) |
| `/depot`, `/page` | GitHub et Notion ([détails](07-roles-et-outils.md#github-et-notion)) |

Quand un code est nécessaire, la réponse affiche la ligne exacte à taper : `/approuver`, l'action, puis le code.

Un traitement long continue si tu fermes la page. S'il est interrompu, `/projet` le dit et rien ne repart tout seul : retape la commande.

## Transmission entre les tâches

Avant d'appeler un agent, le worker vérifie les contributions prévues
par les dépendances du plan approuvé. Pour chaque producteur, il retient
la dernière tentative passée, compare l'identité du producteur et du
destinataire, les chemins et les empreintes des fichiers aux sorties
du projet, puis vérifie la copie transmise à l'agent.

Le fichier `context/dependency-inputs.json` du snapshot indique
l'origine de chaque contribution, la tentative et son empreinte.
Un reçu de préparation est conservé dans
`context/exchange/<tâche>/handoffs/<session>.json`. Il atteste les
entrées préparées pour la session. L'auditeur valide ensuite les critères
et les preuves du projet.

Un dossier manquant ou des octets divergents bloquent l'appel à
l'agent. Une fois la contribution rétablie, la tâche peut reprendre
avec le même compteur de tentatives. Les bundles anciens restent
lisibles après contrôle de leurs métadonnées et de leurs octets.
Les nouveaux enregistrent aussi l'identifiant du projet.

## Projets évolutifs et exercices multiples

Pour un parcours long comme OpsDesk, le projet peut conserver une **feuille de
route persistante** indépendante du plan multi-agent de 1 à 4 tâches. Les jalons,
dépendances, notes et états opérateur sont suivis dans le même dossier, sans
déclarer un exercice « vérifié » sur une simple affirmation.

La première version est accessible en CLI :
[Projets de longue durée](../PROJETS_LONGUE_DUREE.md). Elle ne renouvelle
ni les snapshots GitHub ni les pages Notion, ne crée pas de nouvelles
permissions d'exécution et n'impose pas de nouveau projet pour chaque exercice.

Pour un projet lié à GitHub et déjà commencé, la
[comparaison de snapshots à SHA précis](../GITHUB_SNAPSHOT_REFRESH.md)
conserve les versions successives sans écraser les travaux antérieurs.
L'atelier signale les preuves à requalifier ; l'IA continue de travailler
sur le contexte initial tant qu'un nouveau contexte n'a pas été
explicitement approuvé.

### Preuves techniques sur plusieurs semaines

L'atelier peut consigner les sorties réellement recueillies par l'utilisateur,
avec la cible, le SHA et la date, sans déclarer automatiquement une réussite :
[preuve par jalon et environnement](../PREUVES_JALONS_INFRAOPS.md).
Les observations privées restent sur le poste : aucun modèle distant n'existe.

## Pourquoi ces garde-fous

Un modèle de cette taille fait des erreurs. L'atelier limite leurs conséquences :

- **Tes documents d'origine sont en lecture seule.** Les rôles travaillent sur des copies.
- **Les rôles n'écrivent pas directement.** Ils proposent le contenu des fichiers ; un collecteur vérifie les chemins et les formats avant d'écrire.
- **Les rôles n'exécutent rien.** Un script proposé n'est jamais lancé sur ton PC : c'est toi qui l'exécutes, dans ton environnement d'exercice.
- **Une tâche attend celles dont elle dépend.** Elle ne reçoit leur travail qu'une fois relu.
- **Deux tentatives maximum par tâche**, pour ne pas tourner en rond.

## Pourquoi trois modèles locaux peuvent servir le même projet

**Qwen 3.5 9B** assure le mentor, **Ornith 1.5 9B** l'ingénieur DevOps et **Gemma 4 12B** les cinq autres rôles (recherche, architecture, sécurité, rédaction, audit). Le worker choisit l'agent habilité et Ollama charge le modèle correspondant, un seul à la fois.

Le code des anciens accords OpenRouter est supprimé ; d'anciens fichiers d'accord ne sont plus lus. Aucun repli distant ne peut être activé depuis un projet. Les rapports et preuves sont conservés.

[Voir les rôles et leurs outils](07-roles-et-outils.md) · [Architecture locale](../ARCHITECTURE_LOCALE_QWEN_ORNITH.md).

## Chercher dans tes documents

Dans un projet, clique **Actualiser l'index** puis saisis quelques mots. La recherche indique le fichier et le passage. Elle fonctionne sur le texte, les documents Office et les vingt premières pages des PDF textuels. Un PDF scanné ou une image ne sont pas indexés.

## Garder une décision

Le formulaire **Conserver une décision** enregistre un titre et ses raisons dans le projet. Les rôles peuvent ensuite les retrouver. C'est toi qui écris ces notes ; aucun modèle ne les modifie.

## Modifier un travail déjà fait

Utilise **Demander une modification cohérente du projet** : choisis la tâche à reprendre et regarde son impact. Après ton accord, l'atelier archive les anciennes versions et reprend les tâches qui en dépendaient, documentation et relectures comprises. Modifier un fichier à la main sur ton disque ne déclenche pas cette reprise.

### Reprendre un écart d'audit

Après un audit indépendant en échec, la rubrique de modification
affiche les critères refusés par tâche. Choisis **Préparer la reprise**
sur la contribution concernée. Relis les constats et le périmètre
indiqué, puis approuve la reprise.

L'atelier vérifie l'empreinte de l'audit et le scellé des fichiers avant
d'archiver le résultat. Le producteur sélectionné reçoit les critères
refusés et les versions auditées de ses livrables en lecture seule.
Les tâches qui en dépendent reçoivent ensuite les nouvelles
contributions par le circuit habituel. L'audit suivant utilise une
session indépendante et les nouvelles versions.

En ligne de commande, l'aperçu de `clawfedora project revise` affiche
l'empreinte de l'audit disponible. Joins-la à la demande approuvée avec
`--audit-sha256`. Une reprise libre reste possible depuis la même
rubrique.

## Mettre en pause

Clique **Mettre en pause**. La tâche en cours se termine, puis le travail s'arrête. Tu peux alors passer en mode jeu, et cliquer **Reprendre** plus tard. Les tâches déjà terminées ne sont pas refaites.

### Reprendre après une interruption

**Reprendre** termine l'enregistrement d'une tentative déjà collectée
si le worker s'est arrêté pendant la publication. Le worker vérifie les
empreintes, complète les bundles et garde une seule entrée dans
l'historique. Il conserve le numéro de tentative et les contributions
déjà terminées. Si l'arrêt a eu lieu avant l'enregistrement de la
tentative, une nouvelle session peut reprendre la tâche.

Une correction d'audit qui rend les mêmes sources que la version
auditée est arrêtée avant publication. Les exports dérivés sont
comparés à travers leur source. Le worker arrête également une revue
éditoriale qui a détecté un brouillon déjà audité. Une nouvelle
correction de la tâche arrêtée demande l'approbation d'une reprise.

## En ligne de commande

Tout ce que fait l'interface existe aussi dans le terminal. La commande `clawfedora` est installée dans `/data/IA/Openclaw/runtime/venv/bin` ; ajoute ce dossier à ton `PATH` ou donne le chemin complet.

```bash
export PATH="/data/IA/Openclaw/runtime/venv/bin:$PATH"
clawfedora project status --project-id mon-projet
clawfedora project search --project-id mon-projet --query "reverse proxy"
clawfedora project pause  --project-id mon-projet
clawfedora project resume --project-id mon-projet --apply
clawfedora project --help
```


## Travailler sur plusieurs projets (Projet 1, 2, 3, 4)

Tu peux créer et conserver autant de projets distincts que nécessaire dans l'atelier (la liste
dans le chat est bornée à 50 éléments). Chaque projet possède son propre identifiant,
ses documents, son plan, ses tâches, son état et ses preuves.

- `!projets` : afficher les projets existants ;
- `!projet <identifiant>` : sélectionner le projet voulu **dans cette conversation** ;
- `!etat` : consulter le projet courant et la progression du worker ;
- `!quitter` : désélectionner le projet, sans effacer ses données.

Il est possible de garder le projet 1 en pause, de consulter le projet 2,
de revenir plus tard au premier et de reprendre son état enregistré. Les
opérations de pause/reprise suivent leurs propres conditions d'état ; consulter
le tableau de projets et les commandes affichées avant confirmation.

**Limite matérielle volontaire :** plusieurs projets peuvent exister et être
consultés en alternance, mais le worker est **unique** pour la B580 12 Go.
Une deuxième génération lancée alors qu'une première tourne reçoit un refus
explicite ; les travaux ne sont pas exécutés en parallèle. Ne pas confondre
multi-projets et multi-inférences.

### File d'attente des projets (quatre au plus)

Pour enchaîner plusieurs projets sans les relancer un par un, place-les dans la
file. Elle est enregistrée sur le disque (`state/project-queue.json`) et survit
à un redémarrage. Elle ne lance **rien toute seule** : chaque passage est
demandé par toi.

```bash
clawfedora project queue --action add    --project-id projet-1
clawfedora project queue                  # ordre, état et motif de chaque projet
clawfedora project queue --action next   # quel projet passerait, sans rien lancer
clawfedora project queue --action next --apply
clawfedora project queue --action pause  --project-id projet-1
clawfedora project queue --action resume --project-id projet-1
clawfedora project queue --action cancel --project-id projet-1
```

- **Quatre projets au plus**, avec un plan approuvé (`ASSIGNED` ou
  `IN_PROGRESS`). Un cinquième est refusé, jamais écarté en silence.
- **Premier arrivé, premier servi**, avec rotation : après un passage, un projet
  qui a encore du travail repart en fin de file ; un projet terminé en sort.
- **Un seul worker** : le passage prend le même verrou que `project run`. Si le
  GPU est occupé, la file répond `BUSY` et ne change pas.
- **Inférence locale uniquement** : chaque passage utilise le runner local
  OpenClaw ; il n'existe ni accord cloud ni repli distant à vérifier.
- **Pause, reprise et retrait idempotents** : les répéter ne change rien. La
  pause garde la place et arrête un passage en cours à la fin de sa tâche. Le
  retrait sort le projet de la file sans toucher à ses fichiers.
- **Après un arrêt brutal**, un passage resté `RUNNING` est remis dans la file
  au passage suivant ; la reprise des tâches du worker fait le reste.
