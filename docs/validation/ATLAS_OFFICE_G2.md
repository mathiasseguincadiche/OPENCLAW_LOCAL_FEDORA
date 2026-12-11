# Atlas G2 : Writer, Impress et Calc hors runtime

Ce contrôle ouvre les documents **synthétiques générés par ClawFedora**
avec LibreOffice, dans un répertoire temporaire privé et un profil neuf.
Il ne s'applique pas à des documents externes. Il ne modifie aucun fichier
utilisateur et ne lance ni OpenClaw, ni Ollama.

## Exécuter

Depuis un environnement Python de ClawFedora déjà installé avec ses
dépendances verrouillées, et avec `libreoffice` ou `soffice` dans le PATH :

~~~bash
python -m clawfedora.atlas_office_reception --require-office
~~~

Sans LibreOffice, le rapport indique `UNAVAILABLE` ; l'option
`--require-office` en fait un échec. Aucun téléchargement automatique.

- Writer exporte le DOCX et l'ODT ; le rapport vérifie la présence des titres
  et relève la pagination et l'empreinte de chaque PDF.
- Impress exporte le PPTX ; le rapport vérifie trois diapositives, leur
  titre, leur ordre et le rapport 16:9.
- Calc rouvre une **copie jetable** du XLSX, dont on a mis les deux valeurs
  en cache à zéro sans modifier les formules ni les données. Le profil de
  test force le recalcul OOXML au chargement ; après sauvegarde les deux
  formules et leurs valeurs (36,75 et 12,25) doivent être restaurées.
  L'original généré est inchangé.

Le [mode de recalcul OOXML](https://help.libreoffice.org/latest/en-US/text/shared/optionen/01060900.html)
s'applique uniquement au profil temporaire. Pas d'extension ni de service UNO.
Les PDF et le tableur de contrôle sont temporaires ; conserver un éventuel
rapport hors Git. Les empreintes identifient les fichiers de cette exécution,
pas un résultat binaire reproductible entre versions de LibreOffice.

## Signaux visuels optionnels

Ajouter `--render-pdf` pour appliquer aux PDF Writer et Impress les mêmes
mesures de pixels que dans [G1 et E05](EXCELLENCE_E05_VISUAL.md).
Poppler reste facultatif ; son absence donne UNAVAILABLE pour le rendu,
indépendamment du contrôle Office structurel. Les PNG restent temporaires.
Aucun score éditorial ni contrôle humain n'est déduit des signaux.

## Limites

Ce passage contrôle des exemples ciblés en mode non interactif. Il ne
valide pas Microsoft Office, les polices et le rendu sur le PC Fedora
cible, les débordements sur des documents plus denses ni la revue humaine.
Pour relancer le test natif en plus des tests Python :

~~~bash
CLAWFEDORA_RUN_ATLAS_OFFICE=1 python -m pytest -q tests/test_atlas_office_reception.py
~~~
