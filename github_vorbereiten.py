import os
import re
import ast
import py_compile

SKRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASIS = (
    SKRIPT_DIR
    if os.path.exists(os.path.join(SKRIPT_DIR, "ArgonBuild.py"))
    else os.path.dirname(SKRIPT_DIR)
)

DATEIEN = ["ArgonBuild.py", "auto-Toolbat_Physik.py", "Toolbat_Physik.py"]
LOKALER_KEY_PFAD = os.path.join(BASIS, "_vertex_key.txt")
GITHUB_PLATZHALTER_PFAD = os.path.join(BASIS, "VERTEX_API_KEY_HIER_EINTRAGEN.txt")

ERSATZ_BLOCK = (
    "def _lade_api_key():\n"
    "    if os.environ.get('VERTEX_API_KEY'):\n"
    "        return os.environ['VERTEX_API_KEY'].strip()\n"
    "    for _d in ('_vertex_key.txt', 'VERTEX_API_KEY_HIER_EINTRAGEN.txt'):\n"
    "        _p = os.path.join(PROJEKT_BASIS, _d)\n"
    "        if os.path.exists(_p):\n"
    "            for _z in open(_p, encoding='utf-8').read().splitlines():\n"
    "                _z = _z.strip()\n"
    "                if _z and not _z.startswith('#'):\n"
    "                    return _z\n"
    "    return ''\n\n"
    "MEIN_API_KEY = _lade_api_key()"
)

MUSTER_ORIGINAL = re.compile(
    r'MEIN_API_KEY\s*=\s*os\.environ\.get\(\s*"VERTEX_API_KEY",\s*"([^"]+)"\s*\)',
    re.MULTILINE,
)

MUSTER_V1 = re.compile(
    r"_KEY_PFAD\s*=\s*os\.path\.join\(PROJEKT_BASIS,\s*'_vertex_key\.txt'\)\s*\n"
    r"MEIN_API_KEY\s*=\s*os\.environ\.get\('VERTEX_API_KEY'\)\s*or\s*\(\s*\n"
    r"\s*open\(_KEY_PFAD,\s*encoding='utf-8'\)\.read\(\)\.strip\(\)\s*\n"
    r"\s*if\s+os\.path\.exists\(_KEY_PFAD\)\s+else\s+''\s*\n"
    r"\)",
    re.MULTILINE,
)

gefundener_key = ""
for name in DATEIEN:
    pfad = os.path.join(BASIS, name)
    if not os.path.exists(pfad):
        continue
    with open(pfad, "r", encoding="utf-8") as f:
        inhalt = f.read()

    if "def _lade_api_key():" in inhalt:
        print(f"Bereits auf neuem Stand: {name}")
        continue

    treffer_orig = MUSTER_ORIGINAL.search(inhalt)
    treffer_v1 = MUSTER_V1.search(inhalt)

    if treffer_orig:
        if not gefundener_key and treffer_orig.group(1).startswith("AQ."):
            gefundener_key = treffer_orig.group(1)
        inhalt_neu = MUSTER_ORIGINAL.sub(ERSATZ_BLOCK, inhalt, count=1)
    elif treffer_v1:
        inhalt_neu = MUSTER_V1.sub(ERSATZ_BLOCK, inhalt, count=1)
    else:
        print(f"Hinweis – Key-Stelle nicht gefunden in: {name}")
        continue

    ast.parse(inhalt_neu)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt_neu)
    py_compile.compile(pfad, doraise=True)
    print(f"Aktualisiert & geprueft: {name}")

# 1. Echten Key lokal schuetzen (bleibt in .gitignore, NICHT hochladen):
if gefundener_key and not os.path.exists(LOKALER_KEY_PFAD):
    with open(LOKALER_KEY_PFAD, "w", encoding="utf-8") as f:
        f.write(gefundener_key + "\n")
    print(f"Lokaler Key gesichert in: {LOKALER_KEY_PFAD} (wird von Git ignoriert)")

# 2. Leeres Textdokument fuer GitHub anlegen (1 Zeilenumbruch, damit Browser-Upload klappt):
with open(GITHUB_PLATZHALTER_PFAD, "w", encoding="utf-8") as f:
    f.write("\n")
print(f"Leere Key-Vorlage fuer GitHub erstellt: {GITHUB_PLATZHALTER_PFAD}")

# 3. .gitignore aktualisieren (requirements.txt und leere Key-Vorlage bleiben unberuehrt!):
GITIGNORE = (
    "_vertex_key.txt\n"
    ".env\n"
    "__pycache__/\n"
    "*.pyc\n"
    "Datenstaemme/\n"
    "Fragenordner*/\n"
    "KI-Eintrag*.py\n"
    "aktiver_arbeitsbereich.json\n"
    "ablet_spektrum_plot.py\n"
    "ablet_parameter_test.py\n"
    "Update-Scripte/\n"
)
with open(os.path.join(BASIS, ".gitignore"), "w", encoding="utf-8") as f:
    f.write(GITIGNORE)
