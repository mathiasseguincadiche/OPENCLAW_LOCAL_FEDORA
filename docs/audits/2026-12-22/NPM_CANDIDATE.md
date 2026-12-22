# Candidat npm reconstruit — 22 décembre 2026 (G-SEC-1)

[← Contrat de livraison](../../validation/NPM_TAR8_DELIVERY.md) · [État](../../../STATUS.md) · [Sécurité](../../../SECURITY.md)

## Origine

De nouveaux avis publics ont fait échouer l'audit strict du verrou candidat `ab3897bc…` sur `main` (`b51a4738`), sans aucun changement de verrou :

| Paquet | Gravité | Provenance | Correctif amont |
| --- | --- | --- | --- |
| `parse5` 8.0.1 | élevée (déni de service) | dépendance exacte d'`openclaw` 2026.12.7 | 8.1.1 |
| `promzard` 4.0.0 ([GHSA-fc4x-77cm-c82f](https://github.com/advisories/GHSA-fc4x-77cm-c82f)) | élevée | embarqué dans npm 12.2.3 via `init-package-json` | aucun : 4.0.0 est la dernière version, npm 12.2.3 la dernière de npm |

La politique « zéro exception npm » (#422) est conservée. Mathias a choisi de **reconstruire le candidat** plutôt que d'admettre une exception.

## Modifications

1. **`parse5` 8.1.1 par override**, comme `cross-spawn` en décembre (#431). Les deux verrous changent : seules l'entrée `parse5` et une entrée `parse5/node_modules/entities` 9.0.0 sont touchées. `entities` 9.0.0 figurait déjà dans le verrou. L'override est déclaré dans `config/runtime_versions.yaml`, et `check_dependency_artifact_locks.py` vérifie qu'il est appliqué.
2. **npm 12.2.3 dérivé sans `promzard`**. `init-package-json` est le seul consommateur de `promzard`. Il ne sert qu'à `npm init` sans initialiseur (modèle interactif `package.json`). La migration de source revue (`stage_npm_tar8_source.py`) :
   - retire `init-package-json` des dépendances et du bundle de npm, ancres exactes et contrôle JSON ;
   - remplace, dans `lib/commands/init.js`, l'appel au modèle par un refus `EUNSUPPORTED` explicite ;
   - laisse inchangés `npm init <initialiseur>` et les autres commandes.

   ClawFedora et OpenClaw n'appellent jamais `npm init`. Le verrou régénéré ne perd que `init-package-json` et `promzard` ; `read` et `mute-stream` restent, car npm et `libnpmexec` les utilisent.
3. **Gardes ajoutés** : le verrou régénéré (`regenerate_npm_tar8_lock.py`) et l'inventaire de l'archive reconstruite (`verify_npm_tar8_rebuild.py`) refusent toute réapparition d'`init-package-json` ou de `promzard`. `lib/commands/init.js` rejoint les fichiers dont l'empreinte est vérifiée dans l'archive.

## Empreintes

| Élément | Avant | Après |
| --- | --- | --- |
| Verrou npm régénéré | `sha512-VwbIRDoG…5bLaw==` | `sha512-sc3MrXFu…xHI9wLOA==` |
| Archive npm reconstruite | `sha512-xzEFs6vM…gF0TM4w==` | `sha512-fy//42jz…tlmCfCg==` |
| Archive npm portable (livrée) | `sha512-qF1kzZ22…oZgqqFg==` | `sha512-30aYRcJo…SRlyicpg==` |
| Manifeste candidat (SHA-256) | `c374f161…b30181` | `8572329023af06a7ccad7797b556549c4f6130087c5969cf03fb8f5a4f0c1e1c` |
| Verrou candidat (SHA-256) | `ab3897bc…8571c` | `2aa9e03590b77003dc45d2c4514c07be71fbaa361e4ec3028cbce023e498dbc6` |

Avant de modifier quoi que ce soit, la chaîne du workflow *npm Tar8 Distribution Rebuild* a été rejouée hors CI (Node 24.22.3, Python 3.12) sur l'arbre de `main`. Elle redonne exactement les empreintes épinglées `xzEFs6…` et `qF1kzZ…` : l'environnement est donc équivalent à la CI. Avec les modifications, une reconstruction complète depuis zéro a redonné deux fois les mêmes empreintes. La CI de la PR refait la preuve de son côté.

## Résultats mesurés (22 décembre 2026)

| Contrôle | Résultat |
| --- | --- |
| Smoke de l'archive reconstruite, puis de l'archive portable | 24/24, puis 24/24 |
| Audit strict de l'archive npm (139 paquets) | PASS : 0 critique, 0 élevé, 4 modérés (`glob`, `minimatch`) |
| Préflight, cache épinglé (408 archives), verrou de fermeture, installation hors réseau, octets du bundle et liens | PASS |
| Audit strict de la fermeture (519 paquets, 548 versions) | PASS : 0 critique, 0 élevé, 5 modérés (`glob`, `minimatch`, `semver`), 0 exception |
| OpenClaw 2026.12.7 hors réseau : version, `setup`, `config validate`, manifeste Parallel, plugin chargé | PASS |
| Exports `parse5` utilisés par OpenClaw (`html`, `parse`, `parseFragment`, `ErrorCodes`, `defaultTreeAdapter`) et chargement des deux modules qui les importent | PASS |
| `check_npm_tar8_policy.py` (audit strict du verrou versionné) | PASS : 0 élevé, 5 modérés, 0 exception |

Les avertissements `npm warn tar ENOENT` émis pendant `npm pack` existent à l'identique sur `main` (96 occurrences) ; ils ne viennent pas de cette modification.

## Ce qui n'est pas fait

- **Déploiement refusé**, conformément au précédent #441 : `deployment_approved` repasse à `false`. Les blocs `source` et `release` de la politique désignent encore la release du 10 décembre, qui ne correspond plus au verrou. Après fusion, le run *main* reconstruit le candidat ; un déclenchement manuel depuis `main` avec `prepare_draft_release=true` crée un nouveau brouillon privé. Une PR distincte y rattachera la politique, puis Mathias décidera s'il réapprouve.
- Le premier run `native-openclaw` de cette PR a échoué sur `delivery differs from versioned candidate inputs` : il téléchargeait l'ancien candidat de `main`. La correction CI exécute désormais les quatre sondes natives, avec Node 24.18.0 et isolation réseau inchangée, dans le job de reconstruction sur les octets du candidat du même commit. Le contrôle requis `native-openclaw` vérifie le résultat et l'attestation du SHA émise uniquement après réussite des sondes. Aucun artefact candidat de PR, aucune exception npm, aucun changement des seuils ni des règles de protection. La CI du nouveau commit est la preuve attendue de cette correction.
- La preuve G05-T1, liée par test au verrou de la politique, a été requalifiée ici. La sonde complète a été rejouée sur le nouveau candidat : 16 verdicts identiques, isolation et nettoyage inchangés ([rapport T1](../../validation/G05_T1_NATIVE_SURFACES.md)). Les preuves G05-T2a et G05-T2b ont été produites avec l'ancien candidat. Elles seront requalifiées dans la PR #573, après fusion de ce lot.
- Aucune installation sur le poste ; C11 et C12 restent `NOT_RUN`.
