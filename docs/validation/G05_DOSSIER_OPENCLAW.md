# G05 — Dossier OpenClaw : ce que Mathias doit décider avant l'installation

Préparé le 26 décembre 2026, à la demande de Mathias.

**Décision de Mathias, le 26 décembre 2026 : les quatre premières recommandations du §1 sont acceptées.** `skill-workshop` est coupé (§4). L'approbation du candidat OpenClaw est une étape à part (§6).

**Le même jour, Mathias a demandé de passer tout de suite à la 2026.12.21**, en gardant la base existante. La mise à jour est faite : [rapport](G05_MISE_A_JOUR_2026_12_21.md). Les §2, §3 et §6 gardent les mesures faites avant elle.

**État après ces décisions :** le candidat 2026.12.21 est approuvé pour son seul brouillon, et le guide désigne cette archive. L'installation a ensuite été répétée en entier : [qualification V1](V1_QUALIFICATION.md). Poste : `NOT_RUN`.

## 1. Les décisions

| Sujet | Recommandation | Pourquoi |
| --- | --- | --- |
| Version d'OpenClaw | ~~Garder 2026.12.7~~ Remplacée par la décision de Mathias : **2026.12.21** | Profiter des corrections et des nouveautés avant l'installation, pas après |
| Node | Accepter la version fournie par Fedora : **24.22.3** | Rien à installer à la main. Contrôles rejoués avec elle (§3) |
| Plugin `skill-workshop` | Le **couper** | Il est fait pour apprendre sans demander. Il ne sert pas ici : son outil n'est pas proposé au modèle (§4) |
| Catalogue ClawHub | Accepter la lecture au démarrage | Lecture publique, sans donnée du poste. La bloquer demande un composant de plus (§5) |
| Approbation du candidat | Après ces quatre choix, dans une PR dédiée | §6 |

## 2. Version d'OpenClaw (comparaison du matin, avant la décision)

| | 2026.12.7 | 2026.12.21 |
| --- | --- | --- |
| Publiée | 9 décembre | 25 décembre |
| Node accepté | 24.16.0 ou plus | Identique |
| Mesurée avec ClawFedora | Oui, tout G05 | Non : nos contrôles refusent toute version autre que le candidat relu |
| Avis élevé ou critique dans la livraison | 0 | Inconnu : la livraison n'existe pas |

Entre les deux : quatorze versions et environ 800 nouveautés ou corrections. Trois dépendances sont ajoutées, 26 changent. Le Gateway gagne 21 méthodes et en perd 6. Les droits des méthodes communes ne changent pas. Parmi les corrections, certaines renforcent les approbations et les outils ; aucune n'a été rattachée à un défaut constaté dans ClawFedora.

Changer de version demande de reconstruire le verrou et npm, puis de rejouer tous les contrôles de G05. C'est un lot entier.

**Recommandation d'alors, non retenue :** installer la 2026.12.7, puis ouvrir un lot de mise à jour après les premiers essais réels. Ce lot traiterait aussi les sept avis modérés ou faibles de la [revue de sécurité](../audits/2026-12-26/README.md). Si l'installation est repoussée de plusieurs semaines, revoir ce choix.

## 3. Node

L'anomalie AN-10 venait de Node 24.18.0, sous le seuil de sécurité 24.22.1 conseillé par OpenClaw 2026.12.7. **Elle n'existe plus sur Fedora 45** : la CI Fedora du 26 décembre installe `nodejs24` 24.22.3. Le projet demande le paquet, sans figer son numéro.

Les 16 séries de contrôles du candidat ont été rejouées avec Node 24.22.3 : 336 verdicts, 335 réussis du premier coup. Le dernier (« une seule génération à la fois », missions) a échoué une fois, puis les 27 verdicts de sa série sont passés à la relance. Cause la plus probable : le faux modèle ne retient sa réponse que 60 secondes, et la machine était chargée. Il n'y a jamais eu deux générations en même temps. Le [confort de l'interface](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/592) n'a pas été rejoué avec cette version.

- La 24.22.3 n'a pas les correctifs de sécurité Node du 9 décembre (24.24.0). OpenClaw 2026.12.21 le signale, la 2026.12.7 non. Fedora devrait les livrer : faire `sudo dnf upgrade` avant l'installation, et accepter la version 24 proposée.
- Le contrôle natif de la CI utilise la même version que Fedora, 24.22.3, depuis la mise à jour.

## 4. Plugin `skill-workshop`

Ce module d'OpenClaw relit les conversations pour en tirer des compétences, sans demander. OpenClaw l'ajoute lui-même à la configuration.

Essai du 26 décembre avec Node 24.18.0, 12 questions dans une conversation de `chef-operations`, puis 45 secondes d'attente :

| Configuration | Outil proposé au modèle | Générations d'arrière-plan |
| --- | --- | --- |
| Celle de ClawFedora | Non | 0 |
| Outil autorisé exprès | Non | 0 |
| `enabled: false` seul | Non | 0, mais OpenClaw **efface ce réglage** au démarrage et charge quand même le module |
| `enabled: false`, avec la marque de migration d'OpenClaw | Non | 0, et le module **n'est plus chargé** |

D'après la documentation d'OpenClaw, la relecture se déclenche après 10 réponses, et jamais quand l'outil est caché. Chez nous, il l'est. S'il se déclenchait quand même, la porte d'inférence refuserait toute génération hors d'un tour admis.

### Module coupé

La configuration de ClawFedora contient maintenant `enabled: false`, et la garde du Gateway refuse de démarrer si le module revient.

**Correction.** La première version de ce dossier disait d'écrire aussi la marque de migration `meta.migrations.skillWorkshopPlugin`. C'était faux pour une vraie installation : OpenClaw **refuse** toute la configuration si elle contient cette marque, qu'il gère lui-même. L'essai écrivait le fichier directement, sans passer par l'installateur.

Vérifié ensuite avec les vraies commandes, `openclaw setup` puis `config patch` :

| Départ | Résultat |
| --- | --- |
| Installation neuve | OpenClaw pose sa marque lui-même. Le module est coupé, aucun outil, et le reste après une seconde application et `doctor --fix` |
| Installation où le module était déjà autorisé | Même résultat |
| Fichier sans marque | Même résultat : la marque est posée à l'écriture |

La CI rejoue le cas d'une ancienne installation où le module était actif. `doctor --fix` peut aussi ajouter `ollama` aux modules autorisés : la garde refuse alors de démarrer. Relancer `./menu.sh --action configure-openclaw` remet la liste prévue.

**Limite :** en autorisant l'outil exprès, il n'est pas apparu non plus. L'essai montre donc que rien ne se passe, sans prouver laquelle des protections l'empêche. Seul `chef-operations` a été essayé ; les sept rôles ont le même profil d'outils.

## 5. Catalogue ClawHub

Mesuré en [T2b](G05_T2B_NATIVE_SURFACES.md) : au démarrage, avec l'interface active, OpenClaw lit une fois la liste publique des modules sur `clawhub.ai`. Aucun compte, aucune question et aucun fichier ne partent. Le site voit l'adresse Internet du poste, comme tout site visité. OpenClaw démarre aussi sans Internet.

Aucun réglage ne coupe cette lecture. Sa documentation annonce un réglage du catalogue « à venir ». La recommandation est d'accepter. Revu avec la 2026.12.21 : toujours aucun réglage.

## 6. Le chemin jusqu'à l'installation

| Étape | Qui | État |
| --- | --- | --- |
| 1. Choisir les réponses du §1 | Mathias | Fait le 26 décembre |
| 2. Couper `skill-workshop` | Claude prépare, Mathias fusionne | Fait le 26 décembre |
| 3. Créer un nouveau brouillon de release : onglet Actions, « npm Tar8 Distribution Rebuild », « Run workflow » sur `main`, avec `prepare_draft_release` | Mathias, ou Claude avec son accord | Fait le 26 décembre : `untagged-6e555e54750b7cd35ad9` |
| 4. PR d'approbation : empreintes du nouveau brouillon et `deployment_approved: true` | Claude prépare, Mathias fusionne | Fait le 26 décembre, PR #598 |
| 5. Relancer l'audit npm quelques jours avant l'installation | Claude | Un avis élevé publié entre-temps bloque l'installation. C'est arrivé le 22 décembre |
| 6. Installer Fedora, puis suivre le [guide](../INSTALLATION_SIMPLE_FEDORA45.md) | Mathias | `NOT_RUN` |
| 7. Essais du [carnet](EXCELLENCE_E00_CARNET.md) | Mathias | `NOT_RUN` |

**Pourquoi l'étape 3 est obligatoire.** Le brouillon précédent datait du 10 décembre, avant la reconstruction du 22 (G-SEC-1). Son verrou commence par `ab3897bc`, celui du dépôt par `d0c8105c`.

**Répétition faite ici, avec l'ancienne version.** L'archive a été reconstruite depuis la livraison du bac à sable, puis vérifiée, décompressée et auditée avec les commandes du guide : `NPM_CANDIDATE_VERIFICATION=PASS`, 0 avis élevé ou critique. Empreinte obtenue : `f6a9206786eda05b46b080628650b89aa392b6b6035f0b1d72e7153a74d40860`. L'empreinte attendue pour la 2026.12.21 est dans le [rapport de mise à jour](G05_MISE_A_JOUR_2026_12_21.md). Les étapes `sudo`, le disque `/data` et l'installation ont été répétés plus tard : [qualification V1](V1_QUALIFICATION.md).

À ne pas oublier : l'exception Pillow se termine le 5 janvier 2027.

## 7. Preuves et limites

- Résumé des mesures : [dossier-report.json](evidence-g05-dossier/dossier-report.json).
- Tout vient d'un bac à sable, avec des données fictives et des modèles simulés. Le poste reste `NOT_RUN`.
- L'essai de `skill-workshop` et la comparaison des versions viennent de scripts ponctuels, non versionnés.
- La version de Node vient du journal d'installation de la CI Fedora. Le dépôt de Fedora n'a pas pu être consulté directement.
