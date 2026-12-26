# G05-T7 — Consolidation : ce qui est prouvé, ce qui manque

Dernier lot de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Il n'ajoute aucune fonction. Il relie les 27 cas de test prévus à leurs preuves, adapte le carnet d'essais du poste et complète les guides pour l'usage d'OpenClaw.

**Verdict logiciel proposé : `READY_FOR_NEXT_WORKSTREAM`.** Il veut dire que le développement de G05 est terminé, pas qu'OpenClaw est prêt pour un usage quotidien. **Verdict du poste, inchangé : `NOT_END_TO_END_QUALIFIED`.** Rien n'a été installé ni essayé sur le PC de Mathias.

## 1. Niveaux employés

| Niveau | Sens |
| --- | --- |
| `CANDIDAT` | Testé en CI et démontré sur OpenClaw 2026.12.7, avec des données fictives et des réponses de modèle simulées |
| `CI` | Testé en CI. Le candidat n'apporte au plus qu'un complément |
| `PARTIEL` | Une partie du critère n'est pas démontrée par le logiciel |
| `PHYSIQUE` | Démontrable seulement sur le poste |

Les contrôles sur le candidat se lancent à la main, hors CI. Leurs rapports versionnés datent du lot de chacun. Ils ont été rejoués depuis sur le code actuel, que T7 ne change pas : la plupart pour T6b ; pièces jointes (42 verdicts), compaction (36) et GitHub/Notion (44) pour T7, tous `PASS`.

## 2. Les 27 cas

La colonne « Preuves » compte les références CI, puis les verdicts sur le candidat. La liste exacte est dans [`rattachement.json`](evidence-g05-t7/rattachement.json). Une référence CI sans nom de test désigne le fichier entier.

| Cas | Objet | Niveau | Preuves | Ce qui reste |
| --- | --- | --- | --- | --- |
| T-01 | Versions, bundle, schéma | `CANDIDAT` | 6 · 2 | Candidat non approuvé pour le déploiement ; avertissement Node 24.18.0 à trancher. Configuration effective du poste : NOT_RUN |
| T-02 | Roster et routage | `CANDIDAT` | 5 · 3 | Un échange réel avec chacun des sept rôles : NOT_RUN |
| T-03 | Intégrité des modèles | `CI` | 4 · 0 | Une empreinte divergente n'a pas été essayée sur le candidat, seulement en CI. Empreintes réelles des trois modèles : NOT_RUN |
| T-04 | Entrées d'inférence | `CANDIDAT` | 9 · 7 | Un programme du même compte Fedora peut joindre Ollama directement : limite connue (R12) |
| T-05 | Hook absent, en erreur ou refus | `CANDIDAT` | 6 · 4 | Unités systemd de la porte et du Gateway : NOT_RUN |
| T-06 | Concurrence et maintenance | `CANDIDAT` | 7 · 8 | Arrêt réel d'Ollama après une génération interrompue : NOT_RUN |
| T-07 | Sortie partielle | `CANDIDAT` | 5 · 7 | Avec de vrais modèles, sur le poste : NOT_RUN |
| T-08 | Authentification et droits | `CANDIDAT` | 6 · 10 | Le rejeu d'une connexion navigateur enregistrée n'a pas été essayé. Le nombre d'essais de mot de passe du relais n'est pas limité |
| T-09 | Administration et modèles | `PARTIEL` | 5 · 8 | R18 ouvert : une partie des méthodes qu'un appareil quotidien peut appeler en écriture n'a pas été mesurée. Le greffon amont skill-workshop reste actif, décision à prendre |
| T-10 | Secrets et données | `CANDIDAT` | 7 · 6 | R07 ouvert : l'effet d'une connexion volontaire « Connect My GitHub » n'est pas qualifié. Ne pas utiliser ce bouton |
| T-11 | Vie privée | `PARTIEL` | 3 · 5 | Au démarrage, OpenClaw lit une fois le catalogue public clawhub.ai, sans donnée du poste. Aucun réglage ne le coupe : décision à prendre. Bouton « Connect My GitHub » : voir T-10 |
| T-12 | Séparation des rôles et projets | `CANDIDAT` | 6 · 8 | Aucun manque logiciel connu. Poste : NOT_RUN |
| T-13 | Fichiers et artefacts | `CANDIDAT` | 10 · 8 | OpenClaw garde sur le disque chaque fichier envoyé, même refusé. Coller une capture sous Wayland : NOT_RUN |
| T-14 | Historique | `CANDIDAT` | 6 · 8 | Une discussion de l'Atelier se relit, elle ne se reprend pas dans OpenClaw (choix D-G05-T4B-01). Vraies discussions : NOT_RUN |
| T-15 | Déroulement d'un projet | `CANDIDAT` | 6 · 4 | La demande de correction (/modifier) est testée en CI, pas sur le candidat. Réponses des rôles écrites d'avance : qualité réelle NOT_RUN |
| T-16 | Approbations | `CANDIDAT` | 6 · 8 | Un programme du même compte Fedora reste hors de cette protection (R12) |
| T-17 | Recherche (G04) | `CI` | 6 · 2 | Scénarios synthétiques. Vraie recherche sur le Web depuis OpenClaw : NOT_RUN. G04-8 suspendu |
| T-18 | Documents (G03) | `CI` | 5 · 2 | Ouverture dans Word et LibreOffice sur le poste : NOT_RUN |
| T-19 | GitHub et Notion | `CANDIDAT` | 7 · 8 | Faux services seulement : vrais GitHub, Notion et jetons NOT_RUN. Notion : tableaux, images et texte mis en forme n'existent que dans l'Atelier |
| T-20 | DevOps | `CI` | 6 · 1 | Podman est simulé en CI. Image de validation réelle : NOT_RUN |
| T-21 | Bureau et navigateur | `CI` | 6 · 1 | Depuis OpenClaw, seul l'état est affiché : l'action se lance dans un terminal. Consentement GNOME et Wayland réel : NOT_RUN |
| T-22 | Accessibilité et confort | `PARTIEL` | 5 · 4 | Clavier, thèmes, tailles d'écran, zoom et lecteur d'écran de l'interface OpenClaw : jamais mesurés. Les tests existants portent sur l'Atelier. Prévu au carnet (N12) |
| T-23 | Résilience | `CANDIDAT` | 6 · 8 | Coupure de courant, veille, redémarrage du poste et vraie copie externe : NOT_RUN |
| T-24 | Performance et ressources | `PHYSIQUE` | 0 · 0 | Rien n'est mesurable sans l'Arc B580 : débit, VRAM, mémoire, durée d'un résumé. NOT_RUN |
| T-25 | Installation et retrait | `CANDIDAT` | 9 · 4 | Services systemd, SELinux, paquet Caddy de Fedora, NetworkManager et firewalld : NOT_RUN |
| T-26 | Documentation et certitude | `CI` | 7 · 1 | Un test contrôle les liens, les preuves citées et les statuts, pas la justesse de chaque phrase : la relecture humaine reste nécessaire |
| T-27 | OpenClaw seule interface | `CANDIDAT` | 5 · 4 | Atteint seulement quand la bascule est faite. L'Atelier reste le défaut ; son retrait attend un usage réel et la décision de Mathias |

`tests/test_consolidation_g05.py` vérifie à chaque CI que chaque test cité existe, que chaque verdict cité est bien `PASS` et que ce tableau dit la même chose que le fichier. Il ne prouve pas qu'un test cité couvre tout son cas : ce choix a été fait à la lecture.

## 3. Ce qui manque encore

### Avant un usage quotidien, décisions de Mathias

| Sujet | Pourquoi |
| --- | --- |
| Approuver le candidat OpenClaw | Tant que ce n'est pas fait, ni le relais ni la bascule ne s'appliquent sur le poste |
| R18, méthodes d'écriture non mesurées | Un appareil quotidien peut appeler des méthodes d'OpenClaw dont l'effet n'a pas été mesuré : outils et applications MCP, import de compétences, partage public d'une session, notifications Web, connexions de comptes ([liste](G05_T2B_NATIVE_SURFACES.md)). L'ADR demande de les refuser ou de les mesurer avant l'usage quotidien. **C'est le principal manque logiciel** |
| Greffon amont `skill-workshop` | Actif par défaut. Ses générations sont refusées, mais le garder ou le couper reste à décider |
| Catalogue ClawHub au démarrage | Une lecture publique, sans donnée du poste, qu'aucun réglage ne coupe |
| Node 24.18.0 | OpenClaw recommande 24.22.1 ou plus |

### Connu et accepté pour l'instant

- « Connect My GitHub » (R07) : effet non qualifié, bouton à ne pas utiliser.
- Un programme lancé sous le même compte Fedora n'est pas arrêté par ces protections (R12).
- Le confort et l'accessibilité de l'interface OpenClaw n'ont jamais été mesurés : essai N12 du carnet.
- L'Atelier reste seul à offrir quelques fonctions ([rapport T6b §5](G05_T6B_BASCULE.md)). Il reste donc l'interface par défaut.

### Sur le poste

Tout est `NOT_RUN`. Le [carnet E00](EXCELLENCE_E00_CARNET.md#openclaw-au-quotidien--essais-complémentaires) contient désormais 16 essais propres à OpenClaw (N01 à N16), après les 21 étapes existantes, qui ne changent pas.

## 4. Parcours U01–U12

| Parcours | Rapport | Limite |
| --- | --- | --- |
| U01, U02 — discuter, changer de rôle | [T4b](G05_T4B_DIALOGUES.md) | Vrais modèles : `NOT_RUN` |
| U03, U04 — créer, reprendre un projet | [T3](G05_T3_PROJECTS_READ.md), [T4a](G05_T4A_MISSIONS.md), [T5b](G05_T5B_PIECES_JOINTES.md) | — |
| U05 — conduire une mission | [T4a](G05_T4A_MISSIONS.md) | `/modifier` testé en CI seulement |
| U06 — recherche approfondie | [T5a](G05_T5A_INTEGRATIONS.md) | Recherche dans le projet démontrée ; sur le Web, `NOT_RUN` |
| U07 — documents | [T5a](G05_T5A_INTEGRATIONS.md), [T5b](G05_T5B_PIECES_JOINTES.md) | — |
| U08 — laboratoire DevOps | [T5a](G05_T5A_INTEGRATIONS.md) | Par une tâche approuvée ; Podman réel `NOT_RUN` |
| U09 — GitHub et Notion | [T5d](G05_T5D_GITHUB_NOTION.md) | Faux services ; éditions riches de Notion dans l'Atelier seulement |
| U10 — bureau | [T5a](G05_T5A_INTEGRATIONS.md) | OpenClaw affiche l'état ; l'action reste dans un terminal |
| U11 — terminal | [T4b](G05_T4B_DIALOGUES.md), [T6b](G05_T6B_BASCULE.md) | Un terminal approuvé est administrateur |
| U12 — diagnostic et reprise | [T4b](G05_T4B_DIALOGUES.md), [T5c](G05_T5C_COMPACTION.md), [T6b](G05_T6B_BASCULE.md) | Panne réelle du poste : `NOT_RUN` |

## 5. Risques relus

| Risque | Conclusion |
| --- | --- |
| R09, perte des discussions | Traité en T4b et T6b sur données fictives |
| R10, fin de tour incertaine | Traité en T2a, T2b et T4b |
| R17, appels directs à Ollama | Vérifié ici : vision, revue sémantique, sondes, santé et mesures GPU prennent toutes le verrou commun. Un nouveau test échoue si une adresse de génération d'Ollama apparaît ailleurs dans le produit, ses scripts ou son greffon. Les comparaisons de modèles des workflows GitHub ne le prennent pas : ne pas les lancer sur le poste pendant l'usage |
| R05, R07, R12, R18 | Restent ouverts, voir §3 |

## 6. Guides

- [Conduire un projet dans OpenClaw](../fiches/04-atelier-projets.md#conduire-un-projet-dans-openclaw) : les commandes, dans l'ordre d'usage. Un test échoue si l'une manque ou n'existe plus.
- [Discuter dans OpenClaw](../fiches/03-discuter.md#discuter-dans-openclaw), [le schéma sans l'Atelier](../fiches/11-comment-ca-marche.md#sans-latelier-en-préparation), [dépannage](../fiches/10-depanner.md#la-page-openclaw-ne-souvre-pas).
- Les textes qui disaient « l'Atelier est la seule interface » disent maintenant « l'interface par défaut ». Partout, OpenClaw est annoncé « en préparation ».

## 7. Auto-audit

Fait par l'auteur du lot, à la demande de Mathias, sur `17de414e`. **Ce n'est pas un contre-audit indépendant.** Mathias a choisi de le retenir, sans attendre celui de ChatGPT.

| Gravité | Constat | Correction |
| --- | --- | --- |
| Moyenne | L'essai N03 du carnet invitait à vérifier que `admin` peut mettre à jour OpenClaw. Le faire aurait quitté la version épinglée | Essai limité à un réglage sans conséquence, remis ensuite ; mise à jour interdite |
| Moyenne | Pour R18, le registre proposait de se rabattre sur le terminal. Or un terminal approuvé est administrateur : plus de droits, pas moins | Repli retiré : garder l'Atelier |
| Moyenne | Le test de R17 ne cherchait que deux adresses d'Ollama, et pas dans les scripts. Un appel par une autre adresse passait (reproduit) | Toutes les adresses de génération, dans le produit, ses scripts et son greffon |
| Faible | Trois preuves étaient citées à tort. L'une constatait la lecture de ClawHub, donc le contraire d'une protection (T-11) ; les deux autres ne portaient pas sur le cas (T-20, T-22) | Retirées ; aucun niveau ne change |
| Faible | L'ADR disait encore l'option C (R03) non intégrée, alors que T6a l'a fait | Mis à jour |
| Faible | Le guide affirmait que navigateur et terminal partagent les mêmes conversations. Ce passage de l'un à l'autre n'a pas été mesuré | Affirmation retirée |
