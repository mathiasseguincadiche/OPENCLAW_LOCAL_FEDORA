---
name: redaction-claire
description: "Rédiger ou relire tout texte destiné à être lu : ton, phrases, formules à éviter, test de suppression, typographie française, accessibilité, six lectures de contrôle."
---
# Rédiger clairement

Le but d'un texte : que le lecteur comprenne et sache quoi faire.

## Ton

- Un collègue compétent qui explique à quelqu'un qu'il respecte : précis, direct, sans condescendance.
- Tutoiement dans les cours ; forme impersonnelle dans le README, première personne pour « Mon rôle ».
- Une idée par phrase, une vingtaine à une trentaine de mots ; verbes plutôt que noms ; voix active.
- Noms officiels exacts (`systemd`, `PostgreSQL`, `docker compose`) ; le même mot pour la même chose du début à la fin.
- Aucun superlatif sans preuve : ni « puissant », ni « robuste », ni « moderne ».
- Pas de nom d'outil d'IA dans les documents par défaut ; la provenance reste honnête dans « Mon rôle » et « Licence et provenance ».

## À éviter

| À éviter | À préférer |
| --- | --- |
| « Cette section vous propose de découvrir un processus robuste. » | « Le service enregistre chaque ticket dans PostgreSQL. » |
| « Il est important de noter que le pare-feu est essentiel. » | L'action et sa vérification |
| « Grâce à cette approche, la continuité est garantie. » | Ce qui a été réellement prouvé, et ce qui reste à tester |
| « Concrètement, en résumé, il convient de… » | Rien |
| « Voir la documentation. », « cliquez ici » | Un lien qui dit où il mène |

**Test de suppression** : retirer mentalement la phrase. Si le lecteur comprend, agit et reste en sécurité sans elle, la supprimer. Garder toujours avertissements, conditions et limites.

## Structurer

Un titre dit ce que contient la section. Un seul titre principal, aucun niveau sauté. Paragraphe pour expliquer, liste numérotée pour des étapes, puces pour des éléments sans ordre, tableau pour comparer, schéma pour des relations, bloc de code pour ce qui se copie. L'essentiel d'abord.

## Mots exacts

Redémarrer ≠ recréer ; sauvegarde ≠ volume ; test ≠ garantie ; objectif ≠ résultat ; disponible ≠ vivant ; version ≠ digest ; déploiement ≠ développement.

## Typographie française

Espace avant `:` `;` `?` `!` dans la prose ; guillemets « » dans le texte, droits dans le code ; virgule décimale dans le texte ; majuscules accentuées (« État », « À toi de jouer ») ; fichiers, commandes, ports et chemins en code.

## Accessibilité

Texte alternatif qui dit ce que montre l'image ; jamais l'information par la couleur seule ; contraste 4,5:1 mesuré, sinon « contraste non mesuré » ; pas de texte important seulement dans une image.

## Relire

Trois passes : le fond (faits, états, rien de perdu), la structure (ordre, titres, doublons), la phrase et le rendu. Les rôles qui disposent de `clawfedora_doc_review` obtiennent des signaux localisés (qualificatifs, remplissage, liens vagues, textes alternatifs, valeurs cachées dans une commande) : chacun s'examine, aucun n'est un verdict. Puis six regards : débutant, apprenant, intermédiaire, ingénieur expérimenté, recruteur (trente secondes), contributeur. Une relecture outillée n'est pas un test avec un vrai lecteur.
