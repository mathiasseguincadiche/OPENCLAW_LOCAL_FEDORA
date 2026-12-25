# G05-T5c — Compaction des conversations natives

Lot T5c de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md) (U04, U12). Compacter, c'est remplacer le début d'une longue conversation par un résumé pour qu'elle tienne dans le contexte du modèle. Jusqu'ici, `/compact` était refusé par la porte d'inférence.

**Cette PR active `/compact`.** La fusionner vaut décision d'activation (Mathias), qui met fin au refus conservé de D-G05-T3-03.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | Admission `compact` dans `native_admission.py`, règle sans outil dans `inference_gate.py`, deux hooks dans le toolkit 0.12.0 |
| Testé automatiquement (CI) | `tests/test_native_admission.py`, `tests/test_native_admission_hook.py`, `tests/test_inference_gate.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (`deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 28 verdicts en quatre parties, [rapports](evidence-g05-t5c/) |
| Qualité et durée d'un vrai résumé sur l'Arc B580 | `NOT_RUN`. Les résumés du contrôle sont écrits d'avance |
| Poste physique | `NOT_RUN`. Verdict inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Constat de départ (mesuré)

| Compaction | Avant ce lot |
| --- | --- |
| Automatique, pendant une réponse | Fonctionnait déjà, sous l'admission de cette réponse |
| `/compact` | Refusée par la porte, historique intact |

## 3. Fonctionnement

OpenClaw garde son propre résumeur et son contrôle de qualité. Le toolkit demande seulement une admission quand OpenClaw annonce une compaction hors réponse.

- **Mêmes conditions qu'une réponse** : même verrou, mêmes contrôles du runtime, modèle épinglé du rôle, connexion du Gateway seulement. Refusée en mode jeux, pendant une maintenance, un traitement de l'Atelier ou après une fin incertaine.
- **Aucun outil** : la porte refuse toute génération de compaction qui en propose.
- **Bornée** : elle se ferme à la fin de la compaction, au message suivant de la conversation, à l'arrêt du Gateway, ou après 10 secondes sans génération. Plafond : 30 minutes, celui d'OpenClaw.
- **Échec sans perte** : OpenClaw n'annonce pas l'échec d'une compaction, d'où la fermeture automatique. Fermer trop tôt est sans danger : la porte refuse la suite, OpenClaw abandonne le résumé et garde l'historique.
- **Atelier occupé** : le toolkit réessaie pendant 15 secondes, puis la compaction échoue avec l'explication.

Sept agents, trois modèles, permissions des outils, dépendances, versions, réglages de contexte et workflows inchangés. `sessions.compact`, l'appel direct, reste réservé à l'administrateur.

## 4. Résultats sur le candidat

| Sujet | Mesuré |
| --- | --- |
| `/compact` et `/compact <consigne>` | Résumé fait, consigne transmise, aucun outil offert, verrou rendu aussitôt |
| Message suivant | Reçoit le résumé à la place des anciens messages ; les messages d'origine restent lisibles dans la conversation |
| Projet | La conversation garde son projet, son outil de lecture et `/garder`. Un autre projet reste refusé |
| Isolation | Le résumé ne contient rien d'une autre conversation. Une conversation compactée sans projet, ou sa copie, ne peut pas en prendre un |
| Compaction automatique | Pendant une réponse, et au message suivant quand la réponse a rempli le contexte |
| Résumé vide | Échec annoncé, historique intact, message suivant immédiat |
| Bouton Stop | Compaction abandonnée, historique intact, message suivant normal |
| Autre conversation active | `/compact` attend sa fin ; jamais deux générations à la fois |
| Pendant une compaction | Une question d'une autre conversation est refusée avec explication ; une connexion étrangère au Gateway aussi |
| Atelier occupé | Compaction refusée, aucune génération, historique intact |
| Client en lecture seule | Refusé |
| Témoin sans le hook | `/compact` refusé par la porte |

## 5. Limites

1. Un résumé perd des détails et un modèle peut se tromper. Pour ce qui compte, `/garder` et les fichiers du projet font foi, pas le résumé.
2. Le message d'échec est celui d'OpenClaw, en anglais (« Compaction failed »), suivi de la raison en français quand la porte refuse.
3. Après un échec, les **autres** conversations peuvent attendre jusqu'à 10 secondes.
4. La porte reconnaît le Gateway et le modèle, pas la conversation : OpenClaw ne la transmet pas à Ollama. Une génération annexe du Gateway, avec le même modèle et sans outil, pourrait donc passer pendant l'admission d'une compaction. Elle reste locale et seule à la fois. Même résidu qu'en [T2b](G05_T2B_NATIVE_SURFACES.md), non observé.
5. OpenClaw peut aussi compacter juste avant ou après une réponse. Ces cas passent par le même hook d'après son code, mais n'ont pas été observés pendant les essais.
6. Si le programme d'admission est tué de force pendant une compaction, son registre reste et bloque l'atelier jusqu'à `./menu.sh --action uncertain-recover`, comme pour une réponse.

## 6. Mutations et non-régression

Vingt-quatre protections retirées une à une : 20 détectées du premier coup, deux après ajout ou resserrement d'un test. Une autre était inutile et a été supprimée. La dernière est sans effet observable (oubli d'une entrée déjà fermée).

Rejeu des contrôles candidats des lots précédents : en cours, résultats ajoutés avant la revue.

## 7. Rejouer

```bash
python scripts/validation/check_native_compaction.py --output /tmp/compaction-report.json
```

`--steps` lance une partie seule (`manual`, `automatic`, `failures`, `witness`), environ une minute chacune. À lancer avec un compte non root, dans un espace réseau limité à la boucle locale, avec le candidat dans le `PATH`.
