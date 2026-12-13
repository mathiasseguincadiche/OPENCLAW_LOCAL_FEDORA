# D08 — Qualification du catalogue et du rendu Draw.io sur Fedora 45

**Statut initial : NOT_RUN.** Cette recette complète C11/C12 et Atlas ; elle ne les remplace pas et ne lève aucun blocage. Elle s'exécute après installation du runtime, sur le poste de test, en utilisateur non root. Une session Live USB seule ne démontre ni l'installation ni la persistance du catalogue.

## 1. Préparer les entrées avant la coupure réseau

Utiliser les verrous du commit testé dans config/drawio. Préparer un checkout local du cœur jgraph/drawio à core_submodule_commit du verrou Desktop (et non la branche courante ni le premier inventaire D01, qui peut désigner une autre révision). Conserver le checkout complet sur le volume de données, avec permissions adaptées, hors workspace agent et hors dépôt de l'atelier. Vérifier la révision Git, l'absence de modifications et les notices ; une empreinte de fichier n'est pas une validation des droits. Conserver les sources de provenance et examiner les restrictions des assets et marques.

Préparer le RPM Desktop exact, la base OCI Fedora 45 x86_64 par ID local et la clôture complète de RPM revue avec son manifeste (voir D05c). Ne pas récupérer des dépendances pendant la recette. Le cache D02a peut accueillir les seules bibliothèques complémentaires dont la consultation locale a été approuvée ; la copie n'autorise pas le rendu. Conserver séparément les identifiants de révision et preuves. Le RPM officiel et les fichiers du checkout restent des ressources locales, non copiées automatiquement par D08.

Vérifier la place sur le volume de données et dans le stockage rootless Podman (qui peut être ailleurs). Conserver les octets déjà disponibles ; ne pas déplacer automatiquement le stockage Podman, le runtime ou les modèles. Relever les versions de Fedora, GNOME, Wayland, SELinux, Podman et Desktop ; relever le commit réellement installé. Ne pas publier les détails privés du poste.

## 2. Construire et indexer explicitement

Dans les commandes suivantes, renseigner les variables SOURCE_CORE, RPM, BASE_ID, RPM_CLOSURE avec les chemins/identifiants réellement préparés. Le plan du constructeur ne construit pas l'image ; la seconde commande la construit avec dépôts désactivés et réseau du build désactivé. Relever l'ID exact obtenu dans IMAGE_ID. Vérifier les signatures et droits des entrées séparément.

~~~bash
python -m clawfedora.drawio_renderer_image --base "$BASE_ID" --payload "$RPM_CLOSURE"
python -m clawfedora.drawio_renderer_image --base "$BASE_ID" --payload "$RPM_CLOSURE" --apply
python -m clawfedora.drawio_agent_catalog --source "$SOURCE_CORE"
python -m clawfedora.drawio_agent_catalog --source "$SOURCE_CORE" --install
~~~

Si une révision complémentaire approuvée est retenue, utiliser --revision avec le chemin du cache D02a pour la commande agent_catalog. L'index est créé sans écrasement ; ne pas supprimer un index existant pour contourner un refus. Examiner la divergence et organiser sa mise à jour distincte avec sauvegarde et nouvelle revue de sélection.

## 3. Précontrôle D08 hors ligne

Couper volontairement la connectivité externe du poste de test selon la procédure autorisée, sans interrompre une session distante de travail ni modifier les protections. Relever le constat avant/après et conserver la preuve privée. Le script ne prétend pas mesurer l'absence de trafic de l'hôte. Les commandes de rendu disposent en plus de leur réseau conteneur désactivé.

~~~bash
python -m clawfedora.drawio_offline_acceptance plan
python -m clawfedora.drawio_offline_acceptance preflight \
  --source "$SOURCE_CORE" --rpm "$RPM" --image "$IMAGE_ID"
~~~

Ajouter --revision avec le SHA-256 du reçu de cache D02a (pas son chemin) si l'index a été créé avec ce complément. Le précontrôle exige Fedora 45 x86_64, SELinux enforcing, stockage géré et image Podman rootless locale. Il reconstruit l'index depuis les palettes, bundle et métadonnées verrouillés, relit les 1918 fichiers d'images inventoriés et la notice de stencils par taille et Git blob, et vérifie le RPM. Il compare le contenu et l'empreinte de l'index installé. Les comptes par origine et par requête indiquent les métadonnées trouvées et les candidats à registre unique ; ils ne prouvent pas qu'un logo correspond au composant, ni qu'il peut être utilisé. Une absence reste visible, y compris si des résultats existent dans des origines non activables.

READY_FOR_CASE_TESTS signifie que le précontrôle des entrées a réussi, pas que les requêtes ont toutes un résultat, ni que le moteur s'exécute. Le contrôle GNOME/Wayland, les droits et la preuve de coupure réseau restent manuels. Les ressources d'image et les bibliothèques complémentaires restent sans adaptateur natif autorisé à ce stade. Ne pas transformer une couverture de métadonnées en couverture de rendu.

## 4. Recetter une référence, puis toute la matrice

Pour chaque couple cas/variante du plan (9 × 3), préparer les sources D06 et rechercher les requêtes correspondantes dans le catalogue local. Choisir les identifiants explicites après vérification de leur pertinence et de leurs droits. Ne jamais inventer un identifiant. Un nœud sans forme admissible reste générique ; noter le manque. La galerie et les demandes sont privées.

~~~bash
python -m clawfedora.drawio_technology_gallery --case kubernetes --variant light --apply
python -m clawfedora.drawio_selection_plan --drawio "$GENERIC_DRAWIO" --requests "$REQUESTS"
~~~

Lire le plan et préparer l'accord opérateur D04b, lié aux identifiants, à la variante, au catalogue et à la diffusion exacte. Reprendre la même commande avec --approval "$APPROVAL" uniquement après revue. Les variables GRAPH_JSON, GENERIC_DRAWIO et REQUESTS désignent le graphe préparé, la source générique correspondante et la liste explicite de demandes. Aucun accord n'est généré automatiquement.

Exécuter séparément chacun des trois formats sur une seule page candidate :

~~~bash
python -m clawfedora.drawio_native_export --source "$SOURCE_CORE" \
  --graph "$GRAPH_JSON" --requests "$REQUESTS" --rpm "$RPM" \
  --image "$IMAGE_ID" --page 1 --format png --apply
~~~

Reprendre avec svg puis pdf. Conserver chaque reçu et son identifiant de dossier (RUN_PNG, RUN_SVG, RUN_PDF). Le refus d'un format est un résultat à documenter, non un motif pour desserrer les restrictions. Les exports sont privés ; ne pas ouvrir un fichier refusé. Ne jamais ajouter --no-sandbox, un montage hôte supplémentaire ou une exemption SELinux pour faire passer l'essai.

~~~bash
python -m clawfedora.drawio_offline_acceptance case \
  --source "$SOURCE_CORE" --case kubernetes --variant light \
  --requests "$REQUESTS" --run "$RUN_PNG" --run "$RUN_SVG" --run "$RUN_PDF"
~~~

La commande reconstruit le graphe exact D06, contrôle les demandes et rejoue D07. Elle signale explicitement les nœuds technologiques sans sélection et les formats absents. Utiliser uniquement les --run réellement obtenus, même si un seul existe. Si aucun export n'a été produit, inscrire BLOCKED ou FAIL dans le journal, sans fabriquer de reçu. Le retour 1 signale une couverture incomplète ; 2 un refus ; 0 une revue technique des entrées/reçus, jamais une qualification visuelle. Un choix de stencil n'atteste pas sa pertinence.

## 5. Contrôles natifs et performances

Sur le poste de test, comparer chaque sortie admise à la source éditable dans Draw.io Desktop de la version verrouillée. Examiner identité technologique, relations, frontières, lisibilité, texte alternatif, ouverture native et droits ; comparer les formats réellement ouverts. Ne pas confondre thème de l'aperçu générique et rendu Desktop (SVG natif forcé clair). Vérifier que les fichiers restent privés et que les sorties ne modifient pas les autres données de l'atelier.

Relever, pour chaque exécution, format, dimensions, octets, temps, limites observées, erreurs et nettoyage. Les nouveaux reçus donnent container_elapsed_ms : temps monotone du processus Podman de rendu, comprenant contrôles RPM et démarrage graphique, hors préparation et nettoyage ; ce n'est pas un benchmark isolé du moteur ni une mesure attestée. Les anciens reçus peuvent être sans durée. Comparer plusieurs répétitions sur le même poste, image et page. Relever la consommation CPU/mémoire sur une session de test autorisée ; aucune extrapolation depuis la CI.

Tester également refus de modification d'empreinte, source différente, accord absent, image inconnue, format interdit, fichier inattendu et recherche sans résultat, sur copies de test distinctes, sans dégrader les ressources de référence. Les tests synthétiques du dépôt restent complémentaires.

## 6. Décider sur preuves

Conserver le plan des 27 couples, les rapports de précontrôle et de cas, les reçus, preuves de droits, constats graphiques et mesures dans un dossier privé hors Git. Pour chaque couple, noter séparément chaque format (NOT_RUN, PASS, FAIL, BLOCKED) et chacun des sept critères D07 ; joindre date, commit, image, identifiant du reçu et preuve. Si les trois formats ou tous les nœuds technologiques ne sont pas couverts, ne pas annoncer une couverture complète. Aucun résultat n'est présumé.

Reporter le bilan dans les cas diagrams, visual, negative et, si pertinent, multiformat-native de la campagne Atlas existante. Ne pas substituer cette annexe aux autres preuves Atlas. La comparaison R14 des documents produits par les agents, les lecteurs volontaires, l'ouverture Office et les intégrations autorisées restent distinctes. La décision humaine finale et les gates C11/C12 sont inchangés.

F02b ajoute deux candidats strictement fixes (Docker empaqueté et palette Kubernetes ING). Les mêmes approbations individuelles, le même export isolé et la même revue D07 s'appliquent. Les champs fixed_adapter_candidates et fixed_adapters_verified distinguent préparation technique et droits ; une source vérifiée ne démontre pas la présence ou le rendu dans le paquet Desktop. Ne pas contourner les refus SVG/PDF, ni considérer les autres entrées comme admissibles.

La mesure F02c du dépôt public drawio-libs est distincte du cache D02a installé et du précontrôle D08. Une correspondance de titre vérifiée ne constitue ni une revue de droits ni un adaptateur ; ne pas copier automatiquement le rapport ou les bibliothèques de CI dans l'index agent.

F02d autorise un candidat PNG complémentaire seulement depuis une petite révision D02a revue, en privé et après accord D04b individuel. Vérifier la lisibilité à taille réelle et la réduction des pixels ; ne pas utiliser une ressource aux droits non résolus. Les SVG et PDF restent soumis aux contrôles D05 existants ; un refus est une limite de réception, pas une raison de les désactiver.
