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
signée. La publication durable relève d'une décision distincte.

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

## Avant activation

1. Vérifier les résultats CI de cette livraison sur le commit courant.
2. Choisir et qualifier un canal durable à provenance vérifiable.
3. Intégrer le staging hors réseau, la réhydratation du cache verrouillé,
   le basculement atomique et le rollback dans le chemin de production ;
   tester également les services, la maintenance et la restauration.
4. Mettre à jour le verrou et les contrôles de provenance de production,
   refaire un audit strict sans exception et revoir les quarantaines.
5. Lever uniquement les quarantaines effectivement résolues après revue.
   C11 et C12 restent à réaliser sur Fedora physique.

La comparaison de manifeste Parallel repose sur la référence amont
`6a27c35` ; elle n'autorise aucun consentement dans le profil réel.
Les cinq avis modérés du rapport #416 restent à suivre.
