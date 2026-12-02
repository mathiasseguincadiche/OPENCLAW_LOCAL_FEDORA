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
