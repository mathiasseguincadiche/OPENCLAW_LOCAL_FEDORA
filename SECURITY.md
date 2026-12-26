# Sécurité

**État au 4 décembre 2026 :** les défauts relevés par l'[audit du code source](docs/AUDIT_SOURCE_2026_10_27.md)
sont corrigés (A01 à A12), dont le ciblage de l'accord cloud, la lecture de la liste
privée et la récupération du journal budgétaire. Les dépendances déjà verrouillées sont
auditées **chaque semaine** (workflow `Dependency Audit`) : un nouvel avis élevé ou
critique, ou une exception revue arrivée à expiration (`config/dependency_audit_exceptions.json`),
fait échouer le contrôle, et GitHub le notifie au propriétaire. La transition npm/tar
proposée par #422 utilise exclusivement le verrou candidat audité sans exception ;
les exceptions historiques sont archivées, pas actives. Les mises à jour npm du
candidat exigent une reconstruction revue. Aucun robot ne propose de mise à jour : elles se
font à la demande de Mathias, par PR soumise à toute la CI. Voir [le contrat de livraison](docs/validation/NPM_TAR8_DELIVERY.md). Les protections ci-dessous décrivent le fonctionnement prévu et testé dans les cas
couverts ; elles ne constituent pas une certification de l'installation réelle.

## Protections prévues et couvertes par les tests automatisés

- Tous les services écoutent sur `127.0.0.1` ; aucun port du pare-feu n'est ouvert.
- Les POST de l'Atelier exigent une clé opérateur distincte et renouvelée à chaque démarrage ; les confirmations de publication ne sont pas remplacées par cette authentification. Voir [frontières de confiance](docs/TRUST_BOUNDARIES.md#actions-http-locales-g02c8).
- SELinux reste en mode `Enforcing` ; aucun script ne le désactive.
- **Inférence exclusivement locale.** La [politique active](config/core/model_routing.yaml) interdit les modèles distants, leur activation et tout fallback cloud. OpenRouter, DeepSeek et Sol ne font plus partie du routage actif. Le code cloud a été supprimé du dépôt ; `03_configure_openclaw.sh` désactive à chaque configuration un ancien service `clawfedora-cloud-gateway` éventuel et la validation échoue si un contrat `cloud_policy.yaml` réapparaît.
- Les outils de recherche Web locaux peuvent contacter Internet ; voir le [mode privé](docs/WEB_ACCESS_PRIVATE_MODE.md). Les accès GitHub et Notion sont distincts de l'inférence et restent soumis à leur portée et aux approbations prévues.
- Les rôles ne disposent ni de shell libre, ni d'écriture native directe, ni d'accès navigateur autonome. Le DevOps peut demander des validateurs prédéfinis dans une [sandbox Podman](docs/BOUCLE_ORNITH_EDIT_TEST.md) sur un snapshot approuvé. Les actions visuelles opérateur restent distinctes et sous consentement.
- Les secrets et les données de l'atelier (`/data/IA/Openclaw`, hors dépôt de sources) ne sont jamais dans Git. Le dépôt placé dans `sources/` contient uniquement le code et les configurations de référence ; voir [le stockage](docs/STOCKAGE_DATA.md).
- Les versions d'OpenClaw et d'Ollama sont fixées et vérifiées ; rien ne se met à jour seul.

## Ce qu'il ne garantit pas

Les GET locaux ne sont pas authentifiés ; un processus du même UID peut lire la clé et les données. L'atelier est prévu pour une seule personne sur son propre PC. Il n'est pas conçu pour être exposé sur un réseau ni partagé entre plusieurs utilisateurs. Les sauvegardes locales ne sont pas chiffrées ; leur stockage et leur accès doivent être protégés. Une [copie chiffrée facultative avec age](docs/ENCRYPTED_BACKUPS.md) peut être créée par l'opérateur, sans modifier l'archive d'origine. La qualification de la restauration sur le poste reste à faire.

L'inférence locale ne garantit pas l'absence de flux réseau : les requêtes Web, les accès aux API GitHub et Notion et les publications approuvées peuvent transmettre des données. Ne pas inclure de secrets dans les requêtes ou les livrables ; vérifier la portée de chaque publication.

Un texte lu par le modèle (document, page Web) peut chercher à le manipuler. Les consignes lui demandent de traiter ces contenus comme des données, et les outils sont limités par rôle et par tâche ; cela réduit le risque sans le supprimer. Une résistance générale aux injections n'est pas démontrée.

## Signaler un problème

Ne publie pas de secret ni de donnée privée dans une issue publique. Utilise le signalement privé de vulnérabilité de GitHub sur ce dépôt.
