# Fiche projet — OpsDesk

Mise à jour : 2026-12-10. Cette fiche est la mémoire du projet OpsDesk dans l'atelier : elle est relue au début de chaque session et mise à jour quand une décision change. Elle ne remplace pas `STATUS.md` du dépôt OpsDesk, seule source de l'avancement.

Elle est publique et ne contient donc ni adresse, ni domaine interne, ni note personnelle. Ces informations restent dans le wiki Notion privé et la documentation bureautique.

## En deux phrases

OpsDesk est une application de tickets (FastAPI, React servi par nginx, PostgreSQL 17) qui sert de support à un parcours InfraOps complet, de la VM à la reprise après sinistre. À la fin, le dépôt démontre une infrastructure provisionnée, configurée, déployée, supervisée et restaurée, avec une preuve datée pour chaque étape.

## Buts

- **Service** : une application de tickets déployée en HTTPS, supervisée, sauvegardée et restaurable.
- **Apprentissage** : savoir réaliser seul chaque phase, de Terraform à Borg, et expliquer pourquoi chaque choix tient.
- **Vitrine** : poste d'ingénieur DevOps spécialisé en automatisation d'infrastructure ; un recruteur doit voir le rôle tenu, la méthode et les preuves.

## Ce qui est fourni / ce que je réalise moi-même

- **Fourni ou produit avec de l'aide** : le code de l'application et son Compose local, testés ; les cours et énoncés des treize exercices ; les schémas d'architecture V3.
- **À réaliser personnellement** : les treize exercices d'infrastructure, des phases 0 à 10. Aucun n'est encore validé ; chacun se prouve au fur et à mesure.

## Décisions prises

| Décision | Raison | Date |
| --- | --- | --- |
| Architecture V3 figée : trois VM seulement, `srv-admin`, `srv-app` et `srv-k3s` | La conception est close et validée ; 8 vCPU et 12 Go réservés sur les 48 Go du poste laissent la carte et la mémoire aux modèles locaux | 2026-12-10 |
| Schémas V3 inchangés, en traits pleins | Un schéma validé montre l'architecture retenue, pas un état provisoire ; l'état se dit par un badge | 2026-12-10 |
| K3s ne porte qu'une copie d'essai de l'application | Le service principal reste sous Compose sur `srv-app` ; aucune donnée de production ne migre vers la copie | 2026-12-10 |
| Images déployées par digest, jamais par tag | Le digest déployé doit être celui qui a été testé et scanné | 2026-12-10 |

Toute modification de la stack ou de la topologie demande une raison, une décision d'architecture écrite et un contrôle de compatibilité. Un agent ne propose pas une quatrième VM.

## Contraintes

- Un seul poste : Fedora 45, KVM/QEMU/libvirt, carte Intel Arc B580 de 12 Go, 48 Go de mémoire.
- VM sous Rocky Linux 10.2, SELinux actif, firewalld.
- Pas de test de charge k6 pendant une longue génération d'un modèle local : les deux se faussent.
- Aucun service exposé sur Internet ; HTTPS par l'autorité de certification interne du laboratoire.

## Supports et responsabilités

| Support | Contenu | Règle |
| --- | --- | --- |
| GitHub (public) | Code, infrastructure, README, procédures, schémas de présentation et vue globale, preuves techniques | Rien de privé : ni adresse, ni domaine interne, ni courriel, ni note de travail |
| Notion (privé) | Wiki de formation : cours, treize exercices, préparation de Fedora, suivi des réalisations | Les adresses et la vue détaillée y sont permises ; le wiki n'est jamais recopié sur GitHub |
| Documentation bureautique (privée) | Dossiers techniques Word ou ODT, vue détaillée du schéma | Même niveau de diffusion que Notion |

Les schémas suivent trois niveaux : présentation et vue globale publiques, vue détaillée privée. Avant toute publication, la frontière public/privé de l'atelier refuse une adresse privée, un domaine interne ou un courriel.

## Conventions

- Français, tutoiement dans les cours, voix neutre dans les documents techniques ; la première personne est réservée à « Mon rôle ».
- Signature : Mathias SEGUIN-CADICHE — DevOps / InfraOps.
- Machines : `srv-admin` (administration, Ansible), `srv-app` (service principal sous Compose), `srv-k3s` (copie d'essai sous K3s).
- États sur deux axes : avancement (Prévu, En cours, Réalisé, Abandonné) et contrôle (Non vérifié, Vérifié, Échec constaté).
- Palette « V3 corrigé », police Inter, traits pleins, badge d'état en haut à droite.

## Règles pour les agents de l'atelier

- **Pas de corrigé dans les fiches.** Une fiche de cours ou d'exercice donne l'objectif, le mécanisme, des indices repliés et la vérification attendue ; jamais la solution complète.
- **Guider sans faire l'exercice à ma place.** Sur un exercice, l'agent explique, pose une question, propose la prochaine vérification ; il n'écrit pas le Terraform, le rôle Ansible ou le Compose demandé par l'énoncé. Le niveau d'aide (A0 à A3) est celui que je choisis, et une réalisation aidée est notée comme telle.
- **Aucune réussite sans preuve.** Un exercice passe à « Vérifié » seulement avec une observation datée sur la cible réelle ; une sortie de modèle ne prouve aucune compétence.
- **Commandes lancées par moi.** `terraform apply`, `ansible-playbook`, `docker compose up`, `k6 run` et toute restauration sont lancés par l'opérateur, après lecture du plan ou de la commande.

## Où en est le projet

Voir `STATUS.md` du dépôt OpsDesk, seule source de l'avancement détaillé. Phases du parcours :

| Phases | Domaine |
| --- | --- |
| 0 à 3 | Fedora et libvirt, `srv-admin`, Terraform, Ansible |
| 4 | Service Compose en HTTPS, migrations de base |
| 5 et 7 | K3s, Prometheus, Grafana, alertes par courriel |
| 6 | CI GitHub Actions, scan, images par digest |
| 8 | Tests de charge k6 sur la copie |
| 9 et 10 | Sauvegarde Borg, RPO et RTO mesurés, autonomie |

## Hypothèses et questions ouvertes

- La reprise de `srv-admin` dans Terraform se fait par import, sans recréation → proposition par défaut : décrire la VM existante puis l'importer, plan sans remplacement avant tout `apply`.
- Les migrations de l'application passent par Alembic → à confirmer dans le code avant la phase 4.

## Liens

- Dépôt : [github.com/mathiasseguincadiche/OpsDesk](https://github.com/mathiasseguincadiche/OpsDesk)
- Étude de cas datée dans l'atelier : [Cas de référence InfraOps](../CAS_USAGE_INFRAOPS_OPSDESK.md)
- Wiki Notion : privé, lien dans la documentation personnelle uniquement.

## Utiliser cette fiche dans l'atelier

Joindre la fiche à la création du projet, pour que les sept rôles la lisent à chaque discussion :

```bash
clawfedora project create --project-id opsdesk --title "OpsDesk" \
  --intake docs/projets/OPSDESK_FICHE_PROJET.md --learning-mode guided
```

Le mode `guided` correspond à la règle « guider sans faire » : chaque étape attend ton propre travail avant d'avancer.
