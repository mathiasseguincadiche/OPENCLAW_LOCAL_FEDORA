# Socle éditorial — Notion, GitHub et documents

[Standard transversal](EXCELLENCE_EDITORIALE.md) · [Charte GitHub](GITHUB_REPOSITORY_DESIGN_SYSTEM.md) · [Charte Notion](NOTION_WIKI_DESIGN_SYSTEM.md)

Une même identité et un même vocabulaire pour tous les livrables : un lecteur passe d'un README à une fiche Notion ou à un rapport Word sans changer de repères. Les chartes GitHub et Notion détaillent chaque support ; ce socle fixe ce qu'ils ont en commun.

## L'essentiel

1. **Un document, un lecteur, un besoin.** La première phrase dit ce que le lecteur obtient.
2. **Un ordre d'exposition fixe** : besoin, principe, fonctionnement, application, vérification, limites.
3. **Une voix neutre** : « Le projet contient… », sans « je » ni nom d'outil d'IA. Signature : Mathias SEGUIN-CADICHE — DevOps / InfraOps.
4. **Un fait, une preuve datée.** Sinon, l'étiquette le dit. Aucun faux résultat, journal, capture, badge ou déploiement.
5. **Deux axes d'état** : Avancement (Prévu, En cours, Implémenté) et Contrôle (Non vérifié, Vérifié, Bloqué).
6. **Aucun qualificatif non démontré** : ni « robuste », ni « sécurisé », ni « performant » sans mesure.
7. **Une source de vérité par sujet.** GitHub porte la technique, Notion la formation et le suivi ; un lien remplace une copie.
8. **Des schémas Draw.io exportés en SVG**, jamais Mermaid, avec un texte alternatif sur chaque image.
9. **Un contraste WCAG AA** (4,5:1 pour le texte), lisible en thème clair, en thème sombre et sur mobile.
10. **Court.** Un recruteur comprend le projet en une minute ; un débutant suit la procédure sans aide.

## Identité visuelle

![Nuancier Ardoise et Lagon : quatre couleurs de texte avec leur contraste, trois fonds, six pastilles de statut et les trois polices](assets/nuancier-ardoise-lagon.png)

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

Les deux polices sont libres (licence SIL OFL). Notion et GitHub imposent leur police : seules la palette et la structure s'y appliquent. Les SVG publiés n'incorporent pas de police ; ils déclarent cette pile de polices.

## Statuts et preuves

| Axe | Valeur | Sens | Preuve attendue | Couleur |
| --- | --- | --- | --- | --- |
| Avancement | Prévu | Décidé, pas commencé | Décision ou ticket | Gris `#475569` |
| Avancement | En cours | Commencé, non terminé | Branche ou PR en brouillon | Ambre `#B45309` |
| Avancement | Implémenté | Présent dans le code ou la documentation | Commit, CI | Bleu `#1D4ED8` |
| Contrôle | Non vérifié | Aucun essai sur la cible | — | Gris `#475569` |
| Contrôle | Vérifié | Contrôlé sur la cible, à une date | Date, cible, SHA ou empreinte, sortie observée | Vert `#15803D` |
| Contrôle | Bloqué | Arrêté par un manque | Cause et action de déblocage | Rouge `#B91C1C` |

Six niveaux de preuve InfraOps, du plus faible au plus fort : fichier présent ; syntaxe ou lint réussi ; CI réussie sur un commit identifié ; provisionnement et configuration sur la vraie cible ; service et données vérifiés par un test métier ; incident, sauvegarde et restauration observés. Un niveau ne vaut pas le suivant.

## Rédaction

- Titres : le sujet en clair, jamais une question. Infinitif pour une procédure.
- Phrases de 25 mots au plus, paragraphes de trois phrases au plus.
- Un terme technique est défini à sa première apparition ; un sigle est développé une fois.
- Le terme anglais d'usage reste tel quel (pull request, rollback).
- Nombres : `64 000`, `8,6 Gio`, `48 Go`. Dates : « 9 décembre 2026 » dans le texte, `2026-12-09` dans les tableaux et les noms de fichiers.
- Noms de fichiers techniques en minuscules avec tirets ; documents bureautiques en `projet_type_sujet_vN`.

## Code, commandes et schémas

- Toujours le langage du bloc ; une ligne de contexte avant (machine, utilisateur, dossier).
- Quatre blocs distincts : commande, configuration, sortie attendue, résultat vérifié.
- Commentaires qui expliquent le pourquoi ; aucun commentaire dans un JSON strict ; aucun secret réel.
- Deux vues par projet : présentation (README, trois à cinq blocs) et technique (`docs/architecture.md`).
- Source Draw.io et export SVG côte à côte, même nom ; trait plein pour le réalisé, pointillé pour le prévu ; légende ; fond blanc dans le SVG.

## Règles par support

| Support | Règles propres |
| --- | --- |
| GitHub | README en huit blocs et 120 lignes au plus ; alertes `[!NOTE]` et `[!WARNING]`, deux au plus ; badges vérifiables seulement ; commits `type(portée): message` en français |
| Notion | Icône, couverture 1500 × 600, ligne d'état en callout gris, objectif en callout bleu ; callouts violet (méthode), jaune (précaution), rouge (interdit), vert (résultat vérifié et daté) ; toggles pour indices et corrigés |
| Word et ODT | Styles natifs ; A4, marges de 2,5 cm ; corps 11 pt, interligne 1,15 ; titres 18, 14 et 12 pt ; légendes « Figure 1 — … » ; envoi en PDF exporté depuis la source |
| PowerPoint | 16:9 ; une idée par diapositive, titre en phrase ; texte de 18 pt minimum, cinq puces au plus ; notes de l'orateur ; rendu contrôlé dans ONLYOFFICE |
| Tableurs | Onglets Lisez-moi, Données, Calculs, Synthèse ; tableaux structurés ; dates `AAAA-MM-JJ` ; listes déroulantes et couleurs des statuts |

## Contrôle avant publication

- La première phrase dit ce que le lecteur obtient.
- Chaque statut porte ses deux axes, et chaque « Vérifié » une date et une preuve.
- Aucun qualificatif non démontré, aucune phrase « méta ».
- Chaque commande indique où l'exécuter et ce qu'on doit voir.
- Aucun secret, jeton, adresse privée ou note personnelle dans un support public.
- Chaque schéma a sa source Draw.io, son SVG, sa phrase d'introduction et son texte alternatif.
- Les liens fonctionnent ; le rendu est vérifié en clair, en sombre et sur mobile, ou la mention « rendu non vérifié » est ajoutée.

[← Sommaire de la documentation](README.md)
