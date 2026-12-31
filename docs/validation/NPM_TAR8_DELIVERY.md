# Livraison du runtime npm/tar — candidat contrôlé

**Statut : candidat OpenClaw 2026.12.21 reconstruit le 31 décembre 2026, approuvé
par la fusion de sa PR pour un seul brouillon ; installation physique à recevoir.** La politique
[`policy.json`](../../config/npm-tar8-candidate/policy.json) est la source de vérité :
versions, brouillon, run et empreintes. C11 et C12 ne sont pas exécutés sur le poste.

## Contrat de livraison

Le workflow **npm Tar8 Distribution Rebuild** reconstruit le candidat,
vérifie son SHA-512 épinglé, effectue les audits stricts, exporte trois
fichiers et rejoue la recette Fedora depuis ces fichiers indépendamment
vérifiés. Le cache de test n'est pas publié. Sur push `main`, reconstruction
hebdomadaire ou déclenchement manuel depuis `main`, après tous les contrôles réussis, il conserve
un artefact `npm-tar8-candidate-<sha>` pendant 90 jours, sous réserve de
la politique de conservation GitHub. Les PR ne publient aucun candidat.

Contenu attendu après extraction dans un répertoire privé neuf :

- `package.json` : OpenClaw et Parallel épinglés, npm local.
- `package-lock.json` : fermeture vérifiée, toutes plateformes incluses.
- `rebuild-inputs/npm-12.2.3.tgz` : archive portable exacte.

Aucun cache, secret, configuration utilisateur ou arbre installé ne doit
être livré. La reconstruction depuis la référence Git est répétable ;
l'artefact Actions n'est pas une distribution pérenne ni une release
signée. Le déclenchement manuel
avec `prepare_draft_release=true` prépare après qualification complète
un brouillon de release GitHub avec ZIP reproductible et SHA-256, sans
publication. Les PR vérifient la reproductibilité du ZIP sans droit
d'écriture. Le job main vérifie de nouveau le ZIP et le statut brouillon.
Le job de création du brouillon est distinct et ne lance aucun code
candidat. Le brouillon courant et son run sont dans le bloc `release` de la politique.
Aucun brouillon existant n'est écrasé automatiquement.
La publication publique et l'autorisation de déploiement restent des
décisions distinctes.

## Vérification par l'opérateur (sans installation)

Depuis le dépôt vérifié à la référence correspondante, avec Python 3 et
curl, en utilisateur non root :

```bash
bash scripts/linux/18_npm_closure.sh --verify-candidate /chemin/prive/candidat
```

Le contrôle refuse tout fichier supplémentaire ou lié, toute archive
différente du SHA-512 épinglé, tout changement non autorisé du graphe,
et reconstruit l'inventaire à partir de l'archive et du verrou. Il
interroge ensuite le registre officiel pour un audit frais sans
exception. Un échec réseau ou un avis élevé/critique bloque le résultat.
Le code du candidat n'est pas exécuté ; aucun préfixe n'est modifié.

Le verdict `NPM_CANDIDATE_VERIFICATION=PASS`
ne suffit pas seul à autoriser `--apply`. Le garde exige la politique
approuvée et l'installation refait un audit frais. Ne pas recopier le
candidat dans `config/npm-runtime`, ni réintroduire les exceptions.

### Conduite à tenir en cas d'avis élevé ou critique

1. Arrêter le déploiement et conserver le verdict d'audit, le nom/version du
   paquet, l'identifiant de l'avis, sa gravité et les chemins de dépendance.
2. Examiner avec l'opérateur l'exposition réelle et les versions corrigées ;
   privilégier un candidat reconstruit, vérifié et soumis à contre-audit.
3. Si une exception future est envisagée, consigner sa justification, son
   périmètre exact, les mesures compensatoires, le responsable, la date
   d'expiration et la décision humaine indépendante. Cette décision n'autorise
   pas l'installation avec la politique actuelle : toute évolution de politique
   exige une PR séparée et une requalification complète.
4. Relancer l'audit frais après correction et avant toute autorisation de
   déploiement. À l'expiration, réexaminer l'avis et retirer toute exception
   approuvée selon la procédure qui lui serait applicable.

Le candidat reste strictement sans exception npm : ne pas modifier
`config/dependency_audit_exceptions.json`, désactiver l'audit ou ignorer le garde
pour installer ce candidat.

## Préparation du candidat (sans activation)

La commande suivante prend un instantané des trois entrées, vérifie
l'archive et le SHA-256 exact du verrou qualifié par #418, refait
l'audit strict puis réhydrate uniquement le cache des archives
officielles épinglées. L'installation utilise le npm reconstruit dans
un namespace réseau privé, sans scripts de cycle de vie.

```bash
bash scripts/linux/18_npm_closure.sh --stage-candidate /chemin/prive/candidat
```

Fedora 45, Node compatible, Python, curl et unshare sont requis.
Le résultat indique le répertoire temporaire privé sous /tmp.
Il est conservé en cas de succès pour inspection ; il ne constitue
ni une installation active ni un stockage durable. En cas d'échec,
le répertoire de travail est supprimé. Si la création du namespace
est refusée, l'opération s'arrête sans solution de repli réseau.
Ne pas déplacer le répertoire dans le préfixe actif.

La CI Fedora utilise le même moteur de staging dans son conteneur
hors réseau. Elle vérifie aussi le nouveau module transactionnel
de pointeur atomique : un échec injecté restaure l'état initial ;
les tests unitaires couvrent le retour à un candidat précédent
validé, le refus des liens étrangers et les candidats non valides.
Le module ne prend pas en charge les arrêts brutaux du système,
le service Gateway ni la migration du préfixe historique.
La recette du namespace rootless sur le poste physique reste à faire.

## Raccordement au parcours géré

Le chemin `18_npm_closure.sh --apply` est désormais réservé au candidat
vérifié. Après validation et fusion de la politique, l'opérateur doit
placer les trois entrées du candidat
dans `<runtime-root>/runtime/downloads/npm-tar8-candidate/` sur le disque
géré, sans liens symboliques ni fichiers supplémentaires. Le script
rejoue la préparation, refuse le préfixe historique non migré, arrête
le Gateway géré et utilise une transaction isolée pour le nouveau
préfixe. Les chemins stables sont :

- `~/.openclaw/bin/openclaw` → `../current/node_modules/.bin/openclaw`
- `~/.openclaw/lib/node_modules` → `../current/node_modules`
- `~/.openclaw/current` → `releases/candidate-<id>`

Le verrou du worker sérialise les opérations gérées. Le pointeur est
restauré si le contrôle CLI échoue ; le candidat précédent reste sur
disque. Une installation historique ou un lien étranger est refusé,
sans suppression automatique. Ce refus est intentionnel : aucune
migration automatique d'un ancien arbre vulnérable n'est autorisée.
La réparation et la mise à niveau utilisent le même candidat ; le
contrôle de quarantaine précède l'arrêt des services en mise à niveau.
Le backup/restore d'état reste distinct de l'activation d'un runtime :
ne jamais restaurer un ancien arbre npm comme méthode de rollback.

La CI Fedora exerce le code d'activation sur un préfixe jetable,
sans systemd utilisateur réel. Ce test ne qualifie pas les services,
le namespace rootless du poste, ni une reprise après arrêt brutal.
La vérification du bundle npm compare les octets à l'archive épinglée ;
la fermeture externe est contrôlée par le lock, les identités et
l'installation hors réseau depuis les archives épinglées. Ce n'est
pas une attestation exhaustive d'intégrité du disque après installation.

## Politique versionnée du candidat

Le verrou exact (PR #420, correctif cross-spawn de la PR #431, OpenClaw 2026.12.7 de la PR #441, G-SEC-1 du 22 décembre 2026, puis OpenClaw 2026.12.21 le 26 décembre) est conservé dans
`config/npm-tar8-candidate/package-lock.json` avec son manifeste et
`policy.json`, qui nomme aussi le run et l'artefact de reconstruction.
Les entrées livrées doivent être identiques aux entrées versionnées,
et l'archive correspondre au SHA-512 épinglé. Le workflow Dependency
Audit ajoute un audit strict de ce verrou sur chaque PR, push et
exécution planifiée : zéro exception, zéro avis élevé ou critique.

`config/npm-runtime` demeure la référence historique quarantinée de
reconstruction. Les 23 anciennes exceptions npm sont archivées dans
[legacy-npm-exceptions.json](../audits/2026-12-04/legacy-npm-exceptions.json)
et retirées du registre actif. Les audits de production utilisent
exclusivement le verrou candidat et n'acceptent aucune exception npm.

La politique lie l'autorisation à un seul brouillon privé, à son run de
reconstruction sur `main` et à l'empreinte de son ZIP. Retrouver le brouillon
depuis les [Releases du dépôt](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/releases).

Le fichier `policy.json` permet aussi de révoquer l'autorisation.
Le garde refuse un verrou, une preuve de release ou un lien actif
différent ; le service Gateway vérifie le runtime actif avant démarrage
et utilise le pointeur stable. Sur chaque PR et chaque push `main`, le job
`distribution-rebuild` exécute les contrôles natifs OpenClaw (schéma, toolkit,
prompt et terminaison) avec Node 24.22.3, celui de Fedora 45, hors réseau externe, sur le candidat
reconstruit et vérifié dans le même runner. Aucun candidat de PR n'est publié
ni téléchargé depuis un ancien run `main`. Le contrôle obligatoire
`native-openclaw` vérifie le succès du job et l'attestation du SHA exact,
écrite seulement après les quatre sondes réussies. Un échec, un saut du job
ou une attestation absente/divergente échoue fermé. Le workflow reconstruit
également chaque semaine ; aucun repli sur le verrou historique.

Le bloc `release` porte aussi l'empreinte du verrou contenu dans le brouillon.
`deployment_approved: true` est refusé si elle diffère du verrou versionné : une
approbation ne peut pas passer d'une version à la suivante. Les empreintes et les
versions ne sont plus recopiées dans les scripts. Mise à jour en une commande :
[CONTRIBUTING.md](../../CONTRIBUTING.md#réviser-les-verrous-dinstallation).

## Correctif cross-spawn — 8 décembre 2026

L'audit strict planifié du 7 décembre a bloqué le verrou : cross-spawn
7.1.0 relève de GHSA-w3gc-668g-rf8f (sévérité élevée, corrigé en 7.1.1).
L'override et les deux verrous passent à cross-spawn 7.1.2, dont
l'empreinte SHA-512 a été recalculée sur l'archive du registre. Les
empreintes du manifeste et du verrou candidat sont mises à jour dans la
politique et les scripts de contrôle.

L'ancien brouillon untagged-3f9dceeb3310df6bbe76 contient l'ancien verrou
et n'est plus accepté. Le run main 47980369741 a reconstruit le candidat et
créé le brouillon privé untagged-0a21e843a6a8e2d6c8cf ; son ZIP contient
exactement le manifeste et le verrou versionnés. Les blocs `source` et
`release` de la politique pointent vers ces preuves. Le propriétaire a
réapprouvé ce brouillon le 8 décembre 2026 (`deployment_approved: true`).

Le 10 décembre 2026, OpenClaw et Parallel passent à 2026.12.7 (PR #441,
undici 8.14.1) ; le brouillon untagged-0a21e843a6a8e2d6c8cf n'est plus
accepté. Le run main 48607793451 a reconstruit le candidat et créé le
brouillon privé untagged-ca978e8de950f5a714c5, dont le ZIP contient
exactement le manifeste et le verrou versionnés. Les blocs `source` et
`release` de la politique pointent vers ces preuves. Le propriétaire a
réapprouvé ce brouillon le 10 décembre 2026 (`deployment_approved: true`).

## Correctif parse5 et npm sans promzard — 22 décembre 2026 (G-SEC-1)

Deux avis élevés publiés après le dernier audit vert ont bloqué l'audit strict
du verrou `ab3897bc…` : `parse5` 8.0.1 (dépendance exacte d'OpenClaw, corrigé
en 8.1.1) et `promzard` 4.0.0 (embarqué dans npm via `init-package-json`, sans
version corrigée). La politique sans exception est conservée : le candidat est
reconstruit avec un override `parse5` 8.1.1 et un npm 12.2.3 dérivé sans
`init-package-json` ni `promzard`. Dans ce npm, `npm init` sans initialiseur
refuse explicitement (`EUNSUPPORTED`) ; `npm init <initialiseur>` est inchangé.
Archive portable `sha512-30aYRcJo…SRlyicpg==`, verrou candidat
`2aa9e035…498dbc6`. L'audit strict repasse sans avis critique ou élevé, avec
cinq avis modérés à suivre. Détails, empreintes et mesures :
[revue du 22 décembre](../audits/2026-12-22/NPM_CANDIDATE.md).

`deployment_approved` repasse à `false` : le brouillon
untagged-ca978e8de950f5a714c5 ne correspond plus au verrou. Après fusion, le
run main reconstruit le candidat ; le déclenchement manuel depuis `main`
avec `prepare_draft_release=true` crée le nouveau brouillon privé. Une PR
séparée y rattachera les blocs `source` et `release`, puis Mathias décidera
d'une nouvelle approbation. (Fait le 26 décembre, avec la 2026.12.21 : voir plus bas.)

## Correctif domutils — 22 décembre 2026 (G-SEC-2)

Deux avis élevés sur `domutils` 3.2.2 ont de nouveau bloqué l'audit strict
après G-SEC-1. Cette copie n'était tirée que par le `htmlparser2` 10.1.0
imbriqué sous `linkedom`. L'override `htmlparser2` 12.0.0, la version
qu'OpenClaw utilise déjà, retire cette chaîne des deux verrous. L'archive npm
ne change pas. Nouveau verrou candidat `81342255…7417860`. L'audit strict
repasse sans avis critique ou élevé. `deployment_approved` restait `false` à cette date.
Détails : [revue du 22 décembre](../audits/2026-12-22/NPM_CANDIDATE.md#g-sec-2--domutils-322-le-même-jour).

## OpenClaw 2026.12.21 et approbation — 26 décembre 2026

Le candidat passe à OpenClaw et Parallel 2026.12.21. Le run main
[52000068706](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/52000068706)
l'a reconstruit et a créé le brouillon privé `untagged-6e555e54750b7cd35ad9`.
Mathias l'a approuvé en fusionnant la PR #598. Les brouillons précédents ne
sont plus acceptés. [Rapport](G05_MISE_A_JOUR_2026_12_21.md).

## tar, glob, minimatch et postcss-selector-parser — 29 et 30 décembre 2026

Dix avis, dont deux élevés sur `tar` 8.1.1, ont bloqué l'audit strict du verrou `d0c8105c…`. Trois autres ont suivi le 30 décembre. L'archive npm est reconstruite avec `tar` 8.2.3, `glob` 14.0.8, `minimatch` 11.0.28 et `postcss-selector-parser` 7.2.1. Nouveau verrou candidat `821d45e4…`, nouvelle archive `sha512-pEORfjUT…FwvW2w==`. Deux avis modérés restent sur le `minimatch` 10.2.6 qu'OpenClaw fixe lui-même. Mathias a validé ce maintien le 30 décembre (option A) ; `check_minimatch_exposure.py` et `compare_npm_matchers.cjs` le contrôlent dans la CI.

`deployment_approved` repasse à `false` : le brouillon `untagged-6e555e54750b7cd35ad9` contient l'ancien verrou et n'est plus accepté. [Revue complète](../audits/2026-12-29/README.md).

### Livraison reconstruite et approbation

Le run main [52677137561](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/52677137561) a reconstruit le candidat depuis `1e3441cb` et créé le brouillon privé `untagged-75ba358934d24b1abb6a`. Son ZIP est identique à celui attendu avant la reconstruction : `21b11e71f1974f23fd22f2717cfda4770878d8a601fc6c1dc0ffa946ac7b5ad2`. Mathias l'approuve en fusionnant la PR qui y rattache la politique. Le brouillon `untagged-6e555e54750b7cd35ad9` n'est plus accepté.

Cinq décisions restent distinctes : accepter les deux avis `minimatch` (option A, fait), fusionner la correction npm (PR #612, fait), qualifier la livraison reconstruite, l'approuver pour l'installation, la recevoir sur le PC (`NOT_RUN`).

## ws et glob — 31 décembre 2026

Sept nouveaux avis, dont quatre élevés sur `ws` 8.23.0, ont bloqué l'audit strict du verrou `821d45e4…`. `ws` passe à 8.23.4 dans OpenClaw, par le réglage `overrides` déjà en place. `glob` passe à 15.0.17 dans l'archive npm. Nouveau verrou candidat `d4e4a6a6…`, nouvelle archive `sha512-GapIYAns…xXEyQA==`, ZIP attendu `61901029211b23a66363effb343092f33d5d244f1fbba8920db346929f4efc28`. `check_ws_glob_behaviour.mjs` rejoue les sept avis et le fonctionnement des deux paquets dans la CI.

`deployment_approved` repasse à `false` : le brouillon `untagged-75ba358934d24b1abb6a` contient l'ancien verrou et n'est plus accepté. [Revue complète](../audits/2026-12-31/README.md).

### Livraison du 31 décembre et approbation

Le run main [53000780422](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/53000780422) a reconstruit le candidat depuis `ca0aa4c1` et créé le brouillon privé `untagged-ac46f473f6fe4a9e2645`. Son ZIP est identique à celui contre-audité avant la reconstruction. Mathias l'approuve en fusionnant la PR qui y rattache la politique.

Un risque reste hors de l'inventaire npm : deux copies de `ws` embarquées dans OpenClaw, [provisoirement acceptées par Mathias](../audits/2026-12-31/README.md#risque-accepté--deux-copies-de-ws-embarquées-dans-openclaw) et à revoir avant l'installation.

## Avant installation physique

1. Vérifier que `policy.json` contient toujours `deployment_approved: true`,
   et tous les contrôles du commit courant.
2. Télécharger le ZIP du brouillon avec le compte propriétaire du dépôt.
3. Vérifier son SHA-256 exact, puis son contenu ; suivre
   [l'installation simple](../INSTALLATION_SIMPLE_FEDORA45.md).
4. Lancer C11 : audit frais, staging et installation gérée. Ne pas
   migrer automatiquement une ancienne installation vulnérable.
5. Lancer C12 : Gateway réel, GNOME, matériel, maintenance et restauration.

La comparaison de manifeste Parallel repose sur la référence amont
`6a27c35`. Les avis modérés restent à suivre ; les audits bloquent
tout nouvel avis élevé ou critique. Aucun déploiement réel n'est attesté.
