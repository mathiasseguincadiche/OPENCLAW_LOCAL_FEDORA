# Alertes npm sur `ws` et `glob` — 31 décembre 2026

[← Revue du 29 décembre](../2026-12-29/README.md) · [Contrat de livraison](../../validation/NPM_TAR8_DELIVERY.md) · [État](../../../STATUS.md)

**Des avis publiés après l'approbation du 30 décembre ont bloqué l'audit strict de `main`, sans changement de verrou.** Le candidat est reconstruit. Contrôle fait par le développeur : il n'est **pas indépendant**.

| | Avant (`821d45e4…`) | Après (`d4e4a6a6…`) |
| --- | --- | --- |
| Alertes de la version à installer | 4 élevées, 4 modérées, 1 faible | **0 élevée, 2 modérées, 0 faible** |
| Alertes dans npm seul | 3 | **0** |
| Exceptions npm | 0 | 0 |
| Installation autorisée | Oui | **Par la fusion de la PR d'approbation** |

Les deux alertes modérées restantes sont celles de `minimatch` 10.2.6 dans OpenClaw, déjà acceptées par Mathias le 30 décembre ([option A](../2026-12-29/README.md#ce-qui-reste--minimatch-dans-openclaw)). Aucune autre n'est acceptée.

## Les sept avis

| Paquet | Avis | Gravité | Corrigé dans | Résultat |
| --- | --- | --- | --- | --- |
| `ws` 8.23.0 | [GHSA-rx28-c24h-x234](https://github.com/advisories/GHSA-rx28-c24h-x234) : mémoire retenue par des morceaux de message | **Élevée** | 8.23.2 | Corrigé |
| `ws` 8.23.0 | [GHSA-w7p6-25gg-jppr](https://github.com/advisories/GHSA-w7p6-25gg-jppr) : le processus s'arrête | **Élevée** | 8.23.2 | Corrigé |
| `ws` 8.23.0 | [GHSA-25qv-j4h4-x525](https://github.com/advisories/GHSA-25qv-j4h4-x525) : le programme se fige | **Élevée** | 8.23.4 | Corrigé |
| `ws` 8.23.0 | [GHSA-8862-65x6-997w](https://github.com/advisories/GHSA-8862-65x6-997w) : décompression poursuivie après la limite | **Élevée** | 8.23.4 | Corrigé |
| `glob` 14.0.8 | [GHSA-c2rc-mfgr-7g6v](https://github.com/advisories/GHSA-c2rc-mfgr-7g6v) : exclusion perdue sous un dossier au nom contenant `\` | Modérée | 14.0.9 ; 15.0.3 | Corrigé |
| `glob` 14.0.8 | [GHSA-ph72-6qx5-m2gq](https://github.com/advisories/GHSA-ph72-6qx5-m2gq) : nom de dossier pris pour un motif | Modérée | 15.0.5 | Corrigé |
| `glob` 14.0.8 | [GHSA-w4g8-mp59-hhc3](https://github.com/advisories/GHSA-w4g8-mp59-hhc3) : dossier exclu lu quand même | Faible | 15.0.14 | Corrigé |

**Trois de ces avis sont sortis le 31 décembre, après la demande de correction** : les deux derniers de `ws` et le dernier de `glob`. Les versions minimales demandées au départ (`ws` 8.23.2, `glob` 15.0.5) n'auraient donc plus suffi. L'audit du registre npm ne les connaissait pas encore ; la base OSV les donne.

## Versions choisies

| Paquet | Avant | Après | Pourquoi celle-ci |
| --- | --- | --- | --- |
| `ws` | 8.23.0 | **8.23.4** | Dernière version. Même branche, mêmes conditions d'emploi |
| `glob` (dans npm) | 14.0.8 | **15.0.17** | Aucun `glob` 14 ne corrige les trois avis. Dernière version qui accepte `minimatch` 11.0.28 : à partir de la 15.0.18, il faut la 11.0.29, refusée le 30 décembre car `npm pack` ajoute des fichiers exclus |
| `path-scurry` (dans `glob`) | 3.0.3 | **4.1.8** | Demandé par `glob` 15 |

**OpenClaw ne corrige pas `ws` lui-même.** Les versions stables 2026.12.21 à 2026.12.24 et la bêta 2026.12.24-beta.3 demandent toutes `ws` 8.23.0 exactement. Changer d'OpenClaw n'aurait rien réglé. Le remplacement passe par le réglage `overrides`, déjà en place pour `ws` et cinq autres paquets. Aucun fichier d'OpenClaw n'est modifié.

**`glob` 15 est une version majeure.** Elle retire `globStream`. npm n'utilise que `glob()` et `globSync()`. Quatre paquets de npm demandent encore `glob` 14 : `cacache`, `@npmcli/map-workspaces`, `@npmcli/package-json` et `npm-packlist`. Dans l'archive livrée, une seule valeur change dans leur fiche : la version de `glob`. Leur code est inchangé.

## Compatibilité

Un contrôle neuf, `check_ws_glob_behaviour.mjs`, tourne dans la CI sur le candidat installé. Chaque cas a un résultat attendu, écrit à l'avance. Les sept avis y sont rejoués.

| | Ancien candidat | Nouveau candidat |
| --- | --- | --- |
| Fonctionnement de `ws` (8 cas) | 8/8 | **8/8** |
| Avis `ws` rejoués (4) | 0/4 | **4/4** |
| Fonctionnement de `glob` (13 cas) | 13/13 | **13/13** |
| Avis `glob` rejoués (3) | 0/3 | **3/3** |

| Avis `ws` | Ancien candidat | Nouveau candidat |
| --- | --- | --- |
| Mémoire retenue pour 1 024 octets utiles | 61 Mio | 0 Mio |
| Processus arrêtés sur 5 essais | 4 | 0 |
| Programme figé pour 200 Kio reçus octet par octet | plus de 50 s | moins de 0,1 s |
| Calcul après dépassement de la limite | plus de 8 s | environ 0,1 s |

Les huit cas de `ws` : connexion et texte Unicode, jeton absent, faux et valable, réponse en flux, interruption, coupure puis reprise, redémarrage du serveur, limite de taille, message en morceaux.

**Point sensible vérifié.** OpenClaw remplace la compression de `ws` par la sienne et lit pour cela des champs internes de `ws`. Une version différente aurait pu la désactiver sans message. L'essai charge le vrai module d'OpenClaw : il s'installe, compresse, et sa limite de taille se relève comme prévu.

`compare_npm_matchers.cjs` passe de 37 à **46 cas** : dossiers et fichiers aux noms accentués, japonais, avec espaces, crochets et accolades ; fichiers cachés ; exclusions ; contenu réel de l'archive lu avec `tar` ; reconstruction ; cache avec un contenu abîmé. Le npm officiel et le npm reconstruit donnent chacun le résultat attendu : **46/46**.

**Deux défauts du npm officiel 12.2.3, trouvés en écrivant ces cas.** Ils ne sont pas comptés comme des réussites et existent avec ou sans nos versions : `npm pack` oublie un fichier dont le chemin contient des crochets ou une barre inverse, et le cache n'est pas nettoyé s'il est rangé sous un tel chemin. ClawFedora n'est dans aucun des deux cas.

## Reconstruction et empreintes

Même processus qu'avant, deux fois, dans deux dossiers séparés : tout est identique, jusqu'au ZIP.

| Élément | Empreinte |
| --- | --- |
| Archive npm livrée (SHA-512) | `sha512-GapIYAnsZi1WQSs9OXcuIStJlE23Z//mekycj1Gkm9zJFQp8lFzc4tXteJ5u4evTt7+61UCkKRGOsSF2xXEyQA==` |
| Archive npm avant mise en forme (SHA-512) | `sha512-IzDb6sFtHiIONVDynmmU23m7hkubscCT1wupUkI5MT7jrr9cpNOjNrU6chR9eOQAXyWUmoQ3swdz5pDWcfGYdw==` |
| Verrou de npm régénéré (SHA-512) | `sha512-cd6dai5xph8RDOKBLd72VxDoGOmUWS2gOeOB6VqnygsJnh2hmsISpxtPW12rbLnEULfj9nQaqLcsWm8amPpn7w==` |
| Verrou candidat (SHA-256) | `d4e4a6a638439ad002f922a23ae63f7e4f288fed77e2a7b1b682d739dd7e4156` |
| Manifeste candidat (SHA-256) | `aa1cd6f3ef424b6f4d6d5e6b03cb3a129bdcf8c221139c47fef5dd988984eb11` |
| ZIP de livraison (SHA-256) | `61901029211b23a66363effb343092f33d5d244f1fbba8920db346929f4efc28` |

- **Origine** : signature du registre valide pour les 3 paquets. Attestation de provenance (Sigstore) valide pour `glob` et `path-scurry`. **`ws` n'en publie pas.**
- **Rien d'autre ne change** : comparés fichier par fichier, les paquets installés sont identiques, sauf `ws`, npm et l'index écrit par npm.
- **Audit strict** : 0 alerte pour l'archive npm (143 paquets). 0 critique, 0 élevée, 2 modérées, 0 exception pour la livraison (530 paquets, 555 versions).
- **Recoupement OSV du 31 décembre** (235 087 avis) : les deux mêmes avis sur `minimatch` 10.2.6, aucun autre.

## Contrôles avec le vrai OpenClaw

Modèles et services simulés, sans réseau, données fictives. Commit testé : `704d30dc9608a0724ccd2ef83230a8a853a16ac3`. Les commits suivants ne changent que deux fichiers de tests, la documentation et les relevés.

| Contrôle | Résultat |
| --- | --- |
| [Surfaces, porte et redémarrage](surfaces.md), ancienne et nouvelle distribution | 32/32 chacune, sans différence |
| Sept parcours de changement de bout en bout | 7/7 `PASS` |
| Admission, pièces jointes, bascule, dialogues, missions, relais, confort de l'interface | 7/7 `PASS` |
| Accès distant : brouillon, échecs, sources, Notion | 4/4 `PASS` |
| Droits, identité, projets, intégrations, longues conversations | 5/5 `PASS` |
| Configuration, outils des sept rôles, taille des consignes, fins de réponse | 4/4 `PASS` |
| [Sonde des surfaces](../../validation/evidence-npm-2026-12-31/probe-report.json) (SHA-256 `b82ccc17a475dd6244bb8935e1e00681c120a80dd741406c48f4813f1d3c1407`) | `PASS` |
| [Exposition à `minimatch`](../../validation/evidence-npm-2026-12-31/minimatch-report.json) (SHA-256 `b6abdc044447e1c0a749bf0a064b2f780dfb49d649e118de880fc6abbff6c481`) | `PASS` : l'acceptation du 30 décembre reste fondée |

Relevés faits au commit `10cc1e9629d496e2e2122c321a618c2b6bf8bd63`. Le candidat et ces scripts n'ont pas changé depuis, et la CI les rejoue à chaque envoi :

| Contrôle | Résultat |
| --- | --- |
| [`ws` et `glob`, nouveau candidat](../../validation/evidence-npm-2026-12-31/ws-glob-nouveau-candidat.json) (SHA-256 `305afd5e102170335129a4eb61575f7c70856b60222ce34e344b3d2a14eb295f`) | 28/28 |
| [`ws` et `glob`, ancien candidat](../../validation/evidence-npm-2026-12-31/ws-glob-ancien-candidat.json) (SHA-256 `9dec8ee72926a7b57faddaf50004b4428862c75bc148e3b458e7fd4ea1ff2c68`) | 21/28 : les sept avis, comme attendu |
| [Comparaison des deux npm](../../validation/evidence-npm-2026-12-31/npm-matchers-report.json) (SHA-256 `db67cff8d7d8ed808890726afaf673a46c0535788f036e9f6d76a4bbd15a9c20`) | 46/46 |

### Échecs du premier passage

Le premier passage (commit `10cc1e96`) a échoué sur onze contrôles : `surfaces`, les quatre accès distants et six autres. `comfort` n'avait pas démarré, faute d'une option. Tous passent maintenant sur la même distribution. Causes de `surfaces` : [page dédiée](surfaces.md).

| Contrôle | Ce que montre le relevé | Certitude |
| --- | --- | --- |
| `admission` | OpenClaw tué au bout de 20 s, avant que la question atteigne le modèle : rien à bloquer | **Démontré** : même vérification en échec sur l'ancienne et la nouvelle distribution quand la machine est ralentie |
| `missions` | Réponse relue trop tôt : le code affiché est celui de la question précédente. Aucun second titre accepté | Établi par le relevé |
| `attachments` | Réponse arrivée en retard, comptée dans la question suivante | Établi par le relevé |
| `relay` | Tout est correct, sauf la question pas encore arrivée au modèle | Fortement indiqué, non reproduit |
| `bascule`, `dialogues` | Une seule lecture faite trop tôt | Fortement indiqué, non reproduit à l'identique |
| Accès distant (4) | Fichier témoin absent : aucun contact réseau au démarrage, comme SURF-614-01 | Fortement indiqué |

**Essai croisé.** Les six contrôles ont été rejoués sur les deux distributions en même temps, chacune limitée à un cœur par file. **Mêmes réussites et mêmes échecs des deux côtés** : 4 contrôles passent, `admission` et `bascule` échouent sur la même vérification. Pour `admission`, l'instant de la coupure diffère un peu : avec l'ancienne, le tour venait d'être admis et tout est ensuite refusé ; avec la nouvelle, il ne l'était pas encore. Les deux comportements sont corrects.

**À retenir : ces contrôles ont des délais fixes.** Sur une machine très lente, ils peuvent échouer à tort. Leurs attentes n'ont pas été assouplies.

## Risque accepté : deux copies de `ws` embarquées dans OpenClaw

**Décision de Mathias du 31 décembre 2026 : maintien provisoire accepté**, pour ce périmètre seulement. Ce n'est pas une autorisation d'accepter d'autres vulnérabilités élevées.

| Composant livré avec OpenClaw 2026.12.21 | Fichier qui contient `ws` | SHA-256 du fichier |
| --- | --- | --- |
| `playwright-core` 1.66.0 | `lib/utilsBundle.js` | `56db6bdefa39eb38a5480d7745efe326666f798c1c7f2cba71dd9c411616934a` |
| `chrome-devtools-mcp` 1.12.0 | `build/src/third_party/index.js` | `35630b597be9cc96fa9c35700e4a181ea844523bf4ecd400a3aac3c32928e747` |

**Avis potentiellement applicables : les quatre avis élevés de `ws`** (GHSA-rx28-c24h-x234, GHSA-w7p6-25gg-jppr, GHSA-25qv-j4h4-x525, GHSA-8862-65x6-997w). Le code embarqué a été comparé aux versions officielles 8.23.0, 8.23.2 et 8.23.4 : les correctifs de 8.23.2 et de 8.23.4 n'y sont pas. Les attaques n'ont pas été rejouées contre ces copies. Elles permettent un déni de service.

**Pourquoi l'audit ne les montre pas.** `npm audit` et OSV lisent l'inventaire des paquets installés. Ici, `ws` n'est pas un paquet : son code est recopié dans celui d'un autre. « Zéro alerte élevée » vaut donc pour les 555 versions **inventoriées**, pas pour le code embarqué.

**Protections existantes**

- L'outil `browser` est refusé dans la configuration globale d'OpenClaw et dans les contrats des sept rôles. `exec`, `process` et `gateway` aussi.
- Seuls trois greffons sont autorisés : `parallel`, `clawfedora-toolkit` et `memory-core`. Celui du navigateur n'y est pas.
- Le Gateway n'écoute qu'en local. Il se sert du `ws` 8.23.4 corrigé.

**Preuves de non-chargement**

- Relevé des modules dans les processus d'OpenClaw en marche : seul `ws` 8.23.4 est chargé.
- Essai piégé : dans une vraie copie de l'installation, les deux fichiers ont été remplacés par un fichier qui plante s'il est chargé (vérifié : il plante bien). Démarrage, cinq façons de poser une question, sonde des surfaces, parcours complet et contrôle de l'interface : tout passe, et le piège n'est jamais déclenché.

**Limites de ces preuves.** Modèles simulés et données fictives, sur une machine d'essai. Elles couvrent les usages testés, pas tous les usages possibles. Une commande lancée à la main par le propriétaire (`openclaw browser`, par exemple) n'est pas couverte.

**La décision est à revoir :**

1. avant l'installation physique : chercher une version officielle corrigée ;
2. à tout changement d'OpenClaw, de `playwright-core` ou de `chrome-devtools-mcp` ;
3. à tout changement des outils, des greffons ou des permissions, surtout `browser` ;
4. si un nouvel avis touche `ws`.

Au 31 décembre, aucune version officielle ne corrige ces copies : OpenClaw 2026.12.25 garde les mêmes versions, et ni `playwright-core` 1.66.1 ni `chrome-devtools-mcp` 1.17.0 ne contiennent les correctifs. Aucun fork d'OpenClaw n'est créé.

**Hors de cette décision.** L'option Python `visual` de ClawFedora installe Playwright 1.66.1, qui embarque lui aussi un `ws` sans ces correctifs. Il n'est pas dans la livraison npm et l'installation standard ne le demande pas. À trancher à part, avant d'activer cette option.

## Réserves

- L'approbation du 30 décembre ne couvre pas ce verrou. Le brouillon `untagged-ac46f473f6fe4a9e2645`, construit sur `main`, est approuvé par une PR à part, que seul Mathias peut fusionner. Rien n'est installé.
- Les alertes ne sont corrigées qu'au 31 décembre 2026. `ws` et `glob` publient très souvent ; un nouvel avis peut encore bloquer.
- Contre-audit de la correction (PR #614) : `GO_MERGE_WITH_RESERVATIONS`. Contre-audit de l'approbation : `NOT_RUN`. Essais sur le PC Fedora : `NOT_RUN`.

## Suite, dans cet ordre

1. Contre-audit de ChatGPT, puis fusion par Mathias : fait (PR #614).
2. Reconstruction sur `main` et nouveau brouillon privé : fait (run [53000780422](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/53000780422)).
3. PR d'approbation à part, qui rattache la politique à ce brouillon : contre-audit de ChatGPT, puis fusion par Mathias.
4. Avant l'installation : audit npm à refaire et réexamen des copies de `ws` embarquées.
