# E00 — Carnet de réception sur le PC Fedora

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Recette globale](../RECETTE_GLOBALE.md) · [Installation](../INSTALLATION_SIMPLE_FEDORA45.md)

Ce carnet est un support vierge de collecte opérateur. Il reprend les
21 étapes du plan `acceptance-plan` (source de vérité :
[`acceptance_campaign.STAGES`](../../src/clawfedora/acceptance_campaign.py)).
Il ne lance rien et ne change aucun seuil. Toutes les lignes sont
NOT_RUN ; aucune preuve native n'est revendiquée.

## Avant le Live USB : ouvrir la campagne

Sur le système actuel, préparer une copie privée de ce carnet et un support
externe protégé pour les preuves. Ne pas attendre l'installation de Fedora :
la référence logicielle, la sauvegarde et l'origine de l'ISO se vérifient avant
tout changement de système. La copie du carnet, et non le fichier versionné,
sert de registre de travail. Suivre les [portes P0–P5 du bilan F06f](../audits/2026-12-14/F06F.md) ;
les procédures et leurs seuils restent la source de vérité.

| Porte | Contrôle avant de poursuivre | Résultat initial | Preuve / décision privée |
| --- | --- | --- | --- |
| P0 — Référence | SHA fusionné exact, CI et audits réussis sur ce SHA, alertes fraîches examinées | NOT_RUN | — |
| P1 — Live recommandé | Sauvegarde préalable, ISO stable officielle vérifiée, script Live et observations manuelles sans échec critique, sans mutation des SSD internes | NOT_RUN | — |
| P2 — Fedora installé | Accord humain distinct, bon disque système, sauvegardes, EXT4 secondaire monté sur /data, 50 Gio données et 8 Gio système au minimum | NOT_RUN | — |
| P3 — Précontrôles atelier | Fedora/GNOME/Wayland, protections, READY_TO_INSTALL, candidat npm approuvé, ZIP vérifié et audit frais réussi | NOT_RUN | — |
| P4 — Premier usage | Installation volontaire, santé, quick-check des trois modèles et précontrôle de recette | NOT_RUN | — |
| P5 — Réception complète | Registre C12/E00 ci-dessous, preuves natives et décision humaine ; capacités non reçues explicitement exclues | NOT_RUN | — |

Pour P0, consigner le SHA complet, les liens des workflows réussis sur ce
SHA, la date de vérification et les alertes résiduelles. La référence
F06f validée est documentée dans le bilan ; si une PR ultérieure est
fusionnée, contrôler sa propre CI de main avant de la retenir.
Vérifier que le dépôt utilisé en Live et celui utilisé pour l'installation
correspondent au SHA choisi ; ne pas assimiler un nom de branche à une
référence gelée. En cas de changement, noter l'ancien et le nouveau SHA,
les raisons, la CI du nouveau SHA et les essais à refaire.

Pour P1, suivre le [guide Live USB](../LIVE_USB_FEDORA45_PREQUALIFICATION.md).
Si cette étape facultative est reportée, consigner DEFERRED, la raison et
la décision humaine ; ne jamais déclarer le matériel préqualifié. Si elle
est réalisée, conserver le rapport JSON et les observations sur une
seconde clé de données. Le rapport automatique n'autorise jamais
l'installation. Un échec critique ou une preuve ambiguë impose un arrêt.
Pour P2/P3, ne pas utiliser de commande de formatage ou d'installation
pour contourner un contrôle.

Une décision humaine datée est requise à chaque passage. En cas d'échec,
noter la porte, le symptôme, le SHA, la preuve privée, l'impact, la
correction éventuelle et le résultat du retest. Conserver l'observation
initiale ; les incidents et preuves détaillés restent dans le registre
ci-dessous, sans créer un second carnet.

## Préparer une copie privée après installation

Sur Fedora installé, une fois le montage et l'emplacement du dépôt
vérifiés, créer un dossier privé hors dépôt, puis copier ce carnet.
Si la campagne a commencé avant le Live, reprendre la copie déjà renseignée
et ses preuves depuis le support externe ; ne pas l'écraser avec le modèle
vierge. Les commandes de création suivantes sont destinées à une nouvelle
copie uniquement. Adapter le chemin du dépôt si nécessaire. Ne pas exécuter ces commandes
depuis le Live USB. Ne pas enregistrer de jeton, mot de passe, contenu
de configuration sensible ni identifiant de compte dans les preuves.

~~~bash
cd /data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA
umask 077
EVIDENCE="$(mktemp -d "$HOME/clawfedora-e00.XXXXXXXX")"
cp docs/validation/EXCELLENCE_E00_CARNET.md "$EVIDENCE/carnet.md"
printf '%s\n' "$EVIDENCE"
git rev-parse HEAD > "$EVIDENCE/commit.txt"
git status --short > "$EVIDENCE/git-status.txt"
~~~

Un dépôt modifié exige une revue : consigner les réglages locaux
nécessaires, ne pas modifier le code des services pendant la campagne.
Conserver ce dossier hors Git, même si certaines preuves sont
synthétiques ; conserver une copie sur support distinct protégé.

## Identification à compléter

| Champ | Observation |
| --- | --- |
| Date, opérateur, identifiant de campagne | Non renseigné |
| SHA réellement testé et lien CI réussi sur ce SHA | Non renseigné |
| Réglages locaux et écart éventuel au dépôt | Non renseigné |
| Fedora, GNOME, Wayland, noyau, pilote xe, Mesa/Vulkan, ReBAR | Non renseigné |
| CPU, RAM, B580, VRAM au repos | Non renseigné |
| Montage EXT4 distinct, UUID local, place libre système/données | Non renseigné |
| SELinux, firewalld | Non renseigné |
| Versions OpenClaw, Ollama, Python, npm, digest candidat | Non renseigné |
| Identités et digests des trois modèles | Non renseigné |
| Comptes, VM, fenêtres et corpus de test autorisés | Non renseigné |
| Seuils de confort convenus avant comparaison | Non renseigné |

## Ordre opérateur

1. P0 puis P1 : référence gelée, Live USB recommandé selon le guide dédié. Ce n'est pas C11.
2. C11 : Fedora installé, deuxième SSD monté, seuils 50 Gio et 8 Gio,
   candidat npm exact approuvé et vérifié, précheck, aperçu puis
   installation volontaire selon le guide actif. Arrêter si FAIL.
3. Après reconnexion graphique, vérifier atelier-status, exécuter
   quick-check puis le précontrôle de recette. Conserver les sorties
   locales, sans les diffuser automatiquement.
4. C12 : dérouler les essais actifs du tableau, en suivant les guides
   spécialisés. Réaliser sauvegarde externe/restauration avant les
   données importantes. Ne pas utiliser une ressource de production.
5. Relire les preuves et décider humainement. Le premier projet
   InfraOps intervient seulement après réception du socle.

Après installation et avec le venv géré disponible, depuis le dépôt
et la session GNOME, les commandes de lecture seule suivantes
produisent le plan, les contrats et le précontrôle, sans exécuter
les étapes actives. Conserver les fichiers même en cas d'échec.
Si une commande échoue, arrêter, diagnostiquer et noter l'écart.

~~~bash
./menu.sh --action acceptance-plan > "$EVIDENCE/plan.json" &&
  ./menu.sh --action acceptance-source > "$EVIDENCE/source.json" &&
  ./menu.sh --action acceptance-inspect > "$EVIDENCE/inspect.json"
~~~

Le résultat READY_FOR_MANUAL_TESTS ne clôture pas C12.
Le verdict de ces commandes reste NOT_END_TO_END_QUALIFIED.
Ne pas transformer les statuts du rapport automatique.

## Registre des 21 étapes

Les colonnes sont vierges pour la réception. Dans la copie privée,
remplacer NOT_RUN par PASS ou FAIL après observation, ou
DEFERRED avec raison et périmètre explicitement non qualifié.
Le Live USB est facultatif ; le premier projet est post-réception.
Un report d'une capacité nécessaire bloque sa promotion.

| ID du plan | Guide | Preuve attendue | Résultat | Référence privée |
| --- | --- | --- | --- | --- |
| live-usb | [Procédure](../LIVE_USB_FEDORA45_PREQUALIFICATION.md) | ISO stable officielle, matériel observé, limites du Live ; facultatif | NOT_RUN | — |
| installation | [Procédure](../INSTALLATION_SIMPLE_FEDORA45.md) | SHA, réglages locaux, montage distinct EXT4, place libre, précheck, audit candidat, résultat installation et reconnexion | NOT_RUN | — |
| short-inference | [Procédure](../INSTALLATION_SIMPLE_FEDORA45.md) | Résultat quick-check, trois réponses et identités réellement observées | NOT_RUN | — |
| validator-image | [Procédure](../IMAGE_VALIDATEURS_OFFLINE.md) | Digest OCI approuvé, seize cas, logs et exécutables qualifiés | NOT_RUN | — |
| seven-roles | [Procédure](../RECETTE_GLOBALE.md) | Un échange réel par rôle, modèle, résultat et outils constatés | NOT_RUN | — |
| project-lifecycle | [Procédure](../RECETTE_GLOBALE.md) | Projet fictif, plan, approbation, dépendances, reçus et refus | NOT_RUN | — |
| long-context | [Procédure](../PERFORMANCE_PROJETS_LONGS.md) | Historique, décision retrouvée, nouveau fil et isolation | NOT_RUN | — |
| ornith-work-loop | [Procédure](../RECETTE_GLOBALE.md) | Test rouge, révision corrigée, test vert, diff et reçus | NOT_RUN | — |
| stream-recovery | [Procédure](../STREAMING_DISCUSSIONS_NATIVES.md) | Premier fragment, annulation, arrêt réel, verrou et non-rejeu | NOT_RUN | — |
| native-downloads | [Procédure](../TELECHARGEMENTS_DISCUSSIONS.md) | Téléchargement de fichiers après redémarrage, empreintes et isolation | NOT_RUN | — |
| github-notion | [Procédure](../RECETTE_GLOBALE.md) | Comptes de test, source et SHA, diff approuvé, lecture de vérification | NOT_RUN | — |
| retrieval-vision | [Procédure](../VISION_LOCALE_CANARY.md) | Sources, citations exactes, vision image/PDF synthétiques et revue humaine | NOT_RUN | — |
| browser-use | [Procédure](../NAVIGATEUR_ISOLE.md) | DOM, captures avant/après, champ et navigation approuvés, refus et non-rejeu | NOT_RUN | — |
| wayland-use | [Procédure](../BUREAU_WAYLAND.md) | Consentement fenêtre, capture, mouvement, clic, révocation et refus | NOT_RUN | — |
| visual-observation-review | [Procédure](../OBSERVATION_VISION.md) | Reçus, identité Qwen, résultat et incertitudes, récupération sans inférence | NOT_RUN | — |
| backup-restore | [Procédure](../RECETTE_GLOBALE.md) | Copie externe protégée, restauration vide, empreintes, SQLite, permissions et témoin métier | NOT_RUN | — |
| gpu-comparison | [Procédure](../PROFILS_GPU_EXPERIMENTAUX.md) | Mesures 8K/16K/32K si stables, trois modèles, retour au profil initial | NOT_RUN | — |
| native-visual | [Procédure](../validation/VISUAL_RECEPTION_NATIVE.md) | Captures réelles des panneaux et documents, revue humaine | NOT_RUN | — |
| editorial-premium | [Procédure](../validation/EDITORIAL_ACCEPTANCE.md) | Atlas, treize cas, six vues, revue et contrôles natifs Office | NOT_RUN | — |
| host-stability | [Procédure](../RECETTE_GLOBALE.md) | Redémarrage, veille, AV1, accès stockage, stabilité et retour profil quotidien | NOT_RUN | — |
| first-infraops-project | [Procédure](../CAS_USAGE_INFRAOPS_OPSDESK.md) | Premier exercice de laboratoire après réception ; aide distinguée de la compétence | NOT_RUN | — |

Pour chaque ligne, ajouter une fiche dans le carnet : date, SHA,
cible et configuration, attente, méthode, observation brute,
chemin relatif de la preuve et SHA-256 si fichier, limites,
écart/correction/retest et décision opérateur. En cas d'échec,
conserver aussi la première observation. Ne jamais écraser une
preuve en échec par un résultat ultérieur.

## Référence de performance

Mesurer séparément chaque modèle, à contexte effectivement constaté.
Trois répétitions au minimum par profil comparé, distinguer démarrage
à froid et modèle chaud. Conserver les relevés bruts et les échecs ;
ne pas inventer un p95 significatif à partir de trois mesures.
Pour les campagnes ultérieures, augmenter l'échantillon et annoncer
la méthode de calcul. Ne pas confondre temps d'inférence, chargement,
recherche réseau et attente humaine.

| Modèle / digest | Contexte réel | Profil | Froid/chaud | Répétition | Premier fragment | Total | Tokens/s | VRAM/RAM | Résultat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Non renseigné | — | — | — | — | — | — | — | — | NOT_RUN |

Pour les scénarios métier, relever aussi le temps humain actif,
le nombre d'interventions, les outils réellement appelés, les
corrections et la qualité revue. Utiliser ces mêmes conditions pour
les comparaisons E01–E13. Les seuils de confort sont à définir sur
le poste avec l'opérateur, avant de comparer.

## Décision de clôture

| Dimension | Verdict initial |
| --- | --- |
| C11 physique | NOT_RUN |
| C12 physique | NOT_RUN |
| Réception E00 | NOT_RUN |
| Qualification de l'Atelier | NOT_END_TO_END_QUALIFIED |

Décision humaine, date, capacités explicitement reportées et limites :
non renseignées. Aucun champ prérempli ne vaut validation.
