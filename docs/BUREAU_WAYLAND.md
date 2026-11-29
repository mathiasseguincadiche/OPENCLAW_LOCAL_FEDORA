# Recette du consentement pour le bureau Fedora

La commande utilise une fenêtre synthétique et produit un résultat JSON.

~~~bash
clawfedora desktop-rehearsal --mode observe
clawfedora desktop-rehearsal --mode pointer
~~~

Le simulateur associe le consentement à une fenêtre et à un mode précis
pendant cinq minutes. Le mode `observe` donne accès à l'état de la fenêtre
fictive. Le mode `pointer` ouvre un volet fictif après approbation de
l'action et vérification de l'observation précédente. Le résultat
`SYNTHETIC_NO_COMPOSITOR` décrit les états avant et après.

Le changement de fenêtre, l'expiration, la révocation ou la limite
d'observations ferment la session. Les tests couvrent aussi les refus
avant consentement, l'utilisation d'une observation d'une autre session
et le rejeu d'une action.

## Préparation de l'intégration native

L'observation réelle utilisera les capacités annoncées par le portail
ScreenCast et la source choisie par l'opérateur. Le contrôle du pointeur
dépend de l'accord du portail RemoteDesktop et des périphériques qu'il
accorde. Le signal de fermeture du portail devra révoquer la session
locale. Les sélections, le flux PipeWire et la disponibilité d'EIS
feront partie de la qualification sur le poste Fedora dans C12.

- [Portail ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html)
- [Portail RemoteDesktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html)


## Ouvrir une session native temporaire (F05, lot 1)

Le module `desktop_native_session` utilise Gio sur une connexion D-Bus
dédiée au bus utilisateur. Il nécessite PyGObject disponible dans
l'interpréteur utilisé (sur Fedora, paquet système `python3-gobject`).
Ce premier lot ne modifie pas automatiquement l'installation ni les
dépendances de l'environnement virtuel. Vérifier la disponibilité de
Gio dans l'interpréteur avant la recette.

Depuis un terminal de la session GNOME Wayland, sans privilège root :

~~~bash
bash scripts/linux/23_wayland_run.sh session --mode observe --request-consent
~~~

Le mode `pointer` demande en plus uniquement le périphérique pointeur,
sans clavier ni presse-papiers. Il ne transmet encore aucun événement
d'entrée. Le portail présente son propre dialogue de consentement.
La sélection demande une seule fenêtre, sans restauration ni
permission persistante. Le programme refuse un flux dont le type ou
les dimensions logiques ne sont pas vérifiables.

Les requêtes D-Bus sont liées à l'identité unique de la connexion et
au propriétaire actif du portail. Le transport écoute la réponse
avant l'appel et observe la fermeture de la session. Chaque requête
expire après 60 secondes d'attente de réponse ; le consentement local
est limité à cinq minutes et revérifié avant toute utilisation future.
L'opérateur peut annuler le dialogue ou interrompre la commande.

La recette ouvre, contrôle puis ferme la session immédiatement. Elle
ne lit aucun pixel, ne récupère aucun descripteur PipeWire/EIS et ne
pilote pas le bureau. Le résultat conserve `qualification: PENDING`.
Les tests utilisent un transport simulé ; l'intégration Gio réelle
et les permissions GNOME seront vérifiées sur le poste cible.
La capture et le contrôle d'entrée constituent les lots suivants.

## Capturer une fenêtre consentie via PipeWire (F05, lot 2)

Cette recette demande une session ScreenCast d'observation uniquement.
Elle ouvre le descripteur restreint du portail avec
`OpenPipeWireRemote` ; elle ne se connecte pas au serveur PipeWire
général de l'utilisateur. La chaîne GStreamer utilise `pipewiresrc`,
`capsfilter`, `videoconvert`, `pngenc` et `appsink`. Le numéro de
série du flux est préféré lorsqu'il est fourni ; sinon le nœud
accordé par le portail est utilisé.

~~~bash
install -d -m 700 "$HOME/clawfedora-observations"
bash scripts/linux/23_wayland_run.sh capture --request-consent \
  --output-dir "$HOME/clawfedora-observations"
~~~

PyGObject, les introspections GStreamer et les greffons nécessaires
doivent être disponibles dans l'interpréteur et sur le système.
Leur intégration au runtime Fedora reste à qualifier. Les liens
[ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html)
et [GStreamer appsink](https://gstreamer.freedesktop.org/documentation/app/appsink.html)
décrivent les interfaces utilisées.

Une seule image PNG est conservée (16 Mio au maximum, dimensions
jusqu'à 4096 par 4096 pixels). La boucle de lecture attend au plus
10 secondes après le démarrage du pipeline et vérifie la session
entre les lectures. Les appels natifs de démarrage et d'arrêt du
pipeline restent dépendants de GStreamer. Le flux et son descripteur
sont fermés après acquisition ; toute révocation constatée avant
la fin de l'écriture invalide la capture et supprime les sorties
partielles. Le PNG est vérifié, conservé hors Git dans un dossier
privé et associé à un reçu avec dimensions logiques, dimensions
de l'image et SHA-256. Les deux dimensions peuvent différer.

La CI utilise des descripteurs et images de test, pas un vrai flux
Wayland. La recette opérateur ne transmet aucune image à un agent
ou service distant. Elle n'autorise pas les entrées et conserve
`qualification: PENDING`. Le dialogue et le pipeline natifs seront
testés en C12.

## Déplacer le pointeur via EIS (F05, lot 3)

La recette demande une session RemoteDesktop avec ScreenCast, limitée
à une fenêtre et au pointeur. Elle exige le `mapping_id` de la source
pour sélectionner une région EIS de mêmes dimensions logiques. Aucun
repli vers un écran complet, une région ambiguë ou des coordonnées
relatives n'est autorisé.

Le pont C utilise libei (API de synchronisation disponible à partir
de 1.4). Sur le poste cible, depuis le dépôt relu, compiler le pont
dans le dossier local de l'utilisateur :

~~~bash
pkg-config --exists 'libei-1.0 >= 1.4'
install -d -m 700 "$HOME/.local/lib/clawfedora"
cc -std=c11 -Wall -Wextra -Werror -fPIC -shared \
  $(pkg-config --cflags libei-1.0) native/wayland_eis_motion.c \
  -o "$HOME/.local/lib/clawfedora/libclawfedora-eis.so" \
  $(pkg-config --libs libei-1.0)
chmod 600 "$HOME/.local/lib/clawfedora/libclawfedora-eis.so"
~~~

Le chargement refuse les liens symboliques, un propriétaire différent
de l'utilisateur et les bibliothèques modifiables par autrui.
Le compilateur et les en-têtes libei (paquet Fedora libei-devel),
Gio/PyGObject et le portail compatible doivent être disponibles.

~~~bash
bash scripts/linux/23_wayland_run.sh motion \
  --request-consent --x 100 --y 100
~~~

Les coordonnées sont exprimées en pixels **logiques** relatifs à la
fenêtre sélectionnée par l'opérateur, pas en pixels de la capture.
Relire la sélection et le plan, puis saisir l'empreinte affichée.
La session expire après cinq minutes ; l'attente de confirmation
contrôle la révocation. Le portail fournit le descripteur EIS seulement
après accord. Le pont duplique le descripteur, limite la négociation
et l'envoi à dix secondes et vérifie le consentement entre les
événements. Une région unique et un périphérique virtuel absolu
compatibles sont exigés. Une pause, suppression ou déconnexion
du périphérique sélectionné interrompt la recette.

Une seule motion absolue est autorisée, sans clic ni clavier.
Le résultat `SUBMITTED_PROTOCOL_ROUNDTRIP` signifie que le protocole
a répondu, pas que la position du curseur a été vérifiée visuellement.
La session est fermée après la tentative, même en cas d'interruption.
Ne pas rejouer une action dont le résultat est indéterminé.
Aucun agent n'a accès à cet adaptateur.

Les tests Python injectent un transport et un émetteur simulés.
La compilation contre libei, la négociation avec Mutter, les
correspondances de région et le résultat visuel restent à qualifier
sur Fedora. La recette conserve `qualification: PENDING`.

Références : [RemoteDesktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html),
[ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html),
[libei](https://libinput.pages.freedesktop.org/libei/api/).

## Clic contrôlé avec preuves avant/après (F05, lot 4)

Recompiler le pont C du lot précédent pour disposer de la nouvelle
fonction de clic. Choisir exclusivement une fenêtre de recette dédiée,
sans action sensible, sans autre fenêtre superposée. Le programme
ne sait pas certifier l'identité de l'application ni garantir
l'absence d'occlusion : cette vérification incombe à l'opérateur.

~~~bash
bash scripts/linux/23_wayland_run.sh click --request-consent \
  --test-window-only --x 100 --y 100 \
  --output-dir "$HOME/clawfedora-observations"
~~~

L'opérateur sélectionne la fenêtre, consulte `before.png` dans le
dossier privé affiché par la commande, vérifie la cible en coordonnées
logiques et approuve l'empreinte exacte. Le programme compare ensuite
les pixels d'une nouvelle capture avec l'image initiale. Toute
différence refuse l'action. Cette comparaison ne garantit pas
l'absence d'un changement entre la dernière capture et l'envoi.

Le pont exige les capacités absolues et bouton sur le même périphérique
et une seule région mappée à la fenêtre. Il envoie un mouvement puis
une paire appui/relâchement gauche, jamais de clavier ni de double clic.
Le plan fixe la capture initiale et l'action ; le marqueur de tentative
est écrit avant la connexion EIS. Après le roundtrip, une capture est
effectuée et un reçu privé associe les deux empreintes et indique si
les pixels diffèrent. Le résultat `REVIEW_REQUIRED` requiert la lecture
des captures : une différence ne démontre pas la réussite fonctionnelle.

En cas d'interruption après le marqueur, le résultat est indéterminé,
les images partielles sont supprimées et la session est fermée.
Ne pas rejouer automatiquement. Les tests injectent des captures
et des événements simulés. Aucun outil agent ne déclenche ce clic.
La compilation et les essais Wayland natifs restent à effectuer en C12 ;
la recette ne certifie pas encore les effets dans une application réelle.

## Installer et vérifier les dépendances natives (F05, lot 5)

Le bootstrap Fedora installe les RPM Gio, GStreamer, Pillow, PipeWire
et libei-devel, ainsi que les outils de compilation. Après vérification
du verrou Python de l'atelier, il compile et installe le pont sous
le compte utilisateur. Le script `22_wayland.sh --check` compile et
charge le pont dans un dossier temporaire et vérifie les greffons
et les refus natifs sans ouvrir de session graphique. Le job
`fedora-45-contract` exécute ce contrôle.

Le Python système Fedora utilise l'ABI des RPM ; il ne faut pas
importer ces extensions dans le venv Python 3.13 de l'atelier.
Le lanceur dédié isole les imports et expose uniquement les quatre
recettes. Il ne demande aucun consentement par défaut.

~~~bash
bash scripts/linux/22_wayland.sh --check
bash scripts/linux/22_wayland.sh --install-adapter
bash scripts/linux/23_wayland_run.sh session --request-consent
bash scripts/linux/23_wayland_run.sh capture --request-consent \
  --output-dir "$HOME/clawfedora-observations"
bash scripts/linux/23_wayland_run.sh motion --request-consent --x 100 --y 100
bash scripts/linux/23_wayland_run.sh click --request-consent --test-window-only \
  --x 100 --y 100 --output-dir "$HOME/clawfedora-observations"
~~~

Utiliser uniquement une fenêtre de recette sans action sensible.
Le contrôle de compilation ne constitue pas une qualification du
dialogue GNOME, du flux PipeWire ni des effets du pointeur.
Ces essais restent C12. Aucun changement du verrou Python 3.13
ni ajout de permissions système n'est nécessaire.

## Lire les capacités du portail

Dans une session Wayland, exécutez la sonde depuis un terminal de cette
même session.

~~~bash
clawfedora desktop-portal
~~~

La sonde interroge le propriétaire D-Bus déjà actif du portail sur le bus
utilisateur. Elle lit les versions de ScreenCast et RemoteDesktop, les
sources annoncées pour la capture de fenêtres et les périphériques
annoncés pour le pointeur. Elle désactive l'activation automatique et
l'autorisation interactive sur ses appels de lecture.

`PROBED` indique que les deux interfaces ont répondu. Un champ de capacité
à `null` indique une donnée indisponible ou non vérifiable. Le champ
`eis_api_in_version` indique si la version annoncée de RemoteDesktop
comprend l'API EIS. Le résultat conserve `qualification: PENDING`.
La recette CI utilise des réponses D-Bus simulées. La fenêtre réelle, le
dialogue de consentement et le flux PipeWire feront partie de C12.


## Vérifier la simulation à partir du portail

~~~bash
clawfedora desktop-rehearsal --mode pointer --require-portal
~~~

Le mode observation demande la capacité de capture de fenêtre. Le mode
pointeur demande aussi le périphérique pointeur et une version qui annonce
l'API EIS. Le contrôle porte sur les capacités publiées par le portail.
Une fois ce contrôle passé, les actions de la recette utilisent la fenêtre
fictive et le résultat conserve la portée `SYNTHETIC_NO_COMPOSITOR`.

Le job qualité publie `desktop-c06-synthetic`, un rapport associé au SHA
Git testé. Il couvre l'observation, le refus du pointeur ou d'une version
sans API EIS, l'action approuvée et la fermeture de la session par un
événement simulé du portail. La qualification GNOME reste en C12.
