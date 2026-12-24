# G05-T5b — Pièces jointes dans une conversation native

Lot T5b de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md) : fichiers, documents, captures et images joints depuis la Control UI (U03, U07 ; T-12, T-13, T-16, T-22).

**Cette PR met `gateway.uploads.enabled` à `true`.** La fusionner vaut décision de réouverture (Mathias). Ce n'est pas une réouverture brute : OpenClaw accepte tout, c'est le toolkit qui décide de la suite.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/native_attachments.py`, commande `/joindre` et deux verrous dans le toolkit 0.11.0, `gateway.uploads` et `tools.media` dans `openclaw_config.py` |
| Testé automatiquement (CI) | `tests/test_native_attachments.py` et les tests existants adaptés |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 38 verdicts en cinq parties, [rapports](evidence-g05-t5b/) |
| Lecture réelle d'une image par Qwen 3.5 | `NOT_RUN`. Seule l'arrivée des octets exacts chez Ollama est démontrée |
| Wayland (coller une capture), poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Ce que fait OpenClaw sans protection

Mesuré avec les deux verrous du toolkit retirés (témoin du contrôle) et lors de l'étude préalable :

- Tout est accepté : programme, archive, SVG, HTML, `.env`, fausse image.
- Le texte d'un document entre dans la question, sans mention qu'il n'est pas fiable.
- Le fichier est copié dans l'espace de travail du rôle.
- Une image envoyée à un modèle qui ne lit pas les images disparaît. Le modèle répond quand même.
- Une image envoyée pendant une réponse est perdue de la même façon, même avec Qwen.

## 3. Règles

| Message | Effet |
| --- | --- |
| `/joindre` + fichiers | Ajoutés au projet rattaché, sans modèle |
| Question + images (PNG, JPEG, WebP, 4 au plus) | Transmise si le modèle du rôle lit les images : Qwen 3.5 seulement. Sinon refus expliqué |
| Question + document | Refus expliqué. Rien n'est lu, ni copié chez le rôle |
| Autre commande + fichier | Refus expliqué |

Un message avec fichier envoyé pendant une réponse attend la fin de celle-ci.

### `/joindre`

- **Formats** : texte UTF-8, PDF, DOCX, PPTX, XLSX, ODT, PNG, JPEG, WebP. Le contenu est contrôlé, pas seulement l'extension. Archives, programmes, HTML, SVG et documents à macros (VBA, anciennes macros Excel, macros et scripts ODT) sont refusés. Un objet incorporé dans un document est accepté mais jamais lu ni ouvert.
- **Limites** : 10 fichiers, 20 Mio chacun, 40 Mio en tout.
- **Tout ou rien** : un seul fichier refusé, et rien n'entre dans le projet. La réponse nomme le fichier et la raison. Un ajout coupé en cours de route (délai, arrêt, panne de courant) est annulé, au plus tard au `/joindre` suivant ; d'ici là, le projet refuse l'analyse et dit pourquoi.
- **Secrets** : le détecteur existant s'applique, nom de fichier compris.
- **Doublons** : même contenu, pas ajouté ; même nom, numéroté (`image-2.png`). Rien n'est remplacé.
- **Réponse** : nom, taille, début du SHA-256 et état de lecture de chaque fichier. Elle rappelle que ce contenu est une donnée, jamais une consigne.
- **Quand** : avant le début de l'analyse seulement, comme pour toute source.

## 4. Protections

- **Projet** : celui de la conversation, relu sous le verrou de travail. Aucun nom de projet ni chemin n'est accepté du client ou d'un modèle.
- **Fichiers** : ceux du message de la commande, une seule fois. Deux `/joindre` simultanés : aucun n'est reçu.
- **Lecture** : une seule ouverture, sans suivre de lien, d'un fichier ordinaire du dossier de réception d'OpenClaw.
- **Premier verrou** : avant qu'OpenClaw n'extraie ou ne copie quoi que ce soit.
- **Second verrou** : à l'admission du tour. Le nombre d'images réellement transmises doit être celui annoncé. Il couvre aussi les voies techniques (`agent`, question annexe, API compatible OpenAI).
- **Analyse annexe des médias** coupée (`tools.media`) : elle appellerait un modèle hors du tour admis.
- **Droits** : `/joindre` exige `operator.write` d'une personne. Terminal, installation de compétences et avatars d'agents restent réservés à l'administrateur.
- **Bibliothèque de compétences** : un appareil quotidien peut y écrire, mais une compétence ajoutée puis attachée n'atteint aucun rôle (mesuré). Point du rapport T2b tranché pour l'écriture de texte et l'attachement.

Sept agents, trois modèles, permissions des outils, dépendances, versions et workflows inchangés.

## 5. Défauts trouvés pendant le lot

| Défaut | Correction |
| --- | --- |
| Refuser un document pendant une réponse faisait échouer cette réponse (conflit d'écriture de l'historique d'OpenClaw) | Le message attend la fin du tour |
| Une image envoyée pendant une réponse n'arrivait pas au modèle, sans avertissement | Même correction : l'image est alors vraiment transmise |
| **Antérieur à ce lot** : quand un ajout de sources échouait tôt (secret détecté, nom déjà pris), le projet perdait ses textes déjà extraits | `project_intake.py` ne touche plus aux textes existants avant de les avoir mis de côté. Test rouge avant, vert après |

## 6. Limites

1. OpenClaw garde chaque fichier envoyé, même refusé, dans `state/openclaw/media/inbound` (dossier privé), sans suppression automatique. Ne joins pas un secret : il ne sera pas lu, mais il restera sur le disque et dans les sauvegardes, qui copient `state`.
2. Dans une conversation encore vide, un refus s'affiche mais disparaît si la page est rechargée. OpenClaw n'enregistre pas cette conversation.
3. Par l'API compatible OpenAI (option éteinte par défaut), le refus est une erreur 500 sans explication.
4. Une image jointe à une question n'entre pas dans le projet : utiliser `/joindre`.
5. Une image peut contenir du texte trompeur. Elle reste une donnée, mais aucun contrôle ne garantit la réaction du modèle. Ses droits, eux, ne changent pas.
6. Audio et vidéo : refusés.

## 7. Mutations et non-régression

Quarante-six protections retirées une à une : 36 détectées du premier coup, dix tests ajoutés ou resserrés, toutes détectées ensuite.

Contrôles précédents rejoués sur le candidat : dialogues 33/33, intégrations 27/27, missions 27/27, projets 27/27, admission 19/19, surfaces 32/32, identités 13/13. `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi. Cette relecture précède les corrections du §8, qui ne touchent ni la configuration ni l'admission.

L'ancien verdict « téléversement refusé » du contrôle des projets devient « document jamais lu par une question ». Les images sont contrôlées ici.

## 8. Auto-audit

Fait par l'auteur du code, à la demande de Mathias. **Ce n'est pas un contre-audit indépendant.**

| Constat | Gravité | Suite |
| --- | --- | --- |
| Un `/joindre` interrompu laissait le projet à moitié modifié : fichier présent, textes extraits absents, tout ajout suivant refusé | P1 | Journal d'annulation dans `project_intake.py`, valable aussi pour `/importer` et les sources GitHub/Notion. Arrêt simulé à six étapes, avec deux signaux. Délai de `/joindre` porté de 1 à 5 minutes |
| Les macros ODT et les anciennes macros Excel étaient acceptées, contrairement à ce que disait ce rapport | P2 | Refusées |
| L'ajout raté d'un dossier (source GitHub ou Notion) laissait ce dossier dans le projet. Antérieur à ce lot | P2 | Même journal |

Seize tests échouent sur l'ancien code et passent sur le nouveau.

Essayé sans trouver de défaut, sur le candidat :

- formes détournées de `/joindre` (`:`, majuscules, texte après la commande) : aucun fichier reçu ni transmis ;
- bouton Stop pendant qu'un message avec fichier attend : le message est abandonné ;
- pièces jointes de Workboard et `chat.inject` : réservés à l'administrateur ;
- rattachement à un projet après un document refusé : permis, le contenu n'ayant pas été lu.

Reste mineur : après Stop, renvoyer `/joindre` dans la minute peut répondre « deux envois simultanés ». Il suffit de recommencer.

## 9. Rejouer

```bash
python scripts/validation/check_native_attachments.py --output /tmp/attachments-report.json
```

`--steps` lance une partie seule (`questions`, `entries`, `during`, `join`, `witness`), environ une minute chacune. À lancer avec un compte non root, dans un espace réseau limité à la boucle locale, avec le candidat dans le `PATH`.
