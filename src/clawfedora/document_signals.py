"""Text signals for the impact engine: what a change removed, and where documents still say it.

Every rule is general and deterministic. No model, no network, no project-specific name.
"""
from __future__ import annotations

import ast
import ipaddress
import json
import re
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
READS_ENVIRONMENT = re.compile(r"environ|getenv|\benv\b", re.I)
TARGET = re.compile(r"^([A-Za-z][\w-]*)[ \t]*:(?!=)", re.M)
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


def fold(text: str) -> str:
    """Lower case without accents, same number of lines."""
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).casefold()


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
            marks = ("//", "/*", "*") if kind in CODE else ("#", ";")
            text = "\n".join(x.strip() for x in text.splitlines()
                             if x.strip() and not (x.strip().startswith(marks)
                                                   and not x.startswith("#!")))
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


def environment(path: str, text: str) -> set[str]:
    """Settings read from the environment. In code, a constant alone is not a setting."""
    return {name for line in text.splitlines()
            if suffix(path) not in CODE or READS_ENVIRONMENT.search(line)
            for name in ENVIRONMENT.findall(line)}


def targets(path: str, text: str) -> set[str]:
    """Short commands a project offers: « make seed », « just test », « npm run build »."""
    name = PurePosixPath(path).name.casefold()
    if name in ("makefile", "gnumakefile", "justfile") or name.endswith(".mk"):
        tool = "just" if name == "justfile" else "make"
        return {f"{tool} {target}" for target in TARGET.findall(text)}
    if name == "package.json":
        try:
            scripts = json.loads(text)["scripts"]
            return {f"npm run {script}" for script in scripts} if isinstance(
                scripts, dict) else set()
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
    return set()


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
