# G05-T4b — Dialoguer, dans l'interface ou le terminal, sans rien perdre

Seconde partie du lot T4 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md), après [T4a](G05_T4A_MISSIONS.md). Elle couvre les dialogues (U01, U02, T-07), le terminal (U11), l'état de l'atelier (U12), l'archive des discussions de l'Atelier (R09, T-14) et la fin de T-23.

L'Atelier n'est pas retiré : c'est le lot T6.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/native_status.py`, `src/clawfedora/atelier_history.py`, toolkit 0.9.0 (`/etat`, mention des réponses inachevées), `scripts/linux/26_terminal.sh`, actions de `menu.sh`, correction de la sauvegarde (`lifecycle.py`) |
| Testé automatiquement (CI) | `tests/test_native_status.py`, `tests/test_atelier_history.py`, `tests/test_atelier_history_integrity.py`, ajouts dans `test_session_projects.py`, `test_native_missions.py` et `test_linux_scripts.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), vraie TUI dans un pseudo-terminal, Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 33 verdicts, [dialogues-report.json](evidence-g05-t4b/dialogues-report.json) (SHA-256 `22fdcd6d7c3ab60ad9d9e2b258771c3cdd0e76abf108aabcc04b05ada1f3edfa`) |
| Inférence | **Simulée.** Aucune mesure de qualité, de vitesse ni de carte graphique |
| Poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Défauts trouvés et corrigés

1. **Sauvegarde impossible après un démarrage du Gateway.** OpenClaw 2026.12.7 laisse des liens symboliques dans `state/openclaw/tmp`. La sauvegarde refuse tout lien : elle échouait donc, et avec elle la mise à niveau et la réparation, qui commencent par sauvegarder. `state/openclaw/tmp` et `state/openclaw/plugin-skills` (brouillon et index reconstruit par OpenClaw) ne sont plus sauvegardés. Partout ailleurs, un lien reste refusé.
2. **Réponse tronquée présentée comme complète.** Ni la TUI ni la Control UI ne signalaient une réponse arrêtée à la limite de longueur ou par une panne. Le toolkit ajoute maintenant la mention « Réponse incomplète » ou « Réponse interrompue » au message lui-même, au moment où il est enregistré.

## 3. Ce qui est mesuré sur le candidat

| Cas | Résultat |
| --- | --- |
| U01 | Question admise par le verrou commun, réponse affichée pendant l'écriture. `Échap` ferme la génération chez Ollama, garde le texte partiel et libère le verrou. Conversation retrouvée après fermeture, redémarrage et restauration |
| U02 | Changer de rôle ouvre un contexte propre à ce rôle ; revenir retrouve le premier. `/new` part de zéro |
| U11 | Un nouveau terminal n'envoie rien avant une approbation explicite. Mêmes commandes et mêmes codes que l'interface graphique. Machine occupée : refus, aucune requête. `--local` refusé tant que le Gateway tourne |
| U11, approbation | Un **vrai** code de création, envoyé comme message d'un tour d'agent (`openclaw agent --message`), reste du texte : rien n'est créé |
| U12 | `/etat` décrit le Gateway, la porte d'inférence, Ollama, le modèle et sa part en mémoire vidéo, les contrôles d'admission, le profil de la carte, le travail en cours, le mode privé, la dernière sauvegarde et les derniers traitements. Lecture seule, aucun modèle |
| T-07 | Six messages envoyés d'un coup dans une conversation existante : chacun gardé une fois, une seule génération à la fois. Même message renvoyé avec le même identifiant : une seule requête. Terminal tué pendant la réponse : réponse entière gardée, une seule requête |
| T-07, coupure | Connexion coupée : chaque essai d'OpenClaw reprend l'admission et le verrou, puis les rend (sonde ponctuelle, six essais en 40 s). Chaque début de réponse porte la mention ; la réponse entière n'en porte pas |
| T-14 | Export rejoué : aucun doublon, aucune réécriture. Interruption à chaque étape, versions divergentes et contenu hostile : en CI |
| T-23 | Arrêt et redémarrage du Gateway : aucune requête modèle, conversation intacte. Sauvegarde restaurée et vérifiée. Une conversation créée après la sauvegarde est absente après restauration ; un code d'approbation émis avant est refusé et ne crée rien |

Sonde ponctuelle dans la vraie Control UI (Chromium, hors rapport JSON) : la mention est visible en direct et après rechargement.

## 4. Discussions de l'Atelier (R09, T-14)

`atelier-history export` copie chaque discussion à l'identique dans `state/atelier-archive` (fichiers en lecture seule), avec une page lisible et les empreintes. Relancé, il n'ajoute que ce qui manque. Une discussion prolongée est mise à jour ; une version plus courte, différente ou altérée ne remplace jamais l'archive : elle est nommée et le résultat est `PARTIAL`.

Une demande en attente reste dans l'archive tant qu'une personne ne l'a pas abandonnée explicitement, ce qui l'inscrit au journal de récupération.

`atelier-history check --backup ARCHIVE` répond `READY` seulement si tout est archivé **et** identique dans une sauvegarde qu'il vient de restaurer à part, **et** si chaque fichier cité par une discussion, avec son reçu, est vérifié dans l'espace du rôle et dans cette sauvegarde restaurée.

L'export et le contrôle s'excluent avec les écritures de l'Atelier (`state/atelier-history.lock`). Pendant un tour, ils sont refusés. Pendant un export ou un contrôle, l'Atelier refuse la question avant de l'enregistrer ou de l'envoyer. C'est la condition préalable au retrait de l'Atelier (T6). Ces commandes ne suppriment jamais rien.

**Pas d'import dans les conversations OpenClaw**, volontairement. Les anciens messages deviendraient le contexte d'un rôle, sous un projet dont l'Atelier n'a pas enregistré l'identité complète : ce serait un risque de mélange entre projets.

## 5. Ce qui reste ouvert

- **Endpoint `chatCompletions`** : le streaming natif suffit pour les dialogues natifs. Il est gardé parce que l'Atelier s'en sert encore ; son retrait suit celui de l'Atelier (T6). Il en va de même du transport `chat_gateway`.
- Pièces jointes ([T5b](G05_T5B_PIECES_JOINTES.md)) et compaction ([T5c](G05_T5C_COMPACTION.md)) : fermées dans ce lot, traitées ensuite.

## 6. Limites

1. **Terminal approuvé = administrateur.** La TUI demande les droits d'administration, d'écriture, de lecture et d'approbation. Elle n'apporte donc pas la séparation décidée pour R03 : l'option C concerne l'interface quotidienne et reste à intégrer.
2. **Appareils approuvés sauvegardés.** Une restauration rétablit ceux de sa date. Les relire après une récupération (fiche Entretenir).
3. **Panne d'Ollama.** OpenClaw réessaie seul et garde chaque début de réponse. La mention entre dans le contexte des tours suivants.
4. **Conversation toute neuve.** Six messages envoyés d'un coup *avant* que la conversation existe se gênent dans OpenClaw : certains sont refusés avec une erreur visible, à renvoyer. Comportement amont, non modifié.
5. Les fichiers produits dans une discussion de l'Atelier sont nommés avec leur empreinte, pas copiés dans l'archive. Un fichier définitivement perdu empêche donc `READY` : le retrait de cette discussion demandera une décision de Mathias.
6. Si une extension de l'archive est coupée entre deux écritures **et** que la discussion continue avant l'export suivant, l'export refuse cette discussion au lieu de deviner. L'original reste intact.
7. Redémarrage sous systemd et poste Fedora : **non mesurés**. Le menu et le script du terminal sont testés avec un CLI factice ; seul l'appel `openclaw tui` lui-même est mesuré sur le candidat.

## 7. Mutations et non-régression

Trente-quatre protections retirées une à une : 29 détectées du premier coup. Les cinq autres manquaient de test ou de mutation valide ; tests ajoutés, toutes détectées.

Contrôles précédents rejoués sur le candidat avec ce code : missions 27/27, projets 27/27, surfaces 32/32, admission 19/19, identités 13/13. `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi.

## 8. Contre-audit CA-582

Trente-deux reproducteurs rouges sur `cb2b2b95`, tous verts après correction (`tests/test_atelier_history_integrity.py`). Les huit autres tests du fichier gardent les acquis ou vérifient le verrou et les compteurs, qui n'existaient pas.

| Constat | Correction |
| --- | --- |
| 01 — demande en attente effacée de l'archive par le retour d'un état antérieur | Une seule suite est acceptée : la même demande toujours en attente, sans nouveau message, ou son abandon inscrit à sa place dans le journal. Même texte retapé, demande différente ou journal incomplet : refus, archive gardée, `PARTIAL` |
| 02 — `READY` malgré des fichiers absents | Chaque fichier cité est relu avec son reçu et son empreinte, dans l'espace du rôle **et** dans la sauvegarde restaurée, y compris pour une discussion présente seulement dans l'archive. Un seul manquant ou altéré : `NOT_READY` |
| 03 — export possible au milieu d'un tour | Verrou noyau commun : partagé par les tours et les créations, exclusif pour l'export et le contrôle. Libéré par le système si le programme meurt. En plus, le contrôle relit les empreintes à la fin : un changement fait sans verrou donne `NOT_READY` |

Le verrou garantit aussi le constat 01 : l'export ne voit jamais une demande dont la réponse est en route. Une demande archivée en attente est donc toujours une fin inconnue.

Vingt et une protections retirées une à une : 17 détectées du premier coup ; tests ajoutés pour les quatre autres, toutes détectées.

Tout a été rejoué sur le candidat avec le code corrigé : dialogues 33/33 (deux verdicts ajoutés : demande en attente gardée, exclusion entre un tour et l'export) et les contrôles du §7. Les résultats des §1 et §7 sont ceux de ce rejeu.

**Limite.** Une copie à la main dans `state/atelier-chats` ne prend pas le verrou. Le contrôle la voit si elle survient pendant qu'il tourne ; l'export suivant applique les règles ci-dessus. Après une mise à jour, redémarrer l'Atelier : un ancien processus ne connaît pas ce verrou.

## 9. Rejouer

```bash
python scripts/validation/check_native_dialogues.py --output dialogues-report.json
```

Mêmes prérequis que les contrôles T2b à T4a. Environ cinq minutes ; `--steps` rejoue une partie. Ce contrôle n'est pas en CI (changement de workflow, décision requise).
