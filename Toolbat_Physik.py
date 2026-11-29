# --- FESTE PFAD-VERANKERUNG ---
import os as _os, sys as _sys
PROJEKT_BASIS = _os.path.dirname(_os.path.abspath(__file__))
if PROJEKT_BASIS not in _sys.path:
    _sys.path.insert(0, PROJEKT_BASIS)
_os.chdir(PROJEKT_BASIS)
# ------------------------------

import os
import sys
import json
import time
import py_compile
import subprocess
from google import genai
from google.genai import types

# Bindet das gesamte Daten-, JSON-, Schalter- und CSV-Fundament aus Etappe 1 ein:
from CSV_Teil_B import (
    LEITSATZ_CODEHEADER,
    LEITSATZ_KI_EINTRAG,
    DATENSTAEMME_DIR,
    lade_arbeitsbereich_config,
    speichere_arbeitsbereich_config,
    hole_aktive_pfade,
    lade_quellen_schalter,
    speichere_quellen_schalter,
    erstelle_neuen_notizordner_im_aktiven_fragenordner,
    waehle_oder_erstelle_fragenordner_terminal,
    hole_stammbaum_knoten_per_merker,
    suche_stammbaum_knoten_per_link_oder_webseite,
    ergaenze_zweiter_link_im_stammbaum,
    trage_verzweigungen_in_stammbaum_ein,
    lade_modul_sicher,
    haenge_frage_und_notiz_an,
    baue_gefilterten_kontext_und_kb,
    ist_pdf_wahl_gesperrt,
    sind_abstrakte_abwaehlbar,
    setze_aktives_pdf_per_link_oder_merker,
    setze_abstrakt_kennen_schalter,
    dupliziere_codeheader_sicher,
    aktualisiere_oder_erweitere_zitat_in_csv,
    kompiliere_csv_teil_b,
    plotte_csv_codeheader_uebersicht,
    inspektor_csv_und_stammbaum,
)

# =====================================================================
# 1. VERTEX AI VERBINDUNG & FESTE PHYSIK_TOOLS-REGELN
# =====================================================================
MEIN_API_KEY = os.environ.get(
    "VERTEX_API_KEY",
    ""
)

client = genai.Client(
    vertexai=True,
    api_key=MEIN_API_KEY
)

MODELL_LISTE = [
    "gemini-3.1-pro-preview",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
]

# Feste Grundregel in Toolbat_Physik:
# verweilen = True, bis ab der 3. KI aktiv zurück auf Auto (verweilen = False) geschaltet wird.
VERWEILEN_STANDARD = True
STANDARD_PDF_VERMERKEN_NACH_AUTO = True

HELIX_BEFEHL = "hx"
ABLET_SPEKTRUM_PFAD = "ablet_spektrum_plot.py"
ABLET_PARAMETER_PFAD = "ablet_parameter_test.py"
FALSTAD_LISTE_PFAD = os.path.join(DATENSTAEMME_DIR, "falstad_programmliste.json")
ERROR_REPORT_PFAD = os.path.join(DATENSTAEMME_DIR, "error_reporting_log.json")
MAX_REPARATUR_VERSUCHE = 4

SYSTEMWISSEN_STAMMBAUM_UND_TOOLBAR = f"""
SYSTEM-ARCHITEKTUR-WISSEN FÜR DIE KI IN TOOLBAT_PHYSIK:
1. Stammbaum-Merker & CSV-Nachschlagewerk: 'zitatenliste.csv' (kompiliert über Codeheader.py Teil B / CSV_Teil_B.py)
   ist nach 'Homepage_Autor' sortiert und enthält 'Stammbaum_Knoten_Merker' (z.B. KNOTEN_0001) sowie 'Link_Zur_Arbeit'.
2. Separate JSONs & Einzel-PDF-Regel: Du erhältst automatisch alle aktiven Abstracts (aus separaten abstract.json-Dateien)
   und genau EIN aktives PDF (PDF_Kennen=True, sofern nicht Eintrag.py die PDF-Wahl sperrt).
   Du kannst für die nächste KI über einen CSV-Link ein anderes PDF auf True schalten ('naechstes_pdf_aus_csv_link'),
   wodurch dessen Interne Notiz im Fragenordner aufsummiert wird, oder den 2. Link zur Arbeit ergänzen ('link_zur_arbeit_ergaenzung').
3. Trennung Eintrag.py vs. energie_werte.py:
   - Helix 4 ('Eintrag.py'): Eigenständiges Python-Programm (z.B. Falstad-Java-Applet-Portierung + Kanten/Texturen & Reiter/Werte),
     OHNE Zitatblöcke (\"\"\"/''') und OHNE Vorgabe von 'energie_werte'.
   - Helix 6 ('KI-Rechnung.py') -> schreibt den reinen Zahlen-Snapshot in Helix 5 ('energie_werte.py'),
     den '{ABLET_SPEKTRUM_PFAD}' und '{ABLET_PARAMETER_PFAD}' exklusiv einlesen.
4. Sichtbarkeit ('einsehen'): Nach Appletcode-Sichtung und Empfehlung 2 kannst du 'code_einsehen_fuer_naechste_ki'
   auf false stellen, um Kontext-KB für die nächste KI zu sparen.
"""


# =====================================================================
# 2. HILFSFUNKTIONEN, KI-ZÄHLER (3.-KI-REGEL) & HELIX-PFADPFLEGE
# =====================================================================
def frage_ki(inhalte, als_json=False, temperatur=0.15):
    """Ruft Vertex AI mit Modell-Fallback auf (unterstützt Text + Screenshot-Bytes)."""
    konfig = types.GenerateContentConfig(
        temperature=temperatur,
        response_mime_type="application/json" if als_json else "text/plain"
    )
    for modell in MODELL_LISTE:
        try:
            res = client.models.generate_content(
                model=modell,
                contents=inhalte,
                config=konfig
            )
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            print(f"[Toolbat_Physik | Modellwechsel nach Fehler bei {modell}: {e}]")
            time.sleep(1)
    return "{}" if als_json else ""


def lese_datei(pfad):
    if os.path.exists(pfad):
        with open(pfad, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def bereinige_code(code_text, verbiete_zitate=False):
    """Entfernt Markdown-Blöcke und optional Zitat-Klammern (für Eintrag.py / KI-Eintrag2.py)."""
    text = str(code_text or "").strip()
    if "```python" in text:
        text = text.split("```python", 1)[1].split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0]
    if verbiete_zitate:
        text = text.replace('"""', "#").replace("'''", "#")
    return text.strip()


def synchronisiere_helix_input_pfade():
    """Hält die Helix-Input-Pfade synchron zum jeweils aktiven Fragenordner."""
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    input_map = cfg.get("helix_input_dateien", {})

    for kurz, voll in [
        ("KI-Rechnung.py", pfade["ki_rechnung_py"]),
        ("energie_werte.py", pfade["energie_werte_py"]),
    ]:
        if kurz in input_map and kurz != voll:
            bisheriger_wert = input_map.pop(kurz)
            input_map.setdefault(voll, bisheriger_wert)

    input_map.setdefault(pfade["ki_eintrag_py"], True)
    input_map.setdefault(pfade["ki_eintrag2_py"], False)
    input_map.setdefault(pfade["ki_rechnung_py"], True)
    input_map.setdefault(pfade["energie_werte_py"], True)

    cfg["helix_input_dateien"] = input_map
    cfg.setdefault("ki_schritt_physik_tools", 0)
    cfg.setdefault("verweilen_status", VERWEILEN_STANDARD)
    cfg.setdefault("pdf_vermerken_status", STANDARD_PDF_VERMERKEN_NACH_AUTO)
    speichere_arbeitsbereich_config(cfg)
    return cfg, pfade


def erhoehe_ki_schritt_zaehler():
    """Erhöht den chronologischen KI-Zähler für die 3.-KI-Regel."""
    cfg = lade_arbeitsbereich_config()
    neuer_stand = int(cfg.get("ki_schritt_physik_tools", 0)) + 1
    cfg["ki_schritt_physik_tools"] = neuer_stand
    speichere_arbeitsbereich_config(cfg)
    return neuer_stand


def starte_helix_fenster(titel, dateipfad):
    """Öffnet eine Datei in einem eigenen Terminal-Fenster im Helix-Editor (hx)."""
    os.makedirs(os.path.dirname(dateipfad) or ".", exist_ok=True)
    if not os.path.exists(dateipfad):
        open(dateipfad, "w", encoding="utf-8").close()
    print(f" -> Öffne {titel}: {dateipfad}")
    subprocess.Popen(
        f'start "{titel}" cmd /k "{HELIX_BEFEHL} \"{dateipfad}\""',
        shell=True
    )


def hole_aktiven_knoten_kontext():
    """Liest den aktuellen Stammbaumknoten aus Datenstaemme/datenstamm_register.json."""
    cfg, pfade = synchronisiere_helix_input_pfade()
    n_daten = lade_modul_sicher(pfade["notizdokument_py"])
    merker = n_daten.get("STAMMBAUM_KNOTEN_MERKER") or cfg.get("letzter_stammbaum_knoten", "KNOTEN_0000")
    knoten = hole_stammbaum_knoten_per_merker(merker)
    return merker, knoten


def haenge_entwurf_an_codeheader_teil_a_an(pfade, zusatz_text):
    """Dupliziert Codeheader.py sicher und ergänzt neue Zitate/Vorbereitungen in Teil A."""
    if not zusatz_text or not str(zusatz_text).strip():
        return
    ch_pfad = pfade["codeheader_py"]
    dupliziere_codeheader_sicher(pfade)
    bisher = lese_datei(ch_pfad)
    sauber = str(zusatz_text).replace('"""', "'''").strip()

    if '"""' in bisher:
        seg = bisher.split('"""')
        teil_a = seg[1].strip() if len(seg) >= 2 else ""
        teil_b = seg[2] if len(seg) >= 3 else ""
        if sauber not in teil_a:
            teil_a = f"{teil_a}\n\n# --- ERGÄNZUNG AUS TOOLBAT_PHYSIK ---\n{sauber}".strip()
        neu = f'"""\n{teil_a}\n"""{teil_b}'
    else:
        neu = f'"""\n{LEITSATZ_CODEHEADER}\n\n{sauber}\n"""\n'
    with open(ch_pfad, "w", encoding="utf-8") as f:
        f.write(neu)


# =====================================================================
# 3. WECHSELSEITIGES KREUZ-PLOTTEN (HELIX 2 <-> HELIX 4 + CSV-PLOT)
# =====================================================================
def oeffne_mit_kreuzplot_h2_und_h4(ziel_terminal):
    """
    Setzt die Kreuz-Ansicht um:
    - Helix 2 (Codeheader.py): Öffnet Codeheader.py in hx, plottet die CSV UND plottet/startet
      das Gegenstück Helix 4 (Eintrag.py, sofern befüllt).
    - Helix 4 (Eintrag.py): Öffnet Eintrag.py in hx UND plottet das Gegenstück
      Helix 2 (Codeheader.py Teil-A-Vorschau + grafischer CSV-Plot).
    """
    _, pfade = synchronisiere_helix_input_pfade()

    if ziel_terminal == "h2":
        starte_helix_fenster("Helix 2 - Codeheader.py (A: Zitate / B: CSV)", pfade["codeheader_py"])
        print(" 📊 [Kreuz-Plot zu Helix 2]: Plotte CSV-Übersicht & Gegenstück Helix 4 (Eintrag.py)...")
        plotte_csv_codeheader_uebersicht(starte_grafik=False)
        subprocess.Popen([sys.executable, _os.path.join(PROJEKT_BASIS, "CSV_Teil_B.py"), "--plot"])
        if os.path.exists(pfade["ki_eintrag_py"]) and os.path.getsize(pfade["ki_eintrag_py"]) > 0:
            print(f" 🚀 [Gegenstück Helix 4 plotten]: Starte '{pfade['ki_eintrag_py']}'...")
            subprocess.Popen([sys.executable, pfade["ki_eintrag_py"]])
        else:
            print(f" ℹ️ [Gegenstück Helix 4]: '{pfade['ki_eintrag_py']}' ist aktuell noch leer (0 Bytes).")

    elif ziel_terminal == "h4":
        starte_helix_fenster("Helix 4 - Eintrag.py (Falstad-Python-Applet)", pfade["ki_eintrag_py"])
        print(" 📊 [Kreuz-Plot zu Helix 4]: Plotte Gegenstück Helix 2 (Codeheader.py & CSV)...")
        ch_inhalt = lese_datei(pfade["codeheader_py"])
        if ch_inhalt:
            print("-" * 80)
            print(ch_inhalt[:1200] + ("\n...[Codeheader.py gekürzt]..." if len(ch_inhalt) > 1200 else ""))
            print("-" * 80)
        plotte_csv_codeheader_uebersicht(starte_grafik=False)
        subprocess.Popen([sys.executable, _os.path.join(PROJEKT_BASIS, "CSV_Teil_B.py"), "--plot"])


# =====================================================================
# 4. DIE BEIDEN ABLETS (LESEN EXKLUSIV HELIX 5: ENERGIE_WERTE.PY / SLOT 2)
# =====================================================================
def stelle_beide_ablets_bereit(erzwinge_update=False):
    # Stellt beide Ablets bereit und wandelt komplexe Werte (+0j) via np.real() um.
    helfer = (
        "def _zu_reell(roh, fallback):\n"
        "    arr = np.asarray(roh if roh is not None else fallback)\n"
        "    if np.iscomplexobj(arr):\n"
        "        arr = np.real(arr)\n"
        "    arr = arr.astype(float).flatten()\n"
        "    return arr if arr.size > 0 else np.asarray(fallback, dtype=float)\n\n"
    )

    if erzwinge_update or not os.path.exists(ABLET_SPEKTRUM_PFAD):
        with open(ABLET_SPEKTRUM_PFAD, "w", encoding="utf-8") as f:
            f.write(
                "import sys\nimport numpy as np\nimport matplotlib.pyplot as plt\n"
                "from CSV_Teil_B import hole_aktive_pfade, lade_modul_sicher\n\n"
                + helfer +
                "pfade = hole_aktive_pfade()\n"
                "slot = pfade.get('letzter_befuellter_ki_slot') or pfade['energie_werte_py']\n"
                "quell_pfad = slot if '--slot2' in sys.argv else pfade['energie_werte_py']\n"
                "daten = lade_modul_sicher(quell_pfad)\n"
                "werte = _zu_reell(daten.get('ENERGIE_WERTE', daten.get('energie_werte')), [0.0])\n"
                "frequenzen = _zu_reell(daten.get('FREQUENZEN'), np.arange(len(werte)))\n"
                "x = frequenzen if len(frequenzen) == len(werte) else np.arange(len(werte))\n\n"
                "plt.figure(f'Ablet 1 - Spektrum Plot ({quell_pfad})', figsize=(8.5, 5))\n"
                "plt.plot(x, werte, 'o-', linewidth=1.8, label='ENERGIE_WERTE (Helix 5)')\n"
                "plt.title(f'Spektrum / Eigenwerte aus {quell_pfad}')\n"
                "plt.xlabel('Frequenz / Mode Index')\n"
                "plt.ylabel('Energie / Amplitude (reell)')\n"
                "plt.grid(True, alpha=0.4)\nplt.legend()\nplt.tight_layout()\nplt.show()\n"
            )

    if erzwinge_update or not os.path.exists(ABLET_PARAMETER_PFAD):
        with open(ABLET_PARAMETER_PFAD, "w", encoding="utf-8") as f:
            f.write(
                "import sys\nimport numpy as np\nimport matplotlib.pyplot as plt\n"
                "from matplotlib.widgets import Slider\n"
                "from CSV_Teil_B import hole_aktive_pfade, lade_modul_sicher\n\n"
                + helfer +
                "pfade = hole_aktive_pfade()\n"
                "slot = pfade.get('letzter_befuellter_ki_slot') or pfade['energie_werte_py']\n"
                "quell_pfad = slot if '--slot2' in sys.argv else pfade['energie_werte_py']\n"
                "daten = lade_modul_sicher(quell_pfad)\n"
                "basis_werte = _zu_reell(daten.get('ENERGIE_WERTE', daten.get('energie_werte')), [1.0, 2.0, 3.0])\n"
                "x = np.arange(len(basis_werte))\n\n"
                "fig, ax = plt.subplots(figsize=(8.5, 5.5))\n"
                "plt.subplots_adjust(bottom=0.28)\n"
                "fig.canvas.manager.set_window_title(f'Ablet 2 - Parameter-Test ({quell_pfad})')\n"
                "linie, = ax.plot(x, basis_werte, 's-', color='teal', label='Modifiziert')\n"
                "ax.plot(x, basis_werte, '--', color='gray', alpha=0.5, label='Referenz (Helix 5)')\n"
                "ax.set_title(f'Parameter-Sensitivitaet ({quell_pfad})')\n"
                "ax.grid(True, alpha=0.4)\nax.legend()\n"
                "s_skala = Slider(plt.axes([0.22, 0.14, 0.65, 0.03]), 'Base Scale', 0.1, 3.0, valinit=1.0)\n"
                "s_daempf = Slider(plt.axes([0.22, 0.08, 0.65, 0.03]), 'Damping', 0.0, 0.5, valinit=0.0)\n\n"
                "def update(_):\n"
                "    linie.set_ydata(basis_werte * s_skala.val * np.exp(-s_daempf.val * x))\n"
                "    ax.relim()\n    ax.autoscale_view()\n    fig.canvas.draw_idle()\n\n"
                "s_skala.on_changed(update)\ns_daempf.on_changed(update)\nplt.show()\n"
            )



# =====================================================================
# 5. TOOLBAT-PROGRAMMLISTE (FALSTAD-APPLETS: CODE-EINSICHT & EXE/START)
# =====================================================================
def lade_falstad_programmliste():
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    standard_liste = [
        {
            "name": "Aktives Falstad-Python-Applet (Helix 4: Eintrag.py)",
            "code_pfad": "Eintrag.py",
            "exe_oder_start": "Eintrag.py",
            "typ": "python",
        },
        {
            "name": "Falstad 2D-Membran / Ripple-Tank Referenz",
            "code_pfad": "Eintrag.py",
            "exe_oder_start": "https://www.falstad.com/membrane/",
            "typ": "web_oder_exe",
        },
    ]
    if os.path.exists(FALSTAD_LISTE_PFAD):
        try:
            with open(FALSTAD_LISTE_PFAD, "r", encoding="utf-8") as f:
                daten = json.load(f)
            if isinstance(daten, list) and daten:
                return daten
        except Exception:
            pass
    with open(FALSTAD_LISTE_PFAD, "w", encoding="utf-8") as f:
        json.dump(standard_liste, f, ensure_ascii=False, indent=2)
    return standard_liste


def verwalte_falstad_programmliste():
    """
    Toolbat-Programmliste für Falstad-Applets (jeweils mit Code-Einsicht in Helix / KI-Input
    sowie direktem Start von .py, .exe, .jar oder Web-Applet).
    """
    while True:
        cfg, _ = synchronisiere_helix_input_pfade()
        liste = lade_falstad_programmliste()
        print("\n" + "=" * 86)
        print(" 🕹️ TOOLBAT-PROGRAMMLISTE: FALSTAD-APPLETS (CODE-EINSICHT & EXE / PYTHON-START)")
        print("=" * 86)
        for idx, eintrag in enumerate(liste, start=1):
            c_pfad = eintrag.get("code_pfad", "")
            einsehen = cfg["helix_input_dateien"].get(c_pfad, False) if c_pfad else False
            print(
                f" [{idx}] {eintrag.get('name')}\n"
                f"     Code-Pfad: {c_pfad or '-'} (KI-einsehen={einsehen}) | Start/EXE: {eintrag.get('exe_oder_start')}"
            )
        print("-" * 86)
        print(" [Nummer] Applet wählen (Starten / Code in Helix / KI-einsehen umschalten)")
        print(" [N] Neues Falstad-Applet (Code-Datei & .exe/.jar/.py) in Liste eintragen | [ENTER] Zurück")
        wahl = input(" Auswahl: ").strip()
        if not wahl:
            break
        if wahl.lower() == "n":
            name = input(" Name des Falstad-Applets: ").strip()
            code_p = input(" Pfad zum Quellcode (.py / .java) für Code-Einsicht: ").strip().strip('"')
            exe_p = input(" Pfad zur .exe / .jar / .py oder URL zum Starten: ").strip().strip('"')
            if name:
                liste.append({
                    "name": name,
                    "code_pfad": code_p,
                    "exe_oder_start": exe_p,
                    "typ": "benutzerdefiniert",
                })
                with open(FALSTAD_LISTE_PFAD, "w", encoding="utf-8") as f:
                    json.dump(liste, f, ensure_ascii=False, indent=2)
        elif wahl.isdigit() and 1 <= int(wahl) <= len(liste):
            ziel = liste[int(wahl) - 1]
            akt = input(" Aktion: [S]tarten (EXE/Py/URL) | [C]ode in Helix öffnen | [E]insehen für KI umschalten: ").strip().lower()
            start_ziel = ziel.get("exe_oder_start", "")
            code_ziel = ziel.get("code_pfad", "")
            if akt == "s" and start_ziel:
                if start_ziel.startswith("http"):
                    os.startfile(start_ziel) if hasattr(os, "startfile") else subprocess.Popen(["xdg-open", start_ziel])
                elif start_ziel.lower().endswith(".py"):
                    subprocess.Popen([sys.executable, start_ziel])
                elif start_ziel.lower().endswith(".jar"):
                    subprocess.Popen(["java", "-jar", start_ziel])
                elif os.path.exists(start_ziel):
                    subprocess.Popen([start_ziel], shell=True)
                else:
                    print(f" Startziel '{start_ziel}' noch nicht vorhanden.")
            elif akt == "c" and code_ziel:
                starte_helix_fenster(f"Falstad Code - {ziel.get('name')}", code_ziel)
            elif akt == "e" and code_ziel:
                cfg["helix_input_dateien"][code_ziel] = not cfg["helix_input_dateien"].get(code_ziel, False)
                speichere_arbeitsbereich_config(cfg)
                print(f" -> '{code_ziel}' steht für die nächste KI jetzt auf einsehen = {cfg['helix_input_dateien'][code_ziel]}.")


# =====================================================================
# 6. EMPFEHLUNG 3: ERROR-REPORTING-SCHREIBER & SELF-HEALING
# =====================================================================
def protokolliere_error_report(zieldatei, versuch, stderr_text):
    """Error-Reporting-Schreiber: Sichert jeden abgefangenen Traceback lokal als JSON-Protokoll."""
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    bisher = []
    if os.path.exists(ERROR_REPORT_PFAD):
        try:
            with open(ERROR_REPORT_PFAD, "r", encoding="utf-8") as f:
                bisher = json.load(f)
        except Exception:
            bisher = []
    bisher.append({
        "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
        "datei": zieldatei,
        "versuch": versuch,
        "traceback": stderr_text[-4000:],
    })
    with open(ERROR_REPORT_PFAD, "w", encoding="utf-8") as f:
        json.dump(bisher[-50:], f, ensure_ascii=False, indent=2)


def empfehlung_3_self_healing(zieldatei):
    """Prueft und repariert Eintrag.py, alle KI-Eintrag1..N.py und KI-Rechnung.py."""
    if not os.path.exists(zieldatei):
        open(zieldatei, "w", encoding="utf-8").close()

    inhalt = lese_datei(zieldatei)
    datei_basis = os.path.basename(zieldatei)
    ist_ki_slot = (
        datei_basis.startswith("KI-Eintrag") and datei_basis.endswith(".py")
    )
    ist_zitatfrei_slot = (datei_basis == "Eintrag.py" or ist_ki_slot)

    if inhalt == "" or inhalt.strip() == "":
        if inhalt != "":
            open(zieldatei, "w", encoding="utf-8").close()
        py_compile.compile(zieldatei, doraise=True)
        print(f" [Slot bereit]: '{zieldatei}' ist leer (0 Bytes) & compilierbar.")
        return True

    if ist_zitatfrei_slot and (chr(34)*3 in inhalt or chr(39)*3 in inhalt):
        inhalt = bereinige_code(inhalt, verbiete_zitate=True)
        with open(zieldatei, "w", encoding="utf-8") as f:
            f.write(inhalt + "\n")

    for versuch in range(1, MAX_REPARATUR_VERSUCHE + 1):
        aufruf = [sys.executable, zieldatei]
        if datei_basis == "Eintrag.py":
            aufruf.append("--selftest")

        try:
            lauf = subprocess.run(
                aufruf, capture_output=True, text=True, timeout=25
            )
            returncode = lauf.returncode
            stdout_txt = lauf.stdout or ""
            stderr_txt = lauf.stderr or ""
        except subprocess.TimeoutExpired:
            returncode = 1
            stdout_txt = ""
            stderr_txt = "TimeoutExpired im --selftest Modus (GUI blockiert)."

        if stdout_txt:
            print(f"\n--- AUSGABE ({zieldatei}) ---\n{stdout_txt.strip()[:500]}")
        if returncode == 0 and not stderr_txt:
            print(f" [Self-Healing OK]: '{zieldatei}' laeuft fehlerfrei!")
            return True

        protokolliere_error_report(zieldatei, versuch, stderr_txt)
        print(f" [Reparatur {versuch}/{MAX_REPARATUR_VERSUCHE} fuer {zieldatei}]")
        ki_nr = erhoehe_ki_schritt_zaehler()
        gefilterter_kontext, kb = baue_gefilterten_kontext_und_kb("verweilen")
        zitat_tabu = f"{chr(34)*3} oder {chr(39)*3}"

        zusatz_regeln = ""
        if ist_zitatfrei_slot:
            zusatz_regeln = (
                f"- KEINE Zitat-Bloecke ({zitat_tabu}), nur '#' Kommentare!\n"
                f"- Behalte oben '{LEITSATZ_KI_EINTRAG}' bei.\n"
                f"- KEINE Vorgaben fuer 'ENERGIE_WERTE' definieren.\n"
            )

        fix_prompt = (
            f"{SYSTEMWISSEN_STAMMBAUM_UND_TOOLBAR}\n"
            f"Repariere den Fehler in '{zieldatei}'.\n"
            f"{zusatz_regeln}"
            f"- Gib NUR ausfuehrbaren Python-Code zurueck.\n\n"
            f"=== KONTEXT ({kb} KB) ===\n{gefilterter_kontext[:7000]}\n\n"
            f"=== CODE IN {zieldatei} ===\n{lese_datei(zieldatei)}\n\n"
            f"=== TRACEBACK ===\n{stderr_txt}"
        )
        repariert = bereinige_code(
            frage_ki(fix_prompt, als_json=False), verbiete_zitate=ist_zitatfrei_slot
        )
        if repariert:
            if ist_zitatfrei_slot and LEITSATZ_KI_EINTRAG not in repariert:
                repariert = f"{LEITSATZ_KI_EINTRAG}\n\n{repariert}"
            with open(zieldatei, "w", encoding="utf-8") as f:
                f.write(repariert + "\n")

    return False



# =====================================================================
# 7. GEMEINSAME KI-FOLGEENTSCHEIDUNGEN (CSV, EINZEL-PDF & 3.-KI-REGEL)
# =====================================================================
def verarbeite_ki_folge_entscheidungen(
    ki_nr, daten, bezugs_datei=None, auto_lauf=False
):
    """Setzt Applet-Wechsel, CSV-Updates, Sichtbarkeit & 3.-KI-Regel um."""
    cfg, pfade = synchronisiere_helix_input_pfade()
    schalter = lade_quellen_schalter(pfade)
    basis_dir = os.path.dirname(os.path.abspath(__file__))
    auto_skript = os.path.join(basis_dir, "auto-Toolbat_Physik.py")

    # 1. Dynamischer Applet-Wechsel durch jede KI moeglich:
    neues_applet = str(daten.get("gewaehltes_applet", "")).strip()
    if neues_applet:
        aktiviere_applet_in_eintrag(neues_applet)
    _verz = daten.get('stammbaum_verzweigungen', [])
    if isinstance(_verz, list) and _verz:
        _m_akt, _ = hole_aktiven_knoten_kontext()
        trage_verzweigungen_in_stammbaum_ein(_verz, bezugs_merker=_m_akt)

    # 2. 2. Link zur Arbeit im Stammbaum ergaenzen:
    zweiter_link = str(daten.get("link_zur_arbeit_ergaenzung", "")).strip()
    if zweiter_link:
        ergaenze_zweiter_link_im_stammbaum(
            cfg.get("letzter_auto_knoten", ""), zweiter_link
        )

    # 3. Codeheader-Freigabe & Teil-A-Ergaenzung:
    empf_str = str(daten.get("toolbat_empfehlung", ""))
    if "codeheader" in empf_str.lower() or daten.get("codeheader_beantragen", False):
        schalter["codeheader_beantragt"] = True
        speichere_quellen_schalter(schalter, pfade)
        cfg = lade_arbeitsbereich_config()
        cfg["codeheader_beantragt"] = True
        speichere_arbeitsbereich_config(cfg)

    if daten.get("codeheader_teil_a_ergaenzung"):
        haenge_entwurf_an_codeheader_teil_a_an(
            pfade, daten["codeheader_teil_a_ergaenzung"]
        )

    # 4. Neue Zitate in CSV sichern & optionales Einzel-PDF umschalten:
    neue_zitate = daten.get("neue_zitate_fuer_csv", [])
    if isinstance(neue_zitate, str) and neue_zitate.strip():
        neue_zitate = [neue_zitate.strip()]
    if isinstance(neue_zitate, list):
        for z in neue_zitate:
            if str(z).strip():
                aktualisiere_oder_erweitere_zitat_in_csv(str(z).strip())

    naechstes_pdf = str(daten.get("naechstes_pdf_aus_csv_link", "")).strip()
    if naechstes_pdf:
        erfolg, _ = setze_aktives_pdf_per_link_oder_merker(naechstes_pdf)
        if erfolg:
            kompiliere_csv_teil_b()

    # 5. Sichtbarkeit ('einsehen') fuer naechste KI steuern:
    if daten.get("code_einsehen_fuer_naechste_ki") is False and bezugs_datei:
        if os.path.basename(bezugs_datei) != "Eintrag.py":
            cfg = lade_arbeitsbereich_config()
            cfg["helix_input_dateien"][bezugs_datei] = False
            speichere_arbeitsbereich_config(cfg)
            print(f" [Sichtbarkeit]: '{bezugs_datei}' auf einsehen=False gesetzt.")

    # 6. Empfehlung fuer auto-Toolbat_Physik mit pdf_vermerken = False:
    if daten.get("empfehle_auto_physiktoolbar", False):
        ausfuehren = True
        if not auto_lauf:
            ust = input(
                " Jetzt 'auto-Toolbat_Physik.py --pdf-false' starten? [j/n]: "
            ).strip().lower()
            ausfuehren = (ust == "j")
        if ausfuehren:
            cfg = lade_arbeitsbereich_config()
            cfg["pdf_vermerken_status"] = False
            speichere_arbeitsbereich_config(cfg)
            if not auto_lauf:
                subprocess.run([sys.executable, auto_skript, "--pdf-false"])

    # 7. Ab 3. KI (ki_nr >= 3): Ruecksprung auf Kette KI 1 <-> KI 2:
    if bool(daten.get("wechsel_zurueck_auf_ki1_ki2_kette", False)):
        if ki_nr < 3:
            print(f" [3.-KI-Schutz]: KI #{ki_nr} bleibt auf verweilen=True.")
        else:
            empf_pdf = bool(daten.get("ruecksprung_pdf_kennen", True))
            grund = str(daten.get("datenstamm_empfehlung_fuer_auto", "")).strip()
            if auto_lauf:
                gewaehlt_pdf = empf_pdf
                starte_rueck = True
            else:
                print(
                    f"\n [KI #{ki_nr}]: Empfiehlt Auto-Ruecksprung "
                    f"(pdf_kennen={empf_pdf}, verweilen=False) | Ziel: {grund}"
                )
                w = input(
                    " [1] pdf=True | [2] pdf=False | [ENTER] Bleiben: "
                ).strip()
                starte_rueck = w in ["1", "2"]
                gewaehlt_pdf = (w == "1")

            if starte_rueck:
                cfg = lade_arbeitsbereich_config()
                cfg["verweilen_status"] = False
                cfg["pdf_vermerken_status"] = gewaehlt_pdf
                cfg["ruecksprung_auto_angefordert"] = True
                cfg["ruecksprung_pdf_kennen"] = gewaehlt_pdf
                cfg["ruecksprung_suchfokus"] = grund
                speichere_arbeitsbereich_config(cfg)
                erstelle_neuen_notizordner_im_aktiven_fragenordner()
                flag = "--pdf-true" if gewaehlt_pdf else "--pdf-false"
                subprocess.run([sys.executable, auto_skript, flag])



# =====================================================================
# 8. EMPFEHLUNG 1: FALSTAD-PYTHON-APPLET + KANTEN/TEXTUREN & REITER/WERTE
# =====================================================================
def empfehlung_1_datenstamm_und_screenshot(auto_lauf=False, auto_hinweis=""):
    """
    Zieht 1920x1080-Vollbild aus dem geschuetzten Eintrag.py, schreibt den
    generierten KI-Code in den naechsten freien KI-EintragN.py Slot und legt
    sofort KI-Eintrag(N+1).py leer an (im auto_lauf komplett ohne Stopp).
    """
    from Screenshot import (
        AKTUELLER_SCREENSHOT,
        erfasse_screenshot_automatisch,
        erfasse_win_shift_s_screenshot,
    )

    cfg, pfade = synchronisiere_helix_input_pfade()
    merker, knoten = hole_aktiven_knoten_kontext()
    kontext_text, kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")

    geschuetzt_applet = pfade["ki_eintrag_py"]
    ziel_slot = pfade["ki_eintrag2_py"]
    verfuegbare_applets = liste_verfuegbare_applets()
    aktives_applet = cfg.get("aktives_applet_name", "Eintrag.py")

    print(f"\n--- [EMPFEHLUNG 1] VOLLBILD -> {ziel_slot} (Applet: {aktives_applet}) ---")

    if auto_lauf:
        ok, archiv_png, info = erfasse_screenshot_automatisch(False)
        zusatz = auto_hinweis
    else:
        wahl = input(
            " Bildquelle: [ENTER]=Auto-Vollbild (1920x1080) | "
            "[W]=Win+Shift+S | oder Bildpfad: "
        ).strip().strip('"')
        if wahl == "":
            ok, archiv_png, info = erfasse_screenshot_automatisch(False)
        elif wahl.lower() == "w":
            ok, archiv_png, info = erfasse_win_shift_s_screenshot()
        elif os.path.exists(wahl):
            ok, archiv_png, info = True, wahl.replace("\\", "/"), "Bilddatei"
        else:
            ok, archiv_png, info = False, "", f"Kein Bild ({wahl})"
        zusatz = input(" Optionaler Analyse-Hinweis (oder [ENTER]): ").strip()

    verwendetes_png = ""
    if ok and os.path.exists(archiv_png):
        verwendetes_png = archiv_png
        print(f" Screenshot erfasst ({info}) -> {archiv_png}")
    elif os.path.exists(AKTUELLER_SCREENSHOT):
        verwendetes_png = AKTUELLER_SCREENSHOT
        print(f" Nutze Puffer: {AKTUELLER_SCREENSHOT}")

    applet_quelltext = lese_datei(geschuetzt_applet)[:6000]
    ki_nr = erhoehe_ki_schritt_zaehler()
    zitat_tabu = f"{chr(34)*3} oder {chr(39)*3}"

    prompt = (
        f"{SYSTEMWISSEN_STAMMBAUM_UND_TOOLBAR}\n"
        f"[KI #{ki_nr} | Empfehlung 1 -> {ziel_slot} | "
        f"Aktives Applet in Eintrag.py: {aktives_applet}]\n"
        f"Verfuegbare Applets in Applets/: {verfuegbare_applets}\n\n"
        f"Aufgabe:\n"
        f"Analysiere das 1920x1080-Vollbild ('{verwendetes_png}') von "
        f"'{geschuetzt_applet}' und extrahiere optische Kanten/Texturen sowie "
        f"alle sichtbaren Regler- und Parameterwerte.\n\n"
        f"STRENGE REGELN FUER '{ziel_slot}':\n"
        f"1. KEINE Zitat-Bloecke ({zitat_tabu}), nur '#' Kommentare!\n"
        f"2. Zeile 1 exakt: {LEITSATZ_KI_EINTRAG}\n"
        f"3. KEIN plt.show() und KEIN GUI-Fenster oeffnen!\n"
        f"4. Definiere STAMMBAUM_KNOTEN_MERKER = '{merker}', "
        f"SCREENSHOT_ARCHIV_PFAD = '{verwendetes_png}', "
        f"KANTEN_UND_TEXTUREN = {{...}}, REITER_WERTE_DATENSTAMM = {{...}}, "
        f"TOOLBAT_EMPFEHLUNG = '...'.\n"
        f"5. Unter if __name__ == '__main__': kurze print()-Ausgabe.\n\n"
        f"Antworte als JSON-Objekt mit:\n"
        f"- 'python_code_ohne_zitate': Vollstaendiger Code fuer '{ziel_slot}'\n"
        f"- 'toolbat_empfehlung': Naechster Schritt (z.B. Empfehlung 2 / Codeheader.py)\n"
        f"- 'gewaehltes_applet': Dateiname aus {verfuegbare_applets}, falls das "
        f"Applet in Eintrag.py gewechselt werden soll, sonst 'behalten'\n"
        f"- 'kurz_notiz': Zusammenfassung fuer Notizdokument.py\n"
        f"- 'code_einsehen_fuer_naechste_ki': true (damit Empfehlung 2 es sieht)\n"
        f"- 'link_zur_arbeit_ergaenzung': Optionaler 2. Link (sonst '')\n"
        f"- 'neue_zitate_fuer_csv': Optionale Zitate (sonst [])\n\n"
        f"=== GESCHUETZTER APPLET-CODE ({geschuetzt_applet}) ===\n"
        f"{applet_quelltext}\n\n"
        f"=== STAMMBAUMKNOTEN ({merker}) ===\n"
        f"{json.dumps(knoten, ensure_ascii=False, indent=2)}\n\n"
        f"=== KONTEXT ({kb} KB) ===\n{kontext_text[:7000]}\n\n"
        f"Fokus/Empfehlung: {zusatz}"
    )

    inhalte = [prompt]
    if verwendetes_png and os.path.exists(verwendetes_png):
        with open(verwendetes_png, "rb") as f:
            bild_bytes = f.read()
        mime = (
            "image/png"
            if verwendetes_png.lower().endswith(".png")
            else "image/jpeg"
        )
        inhalte.append(types.Part.from_bytes(data=bild_bytes, mime_type=mime))

    roh_json = frage_ki(inhalte, als_json=True)
    try:
        daten = json.loads(roh_json)
        if isinstance(daten, list):
            daten = daten[0] if (daten and isinstance(daten[0], dict)) else {}
        if not isinstance(daten, dict):
            daten = {}
    except Exception:
        print(" Fehler: Konnte JSON aus Empfehlung 1 nicht lesen.")
        return {}

    reiner_code = bereinige_code(
        daten.get("python_code_ohne_zitate", ""), verbiete_zitate=True
    )
    empfehlung = str(
        daten.get("toolbat_empfehlung", "Empfehlung 2 (KI-Rechnung.py)")
    )
    kurz_notiz = str(
        daten.get("kurz_notiz", f"Vollbild {verwendetes_png} ausgewertet.")
    )

    if reiner_code:
        if LEITSATZ_KI_EINTRAG not in reiner_code:
            reiner_code = f"{LEITSATZ_KI_EINTRAG}\n\n{reiner_code}"
        with open(ziel_slot, "w", encoding="utf-8") as f:
            f.write(reiner_code + "\n")

        cfg = lade_arbeitsbereich_config()
        cfg["helix_input_dateien"][ziel_slot] = True
        speichere_arbeitsbereich_config(cfg)
        empfehlung_3_self_healing(ziel_slot)
        neue_pfade = hole_aktive_pfade()
        print(f" -> Naechster leerer Slot bereit: {neue_pfade['ki_eintrag2_py']}")

    haenge_frage_und_notiz_an(
        frage_text="",
        ki_schritt=ki_nr,
        neue_notiz=f"[Empfehlung 1 | {verwendetes_png} -> {ziel_slot}]: {kurz_notiz}",
        pdf_kennen=cfg.get("pdf_vermerken_status", True),
        toolbat_empfehlung=empfehlung,
        stammbaum_knoten=merker,
    )
    kompiliere_csv_teil_b(
        pdf_kennen_ueberschreibung=cfg.get("pdf_vermerken_status", True),
        toolbat_status=empfehlung,
    )
    if daten.get("code_einsehen_fuer_naechste_ki") is None:
        daten["code_einsehen_fuer_naechste_ki"] = True
    verarbeite_ki_folge_entscheidungen(
        ki_nr, daten, bezugs_datei=ziel_slot, auto_lauf=auto_lauf
    )
    return daten






# =====================================================================
# 9. EMPFEHLUNG 2: HELIX 6 (KI-RECHNUNG.PY) -> HELIX 5 (ENERGIE_WERTE.PY) + ABLETS
# =====================================================================
def empfehlung_2_ki_rechnung_und_ablets(auto_lauf=False, auto_hinweis=""):
    """
    Schreibt KI-Rechnung.py (Helix 6), erzeugt energie_werte.py (Helix 5)
    und laeuft bei auto_lauf=True komplett ohne Zwischenstopp durch.
    """
    cfg, pfade = synchronisiere_helix_input_pfade()
    merker, knoten = hole_aktiven_knoten_kontext()
    kontext_text, kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    codeheader_vorbereitung = lese_datei(pfade["codeheader_py"])[:6000]
    verfuegbare_applets = liste_verfuegbare_applets()
    aktives_applet = cfg.get("aktives_applet_name", "Eintrag.py")

    if auto_lauf:
        rechen_fokus = auto_hinweis
    else:
        rechen_fokus = input(
            "\nBerechnungs-Wunsch fuer KI-Rechnung.py (oder [ENTER]): "
        ).strip()

    ki_nr = erhoehe_ki_schritt_zaehler()
    print(f"\n--- [EMPFEHLUNG 2 | KI #{ki_nr}] RECHNUNG -> {pfade['ki_rechnung_py']} ---")

    prompt = (
        f"{SYSTEMWISSEN_STAMMBAUM_UND_TOOLBAR}\n"
        f"[KI #{ki_nr} in Toolbat_Physik | 3.-KI-Freigabe: {ki_nr >= 3}]\n"
        f"Aktives Applet in Eintrag.py: {aktives_applet} | "
        f"Verfuegbare Applets: {verfuegbare_applets}\n\n"
        f"Aufgabe (Empfehlung 2):\n"
        f"Entwickle fuer '{pfade['ki_rechnung_py']}' ein numerisches "
        f"Python-Physikprogramm (NumPy/SciPy) passend zum Kontext, "
        f"Stammbaumknoten '{merker}', Codeheader Teil A und den "
        f"ausgewerteten Applet-Werten.\n\n"
        f"PFLICHT FUER '{pfade['ki_rechnung_py']}':\n"
        f"1. Berechne die physikalischen Groessen/Eigenwerte/Moden.\n"
        f"2. Schreibe beim Lauf automatisch '{pfade['energie_werte_py']}' (reelle floats via float(np.real(x)), KEINE +0j complex!) mit:\n"
        f"   STAMMBAUM_KNOTEN_MERKER = '{merker}'\n"
        f"   ENERGIE_WERTE = [...]   # Liste aus floats\n"
        f"   energie_werte = ENERGIE_WERTE\n"
        f"   FREQUENZEN = [...]      # Liste aus floats\n"
        f"   PARAMETER_STEMPEL = {{...}}\n"
        f"3. Kurze print()-Ausgabe, KEIN blockierendes Plot-Fenster!\n\n"
        f"Antworte als JSON-Objekt mit:\n"
        f"- 'ki_rechnung_code': Vollstaendiger Python-Code\n"
        f"- 'empfohlenes_ablet': '{ABLET_SPEKTRUM_PFAD}' oder '{ABLET_PARAMETER_PFAD}'\n"
        f"- 'gewaehltes_applet': Dateiname aus {verfuegbare_applets}, falls "
        f"Eintrag.py geaendert werden soll, sonst 'behalten'\n"
        f"- 'toolbat_empfehlung': Empfehlung fuer den weiteren Verlauf\n"
        f"- 'code_einsehen_fuer_naechste_ki': false (spart KB) oder true\n"
        f"- 'naechstes_pdf_aus_csv_link': Optionaler CSV-Link/Merker (sonst '')\n"
        f"- 'neue_zitate_fuer_csv': Optionale Zitate (sonst [])\n"
        f"- 'codeheader_teil_a_ergaenzung': Optionale Ergaenzung (sonst '')\n"
        f"- 'empfehle_auto_physiktoolbar': true oder false\n"
        f"- 'wechsel_zurueck_auf_ki1_ki2_kette': NUR ab KI #3 ({ki_nr >= 3}) "
        f"true fuer neuen Auto-Suchlauf (verweilen=false), sonst false\n"
        f"- 'ruecksprung_pdf_kennen': true oder false (falls Ruecksprung true)\n"
        f"- 'datenstamm_empfehlung_fuer_auto': Suchziel bei Ruecksprung (sonst '')\n"
        f"- 'will_resuemee_schreiben': true, falls jetzt Resuemee sinnvoll ist, sonst false\n"
        f"- 'rechen_notiz': Kurzfassung fuer Notizdokument.py\n\n"
        f"=== STAMMBAUMKNOTEN ({merker}) ===\n"
        f"{json.dumps(knoten, ensure_ascii=False, indent=2)}\n\n"
        f"=== CODEHEADER TEIL A ===\n{codeheader_vorbereitung}\n\n"
        f"=== KONTEXT ({kb} KB) ===\n{kontext_text[:10000]}\n\n"
        f"Fokus: {rechen_fokus}"
    )

    roh_json = frage_ki(prompt, als_json=True, temperatur=0.2)
    try:
        daten = json.loads(roh_json)
        if isinstance(daten, list):
            daten = daten[0] if (daten and isinstance(daten[0], dict)) else {}
        if not isinstance(daten, dict):
            daten = {}
    except Exception:
        print(" Fehler: Konnte JSON aus Empfehlung 2 nicht lesen.")
        return {}

    rechen_code = bereinige_code(
        daten.get("ki_rechnung_code", ""), verbiete_zitate=False
    )
    empf_ablet = str(daten.get("empfohlenes_ablet", ABLET_SPEKTRUM_PFAD))
    rechen_notiz = str(daten.get("rechen_notiz", "KI-Rechnung ausgefuehrt."))

    if not rechen_code:
        print(" Kein Rechen-Code erhalten.")
        return daten

    os.makedirs(os.path.dirname(pfade["ki_rechnung_py"]) or ".", exist_ok=True)
    with open(pfade["ki_rechnung_py"], "w", encoding="utf-8") as f:
        f.write(rechen_code + "\n")

    erfolg = empfehlung_3_self_healing(pfade["ki_rechnung_py"])
    stelle_beide_ablets_bereit(erzwinge_update=True)

    status_text = daten.get("toolbat_empfehlung") or (
        f"Snapshot bereit ({empf_ablet})" if erfolg else "Pruefung Helix 6"
    )
    haenge_frage_und_notiz_an(
        frage_text="",
        ki_schritt=ki_nr,
        neue_notiz=f"[Empfehlung 2 -> energie_werte.py]: {rechen_notiz}",
        pdf_kennen=cfg.get("pdf_vermerken_status", True),
        toolbat_empfehlung=str(status_text),
        stammbaum_knoten=merker,
    )
    kompiliere_csv_teil_b(
        pdf_kennen_ueberschreibung=cfg.get("pdf_vermerken_status", True),
        toolbat_status=str(status_text),
    )

    if erfolg:
        if auto_lauf:
            print(f" [Snapshot bereit]: '{pfade['energie_werte_py']}' -> {empf_ablet}")
        else:
            auswahl = input(
                " Oeffnen: [1] Spektrum | [2] Parameter | [5] Helix 5 | "
                "[6] Helix 6 | [ENTER] Weiter: "
            ).strip().lower()
            if auswahl == "1":
                subprocess.Popen([sys.executable, ABLET_SPEKTRUM_PFAD])
            elif auswahl == "2":
                subprocess.Popen([sys.executable, ABLET_PARAMETER_PFAD])
            elif auswahl == "5":
                starte_helix_fenster("Helix 5", pfade["energie_werte_py"])
            elif auswahl == "6":
                starte_helix_fenster("Helix 6", pfade["ki_rechnung_py"])

    verarbeite_ki_folge_entscheidungen(
        ki_nr, daten, bezugs_datei=pfade["ki_rechnung_py"], auto_lauf=auto_lauf
    )
    return daten



# =====================================================================
# 10. KONTEXT-FILTER, HELIX-INPUTS & LEERES KI-EINTRAG2.PY (KOMPATIBEL)
# =====================================================================
def verwalte_kontext_integer_und_notizmodus():
    """Steuert per Integer die Anzahl der letzten Fragen und den Modus ('alle' vs. 'letzte' Notiz)."""
    cfg = lade_arbeitsbereich_config()
    _, aktuelle_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    print(
        f"\n--- KONTEXTFELD-STEUERUNG (Aktuell: {cfg.get('kontext_anzahl_fragen', 3)} letzte Fragen | "
        f"Notiz-Modus: '{cfg.get('kontext_notiz_modus', 'letzte')}' | Größe: {aktuelle_kb} KB) ---"
    )
    anzahl_str = input(" Wie viele der letzten Fragen laden (Integer, z.B. 1, 3, 5 oder [ENTER]): ").strip()
    if anzahl_str.isdigit():
        cfg["kontext_anzahl_fragen"] = int(anzahl_str)

    modus_str = input(" Notizdokument-Auswahl pro gewählter Frage – [A]lle oder [L]etzte Notiz? [A/L/ENTER]: ").strip().lower()
    if modus_str == "a":
        cfg["kontext_notiz_modus"] = "alle"
    elif modus_str == "l":
        cfg["kontext_notiz_modus"] = "letzte"

    speichere_arbeitsbereich_config(cfg)
    _, neue_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    print(f" ✅ Gespeichert! Neue Kontextfeld-Größe: {neue_kb} KB.")


def verwalte_beliebige_helix_inputs():
    """Verwaltet beliebig viele Helix-Terminals im KI-Input mit eigenem 'einsehen = True / False'."""
    while True:
        cfg, _ = synchronisiere_helix_input_pfade()
        input_map = cfg["helix_input_dateien"]
        datei_liste = list(input_map.keys())
        _, kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")

        print("\n" + "-" * 80)
        print(f" HELIX-TERMINALS IM KI-INPUT VERWALTEN (Aktiver Gesamt-Kontext: {kb} KB)")
        print("-" * 80)
        for idx, pfad in enumerate(datei_liste, start=1):
            status = "einsehen = True " if input_map[pfad] else "einsehen = False"
            groesse = os.path.getsize(pfad) if os.path.exists(pfad) else 0
            print(f"   [{idx}] {status} | {pfad} ({groesse} Bytes)")
        print("   [N] Beliebiges weiteres Helix-Terminal (.py Datei) hinzufügen & optional in hx öffnen")
        print("   [ENTER] Zurück")

        wahl = input(" Nummer zum Umschalten (True/False), [N]eu oder [ENTER]: ").strip()
        if not wahl:
            break
        if wahl.lower() == "n":
            neuer_pfad = input(" Dateiname für neues Helix-Terminal (z.B. Zusatz_Modell.py): ").strip()
            if neuer_pfad:
                if not os.path.exists(neuer_pfad):
                    open(neuer_pfad, "w", encoding="utf-8").close()
                input_map[neuer_pfad] = True
                speichere_arbeitsbereich_config(cfg)
                if input(f" '{neuer_pfad}' sofort in Helix öffnen? [j/n]: ").strip().lower() == "j":
                    starte_helix_fenster(f"Helix Zusatz - {neuer_pfad}", neuer_pfad)
        elif wahl.isdigit() and 1 <= int(wahl) <= len(datei_liste):
            ziel = datei_liste[int(wahl) - 1]
            input_map[ziel] = not input_map[ziel]
            speichere_arbeitsbereich_config(cfg)


def abfrage_leeres_ki_eintrag2():
    """Zeigt das geschuetzte Eintrag.py sowie alle nummerierten KI-Eintrag1..N.py."""
    cfg, pfade = synchronisiere_helix_input_pfade()
    alle_slots = pfade.get("alle_ki_slots", [pfade["ki_eintrag2_py"]])

    print("\n--- UEBERSICHT: EINTRAG.PY & NUMMERIERTE KI-EINTRAG-SLOTS ---")
    gr_applet = os.path.getsize(pfade["ki_eintrag_py"])
    print(f" [A] {pfade['ki_eintrag_py']} (Geschuetztes Applet | {gr_applet} Bytes)")
    for idx, s_name in enumerate(alle_slots, start=1):
        gr = os.path.getsize(s_name) if os.path.exists(s_name) else 0
        eins = cfg["helix_input_dateien"].get(s_name, False)
        status = "LEER (bereit fuer naechsten Lauf)" if gr == 0 else f"{gr} Bytes"
        print(f" [{idx}] {s_name} | {status} | einsehen={eins}")

    wahl = input(
        " Nummer in Helix oeffnen, [A]pplet oeffnen oder [ENTER] Zurueck: "
    ).strip().lower()
    if wahl == "a":
        starte_helix_fenster("Helix 4 - Eintrag.py", pfade["ki_eintrag_py"])
    elif wahl.isdigit() and 1 <= int(wahl) <= len(alle_slots):
        ziel = alle_slots[int(wahl) - 1]
        starte_helix_fenster(f"KI-Slot - {ziel}", ziel)



def zeige_reiter_werte_kopfzeile(pfade):
    """Zeigt den aktuellen Werte-Datenstamm aus dem letzten KI-EintragN.py."""
    kandidat = pfade.get("letzter_befuellter_ki_slot") or pfade["ki_eintrag_py"]
    daten = lade_modul_sicher(kandidat)
    reiter = daten.get("REITER_WERTE_DATENSTAMM")
    if reiter:
        kurz = json.dumps(reiter, ensure_ascii=False)[:155]
        print(f" [Werte in {kandidat}]: {kurz}")




# =====================================================================
# 11. INTERAKTIVE HAUPT-TOOLBAR (TOOLBAT_PHYSIK.PY)
# =====================================================================
def liste_verfuegbare_applets():
    """Liefert alle vorbereiteten Python-Applets im Ordner Applets/."""
    import shutil
    os.makedirs("Applets", exist_ok=True)
    dateien = sorted([
        d for d in os.listdir("Applets")
        if d.lower().endswith(".py") and not d.startswith("_")
    ])
    if not dateien and os.path.exists("Eintrag.py") and os.path.getsize("Eintrag.py") > 0:
        shutil.copy2("Eintrag.py", os.path.join("Applets", "standard_applet.py"))
        dateien = ["standard_applet.py"]
    return dateien


def aktiviere_applet_in_eintrag(applet_wunsch):
    """Kopiert das von der KI gewaehlte Applet aus Applets/ nach Eintrag.py."""
    import shutil
    wunsch = str(applet_wunsch or "").strip()
    if not wunsch or wunsch.lower() in ["behalten", "keines", "none", "eintrag.py"]:
        return False, ""

    verfuegbar = liste_verfuegbare_applets()
    basis = os.path.basename(wunsch)
    kandidat = ""
    for d in verfuegbar:
        if d.lower() == basis.lower() or d.lower() == f"{basis.lower()}.py":
            kandidat = d
            break
    if not kandidat:
        for d in verfuegbar:
            stamm = os.path.splitext(d)[0].lower()
            if stamm in basis.lower() or basis.lower() in stamm:
                kandidat = d
                break

    if not kandidat:
        return False, ""

    quell_pfad = os.path.join("Applets", kandidat)
    shutil.copy2(quell_pfad, "Eintrag.py")
    cfg = lade_arbeitsbereich_config()
    cfg["aktives_applet_name"] = kandidat
    cfg.setdefault("helix_input_dateien", {})["Eintrag.py"] = True
    speichere_arbeitsbereich_config(cfg)
    print(f" [KI-Applet-Auswahl]: 'Applets/{kandidat}' -> aktiv in 'Eintrag.py'.")
    return True, kandidat


def fuehre_toolbat_nahtlos_aus(ki2_daten=None):
    # Respektiert ['keine'] ohne Rechenzwang; fuehrt sonst Empfehlung 1/2 nahtlos aus.
    cfg, _ = synchronisiere_helix_input_pfade()
    daten_in = dict(ki2_daten or {})
    empf = str(
        daten_in.get("toolbat_empfehlung")
        or cfg.get("letzte_auto_toolbat_empfehlung")
        or "Eintrag.py -> Empfehlung 1 & Empfehlung 2"
    ).strip()

    applet_wahl = str(daten_in.get("gewaehltes_applet", "")).strip()
    if applet_wahl:
        aktiviere_applet_in_eintrag(applet_wahl)

    roh = daten_in.get("toolbat_auto_schritte")
    if roh is None:
        roh = cfg.get("letzte_auto_schritte", [])
    if isinstance(roh, str):
        roh = [roh]
    schritte = [str(s).lower().strip() for s in (roh or []) if str(s).strip()]

    if any(s in ["keine", "keiner", "none", "nichts", "cockpit", "false"] for s in schritte):
        print(f"\n[Nahtlos-Uebergang]: Keine Sofort-Rechnung ({empf}) -> direkt ins Cockpit.")
        return daten_in

    empf_low = empf.lower()
    if schritte:
        mache_1 = any(k in s for s in schritte for k in ["1", "screenshot", "applet", "eintrag"])
        mache_2 = any(k in s for s in schritte for k in ["2", "rechnung", "energie"])
    else:
        if "cockpit" in empf_low or "stammbaum aktualisiert" in empf_low:
            return daten_in
        mache_1 = any(k in empf_low for k in ["eintrag", "applet", "screenshot", "empfehlung 1"])
        mache_2 = any(k in empf_low for k in ["empfehlung 2", "rechnung", "energie_werte"])

    if not mache_1 and not mache_2:
        return daten_in

    ergebnis = dict(daten_in)
    print(f"\n[Nahtloser Toolbat-Durchlauf ohne Stopp | Vorgabe: {empf}]")

    if mache_1:
        erg1 = empfehlung_1_datenstamm_und_screenshot(auto_lauf=True, auto_hinweis=empf)
        if isinstance(erg1, dict) and erg1:
            ergebnis.update(erg1)
        if lade_arbeitsbereich_config().get("ruecksprung_auto_angefordert", False):
            return ergebnis

    if mache_2:
        hinweis = str(ergebnis.get("toolbat_empfehlung", empf))
        erg2 = empfehlung_2_ki_rechnung_und_ablets(auto_lauf=True, auto_hinweis=hinweis)
        if isinstance(erg2, dict) and erg2:
            ergebnis.update(erg2)

    return ergebnis



def haupt_toolbar():
    stelle_beide_ablets_bereit()
    basis_dir = os.path.dirname(os.path.abspath(__file__))
    auto_skript = os.path.join(basis_dir, "auto-Toolbat_Physik.py")
    plot1_pfad = os.path.join(basis_dir, ABLET_SPEKTRUM_PFAD)
    plot2_pfad = os.path.join(basis_dir, ABLET_PARAMETER_PFAD)
    zeige_experten = False

    while True:
        cfg, pfade = synchronisiere_helix_input_pfade()
        if cfg.get("ruecksprung_auto_angefordert", False):
            print(" -> Gebe direkt zurueck an ArgonBuild Auto-Kette...")
            break

        schalter = lade_quellen_schalter(pfade)
        merker, _ = hole_aktiven_knoten_kontext()
        _, aktuelle_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
        ki_stand = int(cfg.get("ki_schritt_physik_tools", 0))
        pdf_gesperrt = ist_pdf_wahl_gesperrt(pfade)
        akt_pdf = (
            "Gesperrt (Eintrag.py)"
            if pdf_gesperrt
            else (schalter.get("aktives_pdf_knoten") or "Keines")
        )
        m_label = (
            "Experten-Menue zuklappen"
            if zeige_experten
            else "Mehr / Experten-Menue"
        )

        print("\n" + "=" * 78)
        print(
            f" TOOLBAT_PHYSIK | {pfade['notiz_dir']} | {merker} | "
            f"KI #{ki_stand} | {aktuelle_kb} KB | PDF: {akt_pdf}"
        )
        zeige_reiter_werte_kopfzeile(pfade)
        print("-" * 78)
        print(f" [1] Vollbild-Screenshot auswerten -> {pfade['ki_eintrag2_py']} (Eintrag.py geschuetzt)")
        print(" [2] Physik-Rechnung & Plot-Snapshot (KI-Rechnung -> energie_werte)")
        print(" [3] Self-Healing | [P1] Spektrum-Plot | [P2] Parameter | [E] Applet live")
        print(f" [M] {m_label} | [Q] Zurueck zu ArgonBuild")

        if zeige_experten:
            print("-" * 78)
            print(" [H2] Codeheader (+CSV/H4) | [H4] Eintrag.py (+H2/CSV)")
            print(" [H5] energie_werte.py     | [H6] KI-Rechnung.py")
            print(" [L]  Falstad-Applet-Liste | [U]  Bat-Empfehlungs-Uebersicht")
            print(" [S]  CSV, JSONs & Stammbaum | [P] Einzel-PDF / Abstracts schalten")
            print(" [C]  CSV neu plotten      | [I]  Helix-Inputs ('einsehen' T/F)")
            print(" [Z]  Slots KI-Eintrag1..N  | [K]  Kontext-Filter | [F] Ordnerwahl")
        print("=" * 78)

        w = input("Auswahl: ").strip().lower()

        if w == "1":
            empfehlung_1_datenstamm_und_screenshot()
        elif w == "2":
            empfehlung_2_ki_rechnung_und_ablets()
        elif w == "3":
            empfehlung_3_self_healing(pfade["ki_eintrag_py"])
            for _s in pfade.get("alle_ki_slots", []):
                empfehlung_3_self_healing(_s)
            if os.path.exists(pfade["ki_rechnung_py"]):
                empfehlung_3_self_healing(pfade["ki_rechnung_py"])
        elif w == "e":
            subprocess.Popen([sys.executable, pfade["ki_eintrag_py"]])
        elif w == "m":
            zeige_experten = not zeige_experten
        elif w == "p1":
            subprocess.Popen([sys.executable, plot1_pfad])
        elif w == "p2":
            subprocess.Popen([sys.executable, plot2_pfad])
        elif w == "l":
            verwalte_falstad_programmliste()
        elif w == "h2":
            oeffne_mit_kreuzplot_h2_und_h4("h2")
        elif w == "h4":
            oeffne_mit_kreuzplot_h2_und_h4("h4")
        elif w == "h5":
            starte_helix_fenster("Helix 5 - energie_werte.py", pfade["energie_werte_py"])
        elif w == "h6":
            starte_helix_fenster("Helix 6 - KI-Rechnung.py", pfade["ki_rechnung_py"])
        elif w == "p":
            if pdf_gesperrt:
                fr = input(
                    " PDF-Wahl durch Eintrag.py gesperrt. "
                    "Codeheader.py jetzt freischalten? [j/n]: "
                ).strip().lower()
                if fr == "j":
                    schalter["codeheader_beantragt"] = True
                    schalter["letzte_auto_empfehlung"] = "Codeheader.py"
                    speichere_quellen_schalter(schalter, pfade)
                    cfg["codeheader_beantragt"] = True
                    speichere_arbeitsbereich_config(cfg)
                    print(" -> Codeheader.py & PDF-Wahl sind jetzt freigeschaltet!")
            else:
                inspektor_csv_und_stammbaum()
        elif w == "s":
            inspektor_csv_und_stammbaum()
        elif w == "c":
            kompiliere_csv_teil_b(
                pdf_kennen_ueberschreibung=cfg.get("pdf_vermerken_status", True)
            )
            plotte_csv_codeheader_uebersicht(starte_grafik=True)
        elif w == "u":
            subprocess.run([sys.executable, auto_skript, "--uebersicht"])
        elif w == "i":
            verwalte_beliebige_helix_inputs()
        elif w == "z":
            abfrage_leeres_ki_eintrag2()
        elif w == "k":
            verwalte_kontext_integer_und_notizmodus()
        elif w == "f":
            waehle_oder_erstelle_fragenordner_terminal()
        elif w == "q":
            break




if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--knoten":
        inspektor_csv_und_stammbaum(direkt_knoten=sys.argv[2])
    elif "--inspektor" in sys.argv:
        inspektor_csv_und_stammbaum()
    elif "--uebersicht" in sys.argv:
        subprocess.run([sys.executable, _os.path.join(PROJEKT_BASIS, "auto-Toolbat_Physik.py"), "--uebersicht"])
    elif "--nahtlos" in sys.argv:
        fuehre_toolbat_nahtlos_aus()
    elif "--selfheal" in sys.argv:
        _, aktive_pfade = synchronisiere_helix_input_pfade()
        empfehlung_3_self_healing(aktive_pfade["ki_eintrag_py"])
        if os.path.exists(aktive_pfade["ki_rechnung_py"]):
            empfehlung_3_self_healing(aktive_pfade["ki_rechnung_py"])
    else:
        haupt_toolbar()