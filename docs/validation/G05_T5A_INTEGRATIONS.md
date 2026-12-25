# G05-T5a — Recherches, documents et capacités depuis une conversation native

Première partie du lot T5 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Elle couvre ce qui reste sur le PC : recherche dans le projet (U06), documents et fichiers (U07), affichage des capacités du laboratoire et du bureau (U08, U10). Elle ferme aussi l'accès GitHub que le Gateway prenait seul (R07, R20).

**Les écritures GitHub et Notion depuis une conversation native ne sont pas dans cette PR.** Elles forment le lot T5d proposé : voir §5.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/native_integrations.py`, toolkit 0.10.0 (dix commandes), fermeture de GitHub dans `openclaw_config.py`, action `proposition` de `/approuver` |
| Testé automatiquement (CI) | `tests/test_native_integrations.py`, `tests/test_openclaw_config.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama, faux `gh` : 27 verdicts, [integrations-report.json](evidence-g05-t5a/integrations-report.json) (SHA-256 `51022c734b4acc9dcb78380a6cad9bcbdeb6af77e09597d3f985ad0b7b389e38`) |
| Inférence | **Simulée.** Aucune mesure de qualité ni de vitesse |
| GitHub, Notion, Wayland, Podman réels | `NOT_RUN` |
| Poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. GitHub fermé dans le Gateway (R07, R20)

**Constat, plus large que prévu.** R07 supposait un jeton repris de l'environnement. L'environnement du Gateway n'en contient pas, mais OpenClaw exécute aussi `gh auth token --hostname github.com` : il prend donc la connexion personnelle de `gh`, si elle existe sur le poste. Il s'en sert pour lire et pour « Publish PR ».

**Correction.** `gateway.github` désigne la boucle locale (`127.0.0.1`), où rien ne répond. Ce réglage amont décide à la fois de la recherche publique, des clones par adresse et de la connexion `gh` utilisée. Aucun composant ajouté.

| Demande d'un appareil quotidien | Réglage amont par défaut (témoin) | ClawFedora |
| --- | --- | --- |
| Recherche de dépôts | Contacte `api.github.com` | Refusée, aucun contact |
| Clone par adresse GitHub, dépôt de session | Accepté | Refusé : adresse non reconnue |
| État du compte, options de publication | Lit la connexion `gh`, contacte `api.github.com` | Répond sans la lire, aucun contact |
| Publier (« Publish PR »), depuis une copie de travail | Lit la connexion `gh`, contacte `api.github.com` | Refusé : aucun identifiant disponible |

**Risque résiduel, ouvert (réserve du contre-audit CA-583).** `users.github.authorize.start` (« Connect My GitHub ») contacte toujours `github.com` : aucun réglage ne le coupe. Il faut qu'une personne saisisse un code sur le site de GitHub. Ce qu'une telle connexion volontaire permettrait ensuite, publication comprise, n'est **ni mesuré ni qualifié**.

La fermeture **intégrale** de l'accès GitHub n'est donc pas démontrée. Seuls le sont les refus du tableau, sans connexion volontaire. **Ne pas utiliser ce bouton.** R07 reste ouvert sur ce point.

## 3. Commandes

Tapées par une personne, traitées par le Gateway sans modèle. Aucun outil de modèle ajouté, aucune permission changée.

| Commande | Effet |
| --- | --- |
| `/sources` | Sources du projet rattaché et état de lecture |
| `/chercher <mots>` | Passages cités : fichier, page, ligne, péremption. Chaque passage est recontrôlé avec l'empreinte du fichier ; un fichier modifié n'est plus cité. Pour une note de recherche : sources, dates, couverture, indépendance, contradictions |
| `/garder [titre]` | Garde la dernière réponse du rôle comme proposition. Refusé si elle est incomplète, interrompue ou suivie d'une question sans réponse (question refusée ou commande inconnue comprises) |
| `/propositions`, `/voir <n>` | Liste et relecture intégrale, page par page |
| `/accepter <n>` | Relecture intégrale, puis code à taper : `/approuver proposition <CODE>`. La proposition rejoint les notes du projet, pas les livrables |
| `/refuser <n>` | Écarte la proposition, qui reste lisible |
| `/livrables [n]` | Livrables du projet, empreintes, verdicts d'audit ; aperçu d'un texte |
| `/fichiers [n]` | Fichiers produits par le rôle dans **cette** conversation ; `<n>` en dépose une copie vérifiée dans `state/chat-files` |
| `/capacites` | Ce qui est configuré : Web, fichiers, laboratoire, GitHub/Notion, bureau. Un réglage n'est pas une réception : `NOT_RUN` est affiché |

Sauf `/fichiers` et `/capacites`, toutes exigent une conversation rattachée par `/projet <id>`.

## 4. Protections

- `/garder` et `/fichiers` lisent la conversation enregistrée par OpenClaw, pas ce qu'on leur dicte. Un reçu recopié dans un message ne fait apparaître aucun fichier : seul un résultat d'outil compte.
- Une proposition altérée n'est ni affichée ni acceptée. Un code sert une fois, pour ce projet, cette proposition et tout ce qui a été montré : numéro, titre, modèle, provenance et texte.
- Le texte d'un document n'est jamais retouché par l'interface. Un caractère invisible ou une coupure est nommé entre `⟨ ⟩`, signes que le document lui-même ne peut pas produire.
- Taille, empreinte et aperçu d'un livrable viennent d'une seule lecture. Un fichier qui change pendant cette lecture est refusé.
- Une copie n'écrase jamais un fichier différent, et un dossier lié est refusé.
- `/fichiers` rend la conversation inutilisable pour un premier rattachement : un fichier peut contenir des données de n'importe quelle origine.

## 5. Reste du lot T5

**T5d, proposé — GitHub et Notion depuis une conversation native.** Il manque une décision de Mathias : quel processus détient le jeton. Le Gateway n'en a volontairement aucun (règle §3.3 n° 4 de l'ADR). D'ici là, lecture, aperçu, approbation et écriture limitée restent dans l'Atelier, sans changement. T5d est nécessaire avant T6, sinon U09 disparaîtrait avec l'Atelier.

Laboratoire DevOps : il s'utilise par une tâche d'un plan approuvé (`/lancer`), comme avant. Bureau : `/capacites` lit seulement ce que le portail annonce ; l'action se lance dans un terminal, avec le consentement de GNOME.

## 6. Limites

1. `gh`, GitHub et Ollama sont simulés. Sur le poste, la fermeture reste à vérifier avec une vraie connexion `gh`.
2. `/chercher` est une recherche par mots, pas une recherche de sens. Un fichier ajouté depuis l'indexation n'est pas trouvé.
3. Les listes s'arrêtent à 40 fichiers ; une conversation de plus de 8 Mo n'est pas relue par `/garder` et `/fichiers`.
4. Les copies de `state/chat-files` ne sont jamais supprimées automatiquement.
5. Pièces jointes ([T5b](G05_T5B_PIECES_JOINTES.md)) et compaction ([T5c](G05_T5C_COMPACTION.md)) : fermées dans ce lot, traitées ensuite.

## 7. Mutations et non-régression

Vingt-quatre protections retirées une à une : 20 détectées du premier coup. Trois manquaient de test ; tests ajoutés, toutes détectées. La dernière est doublée par un second contrôle : seule, elle n'ouvre rien.

Contrôles précédents rejoués sur le candidat, à nouveau après les corrections CA-583 : dialogues 33/33, missions 27/27, projets 27/27, surfaces 32/32, admission 19/19, identités 13/13. `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi.

Lors du premier passage, avant CA-583, le contrôle des identités avait d'abord donné 12/13, lancé en même temps que d'autres : la première requête du modèle n'était pas encore arrivée quand la sonde a regardé, après 4 s fixes. Relancé seul, sans changement de code : 13/13.

## 8. Contre-audit CA-583

Tests écrits et lancés avant toute correction : 19 échecs. Après : tous verts. Le même contrôle du candidat a aussi été lancé sur l'ancien code ([rapport avant](evidence-g05-t5a/integrations-report-avant-ca583.json)) : 24 verdicts sur 27, les trois échecs étant ceux des trois constats (SHA-256 `6d56e4511551b62518484a9d5327c286919e161b31b8b4a8848159da8dffba70`).

| Constat | Cause reproduite | Correction |
| --- | --- | --- |
| CA-583-01 (P1) | Des remplacements de texte, faits pour l'interface, portaient aussi sur le document : une phrase était supprimée par `/voir`, une autre remplacée, un `!garder` dans un titre devenait `/garder`. Une liste « 1. 1. » pouvait s'afficher « 1. 2. ». Le titre et le modèle affichés n'étaient pas couverts par le code | Aucun remplacement ne touche plus un document. Seules les commandes écrites par le programme sont traduites. Le code et le mot de chaque page couvrent tout ce qui est montré |
| CA-583-02 (P2) | Tout message commençant par `/` passait pour une commande. Après une question refusée, `/garder` conservait même le message de refus d'OpenClaw | Une commande n'est reconnue que si le Gateway y a répondu lui-même, avec la même clé d'enregistrement. Les messages écrits par OpenClaw ne sont plus pris pour une réponse du rôle |
| CA-583-03 (P2) | Taille, empreinte et texte venaient de trois lectures | Une ouverture et une lecture uniques, contrôlées avant et après. `/fichiers` suit la même règle |

Essais ajoutés sur le candidat : un document de plusieurs pages imitant l'interface est reconstitué à l'identique depuis `/voir` et `/accepter`, puis retrouvé dans la note ; une question refusée bloque `/garder`, `/status` et `/etat` ne le bloquent pas ; un fichier est remplacé en continu pendant ses aperçus.

La correction de CA-583-01 est faite dans le code partagé. Elle protège donc aussi l'affichage des analyses et des plans (T4a), et l'Atelier annonce maintenant `!lancer` après l'accord d'un plan.

Vingt-trois protections de ces corrections retirées une à une : 19 détectées du premier coup, quatre tests ajoutés, toutes détectées ensuite.

CI : `quality` a été annulé une fois à sa limite de 15 minutes, sans test en échec, sur une machine plus lente. La couverture est maintenant mesurée avec `sys.monitoring` (`.coveragerc`) : mêmes tests, même seuil, même workflow.

**Limite.** Le document d'essai est écrit par le moteur de `/garder`, car le modèle simulé ne sait pas le produire. Le rendu visuel du Markdown par le navigateur n'est pas contrôlé ici : la comparaison porte sur le texte reçu par le client.

## 9. Rejouer

```bash
python scripts/validation/check_native_integrations.py --output /tmp/integrations-report.json
```

À lancer avec un compte non root, dans un espace réseau limité à la boucle locale, avec le candidat dans le `PATH`.
