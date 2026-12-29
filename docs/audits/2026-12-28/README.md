# Pillow, CVE-2026-137940 : prolongation unique — 28 décembre 2026

[← Revue du 26 décembre](../2026-12-26/README.md) · [État](../../../STATUS.md) · [Sécurité](../../../SECURITY.md)

**Décision de Mathias, 28 décembre 2026 :** priorité à une version corrigée. À défaut, prolongation exceptionnelle jusqu'au **19 janvier 2027 au plus**, justifiée et vérifiée. Aucune prolongation automatique, aucun contrôle désactivé.

## Existe-t-il une version corrigée ?

**Non, pas encore.** Lu le 28 décembre 2026.

| Source | Constat |
| --- | --- |
| PyPI | 13.0.0 (16 octobre 2026) est la dernière version. L'avis ne cite aucune version corrigée |
| Code de développement de Pillow (`main`, 13.1.0.dev0) | Le correctif est **déjà écrit** : la division et le modulo gardent le cas `INT32_MIN / -1` |
| Calendrier de Pillow (`RELEASING.md`) | Versions le 2 janvier, le 1er avril, le 1er juillet et le 15 octobre |

La 13.1.0 est donc attendue vers le **2 janvier 2027**. C'est une prévision, pas une certitude. Une version de développement n'est pas installée : elle n'est ni publiée ni figée par une empreinte.

Revenir à une version plus ancienne n'aide pas : 12.3.0 porte huit autres avis ([installation](../../INSTALLATION_INTEGRITE.md)).

## ClawFedora est-il exposé ?

**Non, d'après les contrôles suivants.**

| Contrôle | Résultat |
| --- | --- |
| Défaut reproduit à part, avec l'exemple de l'avis, sur 13.0.0 | Le processus s'arrête (`SIGFPE`). Le défaut est réel |
| Code de ClawFedora : `src`, `scripts`, `plugins`, `agents`, `tests` | Aucun usage de `ImageMath` |
| Dépendances Python installées | Aucun usage, y compris ReportLab, pypdf et python-pptx |
| Tous les modules de ClawFedora chargés ensemble | `ImageMath` n'est jamais chargé |
| Image TIFF fabriquée avec la valeur dangereuse, ouverte, convertie et réduite | Aucun arrêt |

L'effet du défaut est un arrêt du programme, pas une fuite de données. Ces contrôles sont dans `tests/test_pillow_exposure.py` et tournent à chaque PR. Si un usage apparaît, la CI devient rouge.

**Limites.** Une bibliothèque chargée plus tard, hors de l'environnement de test, n'est pas couverte. Le Pillow du système Fedora (paquet RPM, utilisé par le bureau) n'est pas vérifié ici : `NOT_RUN`, à regarder sur le PC.

## Ce qui change

- `config/dependency_audit_exceptions.json` : même avis, même paquet, fin le 19 janvier 2027. Durée : 22 jours, sous le maximum de 31 jours qui ne change pas.
- Un test fixe cette date. Le 19 janvier, l'audit passe encore ; le **20 janvier, il échoue**. Un autre avis Pillow échoue dès maintenant.

Rien d'autre n'est modifié : ni version, ni verrou, ni seuil, ni contrôle.

## Suite

1. Dès la publication d'une version corrigée : PR de mise à jour de Pillow et du verrou, retrait de l'exception, tests des images et des documents.
2. Sans version corrigée le 19 janvier : le contrôle devient rouge. Seule une nouvelle décision écrite de Mathias peut changer cela.
