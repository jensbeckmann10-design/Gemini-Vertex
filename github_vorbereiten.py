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
KEY_DATEI = os.path.join(BASIS, "_vertex_key.txt")

ERSATZ_BLOCK = (
    "_KEY_PFAD = os.path.join(PROJEKT_BASIS, '_vertex_key.txt')\n"
    "MEIN_API_KEY = os.environ.get('VERTEX_API_KEY') or (\n"
    "    open(_KEY_PFAD, encoding='utf-8').read().strip()\n"
    "    if os.path.exists(_KEY_PFAD) else ''\n"
    ")"
)

MUSTER = re.compile(
    r'MEIN_API_KEY\s*=\s*os\.environ\.get\(\s*"VERTEX_API_KEY",\s*"([^"]+)"\s*\)',
    re.MULTILINE,
)

gefundener_key = ""
for name in DATEIEN:
    pfad = os.path.join(BASIS, name)
    with open(pfad, "r", encoding="utf-8") as f:
        inhalt = f.read()

    treffer = MUSTER.search(inhalt)
    if treffer:
        if not gefundener_key and treffer.group(1).startswith("AQ."):
            gefundener_key = treffer.group(1)
        inhalt_neu = MUSTER.sub(ERSATZ_BLOCK, inhalt, count=1)
        ast.parse(inhalt_neu)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(inhalt_neu)
        py_compile.compile(pfad, doraise=True)
        print(f"API-Key bereinigt & geprueft: {name}")
    else:
        print(f"Bereits bereinigt: {name}")

if gefundener_key and not os.path.exists(KEY_DATEI):
    with open(KEY_DATEI, "w", encoding="utf-8") as f:
        f.write(gefundener_key + "\n")
    print(f"Lokaler Key gesichert in: {KEY_DATEI}")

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

REQUIREMENTS = (
    "google-genai\n"
    "numpy\n"
    "scipy\n"
    "matplotlib\n"
    "Pillow\n"
    "requests\n"
    "beautifulsoup4\n"
    "pypdf\n"
)
with open(os.path.join(BASIS, "requirements.txt"), "w", encoding="utf-8") as f:
    f.write(REQUIREMENTS)

print("Erstellt: .gitignore und requirements.txt -> Bereit fuer GitHub!")