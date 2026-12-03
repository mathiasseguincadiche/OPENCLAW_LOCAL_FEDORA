# Blocage npm/tar — vérification amont du 3 décembre 2026

## Verdict

**NON RÉSOLU — INSTALLATION NATIVE BLOQUÉE.**

Le verrou actuel de l’atelier contient :

- `openclaw@2026.12.1`, qui déclare une dépendance **directe** `npm@12.2.1` ;
- `node_modules/npm/node_modules/tar@7.5.22`, avec `inBundle: true` ;
- des avis de sécurité élevés visant précisément cette copie, consignés dans
  [l’audit du 2 décembre](../2026-12-02/README.md).

L’`overrides.tar` au niveau de l’application ne change pas les octets d’une
`bundleDependency` de npm. Modifier uniquement le numéro npm ou supprimer
une exception ne corrige pas cette dépendance.

## Recherche d’un correctif upstream (3 décembre)

Le registre officiel indique **npm 12.2.3** comme version `latest`
au moment de la vérification :

- https://registry.npmjs.org/npm/latest
- https://github.com/npm/cli/releases/tag/v12.2.3

**Inspection directe du `package-lock.json` au tag officiel `v12.2.3` de
`npm/cli`** : `node_modules/tar` est toujours en **7.5.22**. Cela ne démontre
donc aucun correctif exploitable pour notre verrou. Le téléchargement de
l’archive publiée et la comparaison de son contenu réel doivent être faits
avant d’adopter un futur candidat ; le lock du tag ne suffit pas à lui seul.

Sources :
- https://github.com/npm/cli/blob/v12.2.3/package-lock.json
- https://github.com/npm/cli/issues/10062
- https://github.com/advisories/GHSA-25mm-r35j-6hgm
- https://github.com/advisories/GHSA-3wwj-8j6r-q339

## Protection supplémentaire apportée

`scripts/validation/check_runtime_quarantine.py` refuse dorénavant :

1. toute copie `npm/node_modules/tar` en version inférieure à **8.0.5**,
   y compris `7.5.23`, `7.5.24` et les premières versions 8.0.x ;
2. toute version non reconnue ou préversion ;
3. une copie embarquée absente/mal déclarée alors que npm est toujours
   installé, au lieu de prendre son absence pour une correction ;
4. la disparition de npm du lock alors que la déclaration de dépendances
   d’OpenClaw exige encore npm ;
5. toute exception de quarantaine `deployment_blocked` persistante.

Ce seuil représente une **condition nécessaire** d’examen, jamais une
certification automatique : une nouvelle vulnérabilité peut affecter la
version candidate et le strict audit reste impératif. Les tests de régression
simulent ces cas sans connexion réseau.

## Remédiations acceptables

### A — Correctif officiel npm, préféré

Attendre une archive npm publiée **avec son tar embarqué corrigé** et une
version d’OpenClaw compatible ; remplacer les versions exactes, vérifier
l’empreinte officielle, régénérer le verrou et refaire les essais.

### B — Suppression amont de la dépendance npm d’OpenClaw

Possible uniquement si une version publiée d’OpenClaw retire effectivement
`dependencies.npm` et que ses flux d’installation de plugins restent
fonctionnels ; une modification locale de `package-lock.json` ne suffit pas.

### Critères obligatoires avant toute levée de quarantaine

1. Vérifier les **octets** de l’archive npm candidate et le tar réellement
   embarqué (pas seulement une version déclarée).
2. Valider `npm ci`, `npm ls --all`, les hashes et la cohérence du lock
   sur un runner isolé.
3. Exécuter un **`npm audit` strict, sans `--code-only`**, sur le nouveau
   lock ; aucun avis sérieux non remédié ne doit subsister.
4. Mettre à jour ensemble OpenClaw et le plugin Parallel s’ils partagent le
   même verrou de release.
5. Nettoyer uniquement les quarantaines réellement résolues, après rapport
   de sécurité ; ne pas prolonger artificiellement leur échéance.
6. Valider CI, Fedora 45 conteneur puis réaliser C11 et C12 sur le poste.

**Ne pas déployer, ne pas forcer le démarrage du Gateway, ne pas supprimer
les protections** tant que ces critères ne sont pas satisfaits.

## Étude d'externalisation

L'[inspection ciblée d'OpenClaw Node.js](NPM_EXTERNALIZATION.md) confirme
le recours au npm du PATH dans plusieurs parcours. La suppression de
la dépendance embarquée et la sécurité d'une CLI externe ne sont pas
qualifiées. Aucune levée de quarantaine n'en découle.
