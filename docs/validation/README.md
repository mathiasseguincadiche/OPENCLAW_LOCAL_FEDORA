# Validation — parcours court et diagnostics facultatifs

## Premier essai sur le PC, en dernière phase : Live USB

Le logiciel est terminé et gelé avant cette étape ([décision D1](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1)).

Suivre la [préqualification Live Fedora 45 / GNOME 51](../LIVE_USB_FEDORA45_PREQUALIFICATION.md).
Le script observe le matériel, sans installer l’Atelier ni télécharger les modèles. Un essai complet
de l'atelier demande une installation et des données persistantes ; il ne découle pas
d'un résultat vert du contrôle Live. Voir [STATUS](../../STATUS.md) pour les limites actuelles et l'[audit historique](../AUDIT_SOURCE_2026_10_27.md) pour le contexte.

## Recette globale de l’Atelier natif

Pour le programme Excellence : [carnet E00](EXCELLENCE_E00_CARNET.md) à remplir sur le poste, et [corpus E02](EXCELLENCE_E02_CORPUS.md) pour préparer les comparaisons de recherche. Ces supports ne sont pas des preuves d'exécution. Pour les lots suivants : [référence E03](EXCELLENCE_E03_CORPUS.md) et [scénarios E04](EXCELLENCE_E04_MISSIONS.md), puis [signaux visuels E05](EXCELLENCE_E05_VISUAL.md) et [sessions E06/E07](EXCELLENCE_E06_E07_SESSIONS.md), puis [missions E08/E09](EXCELLENCE_E08_E09_MISSIONS.md), puis [qualification E10/E11](EXCELLENCE_E10_E11_QUALIFICATION.md), puis [réception E12/E13](EXCELLENCE_E12_E13_RECEPTION.md).

Suivre la [recette globale](../RECETTE_GLOBALE.md) pour les preuves de CI,
l’installation et les contrôles sur le poste Fedora. L'ancienne
[liste WebUI et OpenRouter](../archives/2026/RECEPTION_ETAPE3.md) est conservée
dans les [archives](../archives/2026/README.md) ; ces fonctions ont été retirées.

## Réception minimale : une fois Fedora installé

Utiliser la procédure [Installation simple](../INSTALLATION_SIMPLE_FEDORA45.md), puis une seule commande :

```bash
./menu.sh --action quick-check
```

Ce contrôle vérifie notamment le montage `/data`, les services locaux, la
B580 et une courte génération par modèle. Si le verdict est
`READY_FOR_FIRST_PROJECT`, ouvrir **Discussions** dans l’Atelier natif
(`http://127.0.0.1:18890`), poser une question et créer un premier projet.

## Captures réelles de Notion, GitHub et des panneaux

La [réception visuelle native](VISUAL_RECEPTION_NATIVE.md) explique comment
capturer les pages dans un vrai navigateur, mesurer les débordements,
contrôler les captures par SHA-256 et rédiger un verdict humain distinct
des résultats de CI. Ces étapes restent à exécuter sur le Fedora cible.

## Quand approfondir ?

| Besoin réel | Contrôle spécialisé |
| --- | --- |
| La B580 chauffe, le contexte semble trop grand, la veille échoue | [Recette globale native — performances et stabilité](../RECETTE_GLOBALE.md#7-performances-et-stabilité) |
| Vérifier le navigateur, le bureau et les autorisations | [Navigateur isolé](../NAVIGATEUR_ISOLE.md) · [Bureau Wayland](../BUREAU_WAYLAND.md) |
| Mesurer les réponses des sept agents | [Grille d’évaluation technique /4](../EVALUATION_AGENTS.md) |
| Mesurer clarté, profondeur, interactivité et exactitude sur plusieurs échanges | [Qualification pédagogique sur 20](../EVALUATION_PEDAGOGIE.md) : `clawfedora-pedagogy --plan` (hors ligne, aucune requête payante) |
| Vérifier la vision locale après activation volontaire | [Canary vision](../VISION_LOCALE_CANARY.md) · [Revue des observations](../OBSERVATION_VISION.md) |
| Comparer une CI à une preuve officielle | [Provenance GitHub/GitLab](../PREUVES_CI_GITHUB_GITLAB.md) |
| Exécuter des validateurs DevOps isolés (optionnel) | [Laboratoire DevOps](../LABORATOIRE_DEVOPS.md) |
| Vérifier les versions Python épinglées | [Verrou Python](../PYTHON_RUNTIME_LOCK.md) |
| Préqualification matérielle avant installation | [Live USB](../LIVE_USB_FEDORA45_PREQUALIFICATION.md) |

Les rapports de CI établissent les résultats des scénarios synthétiques. La réception sur le PC et celle des infrastructures générées demandent des mesures sur leurs cibles respectives.

## Recettes par domaine

Ces protocoles complètent le parcours court. Leur présence dans l'index ne signifie pas que les essais sur le PC ont été exécutés.

| Domaine | Recettes et preuves à consulter |
| --- | --- |
| Bilan avant installation | [Qualification V1](V1_QUALIFICATION.md) : constats, essais rejoués, réserves et feuille de route. |
| Essais sur le PC | [N01 à N16 et mesures B580](RECEPTION_N01_N16.md) : commandes, critères et retour arrière. |
| Avant d'installer OpenClaw | [Dossier OpenClaw](G05_DOSSIER_OPENCLAW.md) : ce que Mathias doit décider avant l'installation. |
| Version d'OpenClaw | [Mise à jour vers 2026.12.21](G05_MISE_A_JOUR_2026_12_21.md) : ce qui change, ce qui a été corrigé et rejoué. |
| Réception physique | [Qualification finale Fedora](../QUALIFICATION_FINALE_FEDORA.md) · [Recette globale](../RECETTE_GLOBALE.md) |
| Installation et intégrité | [Livraison npm/tar](NPM_TAR8_DELIVERY.md) · [Intégrité de l'installation](../INSTALLATION_INTEGRITE.md) |
| Orchestration et reprise | [Orchestration](ORCHESTRATION_ACCEPTANCE.md) · [Continuité](CONTINUITY_ACCEPTANCE.md) |
| Documents et qualité éditoriale | [Recette éditoriale](EDITORIAL_ACCEPTANCE.md) · [Atlas multiformat](ATLAS_DOCUMENTARY_I.md) · [Démos comparatives R14 synthétiques](R14_SYNTHETIC_DEMOS.md) · [Documents G1](ATLAS_DOCUMENT_G1.md) · [Office G2](ATLAS_OFFICE_G2.md) |
| Graphisme et langue | [Recette graphique G08](GRAPHIC_ACCEPTANCE_G08.md) · [Catalogue Draw.io hors ligne](DRAWIO_D08_OFFLINE.md) · [Relecture linguistique R02/F03](RELECTURE_LINGUISTIQUE_R02.md) |
| GitHub | [Recette documentaire GitHub](GITHUB_DOCUMENTARY_ACCEPTANCE.md) |
| Notion | [Recette Atlas](NOTION_ATLAS_ACCEPTANCE.md) · [Recette Notion/GitHub](NOTION_GITHUB_ACCEPTANCE.md) |
| Transition OpenClaw natif (G05) | [Confort de l'interface](G05_CONFORT_INTERFACE.md) : clavier, thèmes, tailles et zoom. [Droits de l'identité quotidienne G05-R18](G05_R18_DROITS_QUOTIDIENS.md) : chaque méthode d'OpenClaw appelée avec ces droits. [Synthèse G05-T7](G05_T7_CONSOLIDATION.md) : niveau de preuve et manques des 27 cas, liens vers chaque lot. [Prototype isolé G05-T1](G05_T1_NATIVE_SURFACES.md) : surfaces natives observées sur profil jetable, inférence simulée. [Admission commune G05-T2a](G05_T2A_NATIVE_ADMISSION.md) : refus des tours natifs sous verrou, tickets du worker à correspondance exacte liés à leur surface, fins attestées par l'`agent_end` corrélé au tour, fins incertaines bloquantes jusqu'à une récupération qui atteste l'arrêt d'Ollama, mesurés sur le candidat, inférence simulée. [Surfaces G05-T2b](G05_T2B_NATIVE_SURFACES.md) : neutralisations du §5.1, porte d'inférence fermée par défaut (0 requête modèle dans chaque défaillance du toolkit), liée au propriétaire du tour, une génération à la fois jusqu'à l'arrêt attesté, admission atomique et récupération sous bail (CA-573-07/08), routage exclusif refusant les configurations de contournement, garde local sans réseau, démarrage hors ligne, option C (R03) conforme sur prototype à proxy isolé, intégration faite ensuite en [T6a](G05_T6A_RELAIS.md), mesurés sur le candidat |
| Interface | [Réception visuelle native](VISUAL_RECEPTION_NATIVE.md) · [Constats navigateur du 21 novembre 2026](WORKBENCH_BROWSER_VISUAL_FINDINGS_20261121.md) |
| Sauvegarde | [Recette de restauration isolée](../RECETTE_GLOBALE.md#6-sauvegarde-et-restauration) · [Copies chiffrées](../ENCRYPTED_BACKUPS.md) |
| Gestion des changements (G11) | [Jeu de référence G11-1](G11_1_REFERENCE.md) · [Mesure de l'ancien moteur](G11_1_RESULTATS.md) · [**Nouveau moteur, G11-1B**](G11_1B_RESULTATS.md) · [Dossier de changement, G11-2](G11_2_RESULTATS.md) · [Missions de mise à jour, G11-3](G11_3_RESULTATS.md) · [Publications suivies, G11-4A](G11_4A_RESULTATS.md) · [Un code pour un ensemble, G11-4B](G11_4B_RESULTATS.md) · [**Jouer le jeu réservé**](G11_5A_JEU_RESERVE.md) · [**Qualification logicielle, G11-5A**](G11_5A_RESULTATS.md) et son [relevé des 74 scénarios](G11_5A_RELEVE.md) · [Arbitrage](G11_1_ARBITRAGE.md) · [Guide d'annotation](G11_1_ANNOTATION.md) · [Matrice de 74 scénarios et jeu de référence](G11_MATRICE_QUALIFICATION.md) · [Mesures du repérage d'impact](G11_MESURES_IMPACT.md) sur l'historique de deux dépôts · [Dernière amélioration du repérage, G11-6](G11_6_RESULTATS.md) et [son plan](G11_6_PLAN.md) |

Un protocole, un résultat synthétique et une observation matérielle sont trois niveaux de preuve distincts. Les constats datés ne remplacent pas une nouvelle réception après changement de configuration.

[← Sommaire de la documentation](../README.md)
