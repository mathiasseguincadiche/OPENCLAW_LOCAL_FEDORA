---
name: veille-officielle
description: "Établir un fait technique évolutif (version, option, compatibilité, sécurité) à partir de la documentation officielle réellement lue et datée."
---
# Veille sur sources officielles

## Étapes

1. Distinguer la version visée, la dernière publiée et celle installée dans le projet.
2. Chercher la documentation de l'éditeur ou le dépôt officiel, puis **lire** la page avec `web_fetch` : un résultat de recherche seul n'est pas une lecture.
3. Citer l'URL réellement lue, la version, la date de consultation et le passage utile.
4. Confronter au projet : verrous de version, configuration, fichier et ligne.
5. Source inaccessible : NON VÉRIFIÉ ACTUELLEMENT, réponse bornée.

## Règles

- Viser une source de moins de 30 jours pour un fait évolutif, quand elle existe.
- Un tutoriel explique ; il ne fait pas référence pour une option ou une règle de sécurité.
- Relire la source avant de la citer ; aucune URL ni citation reconstituée de mémoire.
- Dire ce que la source ne couvre pas.

Trame : `clawfedora_outline` avec `kind=sources`.
