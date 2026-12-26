# G05 — Confort et accessibilité de l'interface OpenClaw

Demandé par Mathias le 26 décembre 2026, pour préparer l'usage réel avant d'installer Fedora. L'interface d'OpenClaw n'avait jamais été mesurée sous cet angle.

**Résultat : utilisable au clavier, en français, en clair comme en sombre, du petit écran au grand. Aucun défaut bloquant trouvé.** Mesuré sur le candidat OpenClaw 2026.12.7 avec Chromium, l'identité `quotidien` et des réponses simulées. Firefox, le lecteur d'écran Orca et le poste : `NOT_RUN`.

## 1. Ce qui est mesuré

`scripts/validation/check_native_comfort.py` ouvre l'interface par le vrai relais, dans un vrai navigateur. 17 verdicts, tous `PASS` ([rapport](evidence-g05-confort/comfort-report.json)).

| Question | Résultat |
| --- | --- |
| Langue | En français quand le navigateur est en français |
| Thèmes | Clair et sombre suivent le bureau. Contrastes du texte : aucun défaut relevé |
| Règles automatiques (axe-core, WCAG 2.2 A et AA) | 5 pages, 2 thèmes : trois types de défauts, tous venus d'OpenClaw (§2) |
| Fenêtres de 320, 390 et 1920 pixels, zoom 200 % | Réponse avec liste, tableau et code affichée : rien n'est coupé à droite, pas de défilement sur le côté ; le champ de message reste utilisable |
| Clavier seul | Nouvelle conversation, question, commande `/etat`, arrêt d'une réponse par `Échap` |
| Touche `Tab` | Toute la page de discussion est parcourue : 53 éléments, chacun a un nom et un repère visible |
| Lecteur d'écran | La fin d'une réponse est annoncée dans la page. Jamais écouté avec un vrai lecteur |
| Nom des conversations | La première question. Notre protection refuse que le modèle invente un titre, et OpenClaw se rabat sur la question |
| Panne du Gateway | « Reconnexion en cours » s'affiche ; la conversation reste lisible |

## 2. Défauts trouvés

Tous viennent d'OpenClaw. ClawFedora ne modifie pas son interface : ils sont notés, pas corrigés. Le contrôle échoue si un autre type de défaut apparaît.

| Défaut | Gêne | Que faire |
| --- | --- | --- |
| Lien « En savoir plus » distingué du texte par la couleur seule | Faible | Rien |
| Trois éléments dont le nom lu diffère du texte affiché (autorisations, modèle, version) | Faible, pour la commande vocale | Rien |
| Long bloc de code signalé comme non atteignable au clavier | Faible : dans Chromium, `Tab` l'atteint | Bouton « Activer le retour automatique » au-dessus du code |
| À 320 pixels, l'onglet « Arbres de travail » est caché par le choix du rôle | Faible | Élargir la fenêtre |

## 3. À savoir

Dans le navigateur, une commande tapée seule (`/etat`) demande **deux fois Entrée** : la première la choisit dans le menu, la seconde l'envoie. Suivie d'un mot (`/projet alpha`), elle part à la première. Le [guide](../fiches/03-discuter.md) le dit.

## 4. Audit du lot

Mathias a demandé un contre-audit à Claude, l'auteur du lot : il n'est donc pas indépendant. Il a trouvé et corrigé cinq points.

| Gravité | Constat | Correction |
| --- | --- | --- |
| Moyenne | À 320 pixels, la conversation était mesurée pendant son chargement, donc sans vraie réponse | Le contrôle attend la réponse et le vérifie. Mesure refaite : rien ne change |
| Moyenne | Le repère de focus était comparé après un défilement : tout élément déplacé comptait comme « visible » | Même position de défilement, et image stable exigée. Tous les repères restent visibles |
| Moyenne | Le guide disait « deux fois Entrée » pour toutes les commandes. C'est faux pour celles suivies d'un mot | Guide corrigé, les deux cas mesurés |
| Faible | Un texte coupé à droite sans barre de défilement serait passé inaperçu | Nouveau verdict |
| Faible | « Terminé » pouvait être présent avant la réponse | Absence vérifiée avant la question |

## 5. Limites

- Une longue conversation n'affiche que ses derniers messages. Les plus anciens n'ont pas été parcourus au clavier.
- Des règles automatiques ne trouvent qu'une partie des défauts. Un avis humain reste nécessaire.
- Le zoom est simulé par une page deux fois plus petite, dessinée deux fois plus grande. C'est l'effet du zoom à 200 %, pas le geste.
- Seuls le thème par défaut et la page de discussion au clavier ont été mesurés ; les autres pages n'ont pas été parcourues au clavier.
- axe-core 4.14.1 est un outil du contrôle, donné par son chemin. Ce n'est pas une dépendance de ClawFedora, et la CI ne lance pas ce contrôle.
- Restent pour l'essai N12 du [carnet](EXCELLENCE_E00_CARNET.md) : Firefox, Orca, et ton confort réel devant l'écran.

## 6. Rejouer

Dans le bac à sable de [T6a](G05_T6A_RELAIS.md), avec `axe.min.js` téléchargé hors du dépôt :

```bash
python scripts/validation/check_native_comfort.py --output rapport.json --playwright CHEMIN/playwright --axe CHEMIN/axe.min.js
```
