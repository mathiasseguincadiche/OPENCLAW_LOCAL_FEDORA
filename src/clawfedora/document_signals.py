"""Text signals for the impact engine: what a change removed, and where documents still say it.

Every rule is general and deterministic. No model, no network, no project-specific name.
"""
from __future__ import annotations

import ast
import functools
import io
import ipaddress
import json
import posixpath
import re
import tokenize
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

import yaml
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from clawfedora.drawio import normalize_diagram

TEXT_DOCS = {".md", ".markdown", ".mdown", ".mkd", ".rst", ".adoc", ".mmd"}
GRAPHIC_DOCS = {".svg", ".drawio"}
BINARY_DOCS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".docx", ".xlsx", ".pptx",
               ".odt", ".ods", ".odp"}
MARKDOWN = {".md", ".markdown", ".mdown", ".mkd"}
OLD_FOLDERS = re.compile(r"(?:archives?|legacy|evidence|audits?|old|obsol[eè]tes?)", re.I)
OLD_NAMES = re.compile(r"(?:changelog|history|releases|news)\.\w+", re.I)
LOCKS = re.compile(r"(?:package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|go\.sum|.*\.lock)",
                   re.I)
TESTS = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/|(?:^|/)test_[^/]+$|[._](?:test|spec)\.\w+$")
CODE = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".go", ".rs", ".java", ".c", ".cpp", ".css",
        ".html", ".sql"}
ENVIRONMENT = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
# The same subject in English, as files name it, and in French, as pages name it.
_THEMES = {word: theme for theme, words in {
    "sauvegarde": "backup restore snapshot retention offsite recovery sauvegarde restauration "
                  "copie reprise",
    "supervision": "monitoring alert alerting alertmanager prometheus grafana metric probe "
                   "observability supervision surveillance alerte metrique sonde observabilite",
    "réseau": "network firewall port dns subnet vlan ingress nginx proxy reseau pare parefeu",
    "accès": "role permission rbac auth authentication login session password user account access "
             "security droit profil acces securite connexion compte utilisateur "
             "authentification",
    "livraison": "pipeline workflow deploy deployment release delivery rollback livraison "
                 "deploiement publication",
    "configuration": "settings setting env configuration parameter reglage parametre",
    "journaux": "log logging logrotate journal journaux journalisation",
    "stockage": "storage disk volume bucket stockage disque",
    "base de données": "database db postgres postgresql mysql migration schema base",
    "installation": "install installation setup bootstrap demarrage installer",
    "certificat": "certificate cert tls certificat",
    "courriel": "mail smtp email messagerie courriel notification",
    "tâches planifiées": "cron schedule scheduler tache planification",
    "interface": "api endpoint route openapi",
    "tarif": "price pricing billing invoice tarif prix facturation facture",
}.items() for word in words.split()}
SENSITIVE = re.compile(r"passw|secret|token|credential|api_?key|private_?key|mot_de_passe", re.I)
OPAQUE = re.compile(r"(?=[^\s]{24,})(?=\S*\d)(?=\S*[A-Za-z])[A-Za-z0-9+/=_-]+")
PIECE = re.compile(r"[A-Za-zÀ-ÿ0-9_~/.-][\wÀ-ÿ./~%+-]*")
WORD = re.compile(r"[^\W\d_]+")
VERSIONED = re.compile(
    r"([A-Za-z@][\w./@-]*?)(?:\[[\w,]+\])?[\"']?\s*(?:===?|~=|>=|<=|:|=|@)\s*[\"']?[~^v]*"
    r"(\d+(?:\.\d+)*)(?![\w:/])")
IP = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(/\d{1,2})?(?!\d|\.\d)")
NUMBERS = {name: value for value, names in {
    2: "deux two", 3: "trois three", 4: "quatre four", 5: "cinq five", 6: "six", 7: "sept seven",
    8: "huit eight", 9: "neuf nine", 10: "dix ten", 11: "onze eleven", 12: "douze twelve",
    13: "treize thirteen", 14: "quatorze fourteen", 15: "quinze fifteen", 16: "seize sixteen",
    20: "vingt twenty", 30: "trente thirty", 40: "quarante forty", 50: "cinquante fifty",
    60: "soixante sixty"}.items() for name in names.split()}
_UNITS: dict[str, tuple[str, float]] = {}
for _names, _kind, _factor in (
    ("s sec secs seconde secondes second seconds", "time", 1),
    ("m min mins minute minutes", "time", 60), ("h heure heures hour hours", "time", 3600),
    ("d j jour jours day days nuit nuits night nights", "time", 86400),
    ("semaine semaines week weeks", "time", 604800),
    ("an ans annee annees year years", "time", 31536000),
    ("mo mb mib mio", "size", 1), ("go gb gib gio g gi", "size", 1024), ("mi", "size", 1),
    ("to tb tib tio", "size", 1048576), ("%", "share", 1),
):
    for _name in _names.split():
        _UNITS[_name] = (_kind, _factor)
QUANTITY = re.compile(
    r"(?<![\w.,/:-])(\d+(?:[.,]\d+)?|" + "|".join(NUMBERS)
    + r")(?!\d|[.,:/-]\d)\s*(%|[a-z]+)?(?![\w%])")
STOP = frozenset(re.findall(r"\w+", """
default description enabled disabled environment version versions image images config
configuration service services value values string number object resource resources variable
variables source sources target targets output outputs module modules depends condition
volumes ports false import return print function class self name names dans avec pour sans
cette that this with from have elle elles vers entre toutes chaque plus fichier fichiers
file files document documents documentation readme status main latest metadata
project projet system systeme serveur server require required include exclude command
commands script scripts
"""))


# General notions of software projects, with the words code and pages use for them, in English
# and in French. A report only shows the name on the left: nothing read in a file.
_NOTIONS = """
compte: account user member profile compte utilisateur usager membre adherent profil
connexion: login logout signin signout authenticate authentication auth sso oauth connexion
  connecter deconnecter deconnexion authentification
mot de passe: password passwd passphrase motdepasse
droit: permission role authorize authorization allow allowed deny grant privilege access rbac acl
  scope droit autorisation autoriser acces habilitation interdire interdit
administration: admin administrator root superuser sudo administration administrateur
session: session cookie
sauvegarde: backup snapshot dump sauvegarde sauvegarder copie copier
restauration: restore recovery recover rollback restaurer restauration reprise
conservation: retention retain keep expire expiry expiration ttl lifecycle purge prune cleanup
  conservation conserver garder expirer effacement effacer purger
suppression: delete remove erase drop destroy suppression supprimer retirer retrait
historique: archive replay history archiver historique
journal: log logger logging logrotate syslog journald journal journaux journalisation trace
surveillance: monitoring monitor observability supervision surveillance surveiller probe liveness
  readiness healthcheck health heartbeat sonde sante
alerte: alert alerting alertmanager alarm warning threshold alerte alerter alarme seuil
  avertissement
mesure: metric statistic stats analytics dashboard audience telemetry statistique metrique
  indicateur tableaudebord frequentation
message: mail email smtp sms push notification notify message messagerie courriel courrier
  notifier prevenir avertir
rappel: reminder remind dunning rappel relance relancer rappeler
nouvel essai: retry attempt backoff retries reessayer retenter tentative relance relancer
planification: cron schedule scheduler scheduled timer planification planifier tache horaire
  quotidien hebdomadaire daily weekly hourly nightly monthly mensuel
cadence: interval period frequency every polling refresh intervalle periode frequence cadence
  toutesles rafraichissement actualisation fraicheur
duree: duration timeout deadline hour minute second day week month year timedelta ttl delay sleep
  duree delai heure jour semaine mois annee seconde
limite: limit max maximum min minimum quota cap ceiling limite plafond plafonner plafonnee maximal
  minimal depasser depasse jusqua illimite unlimited
debit: rate throttle throttling ratelimit bandwidth throughput bitrate debit
taille: size length capacity taille longueur poids volume capacite octet byte megabyte megaoctet
  gigaoctet kilooctet
nombre: count number total nombre compter quantite
requete: request query call requete appel appeler interrogation
reponse: response reply answer status reponse repondre renvoyer
erreur: error exception failure fail failed crash broken erreur echec echouer panne incident
  defaut notfound missing introuvable indisponible unavailable
pagination: pagination page paginate paginator offset cursor paginer
recherche: search find filter lookup indexing recherche rechercher chercher filtre filtrer
tri: sort order sorting rank tri trier classement classer
liste: list collection liste lister enumeration
interface: api endpoint route rest graphql grpc openapi swagger interface webhook partenaire
  partner callback
format: format json xml csv yaml parquet avro encode encoder decode codec serialize formatter
  encodage structure
document portable: pdf
image: picture photo image png jpeg jpg svg webp logo illustration thumbnail vignette
son: audio sound mp3 opus stream streaming son diffusion ecoute listen listener listening podcast
video: video camera webcam
fichier: attachment upload document file televerser televersement piecejointe depot deposer envoi
  joindre
stockage: storage bucket disk volume blob s3 filesystem mount stockage disque espace entrepot
  store warehouse partition
memoire: memory ram heap memoire
cache: cache caching cached memcached cdn
base de donnees: database db sql postgres postgresql mysql mariadb sqlite redis valkey mongodb
  elasticsearch base basededonnees
schema: schema migration migrate column table index colonne
chiffrement: encrypt encryption encrypted cipher tls ssl https crypt aes chiffrement chiffrer
  chiffre
certificat: certificate cert certbot acme letsencrypt certificat
cle: key ssh keypair pubkey hsts gpg signature sign signing signer cle
secret: secret token vault credential jeton
reseau: network subnet vlan vpc cidr networkpolicy reseau sousreseau cloisonnement
pare-feu: firewall iptables nftables ufw ingress egress parefeu port inbound outbound filtrage
frontal: proxy nginx caddy traefik apache haproxy balancer loadbalancer mandataire repartiteur
  frontal
nom de domaine: dns domain hostname resolver domaine nomdedomaine
acces distant: vpn wireguard openvpn bastion tunnel tailscale
serveur: server host machine node instance vm serveur hote noeud
conteneur: container docker podman pod image dockerfile compose conteneur
montee en charge: replica autoscaler autoscaling scaling scale hpa concurrency worker workers
  exemplaire replique affluence montee charge capacite
redemarrage: restart reboot reload restarting redemarrage redemarrer relancer
arret: stop shutdown pause suspend halt arret arreter eteindre eteint suspendre suspendu
demarrage: start startup boot launch entrypoint demarrage demarrer lancer lancement allumer allume
installation: install installer setup provision provisioning bootstrap installation prerequis
  prerequisite requirement
mise a jour: update upgrade patch unattended miseajour correctif
version: version release changelog
deploiement: deploy deployment rollout production staging canary deploiement deployer
  miseenproduction miseenligne publier publication publish
validation: approval approve approved review reviewer validation valider approbation approuver
  relire relecture relecteur
controle: validate check verify validator assert constraint lint controle controler verifier
  verification qualite quality reject rejeter
essai: test tests testing pytest unittest e2e coverage playwright essai couverture
chaine: pipeline workflow ci cd integration stage job etape chaine
secours: failover standby redundancy fallback secours redondance bascule
chargement: load loading loader import importer ingestion ingest chargement charger
export: export exporter download extraction telecharger telechargement extraire
synchronisation: sync synchronize replicate replication synchronisation synchroniser
source: source connector feed connecteur provenance flux
transformation: transform convert conversion transformation convertir
paiement: payment pay card cash checkout stripe paypal paiement payer regler carte especes
  reglement
facture: invoice billing bill facture facturation facturer
prix: price pricing cost tariff budget prix tarif cout depense montant amount
remise: discount coupon promotion voucher remise reduction promo
taxe: tax vat taxe tva
achat: purchase order cart basket commande panier achat acheter
expedition: shipping shipment parcel delivery carrier colis expedition transporteur livrer
  livraison
stock: stock inventory stockout inventaire rupture
reservation: booking book reservation reserver reserve slot appointment rendezvous creneau hold
annulation: cancel cancellation annulation annuler
retard: late overdue delayed retard tardif
confirmation: confirm confirmation confirmer
remboursement: refund return chargeback remboursement rembourser retour
inscription: signup register registration enroll inscription inscrire enregistrement
abonnement: subscribe subscription plan abonnement abonner souscription
formation: training course lesson formation cours apprentissage
langue: language locale lang i18n l10n translation langue traduction traduire anglais francais
  allemand espagnol english french german spanish multilingual
apparence: theme dark light colour color style appearance css sombre clair couleur apparence
date: date time timezone utc clock ntp chrony datetime calendar date fuseau horloge heure
  heurelocale calendrier
temperature: temperature celsius frost heat thermostat gel froid chaleur chauffage
energie: battery power energy watt batterie autonomie energie consommation alimentation
veille: idle inactive inactivity veille inactif inactivite
capteur: sensor probe reading capteur releve mesure
etalonnage: calibrate calibration etalonnage calibrage
exterieur: cloud remote external offsite nuage distant exterieur dehors outside
local: local localhost offline onpremise locally horsligne
nuit: night nuit
automatique: automatic auto automatically unattended automated automatique automatiquement
  automatiser manual manually hand manuel manuellement alamain
confidentialite: privacy gdpr personal anonymous anonymize pii consent confidentialite personnel
  anonyme anonymiser rgpd vieprivee consentement
donnees: data record dataset donnees enregistrement
adresse: address ip adresse
suivi: tracking track suivi suivre etat
commentaire: comment feedback commentaire avis remarque
partage: share sharing partage partager
impression: print printer impression imprimer imprimante
etiquette: label sticker tag etiquette
modele: template modele gabarit
entretien: maintenance outofservice repair entretien reparation reparer horsservice
priorite: priority urgent priorite urgence
file d attente: queue broker kafka rabbitmq consumer dequeue fileattente
configuration: config configuration setting settings option parameter variable environment env
  flag reglage parametre configurer
navigateur: browser chrome firefox safari navigateur
mobile: mobile phone smartphone tablet telephone android ios
position: geolocation location latitude longitude gps map localisation position geolocalisation
equipe: team staff group equipe groupe service personnel
client: customer client
produit: product item article produit catalog catalogue
systeme: linux windows macos debian ubuntu fedora alpine operatingsystem systeme noyau kernel
dependance: dependency dependencies package library requirements dependance paquet bibliotheque
licence: license licence licensing
contrat: contract agreement contrat signature
salarie: employee payroll salary salarie paie salaire conge vacation leave
eleve: student pupil teacher grade eleve etudiant enseignant professeur note classe classroom
patient: patient doctor clinic prescription patient medecin ordonnance consultation
evenement: event ticket venue evenement billet billetterie salle
vote: vote poll ballot survey vote scrutin sondage questionnaire
jeu: game player score jeu joueur partie
modele ia: model inference embedding prompt llm gpu modele inference invite
doublon: duplicate dedupe unique idempotent doublon unicite idempotence
arrondi: round rounding decimal precision arrondi arrondir decimale
devise: currency euro dollar exchange devise monnaie change
brouillon: draft brouillon
verrou: lock locked unlock mutex blocked verrou verrouiller verrouillage bloquer blocage bloque
robot: captcha bot spam robot antispam
audit: audit compliance conformite audit tracabilite traceability
debogage: debug verbose verbosity debogage verbeux
compression: compress compression gzip zstd zip compresser archive
parallele: parallel concurrent async asynchronous thread parallele simultane asynchrone
  arriereplan background
ordre de lecture: accessibility keyboard contrast screenreader accessibilite clavier contraste
aide: help support contact aide assistance
desactivation: disable disabled enable enabled toggle activate deactivate desactiver desactivation
  activer activation
"""


def fold(text: str) -> str:
    """Lower case without accents, same number of lines."""
    if not text.isascii():
        text = re.sub(r"[^\x00-\x7f]", lambda m: "" if unicodedata.combining(m[0]) else m[0],
                      unicodedata.normalize("NFKD", text))
    return text.casefold()


def suffix(path: str) -> str:
    return PurePosixPath(path).suffix.casefold()


def is_document(path: str) -> bool:
    kind = suffix(path)
    if kind == ".txt":
        return "docs" in PurePosixPath(path).parts[:-1]
    return kind in TEXT_DOCS | GRAPHIC_DOCS | BINARY_DOCS


def is_historical(path: str) -> bool:
    """Changelogs, archives and dated evidence describe the past: they are not outdated."""
    parts = PurePosixPath(path).parts
    return bool(OLD_NAMES.fullmatch(parts[-1])) or any(
        OLD_FOLDERS.fullmatch(part) or part.casefold().startswith("evidence-")
        for part in parts[:-1])


@dataclass
class Document:
    """Readable text of one document, folded once for every search."""

    path: str
    text: str
    kind: str = "text"
    folded: str = ""
    lines: list[str] = field(default_factory=list)
    rows: list[str] = field(default_factory=list)
    code: list[str] = field(default_factory=list)
    moves: tuple[list[int], list[tuple[int, int, str]]] | None = None
    _quantities: list[tuple[int, str, float]] | None = None

    def __post_init__(self) -> None:
        self.lines = self.text.splitlines()
        self.rows = [fold(line) for line in self.lines]
        self.folded = "\n".join(self.rows)
        self.code = code_spans(self.text) if suffix(self.path) in MARKDOWN else []

    def line(self, offset: int) -> int:
        return self.folded.count("\n", 0, offset) + 1

    def find(self, term: str, *, prefix: bool = False) -> list[int]:
        """Lines where the exact term appears, never inside a longer name."""
        term = fold(term)
        if not term or term not in self.folded:
            return []
        if term.isdigit():
            # « :7107/etat » is that port; « 17107 » and « 1.7107 » are not.
            start, end = r"(?<![\w])(?<!\d[.,])", r"(?!\w|[.,]\d)"
        else:
            start, end = r"(?<![\w~-])(?<![\w~]\.)(?<!\w/)", r"(?![\w~-]|[./]\w)"
        pattern = re.compile(start + re.escape(term) + ("" if prefix else end))
        return sorted({self.line(m.start()) for m in pattern.finditer(self.folded)})

    def in_code(self, term: str) -> list[int]:
        """Short names count only as code: « db » in a command, not in a sentence."""
        pattern = re.compile(r"(?<![\w./~-])" + re.escape(fold(term)) + r"(?![\w./~-])")
        spans = [fold(span) for span in self.code]
        return [n for n in self.find(term)
                if any(pattern.search(s) and s in fold(self.lines[n - 1]) for s in spans)]

    def quantities(self) -> list[tuple[int, str, float]]:
        if self._quantities is None:
            self._quantities = [(number, *item) for number, line in enumerate(self.rows, 1)
                                for item in quantities(line)]
        return self._quantities

    def near(self, number: int, words: set[str], span: int = 6) -> bool:
        window = " ".join(self.rows[max(0, number - 1 - span):number + span])
        return any(stem in window for stem in words)


def code_spans(text: str) -> list[str]:
    """Commands and names between backticks or in fenced blocks, one per line."""
    spans, fenced = [], False
    for line in text.splitlines():
        if re.match(r"\s*(```|~~~)", line):
            fenced = not fenced
        elif fenced:
            spans.append(line.strip().removeprefix("$ "))
        else:
            spans += [s.strip() for s in re.findall(r"`([^`]+)`", line)]
    return [s for s in spans if s]


def quantities(folded_line: str) -> list[tuple[str, float]]:
    """« 14 jours », « deux semaines », « 4 Gio », « 10 % » in one comparable form."""
    found = []
    folded_line = re.sub(r"\b(?:demi-heure|half an hour|half-hour)\b", "30 minutes", folded_line)
    for number, unit in QUANTITY.findall(folded_line):
        value = float(NUMBERS[number]) if number in NUMBERS else float(number.replace(",", "."))
        if unit in _UNITS:
            kind, factor = _UNITS[unit]
            found.append((kind, value * factor))
        found.append(("raw", value))
    return found


def themes(text: str) -> set[str]:
    """General subjects named by a title or a file name, in English or in French."""
    words = re.findall(r"[a-z]+", fold(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)))
    known = (_THEMES.get(w) or _THEMES.get(w.removesuffix("s")) for w in words)
    return {theme for theme in known if theme}

# Expressions read as one word, singular or plural.
_PHRASES: dict[str, list[tuple[tuple[str, ...], str]]] = {}
for _phrase in ("mot de passe", "mise a jour", "mise en production", "mise en ligne",
                "base de donnees", "pare feu", "piece jointe", "tableau de bord",
                "nom de domaine", "hors ligne", "hors service", "a la main", "vie privee",
                "heure locale", "arriere plan", "sous reseau", "rendez vous=rendezvous",
                "file d attente=fileattente", "out of service=horsservice", "by hand=alamain",
                "toutes les=toutesles", "tous les=toutesles", "chaque jour=quotidien",
                "chaque nuit=quotidien", "jusqu a=jusqua", "jusqu au=jusqua",
                "sign in=signin", "log in=signin",
                "signed in=signin", "logged in=signin", "sign out=signout", "log out=signout",
                "signed out=signout", "logged out=signout", "local time=heurelocale",
                "not found=notfound", "does not exist=notfound", "n existe pas=notfound",
                "api version="):
    _said, _, _one = _phrase.partition("=")
    _parts = tuple(w[:-1] if len(w) > 2 and w[-1] in "sx" else w for w in _said.split())
    _PHRASES.setdefault(_parts[0], []).append(
        (_parts, _one if "=" in _phrase else _said.replace(" ", "")))
_ENDING = re.compile(
    r"(?:issements?|issent|ements?|ations?|ateurs?|atrices?|ments?|ions?|antes?|ants?|ings?|"
    r"ables?|ives?|ifs?|elles?|els?|euses?|eurs?|ers?|ees?|ent|ez|ed|ly|es?|s|x)$")
# Words of every program or sentence: alone, they relate nothing.
_ORDINARY = STOP | frozenset(re.findall(r"\w+", """
sans plus celui elles vous nous leur leurs votre notre mais donc puis quand comme aussi tout
toute tous autre autres meme etre sont peut peuvent doit doivent fait faire faut tres bien
alors ainsi encore sous sera seront avant apres pendant lors selon depuis aucun aucune seul
seule voir ici these those your their they them have been were will would should could must
when where which while then than into only each other some more most also about after before
there here does done make made just very much many such same over under between without within
const extern public private static final void string bool boolean true null none undefined await
else elif switch case break continue interface struct enum type types require char long array
object main init args kwargs params spec kind present state create content uses using steps
step jobs this func impl match select bash shell echo usage utilisation exemple example note
"""))
# Notions found in most changes: a hint, never a reason on their own.
USUAL_NOTIONS = frozenset(("configuration", "serveur", "fichier", "donnees", "liste", "nombre",
                            "interface", "version", "equipe", "suivi", "installation",
                            "demarrage", "desactivation", "source"))
PASSAGE_LINES = 8
# Words of the programming language, not of the project.
_KEYWORDS = re.compile(
    r"^[ \t]*(?:import|export|from|package|use|using|assert)\b|"
    r"\b(?:return|async|import(?=[ \t(])|(?:print|map|push|filter|index)(?=\())", re.M)


def _root(word: str) -> str:
    """« sauvegarder », « sauvegardes » and « sauvegarde » share one root of 4 letters or more."""
    for _ in range(2):
        shorter = _ENDING.sub("", word)
        if len(shorter) < 4:
            break
        word = shorter
    return word


def _vocabulary() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    words: dict[str, set[str]] = {}
    roots: dict[str, set[str]] = {}
    for line in _NOTIONS.replace("\n  ", " ").strip().splitlines():
        name, known = line.split(":")
        for word in known.split():
            words.setdefault(word, set()).add(name)
            if len(word) >= 5:
                roots.setdefault(_root(word), set()).add(name)
    return words, roots


_WORDS, _ROOTS = _vocabulary()


@functools.lru_cache(maxsize=50_000)
def _meaning(word: str) -> tuple[tuple[str, bool, float], ...]:
    """(notion or root, is a public notion, weight). An ambiguous word weighs less."""
    if len(word) > 40:
        return ()
    short = word[:-1] if len(word) > 3 and word[-1] in "sx" else word
    known = _WORDS.get(word) or _WORDS.get(short) or (
        _ROOTS.get(_root(word)) if len(word) >= 5 else None)
    if known:
        return (*((name, True, len(known) ** -0.5) for name in sorted(known)),
                (_root(word), False, 0.3))
    if len(word) < 4 or word in _ORDINARY or short in _ORDINARY:
        return ()
    return ((_root(word), False, 1.0),)


Notion = tuple[str, bool]
Notions = dict[Notion, float]


def notions(text: str) -> Notions:
    """What a text is about: public notions first, then the roots of its other words."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    words = re.findall(r"[a-z][a-z0-9]*", fold(text))
    short = [w[:-1] if len(w) > 2 and w[-1] in "sx" else w for w in words]
    for start, first in enumerate(short):
        for parts, word in _PHRASES.get(first, ()):
            if tuple(short[start:start + len(parts)]) == parts:
                words[start:start + len(parts)] = [word] + [""] * (len(parts) - 1)
                break
    found: Notions = {}
    for word in filter(None, words):
        for name, public, weight in _meaning(word):
            found[name, public] = max(weight, found.get((name, public), 0))
    return found


@dataclass
class Change:
    """What one change is about. ``core`` leaves out its folders, which prove nothing."""

    weights: Notions = field(default_factory=dict)
    core: set[Notion] = field(default_factory=set)
    amounts: set[tuple[str, float]] = field(default_factory=set)


def change_notions(path: str, old: str, new: str) -> Change:
    """Changed words first, then their lines, their enclosing blocks and the file name."""
    change = Change()

    def add(text: str, weight: float, core: bool = True) -> None:
        for notion, value in notions(text).items():
            change.weights[notion] = max(value * weight, change.weights.get(notion, 0))
            if core:
                change.core.add(notion)

    where = PurePosixPath(path)
    add(where.stem, 1.5)
    add(" ".join(where.parts[:-1]), 0.7, core=False)
    old, new = without_comments(path, old), without_comments(path, new)
    if suffix(path) in CODE:
        old, new = _KEYWORDS.sub(" ", old), _KEYWORDS.sub(" ", new)
    lost, gained = split_lines(old, new)
    if len(lost) + len(gained) > MAX_CHANGED_LINES:
        return change
    sides = [[line for _, line in lost], gained]
    before, after = (set(re.findall(r"\w+", " ".join(side))) for side in sides)
    for line in [*sides[0], *gained]:
        add(line, 1.0)
        add(" ".join(w for w in re.findall(r"\w+", line) if w in before ^ after), 1.6)
    came, lines, now = set(gained), old.splitlines(), new.splitlines()
    places = [(lines, n) for n, _ in lost] + [(now, n) for n, x in enumerate(now) if x in came]
    for rows, number in places[:MAX_CHANGED_LINES // 4]:
        for block in _ancestors(rows, number):
            add(block, 0.8, core=False)
    signals = Signals(path)
    _amounts(signals, [(n, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", x)) for n, x in lost], lines, new)
    change.amounts = signals.amounts | {
        ("size", v / 2**20) for k, v in signals.amounts if k == "raw" and v >= 2**20}
    return change


MAX_CHANGED_LINES = 400


def passages(document: Document, wanted: set[Notion], amounts: set[tuple[str, float]],
             ) -> tuple[Notions, list[tuple[int, Notions, set[tuple[str, float]]]]]:
    """Notions of the title, then of each paragraph with its section and its quantities.

    Only ``wanted`` notions and ``amounts`` are kept, and two paragraphs that keep the same ones
    are one passage: the first. A long repetitive page then costs no more than a short one.
    """
    def about(text: str) -> Notions:
        return {n: v for n, v in notions(text).items() if n in wanted}

    title = next((x for x in document.lines if x.startswith(("# ", "= "))), "")
    found: dict[Any, tuple[int, Notions, set[tuple[str, float]]]] = {}
    section: Notions = {}
    block: list[tuple[int, str]] = []
    seen: set[tuple[int, str]] = set()
    sections = 0

    def close() -> None:
        for start in range(0, len(block), PASSAGE_LINES):
            part = block[start:start + PASSAGE_LINES]
            text = " ".join(line for _, line in part)
            if (sections, text) in seen:
                continue
            seen.add((sections, text))
            here = {n: max(v, section.get(n, 0) * 1.1) for n, v in
                    {**dict.fromkeys(section, 0.0), **about(text)}.items()}
            sizes = amounts & set(quantities(fold(text))) if amounts else set()
            found.setdefault((frozenset(here.items()), frozenset(sizes)),
                             (part[0][0], here, sizes))
        block.clear()

    for number, line in enumerate(document.lines, 1):
        if line.startswith("#"):
            close()
            section, sections = about(line), sections + 1
        elif line.strip():
            block.append((number, line))
        else:
            close()
    close()
    return about(f"{PurePosixPath(document.path).stem} {title}"), list(found.values())


def graphic_text(path: str, raw: str) -> str:
    """Visible labels only: identifiers, styles and coordinates are not shown to a reader."""
    try:
        if suffix(path) == ".svg":
            # Draw.io exports carry the standard SVG document type: it is ignored, never
            # downloaded. Entity declarations and external entities stay refused.
            root = SafeET.fromstring(raw)
            labels = [" ".join("".join(node.itertext()).split()) for node in root.iter()
                      if isinstance(node.tag, str)
                      and node.tag.rsplit("}", 1)[-1] in ("text", "title", "desc",
                                                                         "foreignObject")]
        else:
            try:
                root = SafeET.fromstring(raw, forbid_dtd=True)
                if any((page.text or "").strip() for page in root.iter("diagram")):
                    root = SafeET.fromstring(normalize_diagram(raw), forbid_dtd=True)
            except SafeET.ParseError as error:
                raise ValueError("XML invalide") from error
            labels = []
            for node in root.iter():
                label = node.get("value") or node.get("label") or (
                    node.get("name") if node.tag == "diagram" else "")
                labels.append(" ".join(re.sub(r"<[^>]*>|&nbsp;", " ", label or "").split()))
    except (SafeET.ParseError, DefusedXmlException) as error:
        raise ValueError("XML refusé ou invalide") from error
    return "\n".join(label for label in labels if label)


# --- What changed --------------------------------------------------------------------------


@dataclass
class Signals:
    """What one modified file lost or gained, ready to be searched."""

    path: str
    functional: bool = True
    why_not: str = ""
    values: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    amounts: set[tuple[str, float]] = field(default_factory=set)
    networks: set[str] = field(default_factory=set)
    upgrades: list[tuple[str, str, str]] = field(default_factory=list)
    collections: list[dict[str, Any]] = field(default_factory=list)
    commands: set[str] = field(default_factory=set)
    settings: set[str] = field(default_factory=set)
    new_settings: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    context: set[str] = field(default_factory=set)
    subjects: set[str] = field(default_factory=set)


def _comment_free(path: str, text: str) -> str:
    """Comparable content without comments, layout or immutable digests."""
    kind = suffix(path)
    try:
        if kind == ".py":
            tree = ast.parse(text)
            for node in ast.walk(tree):
                body = getattr(node, "body", None)
                if (isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef
                               | ast.AsyncFunctionDef) and body
                        and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)):
                    node.body = body[1:]
            return ast.dump(tree)
        if kind in (".yml", ".yaml"):
            text = json.dumps(list(yaml.safe_load_all(text)), default=str)
        elif kind == ".json":
            text = json.dumps(json.loads(text), sort_keys=True)
        else:
            text = "\n".join(x.strip() for x in without_comments(path, text).splitlines()
                             if x.strip())
    except (SyntaxError, ValueError, yaml.YAMLError, RecursionError):
        pass
    return re.sub(r"@sha256:[0-9a-f]{64}|(?<=@)[0-9a-f]{40}\b", "", text)


def split_lines(old: str, new: str) -> tuple[list[tuple[int, str]], list[str]]:
    """Lines lost (numbered) and gained. A line only moved is neither."""
    left: dict[str, int] = {}
    for line in new.splitlines():
        left[line.strip()] = left.get(line.strip(), 0) + 1
    lost = []
    for number, line in enumerate(old.splitlines()):
        if left.get(line.strip(), 0):
            left[line.strip()] -= 1
        elif line.strip():
            lost.append((number, line))
    kept = {line.strip() for line in old.splitlines()}
    return lost, [line for line in new.splitlines() if line.strip() and line.strip() not in kept]


def _pieces(line: str) -> set[str]:
    """Whole tokens and their parts: « 8443:443 » gives both ports."""
    result = set()
    if SENSITIVE.search(line):
        # The name may be documented; the value must never reach a report.
        line = re.split(r"[=:]", line, maxsplit=1)[0]
    for chunk in re.split(r"[\s\"'`,;(){}\[\]<>|$]+", line):
        if OPAQUE.fullmatch(chunk):
            continue
        for part in re.split(r"[=:@]+", chunk):
            part = part.strip(".-/") if not part.startswith(("--", "/")) else part.rstrip("./,")
            if part.startswith("//"):
                part = part.strip("/")
            if part and PIECE.fullmatch(part):
                result.add(part)
    return result


def _distinctive(piece: str) -> bool:
    """Long or structured enough to mean the same thing wherever it is written."""
    if re.fullmatch(r"\d+", piece):
        return len(piece) >= 4 and not re.fullmatch(r"(?:19|20)\d\d", piece)
    if re.fullmatch(r"v?\d+(?:\.\d+)+", piece):
        return piece.count(".") >= 2
    if piece.startswith("--"):
        return len(piece) >= 5
    if piece.startswith("/"):
        return piece.count("/") >= 2 and len(piece) >= 6
    return len(piece) >= 5 and bool(re.search(r"[A-Za-z]", piece)) and bool(
        re.search(r"[\d_./-]", piece))


def _ancestors(lines: list[str], number: int) -> list[str]:
    """Enclosing keys of a line, by indentation: what the value is about."""
    found, depth = [], len(lines[number]) - len(lines[number].lstrip())
    for line in reversed(lines[:number]):
        width = len(line) - len(line.lstrip())
        if line.strip() and width < depth:
            found.append(line)
            depth = width
            if not depth or len(found) == 4:
                break
    return found


def stems(texts: list[str], size: int = 5) -> set[str]:
    """Comparable beginnings of meaningful words: « garder » and « gardent » agree."""
    result = set()
    for text in texts:
        for word in WORD.findall(fold(re.sub(r"[_./-]", " ", text))):
            if len(word) >= size and word not in STOP:
                result.add(word[:max(4, min(len(word) - 1, 7))])
    return result


def _collections(path: str, text: str) -> dict[str, dict[str, Any]]:
    """Named groups of at least three siblings: services, machines, settings."""
    found: dict[str, dict[str, Any]] = {}

    def visit(node: Any, where: str, depth: int) -> None:
        if depth > 8:
            return
        if isinstance(node, dict):
            keys = {str(key): value for key, value in node.items()}
            found[where] = keys
            for key, value in keys.items():
                visit(value, f"{where}/{key}", depth + 1)
        elif isinstance(node, list):
            for value in node[:50]:
                visit(value, f"{where}[]", depth + 1)

    kind = suffix(path)
    try:
        if kind in (".yml", ".yaml"):
            visit(yaml.safe_load(text), "", 0)
        elif kind == ".json":
            visit(json.loads(text), "", 0)
        elif kind in (".tf", ".tfvars", ".hcl", ".toml", ".ini", ".conf"):
            stack: list[str] = [""]
            for line in text.splitlines():
                bare = line.split("#", 1)[0].strip()
                if match := re.fullmatch(r"\[+([^\]]+)\]+", bare):
                    stack = [match[1]]
                elif bare.endswith("{"):
                    stack.append(f"{stack[-1]}/{bare[:-1].strip(' =')}")
                elif bare.startswith("}") and len(stack) > 1:
                    stack.pop()
                elif match := re.match(r"([\w.-]+)\s*=\s*(.+)", bare):
                    found.setdefault(stack[-1], {})[match[1]] = match[2]
    except (ValueError, yaml.YAMLError, RecursionError):
        return {}
    return found


def _aliases(name: str, value: Any) -> set[str]:
    """A service is also known by the image it runs."""
    names = {name}
    if isinstance(value, dict) and isinstance(value.get("image"), str):
        names.add(re.split(r"[:@]", value["image"].rsplit("/", 1)[-1])[0])
    return {n for n in names if len(n) >= 2}


def analyse(path: str, old: str, new: str, current: set[str]) -> Signals:
    """Compare two versions of one file. ``current`` holds what the project still says."""
    signals = Signals(path)
    document = is_document(path)
    lost, gained = split_lines(old, new)
    if not document and _comment_free(path, old) == _comment_free(path, new):
        signals.functional = False
        signals.why_not = "commentaires, présentation ou empreinte d'image seulement"
        return signals
    if LOCKS.fullmatch(PurePosixPath(path).name):
        signals.functional = False
        signals.why_not = "fichier de verrouillage généré"
        return signals
    if TESTS.search(path):
        signals.functional = False
        signals.why_not = "fichier de test"
        return signals
    if suffix(path) in GRAPHIC_DOCS:
        # A drawing illustrates: a label removed from it retires nothing from the project.
        return signals
    lines = old.splitlines()
    before = set().union(*(_pieces(line) for _, line in lost)) if lost else set()
    retired = {p for p in before if p not in current}
    signals.values = {p for p in retired if _distinctive(p)}
    parents = [x for number, _ in lost for x in _ancestors(lines, number)]
    texts = [line for _, line in lost]
    signals.context = stems([*texts, *parents, PurePosixPath(path).stem], 4)
    if not document and suffix(path) not in CODE:
        _amounts(signals, lost, lines, new)
        # What a setting is called tells which pages talk about it.
        keys = [m[1] for text in texts if (m := re.match(r"\s*[-\s]*([\w.-]+)\s*[:=]", text))]
        close = [m[1] for number, _ in lost for up in _ancestors(lines, number)[:1]
                 if (m := re.search(r"([\w.-]+)[\"']?\s*[:={]*\s*$", up))]
        signals.subjects = stems([k for k in keys + close if not SENSITIVE.search(k)], 6)
    for address, mask in IP.findall("\n".join(texts)) if not document else ():
        if mask and address + mask not in new:
            signals.networks.add(address + mask)
    if not document:
        _structure(signals, path, old, new)
        _upgrades(signals, texts, gained)
        signals.settings = environment(path, old)
        signals.new_settings = environment(path, new) - signals.settings
        signals.commands = targets(path, old) - targets(path, new)
    else:
        kept = set(code_spans(new))
        signals.commands = {c for c in code_spans(old) if c not in kept and " " in c}
        plain = {w for w in WORD.findall(fold(" ".join(texts))) if len(w) >= 6}
        signals.words = plain - set(WORD.findall(fold(new))) - STOP
    return signals


def without_comments(path: str, text: str) -> str:
    """Same lines, comments and docstrings blanked: what a file does, not what it says."""
    kind = suffix(path)
    if kind == ".py" and (bare := _python_code(text)) is not None:
        return bare
    if kind == ".json":
        return text
    if kind in (".html", ".xml", ".svg"):
        pattern = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
    elif kind == ".css":
        pattern = re.compile(_STRINGS + r"|/\*.*?(?:\*/|\Z)", re.S)
    elif kind == ".sql":
        pattern = re.compile(_STRINGS + r"|--[^\n]*|/\*.*?(?:\*/|\Z)", re.S)
    elif kind in CODE - {".py"}:
        pattern = re.compile(_STRINGS + r"|//[^\n]*|/\*.*?(?:\*/|\Z)", re.S)
    else:
        # « ; » opens a comment only at the start of a line; « a#b » is a value.
        pattern = re.compile(_STRINGS + r"|(?m:^[ \t]*;[^\n]*)|(?:(?<=\s)|(?m:^))#(?!!)[^\n]*",
                             re.S)
    return pattern.sub(lambda m: m[0] if m.lastgroup == "string"
                       else "\n" * m[0].count("\n"), text)


_STRINGS = r"""(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""


def _python_code(text: str) -> str | None:
    try:
        tree = ast.parse(text)
        spans = [(*t.start, *t.end) for t in tokenize.generate_tokens(io.StringIO(text).readline)
                 if t.type == tokenize.COMMENT and not t.string.startswith("#!")]
    except (SyntaxError, ValueError, RecursionError, tokenize.TokenError):
        return None
    rows = [line.encode() for line in text.split("\n")]
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef | ast.AsyncFunctionDef)
                and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            for number in range(body[0].lineno, (body[0].end_lineno or 0) + 1):
                rows[number - 1] = b""
    for number, start, _, _ in spans:
        if rows[number - 1]:
            rows[number - 1] = rows[number - 1].decode()[:start].encode()
    return "\n".join(row.decode() for row in rows)


def environment(path: str, text: str) -> set[str]:
    """Names of the settings a file defines or reads, by position only.

    A value, a default, a comment or any other string never looks like a name here,
    whatever its spelling: a name may be shown in a report, a value may not.
    """
    kind, name = suffix(path), PurePosixPath(path).name.casefold()
    found: set[str] = set()
    try:
        if kind == ".py":
            found = _python_reads(ast.parse(text))
        elif kind in CODE:
            found = _code_reads(without_comments(path, text))
        elif kind in (".yml", ".yaml"):
            for part in yaml.safe_load_all(text):
                found |= _keys(part)
        elif kind == ".json":
            found = _keys(json.loads(text))
        elif kind == ".toml":
            found = _keys(tomllib.loads(text))
        elif kind in _ASSIGNED or name.startswith((".env", "env.", "dockerfile",
                                                     "containerfile")):
            found = _assigned(path, text)
    except (SyntaxError, ValueError, yaml.YAMLError, RecursionError):
        return set()
    return {setting for setting in found if ENVIRONMENT.fullmatch(setting)}


_ASSIGNED = {".env", ".ini", ".conf", ".cfg", ".properties", ".sh", ".bash", ".service",
             ".container"}
_SHELL = re.compile(r"[ \t]*(?:export[ \t]+)?([A-Z][A-Z0-9_]*)=(?!=)(.*)")
_DOCKER = re.compile(r"[ \t]*(?:ENV|ARG)[ \t]+([A-Z][A-Z0-9_]*)=(?!=)(.*)")
_DOTENV = re.compile(r"[ \t]*(?:export[ \t]+)?([A-Z][A-Z0-9_]*)[ \t]*[:=](?!=)(.*)")
# An indented line of these files may continue the value above it.
_PLAIN = re.compile(r"(?:Environment=)?([A-Z][A-Z0-9_]*)[ \t]*[:=](?!=)(.*)")


def _python_reads(tree: ast.AST) -> set[str]:
    """« os.environ["X"] », « os.environ.get("X", …) », « os.getenv("X", …) »."""
    def named(node: ast.AST, *names: str) -> bool:
        return (isinstance(node, ast.Name) and node.id in names
                or isinstance(node, ast.Attribute) and node.attr in names)
    found = set()
    for node in ast.walk(tree):
        key: ast.AST | None = None
        if isinstance(node, ast.Subscript) and named(node.value, "environ"):
            key = node.slice
        elif isinstance(node, ast.Call) and node.args and (
                named(node.func, "getenv")
                or isinstance(node.func, ast.Attribute) and named(node.func.value, "environ")
                and node.func.attr in ("get", "pop", "setdefault")):
            key = node.args[0]
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            found.add(key.value)
    return found


def _code_reads(text: str) -> set[str]:
    """Same idea for other languages; strings are set aside before looking."""
    strings: list[str] = []

    def aside(match: re.Match[str]) -> str:
        strings.append(match[0][1:-1])
        return f'"{len(strings) - 1}"'
    bare = re.sub(_STRINGS, aside, text)
    found = set(re.findall(r"(?:\bprocess|\bimport\.meta)\.env\.([A-Z][A-Z0-9_]*)\b", bare))
    for number in re.findall(r"(?:\.env\[|\b[Gg]etenv\(|\bLookupEnv\(|\benv::var\()\s*\"(\d+)\"",
                             bare):
        found.add(strings[int(number)])
    return found


def _keys(node: Any, listed: bool = False, depth: int = 0) -> set[str]:
    """Keys, and the « NAME=value » or « name: NAME » entries of an environment list."""
    found: set[str] = set()
    if depth > 12:
        return found
    if isinstance(node, dict):
        found = {str(key) for key in node}
        if listed and isinstance(node.get("name"), str):
            found.add(node["name"])
        for key, value in node.items():
            inside = str(key).casefold() in ("env", "environment") and isinstance(value, list)
            found |= _keys(value, inside, depth + 1)
    elif isinstance(node, list):
        for value in node:
            if listed and isinstance(value, str):
                found.add(value.split("=", 1)[0])
            else:
                found |= _keys(value, listed, depth + 1)
    return found


def _assigned(path: str, text: str) -> set[str]:
    """Names on the left side of « NAME=value », only where the text is surely not a value.

    Programs do not read these files alike. A name counts when the shell reading and, outside
    scripts, the plain « one value per line » reading both see a new assignment there. A text
    never closed, or a shape read differently by both, gives no name at all: a setting may be
    missed, a private text may not be shown.
    """
    text = text.replace("\r\n", "\n")
    kind, name = suffix(path), PurePosixPath(path).name.casefold()
    if (starts := _outside(text, semicolon=kind in _ASSIGNED - {".env", ".sh", ".bash"})) is None:
        return set()
    lines = text.split("\n")
    if kind in (".sh", ".bash"):
        return {m[1] for n in starts if (m := _SHELL.match(lines[n]))}
    form = (_DOCKER if name.startswith(("dockerfile", "containerfile")) else
            _DOTENV if ".env" in (kind, name[:4]) or name.startswith("env.") else _PLAIN)
    found, closing = set(), ""
    for number, line in enumerate(lines):
        if closing:
            closing = "" if _closed(line, closing) else closing
            continue
        if not (match := form.match(line)):
            continue
        if number in starts:
            found.add(match[1])
        value = match[2].strip()
        quote = value[:3] if value[:3] in ('"""', "'''") else value[:1]
        if quote in ('"', "'", "`", '"""', "'''"):
            # « \\' » closes the value for a shell, not for every reader of « .env » files.
            if quote != '"' and re.search(r"\\['`]", value):
                return set()
            closing = "" if _closed(value[len(quote):], quote) else quote
    return set() if closing else found


def _closed(text: str, quote: str) -> bool:
    """Whether a quote that is not escaped ends the value in this text."""
    return re.match(r"(?:\\.|(?!" + quote + r")[^\\])*+" + quote, text) is not None


_HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\\$`\n]+)\"|(\\?)([\w.+@%:,/-]+))"
                      r"(?=[\s;|&<>)]|\Z)")
_ANSI = re.compile(r"(?:\\.|[^'\\])*+'", re.S)
_CODE_MARK = re.compile(r"[\\'\"`#$(){}<\n]|\bcase\b|\b[A-Za-z_]\w*\[")
_INDEX = re.compile(r"(?:[^\[\]\n'\"`\\#()$]|\$(?![({])|\"[^\"\n\\`]*\"|'[^'\n]*'|\$\{[^{}\n]*\}"
                    r"|\$\(\([^()\]\n]*\)\)|\$\([^()\]\n]*\)|\[:[a-z]+:\]|(?<=[^\s;&|()])#)*+\]")
_QUOTE_MARK = re.compile(r"[\\\"`$}\n]")


def _outside(text: str, *, semicolon: bool) -> set[int] | None:
    """Numbers of the lines where a new command starts, as a shell reads the text.

    Lines inside quotes, here-documents, substitutions, lists or continuations are left out.
    None when the text ends inside one of them, or uses a form this reading cannot follow.
    """
    starts, stack, pending = {0}, ["code"], list[tuple[str, bool, bool]]()
    at, line, size, escaped = 0, 0, len(text), -1
    # Where the last « ) » or « ` » ended, and what it closed: see ``_opened``.
    closed = (-1, "")
    if semicolon and text.startswith(";"):
        at = _line_end(text, 0)
    while at < size:
        quoted = stack[-1] in ("quote", "quoted-brace")
        mark = (_QUOTE_MARK if quoted else _CODE_MARK).search(text, at)
        if mark is None:
            break
        if len(stack) > 50:
            return None
        at, sign = mark.end(), mark[0]
        if sign == "\\":
            if text.startswith("\n", at):
                line += 1
            else:
                escaped = at + 1
            at += 1
        elif sign == "\n":
            line += 1
            if quoted:
                continue
            if stack[-1] == "math":
                return None
            for closing, tabs, joined in pending:
                broken = False
                while True:
                    if at >= size:
                        return None
                    end = _line_end(text, at)
                    row = text[at:end]
                    at, line = end + 1, line + 1
                    if not broken and (row.lstrip("\t") if tabs else row) == closing:
                        break
                    # In a here-document that expands, « \\ » joins the next line to this one.
                    broken = joined and (len(row) - len(row.rstrip("\\"))) % 2 == 1
            pending = []
            if stack == ["code"] and at <= size:
                starts.add(line)
            if semicolon and text.startswith(";", at):
                at = _line_end(text, at)
        elif sign == '"':
            if stack[-1] == "quote":
                stack.pop()
            else:
                stack.append("quote")
        elif sign == "`":
            if "tick" in stack:
                if stack[-1] != "tick":
                    return None
                stack.pop()
                closed = (at, "word")
            else:
                stack.append("tick")
        elif sign == "$":
            if text.startswith("((", at):
                stack += ["word", "math"]
                at += 2
            elif text.startswith("(", at):
                stack.append("word")
                at += 1
            elif text.startswith("[", at) and not quoted:
                return None
            elif text.startswith("{", at):
                stack.append("quoted-brace" if quoted else "brace")
                at += 1
            elif text.startswith("'", at) and not quoted:
                if (ansi := _ANSI.match(text, at + 1)) is None:
                    return None
                line += ansi[0].count("\n")
                at = ansi.end()
        elif sign == "'":
            if (last := text.find("'", at)) < 0:
                return None
            line += text.count("\n", at, last)
            at = last + 1
        elif sign == "#":
            # A comment opens a word: not after « \\ » and a space, even over joined lines,
            # nor after « $(x) », which the word goes on from.
            word = at - 1
            while text[max(0, word - 2):word] == "\\\n" and escaped != word - 1:
                word -= 2
            if stack[-1] in ("brace", "math") or word in (escaped, closed[0] if closed[1] == "word"
                                                          else -1):
                continue
            if word == 0 or text[word - 1] in " \t\n;&|()`":
                if "pattern" in (stack[-1], closed[1] if closed[0] == word else "") or (
                        text[word - 1:word] == "|"):
                    return None
                at = _line_end(text, at)
        elif sign == "(":
            if text.startswith("(", at) and stack[-1] != "math":
                stack += [_opened(text, at - 1, stack[-1]), "math"]
                at += 1
            else:
                stack.append("math" if stack[-1] == "math" else _opened(text, at - 1, stack[-1]))
        elif sign == ")":
            # Alone, it ends a « case » choice.
            if stack[-1] in ("word", "command", "pattern", "math"):
                closed = (at, stack.pop())
        elif sign == "}":
            if stack[-1] in ("brace", "quoted-brace"):
                stack.pop()
        elif sign == "case":
            # Its lone « ) » would look like the end of what surrounds it.
            if stack != ["code"]:
                return None
        elif sign[-1] == "[":
            # Up to its « ] », an index may hold blanks, « # » and even new lines.
            if stack[-1] != "math" and not _INDEX.match(text, at):
                return None
        elif sign == "<" and text.startswith("<<", at):
            at += 2
        elif sign == "<" and text.startswith("<", at) and stack[-1] != "math":
            if (opened := _HEREDOC.match(text, at - 1)) is None:
                return None
            pending.append((opened[2] or opened[3] or opened[5], bool(opened[1]),
                            not (opened[2] or opened[3] or opened[4])))
            at = opened.end()
    return starts if stack == ["code"] and not pending else None


def _opened(text: str, at: int, around: str) -> str:
    """What the « ( » at this place opens.

    « word »: a piece of a word, such as « <(x) » or « NAME=(x) ». « command »: a group of
    commands. « pattern »: anything else, such as « [[ $x =~ (a) ]] », where « # » may be text.
    """
    first = max(0, at - 200)
    line = text.rfind("\n", first, at) + 1
    before = text[line or first:at]
    if around == "pattern" or "[[" in before or first and not (line or before.strip(" \t")):
        return "pattern"
    if before.endswith(("<", ">")) or re.search(r"(?:^|[ \t;&|(])[A-Za-z_]\w*\+?=$", before):
        return "word"
    bare = before.rstrip(" \t")
    if not bare:
        return "pattern" if text[:at - len(before)].endswith("\\\n") else "command"
    sure = ";&(" if bare == before else ";&|({`"
    return "command" if bare[-1] in sure else "pattern"


def _line_end(text: str, at: int) -> int:
    return len(text) if (end := text.find("\n", at)) < 0 else end


def offers_commands(path: str) -> bool:
    name = PurePosixPath(path).name.casefold()
    return name in ("makefile", "gnumakefile", "justfile", "package.json") or name.endswith(".mk")


def targets(path: str, text: str) -> set[str]:
    """Commands a project offers: « make seed », « just test », « npm run build ».

    « % » is kept in a Make pattern: it stands for any name.
    """
    name = PurePosixPath(path).name.casefold()
    if name in ("makefile", "gnumakefile") or name.endswith(".mk"):
        rules = re.findall(r"^([^\s#:=][^:=#\n]*)::?(?![:=])", text, re.M)
        return {f"make {target}" for rule in rules for target in rule.rstrip("&").split()
                if re.fullmatch(r"[\w%][\w./%+-]*", target)}
    if name == "justfile":
        found = set(re.findall(r"^alias[ \t]+([\w-]+)[ \t]*:=", text, re.M))
        for line in text.splitlines():
            bare = re.sub(_STRINGS, "", line)
            if match := re.match(r"@?([A-Za-z_][\w-]*)(?:[ \t][^:]*)?:(?!=)", bare):
                found.add(match[1])
        return {f"just {recipe}" for recipe in found}
    if name == "package.json":
        try:
            scripts = json.loads(text)["scripts"]
            return {f"npm run {script}" for script in scripts} if isinstance(
                scripts, dict) else set()
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
    return set()


def offered(command: str, commands: set[str]) -> bool:
    """Whether a command still exists, by its own name or through a Make pattern."""
    if command in commands:
        return True
    for known in commands:
        before, wild, after = known.partition("%")  # Make reads the first « % » only.
        if (wild and command.startswith(before) and command.endswith(after)
                and len(command) > len(before) + len(after)):
            return True
    return False


MAIN_FILES = {"make": ("GNUmakefile", "makefile", "Makefile"),
              "just": ("justfile", "Justfile", ".justfile"), "npm": ("package.json",)}


def included(tool: str, text: str) -> tuple[list[str], bool]:
    """Files read together with a command file, then whether some cannot be followed."""
    if tool == "just":
        return re.findall(r"^import\??[ \t]+[\"']([^\"'\n]+)[\"']", text, re.M), False
    if tool != "make":
        return [], False
    found: list[str] = []
    for names in re.findall(r"^ *(?:-include|sinclude|include)[ \t]+([^\n]*)",
                            text.replace("\\\n", " "), re.M):
        names = re.sub(r"\$\(wildcard[ \t]+([^()$]*)\)", r"\1", names.split("#", 1)[0])
        found += names.replace("$(CURDIR)/", "").split()
    return [name for name in found if "$" not in name], any("$" in name for name in found)


def command_uses(document: Document, pattern: re.Pattern[str], base: str,
                 folders: set[str]) -> list[tuple[int, str, bool]]:
    """Lines giving a command: number, folder it is typed in, and whether the text says so.

    « cd web » counts until the end of its block, or of its line in a sentence. A folder the
    project does not have, such as the name of a clone, changes nothing.
    """
    if document.moves is None:
        document.moves = _folder_moves(document.lines)
    blocks, moves = document.moves
    steps = moves + [(number, match.start(), "") for number, line in enumerate(document.lines, 1)
                     for match in pattern.finditer(line)]
    if len(steps) == len(moves):
        return []
    found, block, here, said = [], 0, base, False
    for number, _, folder in sorted(steps):
        if blocks[number] != block:
            block, here, said = blocks[number], base, False
        if not folder:
            found.append((number, here, said))
            continue
        for start in (here, ""):
            target = posixpath.normpath(posixpath.join(start, folder))
            if (target := "" if target == "." else target) in folders:
                here, said = target, True
                break
    return found


def _folder_moves(lines: list[str]) -> tuple[list[int], list[tuple[int, int, str]]]:
    """For each line, the first line of its block, itself outside a block; then every « cd »."""
    blocks, moves, opened = [0], [], 0
    for number, line in enumerate(lines, 1):
        if _FENCE.match(line):
            opened = 0 if opened else number
        blocks.append(opened or number)
        if "cd" in line:
            moves += [(number, m.start(), m[1]) for m in _CD.finditer(line)]
    return blocks, moves


_FENCE = re.compile(r"\s*(```|~~~)")
_CD = re.compile(r"(?:^|(?<=[\s;&(`$]))cd[ \t]+[\"']?([\w.@/-]+)")


def command_pattern(command: str) -> re.Pattern[str]:
    """This command and not a longer name: neither « build:prod » nor « build-all »."""
    return re.compile(r"(?:^|(?<=[\s;&|(\"'`@$]))" + r"\s+".join(map(re.escape, command.split()))
                      + r"(?=$|[\s;&|)\"'`,<>]|[.:](?:\s|$))")


def named_paths(text: str) -> tuple[set[str], set[str]]:
    """Complete paths written in a text, then the short names written between quotes.

    One pass over the text, whatever the number of pages: « a/b.md.bak » is one path and
    never « a/b.md ». « a/* » and « a/**/*.md » stand for the folder « a ».
    """
    quoted = list(re.finditer(r"([\"'`])([^\"'`\n]+)\1", text))
    paths, short = set(), set()
    for raw in [*re.findall(r"[\w./~+*$%@{}-]+", text), *(m[2] for m in quoted)]:
        path = raw.removeprefix("./").rstrip(".")
        if match := re.fullmatch(r"(.+?)/\*\*?(?:/\*)?(\.\w+)?", path):
            path = match[1] if match[2] is None or match[2] in MARKDOWN else ""
        if "/" in path:
            paths.add(path.rstrip("/"))
    for match in quoted:
        # « "other" / "README.md" » and « join("other", "README.md") » name another file.
        before = text[max(0, match.start() - 200):match.start()].rstrip()
        joined = re.search(r"join\(([^()]*)$", before)
        if not (re.search(r"[\"'`)]\s*/$", before) or joined and re.search(r"[\"'`]", joined[1])):
            short.add(match[2].removeprefix("./"))
    return paths, short


def _amounts(signals: Signals, lost: list[tuple[int, str]], lines: list[str], new: str) -> None:
    """Old quantities, with the unit written in the value or in the name of the setting."""
    remaining = {q for line in fold(new).splitlines() for q in quantities(line)}
    for number, line in lost:
        if SENSITIVE.search(line):
            continue
        hints = [_UNITS[w] for text in [line, *_ancestors(lines, number)[:1]]
                 for w in re.split(r"[\W_]+", fold(text.split("=")[0].split(":")[0]))
                 if len(w) > 1 and w in _UNITS]
        # Versions, dates and addresses are identities, not amounts.
        plain = re.sub(r"\d+(?:\.\d+){2,}|\d{4}-\d\d(?:-\d\d)?", " ", fold(line))
        plain = re.sub(r"[+:=\"'<>,;()\[\]-]", " ", plain)
        for kind, value in quantities(plain):
            if (kind, value) in remaining:
                continue
            if kind == "raw" and (value >= 10_000 or 1900 <= value < 2100
                                  or value < 2 and value == int(value)):
                continue
            signals.amounts.add((kind, value))
            if kind == "raw" and 0 < value < 1:
                signals.amounts.add(("share", round(value * 100, 6)))
            elif kind == "raw":
                signals.amounts |= {(k, value * factor) for k, factor in hints[:1]}


def _shape(value: Any) -> str:
    """Members of a real set look alike; the options of a configuration file do not."""
    if isinstance(value, dict | list):
        return type(value).__name__
    return re.sub(r"[a-z]+", "a", re.sub(r"\d+", "0", str(value).casefold()))


def _structure(signals: Signals, path: str, old: str, new: str) -> None:
    before, after = _collections(path, old), _collections(path, new)
    for where, items in sorted(before.items()):
        now = after.get(where)
        if now is None or items.keys() == now.keys():
            continue
        gone, came = sorted(items.keys() - now.keys()), sorted(now.keys() - items.keys())
        entities = sum(isinstance(v, dict) for v in items.values()) * 2 > len(items)
        if entities:
            signals.names |= {a for key in gone for a in _aliases(key, items[key])}
        if len(items) >= 3 and len(items) != len(now):
            signals.collections.append({
                "name": where.rsplit("/", 1)[-1] or PurePosixPath(path).stem,
                "removed": gone, "added": came, "size": len(items),
                "alike": len({_shape(v) for v in items.values()} - {"a"}) == 1,
                "members": [sorted(_aliases(k, v)) for k, v in sorted(items.items())]})


def _upgrades(signals: Signals, lost: list[str], gained: list[str]) -> None:
    """The same component with another version on both sides."""
    def versions(lines: list[str]) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for line in lines:
            for name, version in VERSIONED.findall(line):
                short = name.rsplit("/", 1)[-1].casefold()
                if len(short) >= 3 and short not in STOP and not IP.fullmatch(version):
                    found.setdefault(short, set()).add(version)
        return found
    old, new = versions(lost), versions(gained)
    signals.upgrades = sorted(
        (name, a, b) for name in old.keys() & new.keys()
        for a in old[name] - new[name] for b in sorted(new[name] - old[name])[:1])


def current_pieces(texts: list[str]) -> set[str]:
    return {piece for text in texts for line in text.splitlines() for piece in _pieces(line)}


def network_hits(document: Document, networks: set[str]) -> list[tuple[int, str]]:
    """Addresses still written inside a network that no longer exists."""
    known = []
    for raw in networks:
        try:
            known.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            continue
    hits = []
    for match in IP.finditer(document.folded) if known else ():
        try:
            address = ipaddress.ip_address(match[1])
        except ValueError:
            continue
        if any(address in network for network in known):
            hits.append((document.line(match.start()), match[0]))
    return hits
