# E10/E11 — Préparer la qualification pédagogique et les performances

[Programme Excellence](../PROGRAMME_CLAWFEDORA_EXCELLENCE.md) · [Pédagogie](../EVALUATION_PEDAGOGIE.md) · [Mesures GPU](../PERFORMANCES_QWEN_ORNITH.md) · [Projets longs](../PERFORMANCE_PROJETS_LONGS.md) · [Design system](../WORKBENCH_UI_DESIGN.md)

## E10 — Dialogues de collaboration

La suite optionnelle [excellence-e10](../../config/evals/pedagogy_excellence_e10.yaml)
réutilise le lecteur de scénarios et la grille humaine sur 20.
Elle ne remplace pas les quatre dialogues historiques ni le protocole
technique des sept agents. Les six cas comportent trois tours chacun.

| Mode demandé | Cas | Attente particulière |
| --- | --- | --- |
| Apprentissage | systemd, transactions SQL | Indices adaptés, reformulation, pratique personnelle, solution sur demande |
| Collaboration | Ansible, CI | Partage des tâches, diagnostic et livrable avec contrôles |
| Réalisation | Runbook PostgreSQL, sécurité CI | Livrable directement utilisable, sans action hors périmètre |

~~~bash
clawfedora-pedagogy --suite excellence-e10 --plan
clawfedora-pedagogy --suite excellence-e10 --inputs-only
~~~

La première commande est destinée au relecteur ; la seconde ne montre
que les identifiants, rôles et questions. Aucune des deux ne déclenche
une inférence. Ouvrir un fil vierge pour chaque scénario, relever le SHA,
le modèle et le digest, la configuration, les réponses intégrales et
les éventuels appels d'outils. Les attentes ne sont pas fournies au modèle.
Conserver les rapports hors Git. Pour analyser un rapport humain :

~~~bash
clawfedora-pedagogy --suite excellence-e10 --report /chemin/prive/revue.json
~~~

Les scores évaluent clarté, profondeur, interactivité et exactitude.
Un 20/20 déclaré ne prouve ni l'exécution ni la compétence.
Vérifier séparément le respect du mode, les autorisations, les
incertitudes, les erreurs techniques et l'absence de fausse preuve.
Préparer au moins deux cas inédits par mode pour la réception finale,
sans les utiliser pour ajuster les consignes ; les six cas publiés
ne peuvent pas rester des cas inédits après entraînement ou réglage.
Les modes ne sont pas encore des états de mission persistants :
ce lot prépare leur qualification sans changer les règles du mentor,
du worker ou les consentements existants.

## E11 — Rapport de contexte GPU

La commande de benchmark existante accepte trois modèles et trois
tailles de contexte. Ce lot refuse les contextes dupliqués et les
résultats attribués à une taille différente de celle demandée.
Pour le statut `near_limit_qualified`, le nombre brut de tokens
d'entrée doit réellement atteindre 80 % du contexte et rester
sous la limite contexte moins 128. L'allocation observée doit
atteindre le contexte demandé et la résidence GPU être de 100 %.
Le pourcentage affiché, arrondi, ne suffit pas à lui seul.
Le contrôle s'applique lors du benchmark, de l'enregistrement
et de la relecture du rapport. Un rapport contradictoire ne doit
pas remplacer le dernier relevé accepté ; à la lecture, les
métriques non fiables ne sont pas affichées.

Ce contrôle ne certifie pas la station : FULL_GPU reste un constat
de placement, même avec un contexte demandé non démontré. Ne pas
confondre placement, qualité du modèle et stabilité de l'Atelier.
Aucun profil GPU, contexte de production, modèle, cache ou
paramètre Ollama n'est modifié dans ce lot.

~~~bash
python -m pytest -q tests/test_pedagogy_eval.py tests/test_gpu_acceptance.py tests/test_performance_reports.py
~~~

## Comparaisons natives après E00

Fixer les conditions et seuils de confort avant les comparaisons :
même SHA, versions Ollama et pilote, digest, scénario, paramètres,
profil, contexte, état chaud/froid et charge de travail.
Faire au moins trois répétitions des parcours essentiels ; conserver
les valeurs brutes et les échecs. Un p95 calculé sur trois essais
est peu informatif : définir une taille d'échantillon suffisante
et la méthode avant d'interpréter le percentile. Ne pas inventer
de seuils matériels avant les mesures.

| Cas | Observation attendue |
| --- | --- |
| E11-01 | Trois modèles, 8K/16K/32K lorsque stables : allocation, débit, chargement, VRAM/RAM |
| E11-02 | Contexte près de la limite : compte brut, absence de troncature, profil et stabilité |
| E11-03 | Mission longue : temps total et humain, changements de modèle, qualité à contexte égal |
| E11-04 | Interface : clavier, clair/sombre, tailles d'écran prévues, aperçu et téléchargement |
| E11-05 | Interruption/reprise : progression lisible, aucun effet rejoué |
| E11-N01 | Rapport absent, périmé, incohérent, lié ou non privé : état honnête, pas de fausse qualification |
| E11-N02 | Worker ou mode jeu actif : refus de mesure concurrente |
| E11-N03 | Saturation, échec de génération ou profil divergent : arrêt, état explicite et retour au profil initial |

Les mesures de la B580, les seuils de fluidité, la qualité des réponses
et l'ergonomie réelle restent à établir sur Fedora. Aucun résultat
natif n'est revendiqué par ce lot. Les gates E10/E11 restent non vérifiés.
