# Qualification logicielle V1 — audit final avant installation

Fait le 26 décembre 2026, à la demande de Mathias, par Claude. **Claude a écrit une grande partie de ce code : cet audit n'est pas indépendant.** Il ne remplace ni un contre-audit, ni les essais sur le PC. Complété le 27 décembre après le contre-audit de ChatGPT : voir [§3 bis](#3-bis-correction-du-27-décembre).

| Décision | Verdict |
| --- | --- |
| Logiciel | `GO_SOFTWARE_WITH_RESERVATIONS` |
| Préparation de l'installation | `READY_WITH_PREREQUISITES` |
| Réception sur le PC | `PENDING_PHYSICAL_ACCEPTANCE` |

> **Mise à jour du 27 décembre 2026.** Cet audit daté garde ses résultats, pour les commits indiqués. Son ordre des travaux est remplacé par la [décision D1](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1) : E00 n'est plus le chemin critique, mais la dernière phase. Le candidat à installer sera le candidat gelé à la fin des développements. Les groupes B et C du §6 seront réexaminés lors de la revue de couverture.

Les réserves sont au [§7](#7-réserves), les conditions avant d'installer au [§8](#8-avant-dinstaller). Aucune mesure ne vient du PC.

## 1. Ce que l'audit a changé

L'installation complète n'avait jamais été répétée avec un vrai systemd. Je l'ai fait dans une machine isolée. **Elle s'arrêtait avant la fin, alors que tous les tests étaient verts.**

| ID | Priorité | Problème | Preuve | Correction | État |
| --- | --- | --- | --- | --- | --- |
| V1-01 | P0 | `openclaw gateway install` est refusé quand l'état d'OpenClaw est hors de `~/.openclaw`, ce qui est toujours notre cas. L'installation s'arrêtait là ; la désinstallation aussi | Installation répétée, code 1 | ClawFedora écrit et retire lui-même l'unité du Gateway, comme la documentation d'OpenClaw le prévoit pour une installation particulière. Seule, elle ne démarre rien | Corrigé |
| V1-02 | P0 | Le guide laissait `/data/IA/Openclaw` au compte root. Le précontrôle refusait ensuite l'installation | `PRECHECK=BLOCKED` en suivant le guide | Commande du guide corrigée, message plus clair | Corrigé |
| V1-03 | P0 | Avec `umask 077` dans le terminal, comme le carnet le demandait, seul root pouvait lancer Ollama | Extraction rejouée avec les règles `sudo` de Fedora | Droits fixés par les scripts ; plus aucun `umask` isolé dans les guides | Corrigé |
| V1-04 | P1 | L'activation du relais échouait : le Gateway se redémarre tout seul après le premier réglage, et le second ne trouvait personne. Le retour arrière, lui, a fonctionné | Activation répétée, code 1 | Gateway arrêté pendant les deux réglages, puis relancé, même après un échec | Corrigé |
| V1-05 | P2 | La désinstallation laissait la veille de nuit, qui aurait échoué chaque nuit, et la porte d'inférence | Unités encore présentes | Retirées toutes les deux | Corrigé |
| V1-06 | P2 | Aucune procédure pour repartir après la perte du disque | Les guides disaient qu'il en fallait une | [Procédure écrite](../fiches/09-entretenir.md#tout-reconstituer-après-une-panne) et répétée en entier | Corrigé |
| V1-07 | P2 | N01 à N16 n'avaient qu'une ligne chacun ; N01 annonçait un résultat faux (sans la porte, le Gateway s'arrête) | Carnet, puis essai | [Procédures complètes](RECEPTION_N01_N16.md) | Corrigé |
| V1-08 | P2 | Plusieurs documents disaient encore le candidat non approuvé, ou des lots fusionnés « en revue » | Relecture | État actuel corrigé, historique daté gardé | Corrigé |
| V1-09 | P3 | Messages du script npm restés à l'ancien état ; message de fin incertaine citant une commande interne | Lecture | Messages corrigés | Corrigé |
| V1-10 | P3 | Un test dépendait de la place libre du disque de la machine | Échec sous 15 % libres | Disque simulé dans ce test | Corrigé |
| V1-11 | P2 | Node 24.22.3 n'a pas les correctifs du 9 décembre. OpenClaw l'affiche à chaque commande | Message d'OpenClaw 2026.12.21 | `dnf upgrade` avant l'installation ; aucun Node hors de Fedora | Ouvert, dépend de Fedora |
| V1-12 | P3 | Une mise à niveau ne remplace pas les fichiers du relais déjà installés | Lecture | [Écrit dans la fiche](../fiches/09-entretenir.md#mettre-à-niveau), au moment de la mise à niveau | Documenté |
| V1-13 (CA-599-01) | P1 | La désinstallation arrêtait et désactivait le service `openclaw-gateway` d'une autre installation, avant de voir qu'il n'était pas à ClawFedora. Le relais, la mise à niveau, la réparation, l'accès web, le mode jeu et le remplacement d'OpenClaw avaient le même défaut | Contre-audit de ChatGPT, tests rouges | À qui est le service : vérifié avant le premier effet, partout. Un service étranger garde son état, son activation et ses fichiers | Corrigé |
| V1-14 | P2 | Sur un compte neuf, la première installation s'arrête sur `b580-vulkan` : la session ne connaît pas encore ses groupes GPU. Caché jusque-là, car le compte d'essai avait déjà ces groupes | Installation répétée sur un compte neuf | [Écrit dans le guide](../fiches/01-installer.md) : se reconnecter, relancer l'installation | Documenté |

Les tests ajoutés échouent sur l'ancien code et passent sur le nouveau. Le plus important : [`tests/test_host_installation.py`](../../tests/test_host_installation.py).

## 2. Installation répétée

Environnement : systemd réel, processus et disque isolés, `/data` en ext4 séparé, vrai compte utilisateur, vrai candidat approuvé, vrai npm et vrai OpenClaw 2026.12.21, Node 24.22.3. **Simulés :** Fedora, `dnf`, SELinux, le pare-feu, GNOME, la B580, la construction Wayland et les réponses des modèles. La vraie archive d'Ollama 0.40.19 a été installée et démarrée à part, sans modèle.

Rejoué sur le commit exact `642ba571`, avec `umask 077` dans le terminal, comme au pire des cas :

| Étape | Résultat |
| --- | --- |
| Effacement complet, puis installation neuve | Réussi (2 min 11 s hors téléchargement d'Ollama et des modèles) |
| Santé et contrôle rapide | Réussi, `READY_FOR_FIRST_PROJECT` |
| Atelier, relais, bascule et retour | Réussi ; 401 sans mot de passe, 200 avec |
| Mise à niveau, puis réparation | Réussi |
| Retrait du relais, puis désinstallation | Réussi, aucune unité restante |

Rejoués juste avant, pendant l'écriture de ce lot : redémarrage complet, reconstitution depuis une sauvegarde externe, reprise d'une mise à niveau interrompue.

[Relevé de la répétition](evidence-v1/repetition.json). Le banc de répétition n'est pas versionné : il dépend de cette machine.

## 3. Campagne sur une seule version

Commit logiciel contrôlé : `642ba571ecf3eb259008115b409bd4826d447463`. Les commits suivants de ce lot ne changent que des documents, des preuves et un test. OpenClaw 2026.12.21, archive approuvée, Node 24.22.3, réseau coupé, modèles et services distants simulés.

**17 séries, 357 contrôles réussis, 0 échec, 0 ignoré.** Commandes, durées et versions : [relevé de la campagne](evidence-v1/campagne.json).

| Série | Réussis | Échecs | Durée | Détail |
| --- | --- | --- | --- | --- |
| Relais du navigateur | 22 | 0 | 295 s | [preuve](evidence-v1/relay.json) |
| Droits de l'identité quotidienne | 14 | 0 | 300 s | [preuve](evidence-v1/rights.json) |
| Deux identités | 13 | 0 | 215 s | [preuve](evidence-v1/identity.json) |
| Bascule et retour | 9 | 0 | 231 s | [preuve](evidence-v1/bascule.json) |
| Surfaces d'OpenClaw | 32 | 0 | 1146 s | [preuve](evidence-v1/surfaces.json) |
| Admission des générations | 19 | 0 | 295 s | [preuve](evidence-v1/admission.json) |
| Projets | 28 | 0 | 429 s | [preuve](evidence-v1/projects.json) |
| Missions | 27 | 0 | 439 s | [preuve](evidence-v1/missions.json) |
| Dialogues | 34 | 0 | 345 s | [preuve](evidence-v1/dialogues.json) |
| Recherche et documents | 27 | 0 | 298 s | [preuve](evidence-v1/integrations.json) |
| Pièces jointes | 38 | 0 | 269 s | [preuve](evidence-v1/attachments.json) |
| Résumé des conversations | 33 | 0 | 360 s | [preuve](evidence-v1/compaction.json) |
| Brouillon GitHub | 14 | 0 | 82 s | [preuve](evidence-v1/remote-draft.json) |
| Notion | 10 | 0 | 62 s | [preuve](evidence-v1/remote-notion.json) |
| Pannes GitHub et Notion | 8 | 0 | 67 s | [preuve](evidence-v1/remote-failures.json) |
| Sources GitHub et Notion | 12 | 0 | 58 s | [preuve](evidence-v1/remote-sources.json) |
| Confort | 17 | 0 | 146 s | [preuve](evidence-v1/comfort.json) |

### Des échecs avant ce résultat

Au premier passage, sept séries ont échoué : admission, confort, surfaces, et les quatre séries GitHub et Notion. Elles sont gardées dans le relevé.

- **Cause trouvée :** OpenClaw saute ses préparatifs de démarrage quand il juge la mémoire presque pleine. Dans la machine d'essai, le cache de fichiers comptait comme mémoire occupée.
- **Démontré :** l'appel public attendu au démarrage manque avant la libération du cache, et revient après. Pour admission et confort, la lenteur qui en découle est l'explication probable. Un troisième Gateway tournait aussi pendant admission, par ma faute.
- **Après libération :** les sept séries passent sans changer une ligne de code. Confort a été rejoué deux fois.
- **Sur le PC :** ce comptage est propre à la machine d'essai. Un PC à court de mémoire aurait quand même une page plus lente juste après le démarrage.

### Pourquoi certains nombres ont baissé

Aucun essai n'a été retiré. Pièces jointes, 42 puis 38 : un même contrôle de nettoyage était compté cinq fois, dans cinq rapports réunis depuis. Résumé, 36 puis 33 : même raison, avec un contrôle ajouté. GitHub et Notion : 44, inchangé, en quatre séries.

### Autres contrôles

| Contrôle | Environnement | Résultat | Commit |
| --- | --- | --- | --- |
| Tests Python | Machine d'essai, en trois parts | 5 000 réussis, 23 ignorés, 1 échec (V1-10), corrigé puis réussi | `642ba571` et documents |
| `validate`, `ruff`, `mypy` | Machine d'essai | Réussi | `642ba571` |
| `shellcheck` | Machine d'essai, version 0.9.0 | 68 remarques SC2317 de niveau info, déjà présentes ; aucune autre. La CI tranche avec sa version | `642ba571` |
| `native-schema`, `native-tools`, `native-prompt` | Vrai OpenClaw | Réussi | `642ba571` |
| `probe_native_surfaces.py` | Vrai OpenClaw | Réussi | `642ba571` |
| `update_openclaw.py --check` | npm, 26 décembre | `UP_TO_DATE`, 2026.12.21 | `642ba571` |
| Tests documentaires | Machine d'essai | Réussi | Ce lot |
| Tout ce qui dépend du PC | Fedora, B580, vrais modèles | `NOT_RUN` | — |

## 3 bis. Correction du 27 décembre

Commit logiciel actuel : `8648050fa9494a5a1f2c928b148f325c5f6ff390`. Il ajoute la correction CA-599-01 à `642ba571`, dans les scripts de `scripts/linux` et leurs tests. Rien ne change dans `src`, `config`, `plugins` ni dans le verrou d'OpenClaw. Les résultats du §2 et du §3 restent ceux de `642ba571` ; seuls ceux-ci sont rattachés au nouveau commit :

| Contrôle | Environnement | Résultat |
| --- | --- | --- |
| Service étranger en place : installation, désinstallation (relais actif puis inactif), activation et retrait du relais, réparation, mise à niveau, mode jeu, accès web | systemd réel, autre installation simulée | Refusés, service et relais inchangés |
| Fiche suivie à la lettre, puis désinstallation deux fois, réinstallation, mise à niveau, réparation, désinstallation | systemd réel | Réussi, aucune unité restante |
| Compte neuf, reconnexion, installation relancée (V1-14) | systemd réel | Arrêt attendu, puis réussi |
| Série : Relais du navigateur | Vrai OpenClaw | 22 réussis, 0 échec, 254 s |
| Série : Droits de l'identité quotidienne | Vrai OpenClaw | 14 réussis, 0 échec, 176 s |
| Série : Deux identités | Vrai OpenClaw | 13 réussis, 0 échec, 196 s |
| Série : Bascule et retour | Vrai OpenClaw | 9 réussis, 0 échec, 194 s |
| Série : Admission des générations | Vrai OpenClaw | 19 réussis, 0 échec, 316 s |
| Tests Python | Machine d'essai, en trois parts | 5 023 réussis, 23 ignorés, 0 échec |
| Tests réservés à un compte normal | Machine d'essai, sans root | 88 réussis |
| `validate`, `ruff`, `mypy`, `shellcheck` | Machine d'essai | Réussi ; mêmes 68 remarques d'information |

Les douze séries non rejouées n'utilisent aucun fichier modifié. [Relevé](evidence-v1/ca-599-01.json).

**Comment le service est reconnu.** ClawFedora lit la première ligne du fichier, et demande à systemd quel fichier il utilise vraiment. Un fichier d'une autre origine, un lien, un service masqué ou fourni par un paquet est étranger. Si systemd ne répond pas, la commande refuse aussi.

**Anciennes installations.** ClawFedora n'a jamais été installé sur le PC. Un service écrit par OpenClaw lors d'un essai plus ancien n'a pas notre première ligne : il est donc traité comme étranger. La marche à suivre est dans la fiche [Un autre service OpenClaw existe déjà](../fiches/09-entretenir.md#un-autre-service-openclaw-existe-déjà).

## 4. Matrice de traçabilité

`IMPLEMENTED_VERIFIED` veut dire : contrôlé sur cette version, avec des données fictives. Ce n'est jamais une preuve sur le PC.

| Exigence | Implémentation | Test | Preuve | État | Action restante |
| --- | --- | --- | --- | --- | --- |
| Installation complète et reprise après coupure | `scripts/linux/06_install.sh` | `tests/test_host_installation.py` | §2 | IMPLEMENTED_VERIFIED | C11 |
| Archive exacte, approuvée, sans avis élevé | `18_npm_closure.sh`, `policy.json` | `tests/test_install_integrity.py` | §2 et audit frais | IMPLEMENTED_VERIFIED | Refaire l'audit avant d'installer |
| Sept rôles, trois modèles | `config/`, `src/clawfedora/agents.py` | `tests/test_agents.py`, séries surfaces et dialogues | §3 | IMPLEMENTED_VERIFIED | N05, qualité réelle |
| Aucune génération hors admission | `inference_gate.py`, `native_admission.py`, toolkit | Séries admission et surfaces | §3 | IMPLEMENTED_VERIFIED | N06 |
| Une seule génération, 12 Go de mémoire vidéo | Verrou du worker, un modèle chargé dans Ollama | Série missions | §3 | IMPLEMENTED_VERIFIED | N05, N16 sur la B580 |
| Projets de bout en bout | `project_worker.py`, `native_missions.py` | Séries projets et missions | §3 | IMPLEMENTED_VERIFIED | N07 |
| Approbation humaine liée au contenu | `chat_approvals.py`, toolkit | Séries missions, intégrations, brouillons, Notion | §3 | IMPLEMENTED_VERIFIED | N07, N11 |
| Deux identités séparées dans le navigateur | `relay.py`, `config/relay` | Séries relais, droits, identité | §2 et §3 | IMPLEMENTED_VERIFIED | N02, N03 |
| Pièces jointes, tout ou rien | `native_attachments.py` | Série pièces jointes | §3 | IMPLEMENTED_VERIFIED | N08 |
| Résumé d'une longue conversation, neuf rubriques | Porte d'inférence, hook d'OpenClaw | Série résumé | §3 | IMPLEMENTED_PARTIAL | Structure prouvée ; le sens reste à juger (N09) |
| Recherche avec sources (G04) | `research_*.py`, `web_access.py` | Suites G04 | CI | IMPLEMENTED_VERIFIED | N10. G04-8 suspendu |
| Documents, tableurs, présentations (G03) | `document_*.py` | Suites G03 | CI | IMPLEMENTED_VERIFIED | N10, ouverture dans LibreOffice |
| GitHub et Notion depuis une conversation | `native_remote.py` | Séries brouillon, Notion, échecs, sources | §3 | IMPLEMENTED_VERIFIED | N11 avec de vrais services |
| Laboratoire DevOps isolé | `devops_lab.py`, `devops_sandbox.py` | Tests avec Podman simulé | CI | IMPLEMENTED_NOT_TESTED | Image réelle : N13 |
| Bureau Wayland | `desktop_*.py`, `22_wayland.sh` | Portail simulé | CI | IMPLEMENTED_NOT_TESTED | N13 |
| Confort et accessibilité | Interface d'OpenClaw | Série confort, Chromium | §3 | IMPLEMENTED_PARTIAL | Firefox et Orca : N12 |
| Bascule et retour | `29_bascule.sh`, `daily_surface.py` | Série bascule | §2 et §3 | IMPLEMENTED_VERIFIED | N14 |
| Sauvegarde, restauration, reconstitution | `lifecycle.py`, `08_backup_restore.sh` | `tests/test_backup_acceptance.py` | §2 | IMPLEMENTED_VERIFIED | N15, copie externe réelle |
| Mise à niveau, réparation, désinstallation, service d'une autre installation respecté | `12_`, `09_`, `10_` | `tests/test_uninstall_gateway.py` et autres | §2 et §3 bis | IMPLEMENTED_VERIFIED | À observer sur le PC |
| Performance sur la B580 | `gpu_acceptance.py` | Réponses simulées | — | REQUIRES_PHYSICAL_HOST | Campagne B580 |
| Retrait de l'Atelier | Bascule réversible seulement | Série bascule | §5 | DEFERRED_BY_DECISION | Décision après N14 |
| Routes de modèles distants | Retirées | Tests de refus | CI | NOT_APPLICABLE | Aucune |

## 5. Ce que seul l'Atelier sait faire

| Fonction | Utile ? | Dans OpenClaw | Autre moyen | Proposition |
| --- | --- | --- | --- | --- |
| Modifier le profil d'accompagnement | Oui, rarement | Non | Revenir à l'Atelier | Commande à ajouter après la V1, si le besoin se confirme |
| Reprendre une revue d'image | Peu | Non | Redemander la revue | Abandonner |
| Page des mesures | Oui, pour la réception | Non | Fichiers JSON de la campagne B580 | Garder les fichiers |
| Mettre en forme une page Notion | Selon l'usage | Texte simple d'un bloc | Dans Notion | Décider après N11 |

Aucune ne bloque la V1 : l'Atelier reste installé et reprend la main en une commande.

## 6. Feuille de route

**Groupe A**, indispensable à la V1 et faisable ici : rien ne reste. **Groupe B**, sur le PC. **Groupe C**, après la V1.

| Chantier | Réalisé | Preuve | Restant | Nécessaire pour la V1 |
| --- | --- | --- | --- | --- |
| G03 Documents | Cinq formats, sommaires, liens, reprise | Suites G03 | Ouverture réelle dans LibreOffice (B) | Oui, N10 |
| G04 Recherche | Plan, sources, contradictions, mode privé | Suites G04 | Vraies recherches (B). G04-8 suspendu (C) | Oui, N10 |
| G05 OpenClaw | T1 à T7, R18, confort | §3 | N01 à N16 (B) | Oui |
| G06 DevOps | Laboratoire, boucle d'Ornith, validateurs | CI, Podman simulé | Image réelle (B) | Le socle oui ; l'image peut attendre |
| G07 Graphisme et bureautique | Moteur de schémas, Draw.io, Excel, PowerPoint | CI, revues synthétiques | Revue humaine (B) ; nouveaux modèles (C) | Le socle oui |
| G08 Intelligence, pédagogie, mémoire | Profils, exercices guidés, recherche dans le projet | CI | Qualité réelle des réponses (B) ; mémoire par le sens (C) | Le socle oui |
| G09 Intégrations et ordinateur | GitHub, Notion, navigateur isolé, Wayland | §3 et CI | Comptes de test et GNOME réels (B) | Non pour l'usage de base |
| G10 Résilience et clôture | Sauvegarde, reprise, reconstitution, veille | §2 | N14, N15 (B) | Oui |
| E00 Réception | Carnet et procédures prêts | Ce lot | Tout exécuter (B) | **Oui, c'est le chemin critique** |
| E01 Modèles | Grilles et comparateurs | CI | Mesures réelles (B) ; autres modèles (C) | N05 suffit |
| E02 Recherche approfondie | Repris par G04 | CI | Corpus réel (C) | N10 suffit |
| E03 Mémoire | Recherche par mots, reprise de projet | CI | Recherche par le sens (C) | Non |
| E04 Missions | Repris par G05-T4 ; file de quatre projets en ligne de commande | §3 | File dans l'interface (C) | N07 suffit |
| E05 Studio documentaire | Repris par G03 | CI | Revue humaine (B) | N10 suffit |
| E06 Navigateur | Parcours isolé et approuvé | CI | Vrai essai (B) | Non |
| E07 Bureau | Observation et clic approuvés | CI, portail simulé | N13 (B) | Non |
| E08 DevOps isolé | Repris par G06 | CI | N13 (B) | Non |
| E09 GitHub et Notion | Repris par G05-T5d | §3 | N11 (B) | Non |
| E10 Pédagogie | Scénarios et grille sur 20 | CI | Notes humaines (B) | Non |
| E11 Performance et confort | Outils de mesure, confort Chromium | §3 | B580, Firefox (B) | N16 et N12 |
| E12 Sécurité et maintenance | Portes, verrous, audits, sauvegarde | §2 et §3 | N14, N15 (B) | Oui |
| E13 Projet complet | Scénario écrit | Document | Après la réception (C) | Non |

G06 à G10 n'ont jamais été ouverts comme lots : ces lignes rattachent leurs sujets au code existant. Rien n'est abandonné en silence. Les abandons assumés restent les modèles distants, Open WebUI et l'accès administrateur permanent.

**Après la V1, dans cet ordre :** contrôles `check_native_*` en CI ; décision sur l'Atelier ; G04-8 ; file de projets dans l'interface ; recherche par le sens.

## 7. Réserves

1. **Matériel, vrais modèles, vrai Fedora : `NOT_RUN`.** Aucune vitesse, aucune qualité de réponse n'est connue.
2. Node de Fedora sans les correctifs du 9 décembre (V1-11), tant que Fedora ne livre pas une version plus récente. **À revoir avant d'installer** (§8).
3. Cinq avis de sécurité modérés restent dans le candidat. Zéro élevé, zéro critique.
4. Exception Pillow, propriétaire Mathias, jusqu'au **5 janvier 2027** : la fonction touchée n'est jamais appelée. La 13.0.0 était toujours la dernière version publiée le 26 décembre : il faudra prolonger avec une nouvelle justification, ou corriger. Après cette date, la CI devient rouge, c'est voulu.
5. « Connect My GitHub » n'est pas qualifié pour `admin` (R07). Un programme lancé par ton compte Fedora peut joindre Ollama directement (R12).
6. Les séries sur le candidat ne tournent pas en CI : il faut les relancer à la main après un changement.
7. Le relais ne limite pas le nombre d'essais de mot de passe. Il n'est joignable que depuis ce PC.

## 8. Avant d'installer

1. Relire et fusionner la PR de ce lot, puis vérifier les 18 contrôles de `main`.
2. Relancer l'audit npm quelques jours avant : un nouvel avis élevé bloque l'installation, c'est voulu.
3. Avoir une sauvegarde de ce que contient le PC, sur un autre support.
4. Installer Fedora 45, monter le second disque sur `/data`, faire `sudo dnf upgrade`. Vérifier ensuite Node avec `node --version` (V1-11) : OpenClaw demande 24.24.0 ou plus récent. Si Fedora ne le livre pas encore, c'est à Mathias de choisir entre attendre et accepter la réserve par écrit.
5. Suivre le [guide](../INSTALLATION_SIMPLE_FEDORA45.md). Première commande du dépôt :

```bash
./menu.sh --action precheck
```

**Retour arrière :** `./menu.sh --action uninstall --apply` garde les projets, les modèles et les sauvegardes. Pour repartir d'une sauvegarde : [Tout reconstituer après une panne](../fiches/09-entretenir.md#tout-reconstituer-après-une-panne).

La V1 ne sera close qu'après les essais du [carnet](EXCELLENCE_E00_CARNET.md) et la décision écrite de Mathias.
