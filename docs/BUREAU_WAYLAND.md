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
python -m clawfedora.desktop_native_session --mode observe --request-consent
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
python -m clawfedora.desktop_native_capture --request-consent \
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
