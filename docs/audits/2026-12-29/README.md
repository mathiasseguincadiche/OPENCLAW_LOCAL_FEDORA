# Alertes npm : candidat reconstruit — 29 et 30 décembre 2026

[← Revue du 28 décembre](../2026-12-28/README.md) · [Revue du 31 décembre](../2026-12-31/README.md) · [Contrat de livraison](../../validation/NPM_TAR8_DELIVERY.md) · [État](../../../STATUS.md)

**Le 29 décembre 2026, des avis publiés le jour même ont bloqué l'audit strict de `main`, sans changement de verrou.** Le candidat est reconstruit. Contrôle fait par le développeur : il n'est **pas indépendant**.

**Le 30 décembre, trois avis de plus ont touché ce premier candidat ou l'ancien.** Il a été reconstruit une seconde fois, avant toute fusion. Les chiffres et empreintes de cette page sont ceux du **second candidat**. Voir [ce qui a changé](#trois-avis-de-plus-le-30-décembre).

| | Avant (`d0c8105c…`) | Après (`821d45e4…`) |
| --- | --- | --- |
| Alertes de la version à installer | 2 élevées, 7 modérées, 3 faibles | **0 élevée, 2 modérées, 0 faible** |
| Alertes dans npm seul | 12 | **0** |
| Exceptions npm | 0 | 0 |
| Installation autorisée | Oui | **Non, en attente de Mathias** |

**Décision de Mathias, le 30 décembre : option A.** Les deux alertes modérées restantes viennent de la copie de `minimatch` d'OpenClaw. Les corriger casse une fonction d'OpenClaw. L'OpenClaw officiel est gardé tel quel. Voir [les options](#ce-qui-reste--minimatch-dans-openclaw).

## Les dix alertes

Sources : l'API d'avis du registre npm et la base OSV (copie des avis GitHub), qui concordent pour les versions installées. La page d'avis de GitHub n'est pas lisible depuis cette session.

| Paquet | Avis | Gravité | Versions touchées | Corrigé dans | Résultat |
| --- | --- | --- | --- | --- | --- |
| `tar` | [GHSA-qxp6-2fh7-hvwj](https://github.com/advisories/GHSA-qxp6-2fh7-hvwj) : archive coupée, le processus s'arrête | **Élevée** | 8.0.0 à 8.1.4 | 8.1.5 | Corrigé |
| `tar` | [GHSA-q6pp-gp3x-fc7h](https://github.com/advisories/GHSA-q6pp-gp3x-fc7h) : lecture de mémoire voisine | **Élevée** | 8.0.0 à 8.1.3 | 8.1.4 | Corrigé |
| `tar` | [GHSA-5vw7-xqq4-x9hg](https://github.com/advisories/GHSA-5vw7-xqq4-x9hg) : chemin très long, calcul sans fin | Modérée | 7.0.0 à 8.1.3 | 8.1.4 | Corrigé |
| `tar` | [GHSA-2h56-6pjq-xv8m](https://github.com/advisories/GHSA-2h56-6pjq-xv8m) : somme de contrôle mal lue | Faible | jusqu'à 8.1.5 | 8.1.6 | Corrigé |
| `tar` | [GHSA-9pfw-68pj-348w](https://github.com/advisories/GHSA-9pfw-68pj-348w) : nom de fichier interprété autrement que par GNU tar | Faible | jusqu'à 8.1.2 | 8.1.3 | Corrigé |
| `glob` | [GHSA-3g3m-2fjr-6pw4](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4) : un parcours annulé continue | Modérée | 9.0.0 à 13.0.6 ; 14.0.0 et 14.0.1 | 13.0.7 ; 14.0.2 | Corrigé |
| `glob` | [GHSA-qxr8-q827-836c](https://github.com/advisories/GHSA-qxr8-q827-836c) : limite oubliée sur les exclusions | Modérée | 13.0.5 à 14.0.5 | 14.0.6 | Corrigé |
| `postcss-selector-parser` | [GHSA-67xj-gfww-g738](https://github.com/advisories/GHSA-67xj-gfww-g738) : sélecteur fabriqué, calcul très long | Modérée | 7.0.0 à 7.1.7 ; 4.0.0-rc.0 à 6.1.5 | 7.1.8 ; 6.1.6 | Corrigé |
| `minimatch` | [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249) : motif fabriqué, calcul très long | Modérée | 7.0.0 à 11.0.0 | 11.0.1 | Corrigé dans npm, **reste dans OpenClaw** |
| `minimatch` | [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4) : `escape()` incomplet | Modérée | 7.4.0 à 11.0.7 | 11.0.8 | Corrigé dans npm, **reste dans OpenClaw** |

### Trois avis de plus le 30 décembre

Le contrôle « Dependency Review » de GitHub a bloqué la PR sur un avis publié dans la nuit. La base OSV en montre deux autres sur `tar`.

| Paquet | Avis | Gravité | Versions touchées | Premier candidat | Second candidat |
| --- | --- | --- | --- | --- | --- |
| `minimatch` | [GHSA-p9q2-3w37-w9wr](https://github.com/advisories/GHSA-p9q2-3w37-w9wr) : motif fabriqué, calcul très long | Modérée | 11.0.0 à 11.0.24 | **Touché** (11.0.11) | Corrigé (11.0.28) |
| `tar` | [GHSA-q375-c72j-q2hj](https://github.com/advisories/GHSA-q375-c72j-q2hj) : lecteur Windows dans un nom de fichier | Faible | jusqu'à 8.2.0 | **Touché** (8.1.12) | Corrigé (8.2.3) |
| `tar` | [GHSA-4fq2-59rh-c7cw](https://github.com/advisories/GHSA-4fq2-59rh-c7cw) : lien créé hors du dossier d'extraction | Modérée | dont la 8.1.1 de `main` | Déjà corrigé | Corrigé |

- Le `minimatch` 10.2.6 d'OpenClaw n'est **pas** touché par le nouvel avis : l'option A ne change pas.
- L'audit du registre npm ne connaissait pas encore l'avis `minimatch`. L'audit strict seul serait donc passé.
- La dernière version de `minimatch`, 11.0.31, a d'abord été essayée. La comparaison des deux npm l'a **refusée** : `npm pack` ajoutait un dossier `build/` pourtant exclu par `.npmignore`. Le défaut commence à la 11.0.29.
- Seuls `tar`, `minimatch` et deux petites dépendances de `minimatch` changent entre les deux candidats.

## Où étaient ces paquets

Les copies de `tar`, `glob` et `postcss-selector-parser` sont toutes **dans npm**. `minimatch` a deux copies : une dans npm, une utilisée par OpenClaw.

| Paquet | Demandé par |
| --- | --- |
| `tar` | npm, `pacote`, `node-gyp`, `libnpmdiff` |
| `glob` | npm, `cacache`, `@npmcli/map-workspaces`, `@npmcli/package-json`, `npm-packlist` |
| `minimatch` (dans npm) | npm, `glob`, `@npmcli/arborist`, `@npmcli/map-workspaces`, `libnpmdiff`, `ignore-walk`, `@tufjs/models` |
| `postcss-selector-parser` | `@npmcli/query` |
| `minimatch` 10.2.6 | `openclaw`, en version exacte |

`config/npm-runtime`, l'ancien verrou historique, garde des copies vulnérables. Il sert de référence et n'est jamais installé.

## Versions choisies

| Paquet | Avant | Après | Pourquoi celle-ci |
| --- | --- | --- | --- |
| `tar` | 8.1.1 | **8.2.3** | Il faut au moins la 8.2.1 pour l'avis du 30 décembre. Publiée le 28 décembre |
| `glob` | 13.0.6 | **14.0.8** | Dernière de la branche 14, celle qu'utilisent déjà les paquets de npm |
| `minimatch` (npm) | 10.2.5 | **11.0.28** | Il faut au moins la 11.0.25. À partir de la 11.0.29, `npm pack` ajoute des fichiers exclus : version refusée |
| `postcss-selector-parser` | 7.1.6 | **7.2.1** | Dans la plage que npm accepte ; la 7.2.0 est dépréciée |

npm 12.2.3 est la dernière version publiée. Elle demande encore `glob` 13 et `minimatch` 10, deux branches sans correctif complet. Mais les mainteneurs de npm ont déjà publié des versions qui acceptent les nouvelles : `cacache` 21.0.2, `@npmcli/map-workspaces` 6.0.1, `@npmcli/package-json` 8.0.1, `npm-packlist` 11.3.2, `ignore-walk` 9.0.1, `tuf-js` 6.0.3 et `@tufjs/models` 5.0.3. Pour les cinq premiers, **aucune ligne de code n'a changé**, seulement les versions demandées. Restaient trois fiches à modifier : npm, `@npmcli/arborist` et `libnpmdiff`.

## Reconstruction

Même processus qu'avant, avec trois ajouts :

- `stage_npm_tar8_source.py` modifie les trois fiches, et fait résoudre de nouveau onze entrées du verrou, pas plus ;
- la résolution s'arrête au 30 décembre 2026 à 0 h UTC (`--before`) : la reconstruction reste identique quand de nouvelles versions sortent ;
- une copie non prévue de l'un des quatre paquets, même imbriquée, est refusée dans le verrou et dans l'archive.

`compare_npm_matchers.cjs` est nouveau. Il compare le npm officiel et le npm reconstruit là où ces paquets servent. Il tourne dans la CI.

## Identité de la nouvelle archive

| Élément | Empreinte |
| --- | --- |
| Archive npm livrée (SHA-512) | `sha512-pEORfjUTX4QsBu6LBlKHreYXVhNSJtagBkc54eKjaaXkBuyvtZ+5bOsuLyexUlEcUmvmT9eNhRDMCOzVFwvW2w==` |
| Archive npm avant mise en forme (SHA-512) | `sha512-XHljJubFGWlGdgaBWz3tKIVnXaprcW3ywKZC5XIQ6QG/1iqUWMmrOW8ewqLQywfxt41i76HD9LVC5zGzudQvwA==` |
| Verrou de npm régénéré (SHA-512) | `sha512-jUfF55e8F7juKLvyW4nZvmWBK7ZwF+58ffvoZeqUq3bv/O/TM8r2sOTdRT2GKkaZX87GDUXyjkF3XuP8uKn23Q==` |
| Verrou candidat (SHA-256) | `821d45e458ca7116139822f54871f489161eb95977a4c37cfc871f5138fd811e` |
| Manifeste candidat (SHA-256), inchangé | `65685a044d0588ce4f9b4440158573a95acd4a5b2d3978f810fad6237f6e7676` |
| ZIP de livraison (SHA-256) | `21b11e71f1974f23fd22f2717cfda4770878d8a601fc6c1dc0ffa946ac7b5ad2` |

## Contrôles faits (hors CI, Node 24.22.3)

| Contrôle | Résultat |
| --- | --- |
| Verrou de npm régénéré deux fois, dossiers séparés | Identique |
| Archive et ZIP produits deux fois | Identiques |
| Essais de npm reconstruit (archive, puis archive livrée) | 24/24, puis 24/24 |
| npm officiel contre npm reconstruit : espaces de travail, `npm query`, `pack`, `diff`, aide, cache, règles TUF | 37/37 résultats attendus et identiques ([comparaison renforcée](#comparaison-des-deux-npm--ca-612-02) le 30 décembre) |
| Audit strict de l'archive npm (143 paquets) | PASS, aucune alerte |
| Audit strict de la livraison (530 paquets, 555 versions) | PASS, 0 critique, 0 élevée, 2 modérées, 0 faible, 0 exception |
| Recoupement avec toute la base OSV du 30 décembre (235 052 avis) | Les deux mêmes avis sur `minimatch` 10.2.6, aucun autre |
| `minimatch` 11.0.28 contre celui du npm officiel, 120 000 couples tirés au sort, réglages de npm | Aucune différence |
| Paquets modifiés hors de npm | **Aucun** : 41 367 fichiers installés, dont tout OpenClaw, sont identiques octet pour octet. Seul l'index écrit par npm lui-même change |
| Signature du registre des 14 paquets remplacés | 14/14 valides |
| Attestation de provenance (Sigstore) | 13/13 valides. `postcss-selector-parser` n'en publie pas |
| Vrai OpenClaw 2026.12.21, modèles simulés : configuration, outils des sept rôles, taille des consignes, fins de réponse | 4/4 `PASS` |
| [Sonde des surfaces d'OpenClaw](../../validation/evidence-npm-2026-12-30/probe-report.json) (SHA-256 `15519550c8141e15ac0a4bf409b6b1890c76de838b9c3d431e388467772ce69f`) | `PASS`. Mêmes observations qu'avec le candidat précédent |

**Un essai avait échoué.** Au premier passage de la sonde, deux gestes du navigateur ont dépassé leur délai, sur une machine à 25 tâches pour 4 cœurs. La sonde entière a été rejouée sur une machine calme, sans changer le code, et passe. Trois des quatre contrôles avaient aussi été coupés par un délai trop court, puis rejoués.

**Avec le second candidat, deux essais ont échoué avant de passer.** Ils attendaient une durée fixe, et OpenClaw a démarré plus lentement. La sonde cliquait « Stop » avant le début de la réponse, puis, après une première correction, trop tard. Dans ce second cas elle se terminait sans erreur alors que l'arrêt n'était pas prouvé. Elle attend désormais le vrai début du flux, et un arrêt non prouvé la fait échouer. Aucun critère n'est assoupli.

## Ce qui reste : `minimatch` dans OpenClaw

OpenClaw 2026.12.21 demande `minimatch` **10.2.6 exactement**. La 2026.12.23, dernière version publiée, aussi. Le mainteneur annonce que la branche 10 ne recevra pas de correctif gratuit.

**Imposer `minimatch` 11 casse OpenClaw.** Un service systemd peut charger des fichiers par motif, par exemple `EnvironmentFile=/dossier/*.env`. OpenClaw les cherche en vérifiant que `minimatch` lui a rendu une expression régulière. La version 11 rend un autre type d'objet. Essai avec le code exact d'OpenClaw, sur un dossier qui contient `a.env` et `b.env` :

| Motif | `minimatch` 10.2.6 | `minimatch` 11.0.11 et 11.0.28 |
| --- | --- | --- |
| `a.env` | `a.env` | `a.env` |
| `*.env`, `[ab].env`, `?.env` | `a.env`, `b.env` | **rien, et aucune erreur** |

Les autres usages d'OpenClaw ont été comparés sur 180 000 couples motif et chemin tirés au sort : seuls quelques motifs rares (`!(a)`, `*(a|b)`) diffèrent, face à un chemin vide.

L'exposition réelle est mesurée [plus bas](#exposition-mesurée--ca-612-01).

| Option | Alertes restantes | Conséquence |
| --- | --- | --- |
| **A. Garder la version d'OpenClaw (validée)** | 2 modérées | Aucun changement d'OpenClaw. L'audit strict passe sans exception. À revoir à chaque nouvelle version d'OpenClaw |
| B. Imposer `minimatch` 11 | 0 | Fonction systemd cassée sans message. ClawFedora ne s'en sert pas aujourd'hui, mais OpenClaw n'est plus dans l'état prévu par ses auteurs |
| C. Imposer `minimatch` 11 et corriger OpenClaw nous-mêmes | 0 | Il faut modifier et maintenir OpenClaw. L'archive officielle n'est plus vérifiable telle quelle |
| D. Attendre OpenClaw pour tout corriger | 12 | `main` et toutes les PR restent bloquées, sans date connue |

**Option A validée par Mathias le 30 décembre 2026.** Elle vaut pour ces deux avis seulement, dans ClawFedora tel qu'il est configuré. Elle ne dit pas que les failles n'existent pas, et n'accepte pas d'avance un futur avis sur `minimatch`. Elle n'approuve ni la fusion, ni l'archive, ni l'installation.

## Exposition mesurée : CA-612-01

Le contre-audit de ChatGPT demandait une preuve, pas une lecture du code. `check_minimatch_exposure.py` relève les usages, rejoue les deux avis et appelle les vraies fonctions d'OpenClaw. Il tourne dans la CI et **échoue si un usage, un réglage ou un résultat change**. Avec `--gateway`, il lance aussi un vrai OpenClaw dans la configuration de production. Depuis CA-612-03, la CI joue aussi cette partie.

| Avis | Classement |
| --- | --- |
| GHSA-g3hv-75wg-m249, CVE-2026-118764 : calcul très long | **Atteignable sous certaines conditions administratives** |
| GHSA-c859-jr93-m5j4, CVE-2026-140006 : `escape()` incomplet | **Non atteignable dans la configuration vérifiée** |

### Les usages dans OpenClaw 2026.12.21

Huit fichiers citent `minimatch`, et non six comme écrit d'abord. Deux le chargent sans s'en servir. Les six autres font neuf appels.

| Avis | Fonction concernée | Origine des données | Accessible aux agents | Protection existante | Risque résiduel | Preuve |
| --- | --- | --- | --- | --- | --- | --- |
| g3hv | Dossiers de mémoire en plus (`extraPaths`, `excludePaths`), 3 appels, **niveau 2** | Configuration, écrite par l'administrateur | Non : outils de configuration, d'écriture et de commande refusés aux sept rôles | Réglage absent, mémoire éteinte, droit `operator.admin` exigé | Un administrateur écrit un motif piégé **et** rallume la mémoire : OpenClaw peut se bloquer | Avis reproduit avec la vraie fonction : 64 variantes pour 6 répétitions. Essai dans OpenClaw |
| g3hv | Fichiers de démarrage des agents, niveau 1 | Configuration d'un greffon interne | Non | Greffon absent. L'étape vulnérable ne s'exécute pas sous le niveau 2 | Aucun connu | Étape comptée : 0 passage aux niveaux 0 et 1 |
| g3hv | Transfert de fichiers entre appareils, 2 appels, niveau 1 | Configuration de ce greffon | Non | Greffon hors de la liste autorisée, et même niveau 1 | Aucun connu | Idem |
| g3hv | Lecture des fichiers d'environnement de systemd, niveau 0 | Fichier de service, écrit par l'installation | Non | Niveau 0 | Aucun connu | Idem |
| c859 | Écriture du fichier de service systemd | Dossier d'état, plus un nom fixe | Non | Relu par systemd, qui n'interprète ni `!`, ni `#`, ni accolades | Aucun écart trouvé sur 25 noms piégés | Relecture par `minimatch` et par la fonction `glob` du système |
| c859 | Mise à jour d'OpenClaw par lui-même | Dossier temporaire créé par OpenClaw | Non | Mise à jour refusée | Même fonction `escape()` ; ce trajet n'est pas exécuté | Même essai de `escape()` ; appel relevé dans le code |

### D'où peut venir un motif

| Source | Peut-elle fournir un motif ou un chemin à ces fonctions ? |
| --- | --- |
| Administrateur | **Oui**, par la configuration. OpenClaw a accepté le réglage piégé, ce qui montre que l'essai est valable |
| Utilisateur quotidien | Non : `config.patch`, `config.set` et `config.apply` refusés ; `/config set` dans une discussion ne change rien |
| Agents | Non : pour chacun des sept rôles, le modèle demande lui-même le changement ; la configuration reste identique |
| Documents, dépôts GitHub, Notion | Aucun chemin trouvé dans le code. Leur texte arrive aux agents comme des données, et le motif piégé écrit dans une discussion n'est jamais compilé |
| Noms de fichiers sur le disque | Ils sont comparés à un motif, ils n'en deviennent pas un |

Pendant sept échanges, un témoin a noté chaque motif compilé par ce `minimatch` : **aucun**. Même après l'écriture du réglage piégé par l'administrateur, rien n'est compilé, car la mémoire reste éteinte. Le témoin est contrôlé : sur la vraie fonction de mémoire, il voit bien le motif.

### `escape()` : pourquoi un chemin complet ne suffisait pas

L'avis a quatre cas, tous reproduits. Deux exigent un `!` ou un `#` en tête : un chemin complet les écarte. Le troisième, une barre oblique inverse suivie d'accolades, **peut arriver dans un chemin complet**. Ce qui protège est donc la relecture : ni OpenClaw ni systemd n'y développent les accolades. Le quatrième demande un mode Windows qu'OpenClaw n'utilise pas ici. Dans un dossier rempli de fichiers leurres, chacun des 25 noms écrits par OpenClaw ne désigne que son propre fichier.

### Copies fondues dans d'autres fichiers

L'audit npm ne voit pas trois copies de `minimatch` incluses dans d'autres paquets : deux fichiers de `glob` dans npm, un de `playwright-core` dans OpenClaw. Les trois contiennent déjà les deux corrections.

### Ce que cette mesure ne prouve pas

- L'absence de chemin vient d'une lecture du code et de sept échanges avec des modèles simulés. Ce n'est pas une preuve pour tous les usages possibles.
- `glob` est celui de ce conteneur, avec les options de systemd. Un vrai service systemd n'a pas été lancé.
- Rallumer la mémoire d'OpenClaw, autoriser le transfert de fichiers ou changer de version oblige à refaire cette analyse.

[Relevé](../../validation/evidence-npm-2026-12-30/minimatch-report.json) (SHA-256 `00d19bd2eaffa592b81f60eb64b261ab70fa927c738c4189bdac1dd2e6864105`).

### Essai dans OpenClaw, rejoué à chaque fois : CA-612-03

Le second contre-audit de ChatGPT, sur `8c3df25b`, a relevé deux faiblesses de la preuve, pas une nouvelle faille.

| Constat | Correction |
| --- | --- |
| La CI ne jouait que l'analyse du code (`gateway=NOT_RUN`) | Le contrôle `distribution-rebuild` lance aussi OpenClaw, sur le candidat qu'il vient de construire. Le relevé est gardé avec les preuves du passage |
| La configuration n'était mesurée qu'après les sept agents | Elle est mesurée avant le premier agent, puis après **chaque** agent et **chaque** demande de l'appareil quotidien |

Chaque mesure compare le fichier entier et les empreintes qu'OpenClaw donne de sa configuration. Aucune différence n'est ignorée. L'administrateur passe seul, après les autres. Son écriture change quatre endroits, tous nommés : `memory`, le réglage demandé, et trois marques qu'OpenClaw 2026.12.21 ajoute à sa première écriture (`meta.lastTouchedVersion`, `meta.migrations.modelPolicyAllowlist`, `meta.migrations.skillLibraryToolSplit`). Tout autre changement fait échouer le contrôle.

**Un défaut de l'ancien essai est aussi corrigé.** OpenClaw redémarre après l'écriture de l'administrateur. L'échange suivant pouvait passer avant ce redémarrage, donc sans le motif piégé. L'essai attend maintenant qu'OpenClaw confirme avoir appliqué le réglage. Le résultat reste le même : aucun motif compilé.

Deux verdicts séparés sont affichés : `MINIMATCH_STATIC` pour le code, `MINIMATCH_GATEWAY` pour l'essai. Un essai absent, interrompu ou mal nettoyé échoue. Le relevé versé au dépôt porte les empreintes de ce dont il dépend : version d'OpenClaw, candidat, sonde, configuration des rôles et code des refus. Si l'un change, un test le déclare périmé.

## Comparaison des deux npm : CA-612-02

La comparaison acceptait deux npm qui échouent de la même façon. **Le défaut était réel, pas seulement possible** : le cas `cache-add` échouait des deux côtés et comptait comme réussi. npm 12.2.3 officiel refuse d'ajouter un dossier au cache, avec ou sans nos versions. Un autre cas, `:attr(keywords…)`, ne rendait rien.

Désormais, chaque cas a un résultat attendu, écrit à l'avance. Chaque npm est d'abord jugé seul, puis les deux sont comparés. Sont refusés : un échec partagé, une réponse vide, un délai dépassé, un arrêt anormal, un cas non joué et tout écart de contenu.

Les 31 cas sont gardés. Six s'ajoutent : l'ajout d'une archive au cache, qui marche, sa fabrication, deux recherches qui trouvent quelque chose, et deux refus voulus. Résultat : **37/37**, dont 34 réussites et 3 refus attendus. L'archive npm ne change pas.

## Réserves

- L'approbation du 26 décembre ne couvre pas ce verrou. Le brouillon `untagged-75ba358934d24b1abb6a`, construit sur `main`, est approuvé par une PR à part, que seul Mathias peut fusionner. Rien n'est installé.
- Les alertes ne sont corrigées qu'au 30 décembre 2026. `tar`, `glob` et `minimatch` publient très souvent ; un nouvel avis peut encore bloquer.
- Comme les précédentes, l'archive npm n'embarque pas les pages d'aide de npm. L'essai de recherche d'aide lui prête celles du npm officiel.
- Les autres séries natives ne sont pas rejouées : aucun fichier d'OpenClaw ne change.
- Contre-audit indépendant de ChatGPT sur `7b95aa02` : `GO_MERGE_WITH_RESERVATIONS`, avec CA-612-01 et CA-612-02. Second contre-audit sur `8c3df25b` : CA-612-03 demandé. Contre-audit de CA-612-03 : `NOT_RUN`. Essais sur le PC Fedora : `NOT_RUN`.
