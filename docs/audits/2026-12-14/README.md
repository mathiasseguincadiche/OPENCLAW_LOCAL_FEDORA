# Revue de finition documentaire F04 — 14 décembre 2026

Référence de lecture : main `66f120f1ea52facccb51b82dd87b94d0f4599fd3`, après #524. Arbre Git `ddf9156854bd756fdda85ba044a0cd01caf629d7`, inventaire non tronqué de 288 fichiers Markdown (tous répertoires confondus). Ce nombre décrit le dépôt, pas une lecture intégrale de 288 documents.

## Preuves de la référence

La [CI de la PR #524](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49238644936) a réussi ses onze jobs. Le [job qualité](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/49238644936/job/151479527211) a exécuté le SHA de fusion de test `19115ddf5b0ec1986e9277874513195c00a3c700`. Son arbre Git est identique à celui du main inventorié. Il indique 2 752 tests réussis, 16 ignorés, 82 % de couverture affichée, Ruff et Mypy (213 fichiers) réussis. Les quatre autres workflows déclenchés ont réussi. Ces observations ne constituent ni un nouveau run sur main ni une mesure sur le PC Fedora.

## Consolidation des cinq lots

| Lot | Résultat et preuve logicielle | Limite |
| --- | --- | --- |
| F04a — [#521](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/521) | Guides alignés sur les trois modèles, les sept rôles et les budgets distincts d'historique | Qualité effective des modèles non mesurée |
| F04b — [#522](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/522) | Installation, vérification du candidat, dépannage et restauration isolée documentés | Reprise après sinistre et installation physique non exécutées |
| F04c — [#523](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/523) | 145 fichiers du périmètre principal, des fiches et des recettes indexés, contrôle automatisé | Rendu GitHub, archives imbriquées et liens externes hors périmètre |
| F04d — [#524](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/524) | Sept consignes assemblées sous 12 000 unités UTF-16, contrat pédagogique et quatre skills alignés | Mesure de tokens, pertinence et compréhension humaine à réaliser |
| F04e — présente revue | Référence CI actualisée, état physique et correcteurs facultatifs explicités, vérification d'ancres des six points d'entrée | Nouveaux tests à valider en CI |

Les erreurs de CI de #523 (lien réparti sur deux lignes) et #524 (assertion de formulation obsolète) ont été corrigées sur leurs branches avant fusion. Les tests de non-régression restent en place.

## Vérification transversale

Lecture ciblée du README, de STATUS, de l'index principal, des index techniques et de validation, du guide, des contrats de plateforme, stockage, runtime et correcteurs. Dix-sept références Markdown locales à des titres ont été repérées dans les six points d'entrée et comparées à leurs titres cibles : aucune divergence dans ce contrôle statique. Le nouveau test réutilise le lecteur Markdown du moteur d'audit GitHub plutôt qu'une expression régulière propre aux liens sur une seule ligne. Il couvre les ancres Markdown internes de ces six pages, pas l'intégralité des ancres du dépôt.

| Contrat | État observé | Décision |
| --- | --- | --- |
| Plateforme et stockage | Fedora 45 Workstation, GNOME 51, Wayland ; EXT4 sous /data ; 50 Gio données et 8 Gio système | Précontrôle réel avant installation |
| Runtime | OpenClaw/Parallel 2026.12.7, Ollama 0.40.19 ; candidat npm/tar approuvé, ancien préfixe interdit | Vérifier le ZIP, la politique et l'audit au moment de l'installation |
| Modèles | Qwen, Ornith et Gemma, inférence locale sans repli distant | F05 : budgets, profils et protocole de qualification |
| Éditorial | Générateurs et démonstrations présents ; aucun correcteur externe actif par défaut | R14, lecture humaine et rendu natif à recevoir |
| Linguistique | Grammalecte candidat synthétique ; LanguageTool bloqué | Maintenir les six conditions d'activation F03i |
| Graphisme | Adaptateurs et recettes préparés | D08, droits et couverture réelle des ressources à vérifier |
| Réception | NOT_END_TO_END_QUALIFIED | C11/C12 et E00 sur le PC, sans promotion automatique |

## Décision de fin de F04

La préparation documentaire peut être clôturée après validation de cette PR. Les sources canoniques restent les contrats de configuration et le code ; le README renvoie à STATUS pour la preuve logicielle datée. Les traces historiques sont conservées. Aucun score d'excellence globale n'est déduit de l'inventaire ou du nombre de tests.

F05 doit préparer des comparaisons reproductibles de qualité et de performances, sans modifier les modèles sur la base de seules estimations. F06 devra réexaminer l'ensemble avant la réception physique. Aucun déploiement, accès à un compte réel, rendu natif, examen de licence complet ou inférence sur la B580 n'a été exécuté dans cette revue.
