# Dix alertes npm : candidat reconstruit — 29 décembre 2026

[← Revue du 28 décembre](../2026-12-28/README.md) · [Contrat de livraison](../../validation/NPM_TAR8_DELIVERY.md) · [État](../../../STATUS.md)

**Le 29 décembre 2026, des avis publiés le jour même ont bloqué l'audit strict de `main`, sans changement de verrou.** Le candidat est reconstruit. Contrôle fait par le développeur : il n'est **pas indépendant**.

| | Avant (`d0c8105c…`) | Après (`9dfdfd11…`) |
| --- | --- | --- |
| Alertes de la version à installer | 2 élevées, 6 modérées, 2 faibles | **0 élevée, 2 modérées, 0 faible** |
| Alertes dans npm seul | 10 | **0** |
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
| `tar` | 8.1.1 | **8.1.12** | 8.1.6 suffisait pour les avis. Les suivantes corrigent aussi un fichier extrait tronqué sans erreur après une écriture partielle. Publiée le 21 décembre |
| `glob` | 13.0.6 | **14.0.8** | Dernière de la branche 14, celle qu'utilisent déjà les paquets de npm |
| `minimatch` (npm) | 10.2.5 | **11.0.11** | Sans avis connu. Les 11.0.6 à 11.0.9 ont un autre avis, faible (GHSA-3924-r96c-gp9w) |
| `postcss-selector-parser` | 7.1.6 | **7.2.1** | Dans la plage que npm accepte ; la 7.2.0 est dépréciée |

npm 12.2.3 est la dernière version publiée. Elle demande encore `glob` 13 et `minimatch` 10, deux branches sans correctif complet. Mais les mainteneurs de npm ont déjà publié des versions qui acceptent les nouvelles : `cacache` 21.0.2, `@npmcli/map-workspaces` 6.0.1, `@npmcli/package-json` 8.0.1, `npm-packlist` 11.3.2, `ignore-walk` 9.0.1, `tuf-js` 6.0.3 et `@tufjs/models` 5.0.3. Pour les cinq premiers, **aucune ligne de code n'a changé**, seulement les versions demandées. Restaient trois fiches à modifier : npm, `@npmcli/arborist` et `libnpmdiff`.

## Reconstruction

Même processus qu'avant, avec trois ajouts :

- `stage_npm_tar8_source.py` modifie les trois fiches, et fait résoudre de nouveau onze entrées du verrou, pas plus ;
- la résolution s'arrête au 22 décembre 2026 (`--before`) : la reconstruction reste identique quand de nouvelles versions sortent ;
- une copie non prévue de l'un des quatre paquets, même imbriquée, est refusée dans le verrou et dans l'archive.

`compare_npm_matchers.cjs` est nouveau. Il compare le npm officiel et le npm reconstruit là où ces paquets servent. Il tourne dans la CI.

## Identité de la nouvelle archive

| Élément | Empreinte |
| --- | --- |
| Archive npm livrée (SHA-512) | `sha512-iuWwx2y0B8dgG1svJZysHGO8lLn6PCqq2XIeRcBf+0irc4bddBPxcga4nJNILMIhYshMUrrug3FM+sZlcyJZxg==` |
| Archive npm avant mise en forme (SHA-512) | `sha512-OZVQ3vj6LDtRo2UET/mJDbwqB6NKYHJzo8OCdhOAWlwssvkJSGJ68i6ZokVk1owEGVPmX/ARuNhKanjAnMhyVg==` |
| Verrou de npm régénéré (SHA-512) | `sha512-mmWnlUvc0Yd3Cg2LKK8wGEao0eBLcBqSYuqs4QAYuy5Hl/9GjPBJxdwY9qQfQSkCLxEb+qjaIC2JwzoFVm0uVw==` |
| Verrou candidat (SHA-256) | `9dfdfd114c6e4427a2182d589bb9d14dab8f4e01c873f3b51f87f5fb93cc695a` |
| Manifeste candidat (SHA-256), inchangé | `65685a044d0588ce4f9b4440158573a95acd4a5b2d3978f810fad6237f6e7676` |
| ZIP de livraison (SHA-256) | `0cd48df266ce4ba829066531f5a103944f9817b9151fd68f3e5d6567d7100e38` |

## Contrôles faits (hors CI, Node 24.22.3)

| Contrôle | Résultat |
| --- | --- |
| Verrou de npm régénéré deux fois, dossiers séparés | Identique |
| Archive et ZIP produits deux fois | Identiques |
| Essais de npm reconstruit (archive, puis archive livrée) | 24/24, puis 24/24 |
| npm officiel contre npm reconstruit : espaces de travail, `npm query`, `pack`, `diff`, aide, cache, règles TUF | 37/37 résultats attendus et identiques ([comparaison renforcée](#comparaison-des-deux-npm--ca-612-02) le 30 décembre) |
| Audit strict de l'archive npm (143 paquets) | PASS, aucune alerte |
| Audit strict de la livraison (530 paquets, 556 versions) | PASS, 0 critique, 0 élevée, 2 modérées, 0 faible, 0 exception |
| Paquets modifiés hors de npm | **Aucun** : 41 367 fichiers installés, dont tout OpenClaw, sont identiques octet pour octet. Seul l'index écrit par npm lui-même change |
| Signature du registre des 13 paquets remplacés | 13/13 valides |
| Attestation de provenance (Sigstore) | 12/12 valides. `postcss-selector-parser` n'en publie pas |
| Vrai OpenClaw 2026.12.21, modèles simulés : configuration, outils des sept rôles, taille des consignes, fins de réponse | 4/4 `PASS` |
| [Sonde des surfaces d'OpenClaw](../../validation/evidence-npm-2026-12-29/probe-report.json) (SHA-256 `f68ce2a79f856885683fda184774e8d46daae7cd789dd1005e3a91ef3586fa8f`) | `PASS`. Mêmes observations qu'avec le candidat précédent |

**Un essai avait échoué.** Au premier passage de la sonde, deux gestes du navigateur ont dépassé leur délai, sur une machine à 25 tâches pour 4 cœurs. La sonde entière a été rejouée sur une machine calme, sans changer le code, et passe. Trois des quatre contrôles avaient aussi été coupés par un délai trop court, puis rejoués.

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
| D. Attendre OpenClaw pour tout corriger | 10 | `main` et toutes les PR restent bloquées, sans date connue |

**Option A validée par Mathias le 30 décembre 2026.** Elle vaut pour ces deux avis seulement, dans ClawFedora tel qu'il est configuré. Elle ne dit pas que les failles n'existent pas, et n'accepte pas d'avance un futur avis sur `minimatch`. Elle n'approuve ni la fusion, ni l'archive, ni l'installation.

## Exposition mesurée : CA-612-01

Le contre-audit de ChatGPT demandait une preuve, pas une lecture du code. `check_minimatch_exposure.py` relève les usages, rejoue les deux avis et appelle les vraies fonctions d'OpenClaw. Il tourne dans la CI et **échoue si un usage, un réglage ou un résultat change**. Avec `--gateway`, il lance aussi un vrai OpenClaw dans la configuration de production ; cette partie est jouée à la main.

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

[Relevé](../../validation/evidence-npm-2026-12-29/minimatch-report.json) (SHA-256 `60b754fc0f20ffb41511e340d6fbfd909a2715a6e7e2d32da1da995a32ab3282`).

## Comparaison des deux npm : CA-612-02

La comparaison acceptait deux npm qui échouent de la même façon. **Le défaut était réel, pas seulement possible** : le cas `cache-add` échouait des deux côtés et comptait comme réussi. npm 12.2.3 officiel refuse d'ajouter un dossier au cache, avec ou sans nos versions. Un autre cas, `:attr(keywords…)`, ne rendait rien.

Désormais, chaque cas a un résultat attendu, écrit à l'avance. Chaque npm est d'abord jugé seul, puis les deux sont comparés. Sont refusés : un échec partagé, une réponse vide, un délai dépassé, un arrêt anormal, un cas non joué et tout écart de contenu.

Les 31 cas sont gardés. Six s'ajoutent : l'ajout d'une archive au cache, qui marche, sa fabrication, deux recherches qui trouvent quelque chose, et deux refus voulus. Résultat : **37/37**, dont 34 réussites et 3 refus attendus. L'archive npm ne change pas.

## Réserves

- **Installation refusée** : `deployment_approved` vaut `false`. L'approbation du 26 décembre ne couvre pas ce verrou. Après la fusion, il faut un nouveau brouillon construit sur `main`, puis une PR d'approbation à part.
- Les alertes ne sont corrigées qu'au 29 décembre 2026. `tar`, `glob` et `minimatch` publient très souvent ; un nouvel avis peut encore bloquer.
- Comme les précédentes, l'archive npm n'embarque pas les pages d'aide de npm. L'essai de recherche d'aide lui prête celles du npm officiel.
- Les autres séries natives ne sont pas rejouées : aucun fichier d'OpenClaw ne change.
- Contre-audit indépendant de ChatGPT sur `7b95aa02` : `GO_MERGE_WITH_RESERVATIONS`, avec CA-612-01 et CA-612-02. Contre-audit des corrections : `NOT_RUN`. Essais sur le PC Fedora : `NOT_RUN`.
