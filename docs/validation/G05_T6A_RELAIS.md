# G05-T6a — Relais local de la Control UI

Première moitié du lot T6 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Elle intègre l'option C de la décision [D-G05-R03](../REGISTRE_DECISIONS_ARCHITECTURE.md) : une identité de tous les jours et une identité administrateur, séparées dans le navigateur. La bascule et le retrait de l'Atelier restent en T6b.

Décisions de Mathias du 26 décembre 2026 : le relais d'abord, désactivé par défaut ; composant Caddy, du dépôt Fedora.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `relay.py`, `config/relay/` (Caddyfile, réseau privé, deux services), `28_relay.sh`, `lib/relay.sh`, désinstallation |
| Testé automatiquement (CI) | `tests/test_relay.py` : réglages, mots de passe, activation, échecs et retour arrière, avec de fausses commandes système |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), son vrai client, Caddy 2.11.9 compilé depuis ses sources, vrai réseau privé, Chromium : 21 verdicts, [rapport](evidence-g05-t6a/relay-report.json) |
| Services systemd, SELinux, firewalld, NetworkManager, paquet `caddy` de Fedora 45 | `NOT_RUN` |
| Poste physique | `NOT_RUN`. Verdict inchangé : `NOT_END_TO_END_QUALIFIED` |

La version de Caddy dans Fedora 45 n'a pas pu être lue : les sites de Fedora sont fermés dans l'environnement de développement. Le script fait donc vérifier la configuration par le Caddy installé avant de changer le système.

## 2. Fonctionnement

```text
navigateur ── mot de passe ──> Caddy (seul dans le réseau « clawrelay »)
                                 10.77.0.2:18790  quotidien
                                 10.77.0.3:18791  admin
                                        │ identité écrite par Caddy
                                        ▼
                  lien privé, une seule destination permise
                                        ▼
                         Gateway, toujours sur 127.0.0.1
```

- **Le Gateway croit une adresse, pas un en-tête.** Il n'accepte une identité que venant de 10.77.0.2. Aucun autre programme du poste ne peut prendre cette adresse sans être root.
- **Le relais ne mène nulle part ailleurs.** Ni au reste du poste, ni au réseau, ni à Internet.
- **Le réseau local ne voit rien.** Le Gateway n'écoute toujours que sur la boucle locale. Un paquet venu d'une autre machine vers ces adresses est jeté.
- **Caddy retire ce que le navigateur prétend** (identité, droits, adresse d'origine) et écrit l'identité de l'adresse utilisée, avec ses droits.
- **Une autre page Web ne peut rien envoyer** à ces adresses, même avec le mot de passe mémorisé par le navigateur.
- **Les API HTTP restent fermées** (`/v1`, `/tools`, `/hooks`) : la Control UI ne s'en sert pas.

Deux écarts avec la liste de T2b, tous deux plus stricts. Le Gateway n'a pas besoin d'écouter sur une adresse de plus : une règle limitée au lien privé suffit, sans toucher à firewalld. Et chaque identité a sa propre adresse, car un navigateur partage ses cookies entre les ports d'une même adresse.

## 3. Usage

| Commande | Effet |
| --- | --- |
| `28_relay.sh status` | État, sans rien changer |
| `28_relay.sh enable` | Plan. Avec `--apply` : active |
| `28_relay.sh disable --apply` | Revient au jeton |
| `28_relay.sh passwords --apply` | Change les deux mots de passe |

Les mots de passe sont tapés dans le terminal, jamais affichés ni passés en argument. Seules leurs empreintes sont écrites, dans un dossier lisible par root et Caddy.

L'activation n'annonce un succès qu'après avoir joint le Gateway à travers chaque adresse. Elle passe pour cela par `/healthz`, seule page servie sans mot de passe : elle répond « live » et rien d'autre.

L'activation refuse de commencer si le streaming de l'Atelier est actif (il exige le jeton), si l'authentification du Gateway n'est pas celle attendue, ou hors de Fedora 45 avec SELinux `Enforcing`. En cas d'échec ou d'interruption (Ctrl+C), elle revient seule en arrière. Si SELinux interdit à Caddy de joindre le Gateway, elle s'arrête et donne le réglage : c'est à Mathias de le décider.

## 4. Découvert avec le vrai client

Le prototype de T2b utilisait un client de test. Le vrai client d'OpenClaw a révélé deux obstacles :

1. **Le mot de passe local disparaît.** `openclaw config patch` l'efface de toute écriture qui choisit aussi le mode relais, alors que la documentation d'OpenClaw prévoit ce réglage. L'activation écrit donc en deux fois. Un arrêt entre les deux est reconnu, et le retour arrière reste possible.
2. **Le terminal et le worker étaient refusés.** Avec un relais, OpenClaw veut approuver une fois ce compte comme appareil. L'activation approuve la demande que son propre appel vient de créer, par son numéro exact, Gateway arrêté. Ce compte avait déjà les droits d'administration par le jeton : il n'en gagne pas.

Après un retour arrière, cette approbation reste enregistrée, comme celles des navigateurs ouverts par le relais (droits de tous les jours seulement). `./menu.sh --action terminal-devices` les montre.

## 5. Résultats sur le candidat

| Sujet | Mesuré |
| --- | --- |
| Avant activation | Jeton en place ; le relais, même démarré, n'ouvre rien |
| Fausse identité envoyée directement au Gateway | Refusée, comme l'ancien jeton |
| Sans mot de passe, ou avec celui de l'autre identité | Refusé |
| Autre page Web, ou page de l'autre identité | Refusée |
| Identité `quotidien` | Lire, écrire, approuver, répondre aux questions. Réglages, mise à jour et appareils refusés, même avec de faux en-têtes d'administrateur |
| Identité `admin` | Droit d'administration effectif |
| Pages HTTP du Gateway | Arrêter une session : refusé à `quotidien`, permis à `admin` |
| Chromium, après rechargement | Mêmes droits ; aucun secret dans le stockage du navigateur ; aucun site externe contacté |
| Worker et ligne de commande | Fonctionnent dans les deux modes. **Rectificatif (T6b)** : le terminal de discussion n'avait pas été essayé et était refusé ; [corrigé en T6b](G05_T6B_BASCULE.md) |
| Retour arrière | Nouveau jeton ; relais et mot de passe local refusés ; aucun autre réglage du Gateway changé |
| Journal du relais | Aucun mot de passe ni jeton |

## 6. Limites

- La TUI, la CLI et le worker restent administrateurs. La séparation concerne le navigateur, pas le compte Fedora, qui peut lire le mot de passe local comme il lisait le jeton.
- Rien ne limite le nombre d'essais de mot de passe. Seuls les programmes de ce poste peuvent essayer ; choisir des mots de passe longs.
- Les échanges avec le relais sont en HTTP, sans chiffrement. Ils ne quittent pas le poste.
- Une sauvegarde contient le mot de passe local du Gateway, comme elle contenait le jeton. Après une restauration sur un poste sans relais, `disable --apply` remet le jeton.
- Le premier essai réel devra vérifier SELinux, le démarrage automatique et la cohabitation avec NetworkManager et firewalld.
- R07 (« Connect My GitHub ») et le flux ClawHub au démarrage restent inchangés.

## 7. Rejouer

```bash
sudo scripts/validation/run_relay_netns.sh UTILISATEUR /chemin/caddy /chemin/venv/bin/python \
  /chemin/venv/bin/python scripts/validation/check_native_relay.py \
  --playwright /chemin/playwright --output rapport.json
```

Le candidat doit être dans le `PATH`. Tout se passe dans des réseaux privés, supprimés à la fin.

## 8. Auto-audit

Fait par l'auteur du code, à la demande de Mathias, sur `a88034bc`. **Ce n'est pas un contre-audit indépendant.** Mathias a choisi de le retenir, sans attendre celui de ChatGPT. Chaque constat a été reproduit avant correction.

| Gravité | Constat | Correction |
| --- | --- | --- |
| Élevée | `quotidien` avait les droits d'administration sur les pages HTTP du Gateway. Les droits par identité d'OpenClaw ne valent que pour le WebSocket ; une requête HTTP sans droits annoncés les reçoit tous, et Caddy retirait cette annonce. Mesuré : `POST /sessions/…/kill`, réservé à l'administrateur, était accepté | Caddy annonce toujours les droits de l'identité |
| Moyenne | L'activation annonçait un succès même si Caddy ne joignait pas le Gateway, par exemple à cause de SELinux ou du pare-feu | Le chemin complet est vérifié à chaque adresse |
| Moyenne | Sans configuration OpenClaw lisible, ni le retour arrière ni la désinstallation ne retiraient le relais | Le relais est toujours retiré ; une configuration illisible reste signalée et n'est pas modifiée |
| Faible | Une activation interrompue (Ctrl+C) laissait un état intermédiaire | Retour arrière automatique |
| Faible | Documentation : navigateurs encore approuvés après un retour arrière, essais de mot de passe non limités | Ajoutés |

Vérifié sans défaut : réparation, diagnostic et nouvelle configuration d'OpenClaw relais actif, qui le laissent en place ; un programme ordinaire qui tente de prendre l'adresse du relais.
