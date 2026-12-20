# Assemblage de documents professionnels en sections

[← Guide](GUIDE.md) · [Impression](PRINT_DOCUMENTS.md) · [Tests Fedora](QUALIFICATION_FINALE_FEDORA.md)

La commande humaine `clawfedora-doc-bundle` assemble des sections Markdown UTF-8
déjà rédigées et relues en un livrable cohérent. Elle ne demande aucune
permission supplémentaire à OpenClaw, ne lit aucun secret, ne télécharge rien et
ne lance aucun processus externe.

Deux parcours existent :

| Parcours | Pour quoi | Taille | Publication |
|---|---|---|---|
| `--plan` (sectionné, G03-2) | un dossier en chapitres, repris et republié | 16 sections, 192 000 octets | un répertoire d'édition, en une étape |
| `--part` (plat, historique) | un livrable court, inchangé à l'octet près | 16 sections, 60 000 octets | fichiers côte à côte |

Les sources structurées (`--spec`, `--deck`, `--workbook`) gardent la publication
plate et leurs contrats V1/V1.1 : elles ne sont pas sectionnées et ne sont jamais
converties en Markdown.

## Rédiger chapitre par chapitre avec les agents (G03-3)

Pour un projet en mode direct déjà analysé (`ANALYZED`), résoudre les questions
bloquantes puis préparer un plan sur le modèle de
[ce guide en trois chapitres](../tests/fixtures/g03-3/infraops.json).
Le seul champ racine, `document_draft`, contient `document_id`, `title`,
`audience` et une liste ordonnée de 1 à 16 sections. Donner à chacune un
identifiant stable et unique (`id`), un titre (`heading`) et un objectif
(`objective`). Joindre les sources au projet dès sa création. Le plan seul
ne fournit aucune preuve sur le service à décrire.

Depuis le dépôt, remplacer la valeur de `projet` par l’identifiant du projet.
Lire le plan enregistré dans `context/project_plan.json` avant de le valider.

```bash
projet=mon-projet
clawfedora project plan --project-id "$projet" --file tests/fixtures/g03-3/infraops.json
clawfedora project transition --project-id "$projet" --to PLANNED --actor chef-operations --reason "Plan relu"
clawfedora project assign --project-id "$projet"
clawfedora project transition --project-id "$projet" --to ASSIGNED --actor chef-operations --reason "Affectations vérifiées"
clawfedora project run --project-id "$projet" --apply
```

Le moteur affecte une tâche par chapitre à `redacteur-pedagogique`. Chaque
tâche après la première dépend de la précédente. Pour suspendre le travail
à la prochaine frontière de tâche, lancer `clawfedora project pause --project-id "$projet"`
dans un autre terminal avec le même identifiant. Reprendre avec
`clawfedora project resume --project-id "$projet" --apply`.

Le rédacteur fournit une seule source Markdown, directement ou via
`clawfedora_artifact`. Elle commence par `## ` suivi du titre exact et contient
du texte ou un autre bloc de contenu. Les sous-titres commencent à `###`.
La collecte contrôle ces règles avant d’écrire
`deliverables/chapitre-<id>/section.md`. Les 12 000 octets UTF-8 par chapitre
sont un plafond. Le budget du modèle peut imposer un découpage plus fin.
En mode guidé, l’apprenant doit toujours compléter la trame.

La liaison documentaire est déterminée par le plan canonique et l’identifiant de
la tâche approuvée, pas par la seule présence du champ `chapter`. Elle est
vérifiée avant l’inférence, la collecte et toute écriture du livrable : supprimer
ce champ ou modifier l’objectif ne permet pas de contourner les obligations.
Les tâches ordinaires sans chapitre conservent leur parcours existant.

Dès `VALIDATING`, préparer un dossier externe au projet et contrôler l’édition.

```bash
mkdir -p ./livraisons
clawfedora project edition --project-id "$projet" --output-dir ./livraisons
```

Cette commande rend les fichiers en mémoire et affiche les sections, les
empreintes et l’identifiant `edition_id`. Elle n’écrit aucun fichier de livraison.
Relire les sources, contrôler notamment les transitions et les renvois.
Suivre le [parcours de validation du projet](PROJETS_LONGUE_DUREE.md)
avec les deux audits, le paquet et la décision humaine de clôture.
Le paquet conserve les sources. La publication de l’édition exige `COMPLETE`,
des audits et un paquet encore valides, puis une approbation explicite de
l’identifiant contrôlé. Ces contrôles sont répétés après le rendu, avec une
seconde vérification des inventaires `intake` et `sources` : une modification
du statut, des contributions, des entrées, des sources, du plan, des audits ou
du paquet pendant celui-ci refuse la publication sans créer de livraison ni
rapport favorable. Pour le plan d’exemple, exécuter ensuite ces commandes.

```bash
read -r -p "Identifiant de l’édition relue : " edition_id
clawfedora project edition --project-id "$projet" --output-dir ./livraisons --apply --approve "$edition_id"
clawfedora-doc-bundle --verify ./livraisons/guide-infraops --rebuild
```

Le répertoire final doit être absent. Le Markdown accompagne toujours les
exports. Pour omettre le PDF, ajouter `--formats docx,odt` lors des deux appels
à `project edition`. Si l’identifiant change, reprendre la relecture.

## Assurer la continuité éditoriale (G03-4)

Le brief G03-3 accepte facultativement un registre `continuity` à côté de
`document_id`, `title`, `audience` et `sections`. Ce registre contient `facts`
et `terms`. Chaque section peut alors déclarer `depends_on`, `facts` et `terms`.
L’exemple [infraops-continuity.json](../tests/fixtures/g03-3/infraops-continuity.json)
montre un dossier fictif complet ; il remplace seulement le fichier passé à
`clawfedora project plan`, les autres commandes restent identiques. Ne placer
ni secret ni preuve privée dans ces registres : ils sont conservés dans le plan
et transmis à la tâche approuvée, même si le rapport final ne les reproduit pas.
Chaque tâche reçoit les registres globaux, sa propre déclaration et l’ordre des
sections, sans dupliquer les déclarations des autres chapitres dans son prompt.
La fiche `context/tasks/<id>.json` est comparée au plan approuvé avant l’inférence
puis une seconde fois dans le collecteur, même si le champ `chapter` a été retiré ;
son identifiant doit aussi correspondre à la tâche sélectionnée dans l’assignation
approuvée, ce qui refuse la substitution d’une fiche entre deux chapitres. Toute
divergence est refusée sans appel du runner ni modification du livrable précédent.
Le JSON UTF-8 sérialisé d’une tâche R09 est limité à
12 000 octets, caractères non ASCII compris : un dépassement refuse le plan ou la
tâche sans tronquer les déclarations.

Les registres R09 sont limités à 12 clés chacun et 160 caractères par valeur.
Une dépendance éditoriale doit désigner une section précédente, sans doublon.
Par défaut, elle désigne la section précédente et les déclarations de faits
et termes sont vides. Ces dépendances éditoriales ne modifient pas les
dépendances techniques : le worker exécute toujours les chapitres séquentiellement.
Le plan est refusé si une clé est absente du registre, si une valeur diffère
ou si une dépendance est future ou dupliquée. Sans registre `continuity`, ces
champs supplémentaires sont refusés et les anciens briefs restent inchangés.

La collecte revérifie les déclarations avant toute écriture. À l’assemblage,
le rapport `continuity` compare chaque source aux empreintes SHA-256 des reçus
`self-history` du worker, puis indique `HASH_MATCHED` pour chaque chapitre relu.
Une source modifiée depuis sa collecte est refusée. Le rapport ne reproduit pas
les valeurs des registres.

Son champ `assessment` reste `DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT` et
`manual_review` vaut `REQUIRED` : les déclarations ne prouvent ni l’exactitude
des faits, ni la qualité des transitions, ni la cohérence sémantique du dossier.
La relecture des sources et du document assemblé reste obligatoire. Aucun texte
n’est corrigé automatiquement et aucun rôle ou droit de publication n’est ajouté.

## Parcours sectionné : démarrage rapide

Un dossier fictif complet est fourni dans `tests/fixtures/g03-2-infraops/`. Copier
ce dossier dans un répertoire de travail, créer un répertoire de livraison, puis :

```bash
clawfedora-doc-bundle --plan dossier/plan.json --output-dir livraisons --name dossier-infraops
```

Cette **prévisualisation** n'écrit rien dans `livraisons`. Elle valide chaque
section, rend l'édition complète dans l'état privé et affiche :

- l'identifiant de l'édition (`edition_id`, 16 caractères hexadécimaux) ;
- pour chaque section : `validée`, `réutilisée`, `recalculée`, `refusée` ou
  `retirée du plan` ;
- pour chaque format : `rendu` ou `réutilisé` ;
- `preview_dir`, le répertoire privé où relire les fichiers produits ;
- la commande suivante.

Après relecture des fichiers de `preview_dir`, publier **cette** édition :

```bash
clawfedora-doc-bundle --plan dossier/plan.json --output-dir livraisons --name dossier-infraops --apply --approve 4e94c4dca0298777
```

Puis vérifier la livraison, hors ligne :

```bash
clawfedora-doc-bundle --verify livraisons/dossier-infraops --rebuild
```

Le déroulé complet (interruption, reprise, modification ciblée, validation
périmée, publication, vérification) est reproductible :

```bash
python3 scripts/validation/demo_assembly.py /tmp/demo-assemblage
```

Sortie observée dans le conteneur de développement (`[mesure]`, pas une
qualification Fedora 45) :

```text
1. Ctrl-C après la 3e section : livraisons []
2. reprise (prévisualisation) édition 16324f0f528d02f2 | contexte=réutilisée, reseau=réutilisée, stockage=réutilisée, exploitation=validée | md=rendu, pdf=rendu, docx=rendu, odt=rendu
3. relance sans changement   édition 16324f0f528d02f2 | contexte=réutilisée, reseau=réutilisée, stockage=réutilisée, exploitation=réutilisée | md=réutilisé, pdf=réutilisé, docx=réutilisé, odt=réutilisé
4. section 2 modifiée        édition 4e94c4dca0298777 | contexte=réutilisée, reseau=recalculée, stockage=réutilisée, exploitation=réutilisée | md=rendu, pdf=rendu, docx=rendu, odt=rendu
5. ancienne validation : validation humaine liée à l'édition : l'édition a changé depuis la prévisualisation (16324f0f528d02f2 → 4e94c4 …
6. publication validée       édition 4e94c4dca0298777 | … | md=réutilisé, pdf=réutilisé, docx=réutilisé, odt=réutilisé
7. vérification hors ligne : {"ok": true, "problems": [], "notes": ["reconstruction en mémoire depuis les sources jointes : comparée"]}
```

Fichiers produits : `dossier-infraops/` contient `dossier-infraops.md`, `.pdf`,
`.docx`, `.odt`, `.manifest.json` et `sources/<id>.md` (les sources telles que lues).

## Le plan

```json
{
  "schema_version": "1.0.0",
  "document_id": "dossier-infraops",
  "title": "Dossier InfraOps — plateforme Atlas",
  "language": "fr",
  "toc": "always",
  "sections": [
    {"id": "contexte", "path": "01-contexte/notes.md"},
    {"id": "reseau", "path": "02-reseau/notes.md"}
  ]
}
```

- L'**ordre** des sections est celui de la liste. L'**identifiant** (`id` :
  minuscules, chiffres, tirets, 48 caractères au plus) est stable et distinct du
  nom de fichier : deux `notes.md` dans des dossiers différents sont deux sections.
- `path` est relatif au plan, sans `..`, sans lien symbolique, terminé par `.md`.
- `title` (facultatif) devient le titre du document et son premier signet ;
  `language` vaut `fr` ou `en` ; `toc` vaut `auto`, `always` ou `never` (règle
  G03-1b : `auto` ajoute le sommaire à partir de 8 titres et 1 500 caractères).
- Refusés : clé JSON en double, champ inconnu, identifiant ou fichier répété,
  plus de 16 sections.

## Ce que l'assemblage garantit

**Provenance.** Chaque section est lue **une seule fois**, par un descripteur
ouvert sans suivre de lien et borné à 12 000 octets. L'empreinte, le décodage et
l'assemblage viennent de ces mêmes octets. Le manifeste distingue :

- l'original (`raw_sha256`, `raw_bytes`, copie dans `sources/<id>.md`) ;
- la source normalisée (`normalized_sha256`) : fins de ligne CRLF ou CR converties
  en LF (`line_endings` le note), BOM retiré (`byte_order_mark`), lignes vides
  finales retirées ; les espaces de fin de ligne sont conservées ;
- l'emplacement dans la source assemblée (`assembled_lines`).

Une section vide, non UTF-8, contenant NUL, non régulière (FIFO, répertoire) ou
liée symboliquement est refusée avec son identifiant.

**Une seule édition.** Les sections sont assemblées en une source, puis rendues
une fois par format. Aucun PDF n'est concaténé et aucun fichier bureautique n'est
construit chapitre par chapitre. Le titre, le sommaire, la pagination continue
et les signets hiérarchiques portent sur tout le dossier.

**Frontières.** Une section doit finir où elle finit. Un bloc de code ou HTML
resté ouvert, ou une suite indentée qui prolongerait la liste de la section
précédente, est refusé. Le message nomme la section et donne la correction, par
exemple : « section « un » (un.md) : bloc de code non fermé jusqu'à la section
suivante ; ajouter la clôture ``` à la fin de la section ».

**Liens entre chapitres.** Les identifiants de titres suivent G03-1b dans chaque
section. Un identifiant présent dans une seule section reste simple (`#stockage`).
Présent dans plusieurs, il est qualifié par la section dans toutes
(`#reseau.vérification`, `#stockage.vérification` ; la forme sans accent
`#reseau.verification` est acceptée). Le titre du plan garde le sien
(`#dossier-infraops--plateforme-atlas`). Un lien vers un titre présent dans deux
sections est **refusé** avec les choix qualifiés ; il n'est jamais redirigé vers
le premier venu. Réordonner les sections ne change donc aucun identifiant ni
aucune cible. Chaque lien est vérifié dans le fichier produit (destination
nommée PDF, signet DOCX et ODT).

## Reprise et état privé

L'état est rangé dans `<dossier du plan>/.clawfedora-state/<document_id>/`
(répertoires 0700, fichiers 0600), ou dans `--state-dir`. Il est distinct des
livraisons et n'est jamais publié. Il contient :

- `state.json`, réécrit atomiquement **après chaque section** : une interruption
  garde le travail fait ;
- `render-<edition_id>/edition.<format>`, le cache de rendu de la seule édition
  courante, avec l'empreinte de chaque fichier. Un cache altéré est rendu à nouveau.

| Situation | Effet |
|---|---|
| section inchangée (mêmes octets) | `réutilisée` |
| section modifiée | `recalculée` ; l'édition change, tous les formats sont rendus à nouveau (liens, sommaire, pagination dépendent du tout) |
| section déplacée dans un autre fichier | `réutilisée`, avec `moved_from` |
| ordre changé, section ajoutée ou retirée | nouvelle édition ; `retirée du plan` est affiché |
| `state.json` tronqué, d'une autre version ou d'un autre document | ignoré et signalé dans `state_notes`, recalcul complet |
| moteur ou paramètres de rendu modifiés (versions, polices, profil) | validations recalculées |

Choisir un dossier privé vide pour la première utilisation de `--state-dir`.
Il ne doit contenir ni le plan ni ses sources et doit rester séparé de la
destination. La prévisualisation écrit dans cet espace de travail. Un verrou
de répertoire sérialise les utilisations concurrentes du même état.

Le marqueur `.clawfedora-owner` identifie le document ou le rendu. Un dossier
déjà rempli sans ce marqueur, y compris un ancien cache de développement,
est refusé. Dans ce cas, choisir un nouveau dossier vide. Seul le cache
précédemment enregistré est retiré, après contrôle du marqueur, des noms et
des empreintes. En cas de doute, les fichiers restent sur place.

**Validation humaine liée à l'édition.** `--apply` exige
`--approve <edition_id>`. L'identifiant résume le moteur, le document, le titre,
la langue, le sommaire, les formats et chaque section (identifiant, empreintes
brute et normalisée). Si une source change entre la prévisualisation et la
publication, la publication est refusée : il faut relire la nouvelle édition.

## Publication et interruptions

L'édition est préparée en entier dans un répertoire privé
`.clawfedora-edition-<nom>-<pid>-<aléa>` du répertoire de livraison (même système
de fichiers). Chaque fichier y est écrit en création exclusive, synchronisé puis
relu et comparé au manifeste. Cette comparaison intégrale est répétée après le
dernier point d’interruption et immédiatement avant le renommage : toute modification
du staging après construction du manifeste refuse la publication. Un seul renommage
sans écrasement (`renameat2(RENAME_NOREPLACE)`) publie ensuite l’édition sous
`<livraison>/<nom>/`. Les fichiers voisins, y compris d'anciens livrables plats de
même nom, ne sont jamais touchés.

| Événement | Résultat |
|---|---|
| refus de rendu (taille, glyphe, lien) | rien n'est publié ; les formats déjà rendus restent en cache |
| `<nom>` existe ou apparaît pendant la préparation | refus, rien n'est remplacé (code 2) |
| écriture ou synchronisation impossible | refus ; préparation retirée |
| fichier stagé modifié après construction du manifeste | second contrôle en échec, rien publié ; préparation altérée conservée pour examen |
| Ctrl-C | code 130, préparation retirée, rien publié |
| SIGTERM | code 143, préparation retirée, rien publié |
| arrêt brutal (SIGKILL, coupure) | une préparation privée peut rester ; elle n'est jamais présentée comme livrée |
| deux publications simultanées du même nom | une seule réussit, l'autre est refusée |
| système de fichiers sans renommage sans écrasement | refus explicite ; choisir une destination locale (ext4, xfs, btrfs, tmpfs) |

Une préparation laissée par un processus terminé est signalée dans
`stale_preparations` et se retire avec :

```bash
clawfedora-doc-bundle --clean --output-dir livraisons --name dossier-infraops
```

`--clean` ne retire que les répertoires de préparation de l'utilisateur dont le
processus n'existe plus et dont le manifeste 2.0.0 et le contenu complet
ont pu être vérifiés. Une préparation incomplète doit être examinée à la main.
Sinon ils sont listés dans `kept_foreign_content` et conservés. On peut aussi
vérifier une préparation avec `--verify` avant de la supprimer.

**Formats.** Une livraison groupée échoue entièrement si un format demandé
échoue. `--formats docx,odt` produit une édition sans PDF (le Markdown est
toujours joint), par exemple quand seul le PDF dépasse 200 pages ou qu'un
caractère manque à la police PDF embarquée.

## Vérifier une livraison

`--verify <répertoire d'édition>` (manifeste 2.0.0) ou
`--verify <nom>.manifest.json` (manifeste plat 1.0.0) relit les fichiers, sans
rien écrire ni régénérer. Il signale chaque fichier manquant, non régulier,
modifié ou inattendu, ainsi qu'une version de manifeste incompatible. Avec
`--rebuild`, l'édition est reconstruite **en mémoire** à partir de
`sources/` puis comparée octet par octet (« export non reproductible : … »). Si
le moteur diffère de celui de l'édition, la reconstruction n'est pas tentée et
c'est indiqué ; l'ancien livrable n'est jamais remplacé.

Dès la vérification simple, les formats et les sections déterminent les
fichiers exigés. Les sources jointes servent à recalculer la provenance,
les plages de lignes, le Markdown et l'identité de l'édition. Les chemins
d'origine restent déclaratifs. Ce contrôle de cohérence ne prouve pas
l'authenticité d'une livraison dont le manifeste aurait été remplacé avec
les fichiers. Les manifestes plats ne permettent pas cette reconstruction.

Le manifeste 2.0.0 (`kind` : `sectioned-markdown-edition`) contient :

- l'ordre, les identifiants et les empreintes des sections ;
- les titres de l'édition et l'empreinte de chaque fichier ;
- les paramètres, les limites et la version du moteur ;
- `human_approval.edition_id`.

Il ne contient ni chemin absolu, ni nom d'utilisateur, ni secret. Une empreinte
prouve l'identité des octets, **pas** la qualité éditoriale ni la justesse
technique (`scope` : `not-proof-of-technical-correctness`,
`visual_qualification` : `false`).

## Limites, mesures et dossiers plus longs

Les limites par couche sont déclarées une seule fois dans
`src/clawfedora/document_limits.py` :

| Couche | Limite | Inchangée par G03-2 |
|---|---|---|
| appel d'un agent, révision, ingestion | 12 000 octets par production | oui |
| section | 12 000 octets ; 16 sections | oui |
| document Markdown seul, `--part` | 60 000 octets, 500 blocs, 80 pages PDF | oui |
| édition sectionnée `--plan` (nouveau, `ASSEMBLY_*`) | 192 000 octets, 2 400 blocs, 200 pages PDF | — |

Mesures `[mesure]` du conteneur de développement : un processus par cas, limites
levées, mélange de prose française, de code et de tableaux.

| Sections | Octets | Blocs | Pages PDF | PDF | DOCX | ODT | Mémoire max |
|---|---|---|---|---|---|---|---|
| 1 | 10 605 | 121 | 8 | 0,51 s | 0,22 s | 0,02 s | 70 Mio |
| 5 | 53 029 | 605 | 40 | 1,72 s | 0,83 s | 0,11 s | 80 Mio |
| 6 | 63 635 | 726 | 48 | 2,07 s | 1,02 s | 0,11 s | 81 Mio |
| 16 | 169 835 | 1 936 | 126 | 5,2 s | 2,76 s | 0,33 s | 106 Mio |

Le parcours plat refuse déjà 5 sections mélangées (605 blocs > 500) et 6 sections
(> 60 000 octets). Les nouveaux plafonds couvrent 16 sections pleines avec une
marge mesurée. Les cas pathologiques sont refusés vite :

- code, 189 125 octets : PDF refusé à 200 pages en 0,5 s ;
- tableaux de 96 × 100 lignes : PDF refusé en 2,6 s, 145 Mio au plus ;
- 46 400 éléments de liste ou des milliers de titres : refusés à 2 400 blocs en
  moins de 1,5 s.

**Au-delà de 192 000 octets ou de 200 pages**, publier le dossier en plusieurs
éditions (par exemple « volume 1 » et « volume 2 », chacune avec son plan). C'est
une solution bornée : chaque volume reste vérifiable et reproductible. En
contrepartie, les liens entre volumes ne sont pas actifs et chaque volume a son
propre sommaire et sa propre pagination.

## Parcours plat `--part` : limites et migration

```bash
clawfedora-doc-bundle --part intro.md --part architecture.md --part runbook.md --output-dir ./livrables --name guide-devops
```

La prévisualisation n'écrit rien ; `--apply` produit `guide-devops.md`, `.pdf`,
`.docx`, `.odt` et `.manifest.json` (1.0.0) côte à côte. Les sections sont
jointes par une règle horizontale, à 60 000 octets au plus. Les fichiers produits
sont identiques à l'octet à ceux d'avant G03-2 (comparés sur des sections CRLF,
avec espaces de fin, tableaux et le guide de démonstration G03-1b).

G03-2 y corrige deux défauts :

- chaque section est lue une seule fois, et l'empreinte du manifeste est celle
  des octets assemblés ;
- une erreur, un Ctrl-C ou un SIGTERM retire les fichiers déjà publiés par cette
  commande, et seulement eux (même inode que la copie privée).

Limites qui restent propres au mode plat :

- les fichiers apparaissent un par un : un lecteur concurrent peut voir un jeu
  partiel pendant la publication ;
- un arrêt brutal peut laisser des fichiers publiés, à contrôler avec
  `--verify <nom>.manifest.json` ;
- pas de reprise, pas de liens qualifiés entre sections, pas de sources jointes.

Migration : écrire un `plan.json` qui liste les mêmes fichiers dans le même ordre,
puis utiliser `--plan`. La règle horizontale entre sections disparaît ; ajouter
`---` en fin de section si on la souhaite. Les anciens livrables plats restent
vérifiables avec `--verify`.

## Ce qui est contrôlé, et ce qui ne l'est pas

- **Contrôles automatiques** (tests `tests/test_g03_2_assembly.py`) : les liens
  et signets sont lus dans les octets PDF, DOCX et ODT. Ils contrôlent aussi les
  numéros de page continus du PDF, l'ordre des chapitres dans les signets et le
  dernier marqueur de chaque chapitre dans les trois formats.
- **Conversion LibreOffice** du DOCX et de l'ODT de la démonstration, dans le
  conteneur de développement : les quatre marqueurs de fin et les 14 liens sont
  présents, et les signets sont hiérarchiques. Le sommaire DOCX/ODT est un index
  natif sans numéros, à mettre à jour dans le traitement de texte (G03-1b).
- **Non fait** : inspection visuelle humaine, essai sur Fedora 45 et la B580. Les
  liens `#section.titre` du livrable `.md` fonctionnent dans les exports, mais
  pas forcément dans l'aperçu Markdown de GitHub.

Cette fonction assemble des **sources relues** ; elle ne démontre ni la justesse
des schémas ni la qualité pédagogique. Vérifier visuellement tableaux, retours à
la ligne, blocs de code et pagination sur les véritables livrables avant
soutenance ou livraison.
