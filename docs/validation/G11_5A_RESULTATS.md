[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Relevé des 74 scénarios](G11_5A_RELEVE.md) · [Guide](../G11_CHANGEMENT.md) · [Résultats G11-4B](G11_4B_RESULTATS.md) · [Index des validations](README.md)

# G11-5A — Qualification logicielle : résultats et limites

- **Date :** 29 décembre 2026
- **Base :** `306e73fd7192e2326c49259bc408df5380e00413` (G11-4B fusionné)
- **Commit essayé :** `78c90a239dcd460c2be74b4fb6980267a7b32506`. Les commits suivants de la PR ne changent que la documentation : le relevé refuse tout autre changement
- **Contrat :** [architecture G11, §29 et §30](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md#30-critères-de-clôture)
- **Environnement :** conteneur Linux sans réseau, OpenClaw 2026.12.21 réel (archive npm approuvée), Node 24, faux Ollama, faux GitHub et faux Notion locaux

**Verdict proposé :** `PARTIAL`. Onze critères de clôture sur douze sont tenus. Le **jeu réservé n'est pas joué** : ChatGPT en a retrouvé le fichier, et la [procédure](G11_5A_JEU_RESERVE.md) est prête. G11 n'est donc pas encore « qualifié logiciellement ». Ce relevé est écrit par le développeur : **il n'est pas indépendant**. Il corrige les cinq constats du [contre-audit de ChatGPT](#contre-audit-indépendant-de-chatgpt) et attend son nouvel avis.

## 1. Bilan des 74 scénarios

| Partie | `PASS` | `PARTIAL` | `FAIL` | `NOT_RUN` |
| --- | --- | --- | --- | --- |
| S, tests simulés | 71 | 1 | 0 | 1 |
| C, vrai OpenClaw isolé | 14 | 0 | 0 | 0 |
| P, sur le PC | 0 | 0 | 0 | 12 |

Le [relevé complet](G11_5A_RELEVE.md) donne, pour chaque scénario, l'exigence, les données, l'attendu, l'observé, la preuve, un verdict par partie et les limites.

- **37, `PARTIAL`.** Une demande répétée ne crée rien. Mais une première mission dont le texte ne change pas garde ses propres copies : l'Auditeur contrôle exactement ces fichiers. [Détail](G11_3_RESULTATS.md#scénario-37-ce-qui-est-prouvé).
- **73, `NOT_RUN`.** Jeu réservé, voir la section 5.

## 2. Critères de clôture (§30)

| N° | Critère | Preuve principale | Verdict |
| --- | --- | --- | --- |
| 1 | Aucune clôture avec une ligne ouverte | `test_closure_refuses_open_lines…`, `test_ca_604_09_closable_matrix` ; OpenClaw : clôture refusée avec une PR encore ouverte | `PASS` |
| 2 | Tout ce qui n'est pas lu est nommé | Scénarios 29, 35, 41, 46 ; copie d'OpsDesk : fichiers hors périmètre comptés | `PASS` |
| 3 | Une source inaccessible n'est jamais conforme | Scénarios 16, 17, 35, 36, 56 | `PASS` |
| 4 | Deux évolutions complètes, dont une avec modification simultanée | OpenClaw : `chain` et `both`, de la livraison ou du commit à la clôture | `PASS` |
| 5 | Aucune publication double, non approuvée ou périmée | Scénarios 21, 24, 48, 58, 71 ; `test_the_nine_interruptions_never_send_twice` | `PASS` |
| 6 | Un document retouché à la main traverse la chaîne intact | Scénarios 9, 12, 13 à l'octet près ; OpenClaw `both` : la phrase et la note personnelles sont gardées | `PASS` |
| 7 | Les 18 contrôles de CI restent verts, aucun seuil baissé | CI de la PR sur `3c3fb21a` : 20 réussis, 1 sauté. Le commit final se lit dans la PR. Aucun contrôle ni seuil modifié | `PASS` |
| 8 | Une source modifiée rouvre ses décisions, et elles seules | Scénarios 49, 52, 53, 54 | `PASS` |
| 9 | Aucune livraison validée n'échappe à l'analyse en silence | Scénarios 61, 63, 64 | `PASS` |
| 10 | Critères du jeu de référence, **jeu réservé compris** | Jeu connu : tenus, sans régression. Jeu réservé : **non joué** | `NOT_RUN` |
| 11 | Un dossier clos avec réserves n'est jamais « intégralement vérifié » | Scénario 68, `test_ca_604_05_global_views…` | `PASS` |
| 12 | La carte et les dossiers survivent à une restauration | Scénario 69, `test_journey_f_backup_and_restore_somewhere_else` | `PASS` |

## 3. Parcours dans le vrai OpenClaw

Nouveau contrôle `scripts/validation/check_native_changes.py`, hors CI. Tout est tapé dans des conversations de la vraie Gateway : configuration de production, vrais outils, vraie file de travail, vrais codes, vrai processus détaché.

| Étape | Ce qui est joué | Scénarios |
| --- | --- | --- |
| `chain` | Livraison, dossier ouvert seul, commit identique, mission, `/depot ensemble` avec PR et Notion, fusion, clôture | 25, 61, 64, 74 |
| `both` | GitHub **et** Notion modifiés en même temps, choix humain, nouvelle mission, deux envois séparés, clôture | 14 |
| `stale` | Texte, bloc Notion ou source changés après le code : rien ne part | 14, 24, 58, 71 |
| `partial` | PR réussie, Notion en échec, puis Notion seul repris | 21 |
| `lost` | Deux réponses perdues, relues, jamais renvoyées ; note tapée trop tard | 48, 71 |
| `isolation` | Deux projets sur le même dépôt, passage privé, source revenue, mission dépassée | 31, 47, 56, 66 |
| `opsdesk` | Copie locale de deux vrais commits d'OpsDesk, du commit à la clôture | 40 |

Nettoyage, jetons, codes et conditions d'envoi d'une étape comptent pour **chacun** de ses scénarios.

### OpsDesk, scénario 40

Toujours les deux mêmes commits publics, pour que l'essai puisse être refait :

- avant : `84e8cdb635552c946805a75f9517ef5fcc0b19fa` ;
- après : `dcf5a5e39eea56183dd37784e9c4160d1cfb6ed4`, qui change `compose.yaml`.

Document suivi : `docs/diagrams/README.md`. Le contenu est comparé par empreinte, sur le faux GitHub **et** dans la copie du projet.

| Moment | Contenu de `main` | Ligne | Destination |
| --- | --- | --- | --- |
| Avant la préparation | Original | `A_EXAMINER` | Aucune |
| Proposition relue par l'Auditeur | Original, aucune écriture | `PROPOSE` | Aucune |
| PR ouverte, puis relue | Original. Le texte approuvé est dans la PR seulement ; clôture refusée | `PROPOSE` | `TENTEE`, `PR_OUVERTE` |
| Fusion faite, pas encore lue | Nouveau texte | `PROPOSE` | `TENTEE` |
| Fusion lue | Nouveau texte, copie du projet identique | `VERIFIE` | `VERIFIEE`, `PR_FUSIONNEE`, commit de fusion |
| Clôture | Nouveau texte | `VERIFIE` | `CLOS`, décisions motivées, documents non lus comptés, aucune réserve à déclarer |

**Le vrai dépôt OpsDesk n’a jamais été touché** : le clone local est seulement lu, et ses branches, son commit et ses fichiers sont identiques avant et après. Le « GitHub » de l’essai est faux.

## 4. Défauts trouvés et limites observées

| ID | Priorité | Constat | Suite |
| --- | --- | --- | --- |
| G11-5A-01 | P2 | Après une page Notion relue et prouvée, l'état du projet disait encore « Notion : non contrôlé » et « Destinations distantes : NOT_CHECKED » | Corrigé : date de la dernière relecture. Après une restauration ou un import, l'écran redit « non contrôlé ». `test_g11_5a_01_…`, échoue sur l'ancien code |
| G11-5A-03 | P1 | Après la fusion de sa propre PR, une ligne déjà prouvée revenait à examiner et sa page Notion devenait `OBSOLETE`, dans deux cas : le document **écrit la version suivie par une règle**, ou il était modifié pendant le dossier. La clôture était bloquée à tort. Aucune fausse preuve, aucun envoi en trop. Présent dans `main` | Corrigé : le texte publié et la valeur qu'il déclare ne comptent plus comme un changement extérieur. Si cette valeur contredit encore sa source, la ligne revient à examiner. Trois tests dans `test_change_publications_simultaneous.py` ; les deux premiers échouent sur l'ancien code |
| G11-5A-02 | Ergonomie | `SANS_OBJET` tapé par erreur ne se corrige pas tant que rien ne change. C'est la règle du contrat (§15), elle n'est pas modifiée | À décider par Mathias, dans un lot séparé |

## 5. Jeu réservé (scénario 73)

> **Mise à jour du 29 décembre 2026.** ChatGPT a joué ce jeu : `PASS`, six critères bloquants tenus, rappel implicite de 30,77 % sous l'objectif de 50 %. [Chiffres et empreintes](G11_6_RESULTATS.md#1-point-de-départ). Le texte ci-dessous est celui d'avant l'essai.

`NOT_RUN`. ChatGPT a écrit douze cas et a retrouvé le fichier. Claude n'en connaît que l'empreinte : `75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f`.

Le moteur de repérage est **figé** et ne sera pas réglé après l'ouverture. Sur les 54 cas connus, chaque résultat est identique à celui de G11-1B. Un seul de ses fichiers a changé depuis : le lecteur de règles accepte `depends_on`, ajouté en G11-2.

**[Procédure pour ChatGPT ou Mathias](G11_5A_JEU_RESERVE.md)**, répétée de bout en bout avec un faux jeu. Si le résultat est mauvais, il est publié tel quel, et un nouveau jeu est nécessaire.

## 6. Contrôles exécutés

Tous sur le commit essayé.

| Contrôle | Résultat |
| --- | --- |
| Suite complète, Python 3.13 | 5 721 réussis, 23 sautés, aucun échec. Chaque essai sauté est nommé dans le [relevé](G11_5A_RELEVE.md) |
| Tests G11, GitHub et Notion, Python 3.12 | 576 réussis |
| Style, typage, `make validate` | `PASS` |
| Jeu connu, comparé à G11-1B | 54 cas, aucune régression ni perte : précision 0,8088, rappel 0,7319, rappel implicite 0,6636, identiques |
| Sept parcours dans OpenClaw réel | `PASS`, garanties comprises |
| Contrôles OpenClaw existants : brouillon, pannes, sources, Notion, outils, schéma, taille des consignes | `PASS` |

Pendant la mise au point du scénario 40, un contrôle a échoué : l'essai regardait la copie du premier import au lieu de la copie actualisée. L'endroit lu a été corrigé, le contrôle n'a pas été assoupli.

### Contre-audit indépendant de ChatGPT

| ID | Reproduction | Cause | Correction | Tests |
| --- | --- | --- | --- | --- |
| CA-609-04, P2 | Code commun ancien, fusion qui change le contexte, puis code individuel du même texte : utiliser l'ancien rendait le nouveau `OBSOLETE` | Une préparation était reconnue à son texte et à sa place seulement | Chaque aperçu a une identité propre ; contexte, contenu, texte de départ et destination sont aussi comparés. Un aperçu qui n'obtient pas de code ne remplace rien | `test_change_publications_order.py`, 17 essais : deux ordres, seul et en groupe |
| CA-610-01, P1 | Sur l'ancien générateur : échec et absence → `NOT_RUN` ; nettoyage en échec → `PASS` ; deux résultats opposés → `PASS` ; variante ignorée → `PASS` | Essais ignorés jetés, garanties sans numéro oubliées, dernier fichier lu gagnant | Échec d'abord ; puis `CONTRADICTOIRE`, `INCOMPLET`, `IGNORE`, `NOT_RUN`. Nombre de variantes prévu enregistré par pytest. Garanties comptées pour chaque scénario | `test_g11_releve.py` |
| CA-610-02, P1 | Un fichier de résultats sans commit était accepté | Aucune origine écrite dans les preuves | Commit, propreté, empreintes et environnement dans chaque preuve ; OpenClaw contrôlé par son verrou **et** ses fichiers installés. Changement de code, tests, configuration ou matrice : preuve refusée. Documentation seule : acceptée, et dite | `test_g11_releve.py`, `tests/conftest.py` |
| CA-610-03, P2 | Le parcours `opsdesk` ne regardait pas le contenu pendant la PR | Contrôle trop court | Six moments, neuf contrôles et deux garanties propres, en plus des trois garanties communes ; commits fixes | `check_native_changes.py --step opsdesk` |
| CA-610-04, P2 | Après restauration, relire une page laissait partout `NOT_CHECKED_AFTER_RESTORE` | Un seul état pour tout le projet | État calculé par destination. Une relecture ne rétablit qu'elle ; les autres sont nommées, y compris celles des dossiers clos avant la restauration | `test_change_destinations_read.py`, 8 essais |

### Contre-audit du développeur, non indépendant

| ID | Constat | Correction |
| --- | --- | --- |
| CA-5A-01 | Plusieurs `PASS` citaient un essai voisin : aucune boucle pour le 26, deux fichiers au lieu de dix pour le 5 | Scénarios 1, 3, 5, 8, 16, 17, 26, 30, 32, 41, 42 et 63 joués sur les données de la matrice : `test_g11_matrix_data.py` |
| CA-5A-02 | Un parcours OpenClaw manquant pouvait laisser un `PASS`, et le code joué n'était pas contrôlé | Parcours manquant : `NOT_RUN`. Autre code : relevé refusé |
| CA-5A-03 | Dans la première correction de G11-5A-03, deux valeurs non lues comptaient comme identiques | Une valeur non lue ne prouve rien |
| CA-5A-04 | « Relues une par une » affiché même si une seule destination l'était | « Dernière relecture », avec l'heure UTC |
| CA-5A-05 | Un test Draw.io remplaçait la recherche de programmes pour toute la session ; selon l'ordre, trois tests PDF échouaient. Déjà dans `main`. Le produit n'est pas touché, même avec `jbig2dec` installé | Le test charge la bibliothèque PDF avant ce remplacement. Aucune vérification retirée |

## 7. Refaire le relevé

Sur une copie propre du commit : un fichier modifié ou en plus, et la preuve est refusée.

```bash
.venv/bin/python -m pytest $(.venv/bin/python scripts/validation/g11_releve.py --tests) --junitxml ../s.xml
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py mesurer --reference tests/fixtures/g11-1/reference.json --controles --opsdesk CLONE > ../mesure.json
```

```bash
.venv/bin/python scripts/validation/g11_releve.py --junit ../s.xml --natif DOSSIER --mesure ../mesure.json --preuves ../preuves.json > ../releve.md
```

`DOSSIER` contient un résultat JSON par étape de `check_native_changes.py`, qui demande l'archive npm approuvée. Sans OpenClaw, le document se refait à l'identique depuis les [preuves conservées](preuves/G11_5A_PREUVES.json) :

```bash
.venv/bin/python scripts/validation/g11_releve.py --depuis docs/validation/preuves/G11_5A_PREUVES.json
```

Les preuves gardent commits, empreintes, versions, comptes et verdicts. Elles ne contiennent ni conversation, ni chemin personnel, ni jeton.

## 8. Ce que ce relevé ne prouve pas

- **Les preuves ne sont pas signées.** Elles protègent d'une erreur ou d'un mélange de versions, pas d'une falsification volontaire. Rejouer reste la vraie vérification.
- **Les modèles sont simulés.** Rien n'est dit de la qualité des textes, ni de la réaction d'un vrai modèle à un document piégé.
- **GitHub et Notion sont simulés.** Vrais délais, droits, limites de débit et TLS : `NOT_RUN`.
- **systemd réel : `NOT_RUN`.** Un systemd isolé n'a pas démarré proprement dans ce conteneur. C'était un renfort facultatif des scénarios 18, 20, 63 et 69.
- **Le PC, Fedora, la B580 : `NOT_RUN`.** Les douze parties P appartiennent à G11-5B, non commencé.
- **Dossiers d'archives :** seuls `archives`, `audits`, `evidence` et `legacy` sont reconnus. Un dossier `preuves` peut être proposé à la relecture pour rien. Le moteur reste figé jusqu'au jeu réservé.
- La clarté des explications (scénario 74) reste à juger par Mathias.
