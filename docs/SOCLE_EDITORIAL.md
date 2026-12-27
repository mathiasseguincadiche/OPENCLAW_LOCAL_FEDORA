# Socle éditorial — Notion, GitHub et documents

[Standard transversal](EXCELLENCE_EDITORIALE.md) · [Charte GitHub](GITHUB_REPOSITORY_DESIGN_SYSTEM.md) · [Charte Notion](NOTION_WIKI_DESIGN_SYSTEM.md) · [Méthodes V26 et skills](METHODES_V26_CLAWFEDORA.md)

Une même identité et un même vocabulaire pour tous les livrables : un lecteur passe d'un README à une fiche Notion ou à un rapport Word sans changer de repères. Ce socle suit la collection « Prompts de projets » V26 ; les skills des agents en reprennent les règles et les modèles.

## L'essentiel

1. **Un document, un lecteur, un besoin.** La première phrase dit ce que le lecteur obtient.
2. **Un ordre d'explication** : besoin, mécanisme, exemple, vérification, limites.
3. **Une voix neutre** : « Le projet contient… », sans nom d'outil d'IA. La première personne est réservée à « Mon rôle ». Signature : Mathias SEGUIN-CADICHE — DevOps / InfraOps.
4. **Un fait, une preuve datée.** Sinon, l'étiquette le dit. Aucun faux résultat, journal, capture, badge ou déploiement.
5. **Deux axes d'état** : Avancement (Prévu, En cours, Réalisé, Abandonné) et Contrôle (Vérifié, Échec constaté, Non vérifié).
6. **Aucun qualificatif non démontré** : ni « robuste », ni « sécurisé », ni « performant » sans mesure.
7. **Une source de vérité par sujet.** GitHub porte la réalisation et la documentation opérationnelle, Notion la formation et le suivi personnel ; un lien remplace une copie.
8. **Des schémas Draw.io exportés en SVG**, avec un texte alternatif sur chaque image. Pas de nouveau schéma d'architecture en Mermaid ; un bloc Mermaid existant et utile peut rester ([D2](REGISTRE_DECISIONS_ARCHITECTURE.md#d-g11--gestion-des-changements-décidée-le-27-décembre-2026-non-réalisée)).
9. **Un contraste WCAG AA** (4,5:1 pour le texte), lisible en thème clair, en thème sombre et sur mobile.
10. **Court.** Un recruteur comprend le projet en une minute ; un débutant suit la procédure sans aide.

## Identité visuelle des documents

![Nuancier Ardoise et Lagon : quatre couleurs de texte avec leur contraste, trois fonds, sept pastilles de statut et les trois polices](assets/nuancier-ardoise-lagon.png)

| Nom | Code | Usage | Contraste sur blanc |
| --- | --- | --- | --- |
| Encre | `#1E293B` | Texte courant | 14,6:1 |
| Ardoise | `#0F2A44` | Titres, bandeaux sombres | 14,6:1 |
| Lagon | `#0F766E` | Accent unique : titres de niveau 2, repères, bannières | 5,5:1 |
| Gris | `#475569` | Texte secondaire, légendes | 7,6:1 |
| Fond doux | `#F1F5F9` | Fond des tableaux, encadrés, code | — |
| Filet | `#CBD5E1` | Bordures, séparateurs | — |
| Lagon clair | `#E6F4F2` | Fond d'accent, sans texte de statut dessus | — |

En thème sombre, le Lagon passe à `#2DD4BF` et le texte à `#E2E8F0`. Un projet peut remplacer le Lagon par son propre accent, à condition de garder les neutres, les couleurs de statut et le contraste de 4,5:1.

| Usage | Police | Repli |
| --- | --- | --- |
| Titres | IBM Plex Sans SemiBold | Arial Bold, Liberation Sans Bold |
| Texte | IBM Plex Sans Regular | Arial, Liberation Sans |
| Code | JetBrains Mono | Consolas, DejaVu Sans Mono |

Les deux polices sont libres (licence SIL OFL). Notion et GitHub imposent leur police : seules la palette et la structure s'y appliquent. Les SVG publiés n'incorporent pas de police ; ils déclarent une pile de polices.

## Statuts et preuves

| Axe | Valeur | Sens | Preuve attendue | Couleur |
| --- | --- | --- | --- | --- |
| Avancement | Prévu | Décidé, pas commencé | Décision ou ticket | Gris `#475569` |
| Avancement | En cours | Commencé, non terminé | Branche ou PR en brouillon | Ambre `#B45309` |
| Avancement | Réalisé | Présent dans le code, la configuration ou la documentation | Commit, fichier | Bleu `#1D4ED8` |
| Avancement | Abandonné | Arrêté volontairement | Décision datée et raison | Ardoise `#334155` |
| Contrôle | Non vérifié | Aucun contrôle sur la cible | — | Gris `#475569` |
| Contrôle | Vérifié | Contrôlé à une date, sur une cible | Date, cible, SHA ou digest, méthode, sortie observée, limites | Vert `#15803D` |
| Contrôle | Échec constaté | Contrôle en échec, conservé dans l'historique | Date, sortie, suite donnée | Rouge `#B91C1C` |

Un élément réalisé peut rester non vérifié : c'est le cas le plus fréquent. Niveaux de preuve, du plus faible au plus fort : **présent**, **relu**, **exécuté en local**, **exécuté sur la cible**, **en service**. Aucun niveau ne prouve le suivant. Les compétences d'exploitation se démontrent par des mises en situation jouées sur une cible d'essai (reconstruction, idempotence, incident, restauration, rollback, accès, charge, résilience).

## Rédaction

- Titres : le sujet en clair, jamais une question. Verbe pour une procédure (« Restaurer la base »).
- Une idée par phrase, une vingtaine à une trentaine de mots ; voix active ; verbes plutôt que noms.
- Un terme technique est défini à sa première apparition ; un sigle est développé une fois ; le même mot pour la même chose.
- Le terme anglais d'usage reste tel quel (pull request, rollback).
- Typographie française : espace avant `:` `;` `?` `!`, guillemets « », virgule décimale dans le texte, majuscules accentuées.
- Nombres : `64 000`, `8,6 Gio`, `48 Go`. Dates : « 9 décembre 2026 » dans le texte, `2026-12-09` dans les tableaux et les noms de fichiers.
- Test de suppression : une phrase qui n'aide ni à comprendre, ni à agir, ni à rester en sécurité disparaît. Avertissements, conditions et limites restent.

## Code et commandes

- Toujours le langage du bloc ; pas de `$` ni de numéro de ligne ; une ligne de contexte avant (machine, utilisateur, dossier, effet).
- Aucune valeur à remplacer cachée dans une commande : une variable définie en tête avec un garde-fou `: "${VAR:?…}"`.
- Commande, configuration, sortie réelle et sortie type sont séparées ; une sortie non obtenue s'annonce « sortie type ».
- Commentaires qui expliquent le pourquoi ; aucun commentaire dans un JSON strict ; aucun secret réel.
- Un point de non-retour s'annonce avant l'étape, dans un encadré.

## Schémas

Trois familles : **présentation** (c'est quoi, pour qui, où en est-on), **architecture technique** (qu'est-ce qui s'exécute où, qui parle à qui), **pédagogique** (comment ça marche).

| Vue | Diffusion | Contenu |
| --- | --- | --- |
| Présentation | Publique : README, accueil Notion | Phases ou fonctions, technologies, état global |
| Vue globale | Publique : GitHub | Hôte, réseau, machines, composants, familles de flux ; aucune adresse privée |
| Vue détaillée | Privée : Notion personnel, documents bureautiques | Adresses, ports, ressources, valeurs « à confirmer », note de source datée |

Les schémas suivent la palette V3 corrigée : l'allure des schémas OpsDesk V3, avec des contrastes mesurés. Huit familles : accès et interface `#2469FB`, traitement `#7B34F0`, données `#15803D`, administration et automatisation `#0B7D73`, observabilité `#DD2F7F` (texte `#C51B67`), sauvegarde `#C2410C` (texte `#B45309`), sécurité `#B42318`, infrastructure `#4F5D7E`. Quatre familles de flux : applicatif, administration, observabilité, sauvegarde. Un cadre pour chaque vraie frontière, la couleur pour la nature d'un flux. Un schéma validé montre l'architecture retenue, en traits pleins : l'état global se dit par un badge en haut à droite (« conception validée · non déployée ») et l'avancement détaillé vit dans `STATUS.md`. Police : Inter, puis Segoe UI, Noto Sans, Helvetica, Arial, jamais intégrée. Aucun texte sous 11 px à la largeur réelle (README ≈ 950 px, Notion 760 px, téléphone 375 px) : une vue large se consulte en grand, avec un résumé de deux phrases dans la page. Source `.drawio` et export `.svg` côte à côte, même nom ; fond intégré à l'export.

## Secrétariat documentaire

L’Atelier identifie le besoin, le public et le support, puis s’appuie sur un gabarit prévalidé par l’opérateur. Le gabarit organise le contenu. Les règles du support guident la mise en forme et les contrôles avant livraison.

![Du besoin et du gabarit prévalidé au fichier local, au dépôt GitHub ou à l’espace Notion](diagrams/secretariat-documentaire.svg)

- **Fichiers locaux** Le type de livrable détermine les styles et les contrôles de rendu pour Word, OpenDocument, PDF, PowerPoint ou Excel.
- **GitHub** L’Atelier prépare l’arborescence, les fichiers de départ, le README et les procédures. La création du dépôt et l’ouverture de changements suivent les approbations du parcours GitHub. [Mode opératoire GitHub](GITHUB_CHAT_DASHBOARD.md)
- **Notion** Le gabarit organise les espaces, l’accueil, les pages et la navigation du wiki. Le contenu est préparé avant l’approbation de sa mise en ligne. [Parcours éditorial Notion](NOTION_PREMIUM_AGENT_TOOLS.md)

[Source éditable du schéma](diagrams/secretariat-documentaire.drawio) · [Architecture de l’Atelier](fiches/11-comment-ca-marche.md)

## Règles par support

| Support | Règles propres |
| --- | --- |
| GitHub | README dans l'ordre du visiteur : accroche, accès rapides, Mon rôle avant tout grand visuel, ce que montre le projet, architecture, pourquoi ces choix, démarrer, documentation, contribuer, licence et provenance ; tableaux de trois colonnes au plus, colonne d'état en premier ; `[!NOTE]` et `[!WARNING]` avec parcimonie ; badges vérifiables seulement |
| Notion | Encadrés à sens fixe : bleu 🎯 objectif, vert ✅ en bref et à retenir, gris 💡 analogie, jaune ⚠️ attention, rouge 🛑 irréversible, violet 🔍 prouve / ne prouve pas ; blocs repliés pour indices, approfondissements et corrigés, jamais pour un prérequis ou une consigne de sécurité ; trois encadrés à la suite au plus |
| Word et ODT | Styles natifs ; A4, marges de 2,5 cm ; corps 11 pt, interligne 1,15 ; titres 18, 14 et 12 pt ; légendes « Figure 1 — … » ; envoi en PDF exporté depuis la source |
| PowerPoint | 16:9 ; une idée par diapositive, titre en phrase ; texte de 18 pt minimum, cinq puces au plus ; notes de l'orateur ; rendu contrôlé dans ONLYOFFICE |
| Tableurs | Onglets Lisez-moi, Données, Calculs, Synthèse ; tableaux structurés ; dates `AAAA-MM-JJ` ; listes déroulantes et couleurs des statuts |

## Modèles

| Besoin | Modèle |
| --- | --- |
| Mémoire d'un projet | [Fiche projet](../templates/projet/fiche-projet.md) |
| Fin d'un lot | [Bilan de lot](../templates/projet/bilan-lot.md) |
| Évaluer un livrable | [Rapport d'évaluation](../templates/projet/rapport-evaluation.md) |
| Préparer un schéma | [Fiche du schéma](../templates/projet/fiche-schema.md) |
| README et état | [README](../templates/github/readme-projet.md) · [STATUS](../templates/github/status.md) |
| Décision et procédure | [Architecture et décision](../templates/github/architecture-adr.md) · [Procédure](../templates/github/runbook.md) |
| Notion | [Accueil](../templates/notion/accueil-wiki.md) · [Fiche de cours](../templates/notion/exercice-infraops.md) |

## Contrôle avant publication

- La première phrase dit ce que le lecteur obtient.
- Chaque statut porte ses deux axes, et chaque « Vérifié » une date et une preuve.
- Aucun qualificatif non démontré, aucune phrase « méta ».
- Chaque commande indique où l'exécuter et ce qu'on doit voir.
- Aucun secret, jeton, adresse privée ou note personnelle dans un support public.
- Chaque schéma a sa source Draw.io, son SVG, sa phrase d'introduction et son texte alternatif.
- Les liens fonctionnent ; le rendu est vérifié en clair, en sombre et sur mobile, ou la mention « rendu non vérifié » est ajoutée.

[← Sommaire de la documentation](README.md)
