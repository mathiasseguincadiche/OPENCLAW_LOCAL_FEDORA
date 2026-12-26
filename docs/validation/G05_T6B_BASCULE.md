# G05-T6b — OpenClaw seul au quotidien, retour possible

Seconde moitié du lot T6 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md), après le [relais](G05_T6A_RELAIS.md). Une commande fait d'OpenClaw la seule interface de tous les jours : le navigateur, par le relais, et le terminal. Une autre remet l'Atelier. Aucune des deux ne supprime de donnée.

**L'Atelier reste l'interface par défaut.** Son retrait définitif est préparé ici (§5), pas fait : il attend la décision de Mathias.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `daily_surface.py`, `29_bascule.sh`, `lib/bascule.sh` ; installation, mise à niveau, désinstallation et contrôles de réception qui respectent le choix ; correction du terminal (§4) |
| Testé automatiquement (CI) | `tests/test_daily_surface.py` : les vrais scripts, la vraie archive et la vraie sauvegarde, avec de fausses commandes système |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), vrai Atelier, vrai relais Caddy, vrai terminal, inférence simulée : 9 verdicts, [rapport](evidence-g05-t6b/bascule-report.json) |
| Services systemd, SELinux, bureau GNOME, script lancé sur Fedora 45 | `NOT_RUN` |
| Poste physique | `NOT_RUN`. Verdict inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Usage

| Commande | Effet |
| --- | --- |
| `./menu.sh --action bascule-status` | Interface choisie, relais, service de l'Atelier |
| `./menu.sh --action bascule-enable` | Plan. Avec `--apply` : OpenClaw seul |
| `./menu.sh --action bascule-disable --apply` | Remet l'Atelier avec ses discussions |

`bascule-enable --apply` procède dans cet ordre :

1. **Refus d'abord, sans rien changer** : hors de Fedora 45 avec SELinux `Enforcing`, candidat OpenClaw non autorisé, Gateway arrêté, relais inactif ou qui ne joint pas le Gateway, streaming de l'Atelier activé, API HTTP de discussion ouverte, génération en cours.
2. Arrêt et désactivation du service de l'Atelier. Un Atelier ouvert à la main dans un terminal est refusé aussi.
3. Archive des discussions, sauvegarde, puis restauration de cette sauvegarde à part. Il faut la réponse `READY` : chaque discussion et chaque fichier cité retrouvés à l'identique.
4. Enregistrement du choix, puis remplacement du raccourci de l'Atelier par celui d'OpenClaw.

Un échec ou une interruption (Ctrl+C) remet l'état précédent. À la date de ce lot, le candidat n'était pas autorisé et la commande refusait de s'appliquer. Il l'est depuis le 26 décembre 2026, pour la version 2026.12.21.

Une fois la bascule faite, rien ne relance l'Atelier à côté : ni ses propres commandes, ni une installation, ni une mise à niveau, ni un démarrage à la main. L'API HTTP `chatCompletions` du Gateway, qui ne servait qu'à lui, reste fermée. Un choix altéré n'est lu ni comme l'un ni comme l'autre : tout refuse, sauf le retour à l'Atelier.

## 3. Résultats

| Cas | Constat |
| --- | --- |
| T-27 — surfaces exclusives | Le navigateur (`quotidien`) et le terminal répondent. L'Atelier refuse de démarrer, son port est fermé. L'API de discussion répond 404 en local, 403 par le relais. Le worker et les projets fonctionnent |
| T-23 — redémarrage et panne | Gateway arrêté proprement, puis tué : même conversation, même projet, même choix, aucune requête envoyée à un modèle |
| T-23 — sauvegarde et restauration | Choix, archive, conversations et projets retrouvés |
| T-25 — retour arrière | Même Atelier, mêmes discussions, mêmes projets et espaces des rôles ; la conversation OpenClaw et l'archive sont gardées |
| T-25 — plan et refus | Onze refus testés un par un : aucun service touché, aucune archive ni sauvegarde créée |

## 4. Défaut de T6a trouvé et corrigé

**Relais actif, le terminal était refusé (« unauthorized »).** La TUI ne lit pas le mot de passe local dans la configuration, contrairement à la ligne de commande et au worker. Elle ne fonctionnait qu'après un premier tour du worker, qui laisse un accès enregistré.

Le rapport T6a annonçait « worker et terminal fonctionnent ». C'était inexact pour le terminal : seule la ligne de commande avait été essayée, et l'auto-audit ne l'a pas vu.

Correction : `26_terminal.sh` transmet ce mot de passe par la variable prévue par OpenClaw, au seul terminal qu'il ouvre. Il n'est jamais affiché ni passé en argument. Une première version le faisait passer par la sortie d'une commande ; CodeQL l'a signalé, ce passage est supprimé. Le refus et la correction sont tous deux mesurés sur le candidat.

## 5. Retrait définitif de l'Atelier, préparé

Conditions de l'[ADR §5](../ARCHITECTURE_TRANSITION_OPENCLAW.md), et où elles en sont :

| Condition | État |
| --- | --- |
| Aucun appelant natif | Vérifié par un test à chaque CI. Deux liens restent à couper ce jour-là : la commande `dashboard` de `cli.py`, et l'envoi de messages dans `atelier_chat.py`, dont l'archive n'utilise que la lecture |
| Gardes transférés | Admission, verrou, approbations par code, fichiers, GitHub et Notion : rapports T2 à T5 |
| Données sauvegardées | Exigé par la bascule elle-même |
| Retour éprouvé | Oui sur données synthétiques ; `NOT_RUN` sur le poste |
| GO de Mathias | À donner, après un usage réel |

| Élément | Contenu |
| --- | --- |
| Modules à retirer | `atelier_chat_stream.py`, `atelier_setup.py`, `chat_context.py`, `chat_gateway.py`, `chat_gateway_stream.py`, `dashboard.py`, `local_http.py`, `notion_media.py`, `notion_panel.py`, `notion_rich.py`, `operator_access.py` |
| Aussi | `src/clawfedora/web/`, `21_atelier.sh`, actions `atelier-*` et `dashboard` du menu, réception de l'Atelier, option de streaming |
| À garder | L'archive, son export et son contrôle ; tous les moteurs de projet, documents, recherche, GitHub et Notion |
| Demande une décision | Le contrôle CI `workbench-browser` teste l'Atelier : son retrait change un workflow |

**Ce que l'Atelier est encore seul à offrir.** À trancher avant le retrait ; d'ici là, le retour arrière y redonne accès :

- modifier son profil d'accompagnement (niveau, style d'explication, notes de suivi). Le profil enregistré continue de s'appliquer ;
- reprendre une revue d'image interrompue ;
- la page des mesures de performance (les mesures, elles, se lancent en ligne de commande) ;
- texte mis en forme, tableaux et images Notion : la décision [D-G05-T6-02](../REGISTRE_DECISIONS_ARCHITECTURE.md) les veut en ligne de commande, or `notion_media.py` et `notion_rich.py` ne sont appelés que par l'Atelier. Les lots de texte simple, eux, ont bien leur commande (`notion_batch.py`).

## 6. Limites

- Si le relais est retiré pendant qu'OpenClaw est la seule interface, le navigateur n'a plus d'adresse quotidienne. Le terminal reste ; la commande le dit.
- La bascule restaure la sauvegarde entière pour la vérifier. Il faut la place correspondante sur le disque de données.
- Une sauvegarde faite avant la bascule redonne l'Atelier ; une sauvegarde faite après redonne OpenClaw seul.
- Une question ne peut pas passer d'une discussion de l'Atelier à une conversation OpenClaw : l'archive se lit, elle ne se reprend pas (D-G05-T4B-01).
- R07 (« Connect My GitHub ») et le flux ClawHub au démarrage restent inchangés.

## 7. Mutations

42 modifications volontaires du code, une à une, toutes détectées par les tests, dont 6 sur les corrections de l'auto-audit. Une première passe en laissait échapper une (relais répondant en erreur) ; un test a été ajouté.

## 8. Rejouer

```bash
sudo scripts/validation/run_relay_netns.sh UTILISATEUR /chemin/caddy /chemin/venv/bin/python \
  /chemin/venv/bin/python scripts/validation/check_native_bascule.py --output rapport.json
```

Le candidat doit être dans le `PATH`. Tout se passe dans des réseaux privés, supprimés à la fin.

## 9. Auto-audit

Fait par l'auteur du code, à la demande de Mathias, sur `0b6dc46a`. **Ce n'est pas un contre-audit indépendant.** Mathias a choisi de le retenir, sans attendre celui de ChatGPT. Chaque constat a été reproduit avant correction.

| Gravité | Constat | Correction |
| --- | --- | --- |
| Moyenne | Un Atelier ouvert à la main sur un autre port que 18890 échappait à la bascule et continuait de répondre à côté d'OpenClaw | Il refuse chaque demande dès la bascule, quel que soit son port |
| Moyenne | Désinstaller retire le relais mais garde les données, donc le choix. Une réinstallation réussissait alors sans navigateur ni Atelier, sans le dire | L'installation avertit et donne les deux commandes possibles |
| Faible | Un retour arrière qui échouait avait déjà retiré le raccourci d'OpenClaw, sans avoir remis celui de l'Atelier | Le raccourci n'est retiré qu'une fois l'Atelier remis |
| Faible | La preuve sur le candidat datait d'avant la correction signalée par CodeQL et n'ouvrait pas le terminal par sa vraie commande | Contrôle refait avec cette commande : 9 verdicts PASS |
| Faible | Deux outils de contrôle pouvaient échouer à tort sur une machine chargée (attente fixe, réponse longue coupée) | Attente jusqu'à la réponse ; réponse envoyée en entier |

Vérifié sans défaut : plus aucun mot de passe affiché ou passé en argument ; mise à niveau, réparation, veille de nuit et profil quotidien, qui ne relancent pas l'Atelier ; choix altéré.

Reste connu : le terminal d'OpenClaw permet de lancer une commande du poste avec `!`. Cette commande, tapée par la personne, hérite du mot de passe local. Elle s'exécute sous le compte Fedora, qui peut déjà le lire.
