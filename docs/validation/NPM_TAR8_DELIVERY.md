# Livraison du runtime npm/tar — candidat contrôlé

**Statut : candidat, déploiement interdit.** La PR #416 a qualifié npm
12.2.3 reconstruit avec tar 8.1.1 ; la PR #417 a qualifié le staging dans
Fedora 45 et le retour arrière vers un marqueur inerte. La CI post-fusion
de #417 est verte. Ces preuves ne lèvent pas la quarantaine.

## Contrat de livraison

Le workflow **npm Tar8 Distribution Rebuild** reconstruit le candidat,
vérifie son SHA-512 épinglé, effectue les audits stricts, exporte trois
fichiers et rejoue la recette Fedora depuis ces fichiers indépendamment
vérifiés. Le cache de test n'est pas publié. Sur déclenchement manuel
depuis `main` uniquement, après tous les contrôles réussis, il conserve
un artefact `npm-tar8-candidate-<sha>` pendant 90 jours, sous réserve de
la politique de conservation GitHub. Les PR ne publient aucun candidat.

Contenu attendu après extraction dans un répertoire privé neuf :

- `package.json` : OpenClaw et Parallel épinglés, npm local.
- `package-lock.json` : fermeture vérifiée, toutes plateformes incluses.
- `rebuild-inputs/npm-12.2.3.tgz` : archive portable exacte.

Aucun cache, secret, configuration utilisateur ou arbre installé ne doit
être livré. La reconstruction depuis la référence Git est répétable ;
l'artefact Actions n'est pas une distribution pérenne ni une release
signée. Le déclenchement manuel depuis main avec l'option
`prepare_draft_release=true` prépare, après qualification complète,
un brouillon de release GitHub avec ZIP et SHA-256, sans publication.
Le job de publication de brouillon est distinct et ne lance aucun code
candidat. Cette voie manuelle reste à vérifier après fusion.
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

Le verdict `NPM_CANDIDATE_VERIFICATION=PASS deployment_approved=false`
n'autorise pas `--apply`. Ne pas recopier le candidat dans
`config/npm-runtime`, ni modifier les exceptions de quarantaine.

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
vérifié. Il demeure interdit par la quarantaine en vigueur. Après revue
et autorisation, l'opérateur devra placer les trois entrées du candidat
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

## Avant activation

1. Vérifier les résultats CI de cette livraison sur le commit courant.
2. Choisir et qualifier un canal durable à provenance vérifiable.
3. Qualifier les services, la maintenance et la restauration réelles
   avec le nouveau parcours ; traiter séparément toute migration héritée.
4. Mettre à jour le verrou et les contrôles de provenance de production,
   refaire un audit strict sans exception et revoir les quarantaines.
5. Lever uniquement les quarantaines effectivement résolues après revue.
   C11 et C12 restent à réaliser sur Fedora physique.

La comparaison de manifeste Parallel repose sur la référence amont
`6a27c35` ; elle n'autorise aucun consentement dans le profil réel.
Les cinq avis modérés du rapport #416 restent à suivre.
