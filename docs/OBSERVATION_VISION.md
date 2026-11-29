# Revue locale des observations visuelles — F06, lot 1

La revue utilise exclusivement le modèle Qwen local déjà adopté,
via Ollama sur 127.0.0.1. Elle est indépendante de l'exécution des
actions Browser Use et Computer Use.

## Périmètre

| Type | Source | Images |
| --- | --- | --- |
| browser | observation.json et paquet statique isolé | observation.png |
| wayland | receipt.json de capture consentie | window.png |
| wayland-click | receipt.json de clic à relire | before.png, after.png |

Un reçu indéterminé ne constitue pas une preuve à analyser par ce
circuit. Les captures et reçus doivent rester privés hors Git.
Le contrôle d'empreinte vérifie la cohérence des fichiers fournis,
pas leur provenance historique ni une attestation du compositeur.

## Préparer la revue

Activer préalablement la vision locale selon la configuration
existante, puis utiliser le Python géré de l'atelier. L'aperçu
vérifie le reçu et les images sans contacter Ollama.

~~~bash
python -m clawfedora.observation_vision \
  --repo-root "$REPO_ROOT" --runtime "$RUNTIME" \
  --directory "$SESSION" --kind browser \
  --source-sha256 EMPREINTE_OBSERVATION
~~~

Pour Wayland, remplacer le type et utiliser l'empreinte du reçu.
Relire les images et les empreintes de l'aperçu avant approbation.
Le modèle reçoit une version RGB limitée à 1280 pixels par côté,
sans métadonnées d'image, d'au plus 2 Mio. Le plan scelle l'image
originale et les octets réellement préparés pour l'inférence.

## Exécuter la revue approuvée

~~~bash
python -m clawfedora.observation_vision \
  --repo-root "$REPO_ROOT" --runtime "$RUNTIME" \
  --directory "$SESSION" --kind browser \
  --source-sha256 EMPREINTE_OBSERVATION \
  --approve-sha256 EMPREINTE_APPROUVEE \
  --output "$SESSION/vision-review.json"
~~~

Le verrou worker est partagé avec les autres inférences locales.
La version Ollama, le digest adopté et la capacité vision du modèle
sont vérifiés ; aucun téléchargement ni fallback cloud n'est
demandé. La révocation et l'intégrité des sources sont revérifiées
avant de restituer le rapport.

Le résultat contient une description et les incertitudes pour chaque
image, l'identité du modèle, les empreintes et le statut
LOCAL_VISUAL_REVIEW_REQUIRED. Les descriptions sont des données
non fiables : aucune action n'est autorisée et aucun verdict
fonctionnel n'est déduit des pixels. Le rapport ne contient pas
les images encodées. La qualité du modèle et la qualification
native restent à mesurer sur Fedora en C12.

## Interface ClawFedora — F06, lot 2

Préparer le répertoire dédié sous le runtime existant :

~~~bash
install -d -m 700 "$RUNTIME/state/visual-observations"
~~~

Utiliser ce répertoire comme racine de sortie des recettes de capture,
sans déplacer les sessions Chromium (le reçu lie leur chemin original).
Dans le tableau de bord, sélectionner le type, saisir le nom de session
sans chemin et l'empreinte SHA-256 du reçu. Préparer le plan hors ligne,
relire les images sur le poste, puis cocher la confirmation et lancer
l'analyse. Toute modification de la saisie invalide l'aperçu.

Le rapport est affiché comme texte non fiable et enregistré une seule
fois dans la session sous vision-review.json, sans écrasement.
Aucun accès à un chemin arbitraire, aucune capture ni action depuis
ce panneau. La vision reste soumise à l'activation locale, au verrou
worker, à l'identité du modèle et au contrôle d'intégrité existants.
La qualification visuelle réelle reste en attente de C12.


## Résilience — F07

Le verrou worker couvre désormais l'inférence et la publication du
rapport. Avant la première inférence, un marqueur privé d'intention
est enregistré à côté du rapport (suffixe .attempt.json). Le marqueur
interdit une seconde tentative sur cette même destination, y compris
après interruption. Un refus avant ce marqueur ne consomme pas la
tentative. Une nouvelle observation et une nouvelle approbation sont
requises pour une nouvelle analyse après un échec engagé.

Le bouton « Retrouver le rapport » effectue une lecture hors ligne
des empreintes et du rapport, sans démarrer de modèle. Un marqueur
sans rapport signifie que la tentative est engagée ou interrompue ;
il ne prouve pas que l'inférence est terminée. Ne pas le supprimer
pour relancer. Si le rapport existe, vérifier sa cohérence avec le
plan et le reçu avant de l'afficher. Les anciens rapports restent
lisibles s'ils satisfont ces contrôles.
