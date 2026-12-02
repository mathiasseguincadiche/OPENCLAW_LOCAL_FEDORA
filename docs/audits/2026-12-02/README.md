# Remédiation des dépendances npm — 2 décembre 2026

Le contrôle npm-audit de la PR D1 a identifié de nouveaux avis sérieux.
La correction Mypy du moteur PowerPoint est indépendante de cet audit.

## Correctifs candidats hors bundle

| Paquet | Ancien verrou | Candidat | Référence |
| --- | --- | --- | --- |
| cross-spawn | 7.0.6 | 7.1.0 | [GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) |
| ws | 8.22.0 | 8.23.0 | [GHSA-37g9-w4hg-h9qr](https://github.com/advisories/GHSA-37g9-w4hg-h9qr) |
| tar | 7.5.22 | 8.0.5 | [GHSA-25mm-r35j-6hgm](https://github.com/advisories/GHSA-25mm-r35j-6hgm) et autres avis |

Les versions et empreintes des candidats sont inscrites dans le verrou.
Les manifestes des versions publiées ont été comparés ; tar 8 est une
migration majeure, sans dépendance de production déclarée et exigeant Node
22 ou plus. Les empreintes cross-spawn et ws sont corroborées par des
verrous publics et celle de tar par le registre npm. Le téléchargement
avec vérification des octets et la compatibilité effective restent à
qualifier par npm ci, npm ls, la CI native et Fedora.

## Risque résiduel bloquant

npm 12.2.1 embarque tar 7.5.22 ; aucun override ne modifie les octets
de cette copie. L'entrée inBundle reste inchangée. Aucun avis nouveau
n'est ajouté aux exceptions et aucun contrôle n'est désactivé.

Le verrou candidat est une modification ciblée, non une régénération
complète par npm. Il ne doit pas être fusionné avant installation,
audit et tests réussis. Une publication npm contenant une version
corrigée ou une remédiation alternative dûment qualifiée est nécessaire
pour lever le blocage de la copie embarquée.

## Suivi et règle de fusion — D2a

La PR D1 a été fusionnée avec les correctifs candidats hors bundle, mais
aucun résultat de CI n'a été enregistré pour son dernier SHA lors du
contrôle du 2 décembre. Ne pas considérer cette fusion comme une preuve
que le verrou npm est valide.

La version npm 12.2.3 consultée le 2 décembre conserve une dépendance
tar 7.x. Voir [versions npm](https://github.com/npm/cli/releases) et
[versions node-tar](https://github.com/isaacs/node-tar/releases).
La copie embarquée dans npm 12.2.1 reste à remédier. Une mise à jour
hors bundle ne suffit pas ; ne pas inventer d'empreinte ou de dérogation.

Le workflow Dependency Audit est étendu aux PR vers main et aux push
sur main, même sans changement de verrou. Les rapports bruts sont
conservés sept jours, y compris si le verdict est négatif. La règle
fail-closed et les exceptions existantes restent inchangées.

Lancer manuellement Dependency Audit sur main depuis Actions si aucun
run n'est enregistré. Ne pas fusionner D2a ni installer le runtime
avant un audit et une CI valides pour les SHA concernés. Si aucune
version corrigée du bundle n'est disponible, le risque reste bloquant
et doit être réexaminé lors de la prochaine publication amont.

## Quarantaine de développement — décision temporaire

Les 17 avis tar de niveau high observés dans le journal npm-audit
du commit 3dee51d sont inscrits individuellement dans le registre
avec une date de révision au 9 décembre 2026. La CI code-only ne
les accepte que si le rapport frais confirme une seule occurrence :
node_modules/npm/node_modules/tar, inBundle=true, tar 7.5.22 et
npm 12.2.1. Toute occurrence additionnelle, sévérité critique,
alerte nouvelle ou échéance dépassée échoue. Les copies hors bundle
ne sont pas couvertes. Le verdict PASS_WITH_QUARANTINE signifie
acceptation du code pour intégration, pas sécurité du runtime.
L'audit sans --code-only demeure strictement bloquant.

La garde de déploiement est indépendante de la date : elle refuse
les parcours gérés d'installation OpenClaw, de configuration,
de réparation et de reprise du gateway tant que cette quarantaine
reste déclarée ou que le verrou contient la copie connue. La CI
peut tester les paquets verrouillés dans son runner éphémère, mais
aucun déploiement Fedora n'est validé. Cette garde n'est pas un
confinement système : elle ne bloque pas une commande manuelle
exécutée hors des scripts gérés ni un service déjà en cours.

Lever la quarantaine uniquement après une PR de remédiation,
installation du verrou en CI, audit strict vert sans --code-only
et revue humaine. Le risque n'est ni corrigé ni accepté en production.

## Proposition de maintien temporaire de l’intégration du code

Les nouveaux avis [GHSA-9hmx-4f52-v64x](https://github.com/advisories/GHSA-9hmx-4f52-v64x)
et [GHSA-xm6h-2993-3ch9](https://github.com/advisories/GHSA-xm6h-2993-3ch9)
touchent la même copie embarquée de tar 7.5.22 dans npm 12.2.1.
La proposition ajoute **uniquement ces deux avis** à la quarantaine code
existante, sans prolonger l'échéance du 9 décembre 2026.

- Un verdict `PASS_WITH_QUARANTINE` autorise l'examen du code, pas
  l'installation ou l'exécution du runtime. Aucun risque de production
  n'est accepté. L'audit strict, les verrous et les gardes restent inchangés.
- Un nouveau problème, une sévérité accrue, un autre emplacement, une
  autre version ou une date dépassée reste bloquant.
- Ne pas déclarer ce changement comme un correctif de tar. Réévaluer
  après la publication d’un paquet contenant la vraie correction ;
  vérifier ses octets, puis exiger l’audit strict avant de lever la garde.
- Revue explicite requise avant d'adopter cette proposition sur main.
