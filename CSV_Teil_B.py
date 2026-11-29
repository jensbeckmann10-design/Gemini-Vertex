# --- FESTE PFAD-VERANKERUNG ---
import os as _os, sys as _sys
PROJEKT_BASIS = _os.path.dirname(_os.path.abspath(__file__))
if PROJEKT_BASIS not in _sys.path:
    _sys.path.insert(0, PROJEKT_BASIS)
_os.chdir(PROJEKT_BASIS)
# ------------------------------

import os
import re
import sys
import csv
import json
import time
import shutil
import pprint
import importlib.util

try:
    from pypdf import PdfReader
    PDF_LESER_VERFUEGBAR = True
except ImportError:
    PDF_LESER_VERFUEGBAR = False

# =====================================================================
# 1. LEITSÄTZE & ZENTRALE KONFIGURATIONSDATEIEN
# =====================================================================
LEITSATZ_CODEHEADER = (
    "# Es ist wie es ist, weil die Hintergrundfrequenz sich ändert, "
    "sodass die Erkenntnis deutlich leichter zu integrieren ist."
)
LEITSATZ_KI_EINTRAG = (
    "# Die Erkenntnis liegt da, wo du keine Vorlieben mehr hast, "
    "wo du keinen mehr brauchst."
)

ARBEITSBEREICH_CONFIG = "aktiver_arbeitsbereich.json"
DATENSTAEMME_DIR = "Datenstaemme"
DATENSTAEMME_REGISTER = os.path.join(DATENSTAEMME_DIR, "datenstamm_register.json")
NACHSCHLAGEWERK_INDEX = os.path.join(DATENSTAEMME_DIR, "nachschlagewerk_index.json")

CSV_SPALTEN = [
    "Homepage_Autor",
    "Stammbaum_Knoten_Merker",
    "Link_Zur_Arbeit",
    "PDF_Name",
    "PDF_Pfad",
    "PDF_Kennen",
    "Abstrakt_Kennen",
    "Interne_Notiz_Kennen",
    "Frage_Nr",
    "Fragenordner",
    "Notizordner",
    "Toolbat_Empfehlung",
    "Zitate",
    "Abstract_JSON_Pfad",
    "Notizen_JSON_Pfad",
]

STANDARD_CONFIG = {
    "aktiver_fragenordner": "Fragenordner",
    "aktiver_notizordner": "Fragenordner/Notizordner_01",
    "letzter_stammbaum_knoten": "KNOTEN_0000",
    "letzter_auto_knoten": "KNOTEN_0000",
    "letzte_auto_webseite": "",
    "letzter_auto_link_zur_arbeit": "",
    "letztes_auto_pdf": "keine_pdf.pdf",
    "letzte_auto_toolbat_empfehlung": "",
    "codeheader_beantragt": False,
    "pdf_vermerken_status": False,
    "ki_schritt_physik_tools": 0,
    "kontext_anzahl_fragen": 3,
    "kontext_notiz_modus": "letzte",  # "alle" oder "letzte" pro gewählter Frage
    "helix_input_dateien": {
        "Eintrag.py": True,
        "KI-Eintrag2.py": False,
        "Fragenordner/KI-Rechnung.py": True,
        "Fragenordner/energie_werte.py": True,
    },
}


# =====================================================================
# 2. BASIS-HILFSFUNKTIONEN FÜR JSON, PFADE & FRAGENORDNER-SPEICHER
# =====================================================================
def _norm_pfad(pfad):
    return str(pfad or "").replace("\\", "/").strip()


def _lade_json_sicher(pfad, standard):
    if os.path.exists(pfad):
        try:
            with open(pfad, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return standard


def _speichere_json_sicher(pfad, daten):
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)


def lade_arbeitsbereich_config():
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    daten = _lade_json_sicher(ARBEITSBEREICH_CONFIG, None)
    if isinstance(daten, dict):
        for k, v in STANDARD_CONFIG.items():
            if k not in daten:
                daten[k] = json.loads(json.dumps(v))
        return daten
    neu = json.loads(json.dumps(STANDARD_CONFIG))
    speichere_arbeitsbereich_config(neu)
    return neu


def speichere_arbeitsbereich_config(cfg):
    _speichere_json_sicher(ARBEITSBEREICH_CONFIG, cfg)


def hole_aktive_pfade():
    """
    Halt 'Eintrag.py' (geschuetztes Applet, nie leer) bereit und nummeriert
    'KI-Eintrag1.py', 'KI-Eintrag2.py', 'KI-Eintrag3.py' ... automatisch hoch:
    Sobald der hoechste Slot beschrieben wurde, entsteht sofort der naechste leere!
    """
    cfg = lade_arbeitsbereich_config()
    fragen_dir = _norm_pfad(cfg["aktiver_fragenordner"]) or "Fragenordner"
    os.makedirs(fragen_dir, exist_ok=True)
    os.makedirs("Applets", exist_ok=True)

    aktiver_notiz = _norm_pfad(cfg.get("aktiver_notizordner", ""))
    if not aktiver_notiz or not aktiver_notiz.startswith(fragen_dir + "/"):
        aktiver_notiz = f"{fragen_dir}/Notizordner_01"
        cfg["aktiver_notizordner"] = aktiver_notiz
    os.makedirs(aktiver_notiz, exist_ok=True)

    historie_dir = f"{fragen_dir}/Codeheader_Historie"
    os.makedirs(historie_dir, exist_ok=True)

    # 1. Geschuetztes Applet 'Eintrag.py' darf niemals leer sein:
    if not os.path.exists("Eintrag.py") or os.path.getsize("Eintrag.py") == 0:
        vorlagen = sorted([
            os.path.join("Applets", d)
            for d in os.listdir("Applets")
            if d.lower().endswith(".py")
        ])
        if vorlagen:
            shutil.copy2(vorlagen[0], "Eintrag.py")
        else:
            with open("Eintrag.py", "w", encoding="utf-8") as f:
                f.write(f"{LEITSATZ_KI_EINTRAG}\nprint('Eintrag.py bereit')\n")

    # 2. Fortlaufende KI-Eintrag1.py, KI-Eintrag2.py, KI-Eintrag3.py ... pflegen:
    gefunden = []
    for d in os.listdir("."):
        m = re.match(r"^KI-Eintrag(\d+)\.py$", d)
        if m:
            gefunden.append((int(m.group(1)), d))
    gefunden.sort(key=lambda x: x[0])

    if not gefunden:
        open("KI-Eintrag1.py", "w", encoding="utf-8").close()
        gefunden = [(1, "KI-Eintrag1.py")]

    hoechste_nr, hoechste_datei = gefunden[-1]
    if os.path.getsize(hoechste_datei) > 0:
        naechster_name = f"KI-Eintrag{hoechste_nr + 1}.py"
        if not os.path.exists(naechster_name):
            open(naechster_name, "w", encoding="utf-8").close()
        gefunden.append((hoechste_nr + 1, naechster_name))

    alle_ki_slots = [name for _, name in gefunden]
    freie_slots = [name for name in alle_ki_slots if os.path.getsize(name) == 0]
    freier_slot = freie_slots[0] if freie_slots else alle_ki_slots[-1]
    befuellte = [name for name in alle_ki_slots if os.path.getsize(name) > 0]
    letzter_befuellter = befuellte[-1] if befuellte else ""

    # 3. Helix-Input-Map sauber migrieren & aktualisieren:
    hx_map = cfg.get("helix_input_dateien", {})
    if "KI-Eintrag.py" in hx_map:
        hx_map.pop("KI-Eintrag.py", None)
    hx_map.setdefault("Eintrag.py", True)
    for s_name in alle_ki_slots:
        if os.path.getsize(s_name) == 0:
            hx_map.setdefault(s_name, False)
    cfg["helix_input_dateien"] = hx_map
    speichere_arbeitsbereich_config(cfg)

    return {
        "fragen_dir": fragen_dir,
        "notiz_dir": aktiver_notiz,
        "notizdokument_py": f"{aktiver_notiz}/Notizdokument.py",
        "abstract_json": f"{aktiver_notiz}/abstract.json",
        "notizen_json": f"{aktiver_notiz}/interne_notizen.json",
        "pdf_cache_json": f"{aktiver_notiz}/pdf_volltext.json",
        "letztes_auto_abstract_json": f"{fragen_dir}/letztes_auto_abstract.json",
        "quellen_schalter_json": f"{fragen_dir}/quellen_schalter.json",
        "codeheader_historie_dir": historie_dir,
        "textdokument_py": f"{fragen_dir}/Textdokument.py",
        "chat_memory_csv": f"{fragen_dir}/chat_memory.csv",
        "zitaten_csv": f"{fragen_dir}/zitatenliste.csv",
        "codeheader_py": f"{fragen_dir}/Codeheader.py",
        "ki_eintrag_py": "Eintrag.py",
        "ki_eintrag2_py": freier_slot,
        "letzter_befuellter_ki_slot": letzter_befuellter,
        "alle_ki_slots": alle_ki_slots,
        "ki_rechnung_py": f"{fragen_dir}/KI-Rechnung.py",
        "energie_werte_py": f"{fragen_dir}/energie_werte.py",
    }



def _standard_quellen_schalter():
    return {
        "aktives_pdf_knoten": "",
        "abgewaehlte_abstrakt_knoten": [],
        "summierte_notiz_knoten": [],
        "letzter_auto_knoten": "",
        "letzte_auto_empfehlung": "",
        "codeheader_beantragt": False,
    }


def lade_quellen_schalter(pfade=None):
    pfade = pfade or hole_aktive_pfade()
    daten = _lade_json_sicher(pfade["quellen_schalter_json"], None)
    basis = _standard_quellen_schalter()
    if isinstance(daten, dict):
        for k, v in basis.items():
            if k not in daten:
                daten[k] = v
        return daten
    _speichere_json_sicher(pfade["quellen_schalter_json"], basis)
    return basis


def speichere_quellen_schalter(schalter, pfade=None):
    pfade = pfade or hole_aktive_pfade()
    _speichere_json_sicher(pfade["quellen_schalter_json"], schalter)


def setze_quellen_schalter_fuer_neuen_fragenordner_zurueck(pfade=None):
    """Löscht aufsummierte interne-Notiz-Freigaben gezielt beim Wechsel in einen neuen Fragenordner."""
    pfade = pfade or hole_aktive_pfade()
    frisch = _standard_quellen_schalter()
    speichere_quellen_schalter(frisch, pfade)
    return frisch


def erstelle_neuen_notizordner_im_aktiven_fragenordner():
    """
    Legt im aktiven Fragenordner einen neuen Notizordner an (nach Resümee oder
    beim 3.-KI-Rücksprung auf Auto), ohne die Fragenordner-Summe zu verlieren.
    """
    cfg = lade_arbeitsbereich_config()
    fragen_dir = _norm_pfad(cfg["aktiver_fragenordner"])
    os.makedirs(fragen_dir, exist_ok=True)
    vorhandene = sorted([
        d for d in os.listdir(fragen_dir)
        if os.path.isdir(os.path.join(fragen_dir, d)) and d.startswith("Notizordner_")
    ])
    neue_nr = len(vorhandene) + 1
    neuer_ordner = f"{fragen_dir}/Notizordner_{neue_nr:02d}"
    os.makedirs(neuer_ordner, exist_ok=True)
    cfg["aktiver_notizordner"] = neuer_ordner
    speichere_arbeitsbereich_config(cfg)
    print(f" [Neuer Notizordner aktiviert]: {neuer_ordner}")
    return neuer_ordner, f"{neuer_ordner}/Notizdokument.py"


def waehle_oder_erstelle_fragenordner_terminal():
    """
    Terminal-Abfrage zum Wechseln oder Neuanlegen eines Fragenordners.
    Wird ein anderer oder neuer Fragenordner gewählt, wird die aufsummierte
    Interne-Notiz-Liste sauber für diesen Fragenordner zurückgesetzt/getrennt.
    """
    cfg = lade_arbeitsbereich_config()
    bisheriger_ordner = cfg.get("aktiver_fragenordner", "Fragenordner")
    alle_fragenordner = sorted([
        d for d in os.listdir(".")
        if os.path.isdir(d) and (d == "Fragenordner" or d.startswith("Fragenordner_"))
    ])
    if not alle_fragenordner:
        os.makedirs("Fragenordner", exist_ok=True)
        alle_fragenordner = ["Fragenordner"]

    print("\n" + "=" * 78)
    print(f" SPEICHER- & FRAGENORDNER-WAHL (Aktuell aktiv: {bisheriger_ordner})")
    print("-" * 78)
    for idx, ordner_name in enumerate(alle_fragenordner, start=1):
        marker = " <-- AKTIV" if ordner_name == bisheriger_ordner else ""
        print(f"   [{idx}] {ordner_name}{marker}")
    print("   [N] Neuen Fragenordner mit frischem 0-KB-Speicher anlegen")
    print("   [ENTER] Im aktuellen Fragenordner bleiben")
    print("=" * 78)

    auswahl = input("Auswahl [Nummer / N / ENTER]: ").strip()
    if auswahl.lower() == "n":
        wunsch = input("Name für den neuen Fragenordner (z.B. Falstad_Membran oder [ENTER]): ").strip()
        sicher = "".join(c if c.isalnum() or c in "_-" else "_" for c in wunsch).strip("_")
        neuer_name = f"Fragenordner_{sicher}" if sicher else f"Fragenordner_{len(alle_fragenordner)+1:02d}"
        os.makedirs(neuer_name, exist_ok=True)
        erster_notiz = f"{neuer_name}/Notizordner_01"
        os.makedirs(erster_notiz, exist_ok=True)
        cfg["aktiver_fragenordner"] = neuer_name
        cfg["aktiver_notizordner"] = erster_notiz
        cfg["codeheader_beantragt"] = False
        cfg["letzte_auto_toolbat_empfehlung"] = ""
        speichere_arbeitsbereich_config(cfg)
        neue_pfade = hole_aktive_pfade()
        setze_quellen_schalter_fuer_neuen_fragenordner_zurueck(neue_pfade)
        print(f" Neuer Fragenordner aktiviert (Notiz-Summe zurückgesetzt): {neuer_name}")
        return neue_pfade

    if auswahl.isdigit():
        nr = int(auswahl)
        if 1 <= nr <= len(alle_fragenordner):
            gewaehlt = alle_fragenordner[nr - 1]
            ordner_gewechselt = (gewaehlt != bisheriger_ordner)
            cfg["aktiver_fragenordner"] = gewaehlt
            unterordner = sorted([
                d for d in os.listdir(gewaehlt)
                if os.path.isdir(os.path.join(gewaehlt, d)) and d.startswith("Notizordner_")
            ])
            cfg["aktiver_notizordner"] = (
                f"{gewaehlt}/{unterordner[-1]}" if unterordner else f"{gewaehlt}/Notizordner_01"
            )
            os.makedirs(cfg["aktiver_notizordner"], exist_ok=True)
            speichere_arbeitsbereich_config(cfg)
            neue_pfade = hole_aktive_pfade()
            if ordner_gewechselt:
                # Lädt den eigenen Schalterstand des gewählten Fragenordners:
                schalter = lade_quellen_schalter(neue_pfade)
                cfg["codeheader_beantragt"] = bool(schalter.get("codeheader_beantragt", False))
                cfg["letzte_auto_toolbat_empfehlung"] = str(schalter.get("letzte_auto_empfehlung", ""))
                speichere_arbeitsbereich_config(cfg)
            print(f" Gewechselt auf Fragenordner & Speicher: {gewaehlt}")
            return neue_pfade

    return hole_aktive_pfade()


# =====================================================================
# 3. STAMMBAUM-KNOTEN-REGISTER & 2.-LINK-IDENTIFIKATION (DATENSTÄMME)
# =====================================================================
def lade_stammbaum_register():
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    reg = _lade_json_sicher(DATENSTAEMME_REGISTER, [])
    return reg if isinstance(reg, list) else []


def speichere_stammbaum_register(reg):
    _speichere_json_sicher(DATENSTAEMME_REGISTER, reg)


def registriere_stammbaum_knoten(
    webseite="",
    seitenpfad="",
    pdf_downloads=None,
    notizordner="",
    link_zur_arbeit=""
):
    """
    Trägt einen Stammbaumknoten in 'Datenstaemme/datenstamm_register.json' ein oder
    aktualisiert den bestehenden Knoten des aktuellen Notizordners + Arbeitslinks.
    """
    reg = lade_stammbaum_register()
    cfg = lade_arbeitsbereich_config()
    ziel_notiz = _norm_pfad(notizordner or cfg["aktiver_notizordner"])
    arbeits_link = (link_zur_arbeit or seitenpfad or "").strip()
    homepage = (webseite or arbeits_link or "").strip()

    pdf_liste = (
        [p for p in pdf_downloads if p]
        if isinstance(pdf_downloads, list)
        else ([pdf_downloads] if pdf_downloads else [])
    )

    # Prüfen, ob für genau diesen Notizordner + Arbeitslink schon ein Knoten existiert:
    for eintrag in reversed(reg):
        if _norm_pfad(eintrag.get("notizordner")) == ziel_notiz:
            bisher_link = eintrag.get("link_zur_arbeit") or eintrag.get("seitenpfad", "")
            if not bisher_link or not arbeits_link or bisher_link == arbeits_link:
                if homepage and not eintrag.get("webseite"):
                    eintrag["webseite"] = homepage
                    eintrag["homepage_autor"] = homepage
                if arbeits_link:
                    eintrag["seitenpfad"] = arbeits_link
                    eintrag["link_zur_arbeit"] = arbeits_link
                vorh_pdfs = eintrag.get("pdf_downloads", [])
                if not isinstance(vorh_pdfs, list):
                    vorh_pdfs = []
                for p in pdf_liste:
                    if p not in vorh_pdfs:
                        vorh_pdfs.append(p)
                eintrag["pdf_downloads"] = vorh_pdfs
                eintrag["abstract_json"] = f"{ziel_notiz}/abstract.json"
                eintrag["notizen_json"] = f"{ziel_notiz}/interne_notizen.json"
                speichere_stammbaum_register(reg)
                merker = eintrag["stammbaum_knoten_merker"]
                cfg["letzter_stammbaum_knoten"] = merker
                speichere_arbeitsbereich_config(cfg)
                aktualisiere_globales_nachschlagewerk()
                return merker

    knoten_id = f"KNOTEN_{len(reg) + 1:04d}"
    eintrag = {
        "stammbaum_knoten_merker": knoten_id,
        "zeitstempel": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fragenordner": _norm_pfad(cfg["aktiver_fragenordner"]),
        "notizordner": ziel_notiz,
        "homepage_autor": homepage,
        "webseite": homepage,
        "seitenpfad": arbeits_link,
        "link_zur_arbeit": arbeits_link,
        "zweiter_identifikations_link": link_zur_arbeit.strip() if link_zur_arbeit else "",
        "pdf_downloads": pdf_liste,
        "abstract_json": f"{ziel_notiz}/abstract.json",
        "notizen_json": f"{ziel_notiz}/interne_notizen.json",
    }
    reg.append(eintrag)
    speichere_stammbaum_register(reg)

    cfg["letzter_stammbaum_knoten"] = knoten_id
    speichere_arbeitsbereich_config(cfg)
    aktualisiere_globales_nachschlagewerk()
    return knoten_id


def ergaenze_zweiter_link_im_stammbaum(knoten_merker_oder_webseite, link_zur_arbeit):
    """
    Erlaubt der KI, den Webseite-Eintrag der letzten auto-Toolbat-Phase nachträglich
    mit der Rückgabevariable 'link_zur_arbeit' (2. Link zur konkreten Abhandlung) zu ergänzen.
    """
    link_zur_arbeit = str(link_zur_arbeit or "").strip()
    if not link_zur_arbeit:
        return ""

    reg = lade_stammbaum_register()
    cfg = lade_arbeitsbereich_config()
    such_schluessel = str(knoten_merker_oder_webseite or cfg.get("letzter_auto_knoten", "")).strip()
    ziel_knoten = ""

    for eintrag in reversed(reg):
        if (
            eintrag.get("stammbaum_knoten_merker") == such_schluessel
            or eintrag.get("webseite") == such_schluessel
            or eintrag.get("homepage_autor") == such_schluessel
        ):
            eintrag["zweiter_identifikations_link"] = link_zur_arbeit
            eintrag["link_zur_arbeit"] = link_zur_arbeit
            if not eintrag.get("seitenpfad"):
                eintrag["seitenpfad"] = link_zur_arbeit
            ziel_knoten = eintrag["stammbaum_knoten_merker"]
            break

    if ziel_knoten:
        speichere_stammbaum_register(reg)
        if cfg.get("letzter_auto_knoten") == ziel_knoten:
            cfg["letzter_auto_link_zur_arbeit"] = link_zur_arbeit
            speichere_arbeitsbereich_config(cfg)
        aktualisiere_globales_nachschlagewerk()
    return ziel_knoten


def trage_verzweigungen_in_stammbaum_ein(verzweigungen, bezugs_merker=""):
    """
    Traegt mehrere Web-Empfehlungen / Programm-Links gleichzeitig ein:
    1. Als klickbare Unterverzweigungen in Datenstaemme/eigene_verzweigungen.json
       (direkt sichtbar unter dem aktuellen Knoten in Stammbaum_CSV_Fenster.py).
    2. Als eigene Stammbaumknoten in datenstamm_register.json (damit sie nach
       Homepage_Autor sortiert in zitatenliste.csv erscheinen).
    """
    from urllib.parse import urlparse

    if not isinstance(verzweigungen, list) or not verzweigungen:
        return []

    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    haupt_merker = (
        str(bezugs_merker or "").strip()
        or cfg.get("letzter_stammbaum_knoten", "KNOTEN_0001")
    )

    eigene_pfad = os.path.join(DATENSTAEMME_DIR, "eigene_verzweigungen.json")
    eigene_map = _lade_json_sicher(eigene_pfad, {})
    if not isinstance(eigene_map, dict):
        eigene_map = {}
    unter_liste = eigene_map.setdefault(haupt_merker, [])

    reg = lade_stammbaum_register()
    angelegte_merker = []

    for el in verzweigungen:
        if not isinstance(el, dict):
            continue
        name = str(el.get("name") or el.get("titel") or "").strip()
        url = str(el.get("url") or el.get("link_zur_arbeit") or "").strip()
        home = str(el.get("homepage_autor") or "").strip()
        notiz = str(el.get("notiz") or el.get("zitat") or "").strip()

        if not name and not url:
            continue
        if url and not home:
            p = urlparse(url)
            home = f"{p.scheme}://{p.netloc}" if p.scheme else url
        if not name:
            name = url

        # A) Unterverzweigung am Bezugsknoten fuer das Baum-Fenster anlegen:
        schon_im_baum = any(
            u.get("name") == name and u.get("url") == url for u in unter_liste
        )
        if not schon_im_baum:
            unter_liste.append({"name": name, "url": url})

        # B) Eigenen CSV-/Stammbaum-Knoten anlegen, falls URL neu im Fragenordner:
        if url.startswith(("http://", "https://")):
            existiert_merker = ""
            for r_eintrag in reg:
                if (
                    _norm_pfad(r_eintrag.get("fragenordner")) == pfade["fragen_dir"]
                    and r_eintrag.get("link_zur_arbeit") == url
                ):
                    existiert_merker = r_eintrag.get("stammbaum_knoten_merker", "")
                    break

            zitat_eintrag = f"[{name}]: {notiz}" if notiz else name
            if existiert_merker:
                angelegte_merker.append(existiert_merker)
            else:
                knoten_id = f"KNOTEN_{len(reg) + 1:04d}"
                reg.append({
                    "stammbaum_knoten_merker": knoten_id,
                    "zeitstempel": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "fragenordner": pfade["fragen_dir"],
                    "notizordner": pfade["notiz_dir"],
                    "homepage_autor": home,
                    "webseite": home,
                    "seitenpfad": url,
                    "link_zur_arbeit": url,
                    "zweiter_identifikations_link": url,
                    "pdf_downloads": [],
                    "zitate": [zitat_eintrag],
                    "abstract_json": f"{pfade['notiz_dir']}/abstract.json",
                    "notizen_json": f"{pfade['notiz_dir']}/interne_notizen.json",
                })
                angelegte_merker.append(knoten_id)

    _speichere_json_sicher(eigene_pfad, eigene_map)
    speichere_stammbaum_register(reg)
    aktualisiere_globales_nachschlagewerk()
    return angelegte_merker


def hole_stammbaum_knoten_per_merker(knoten_merker):
    merker = str(knoten_merker or "").strip()
    for eintrag in lade_stammbaum_register():
        if eintrag.get("stammbaum_knoten_merker") == merker:
            return eintrag
    return {}


def suche_stammbaum_knoten_per_link_oder_webseite(such_begriff):
    """Identifiziert einen Stammbaumknoten anhand von Merker, Arbeitslink, PDF-Name oder Homepage."""
    ziel = str(such_begriff or "").strip()
    if not ziel:
        return {}
    if ziel.startswith("KNOTEN_"):
        treffer = hole_stammbaum_knoten_per_merker(ziel)
        if treffer:
            return treffer

    reg = lade_stammbaum_register()
    # 1. Exakter Treffer auf 2. Link / Seitenpfad / PDF:
    for eintrag in reversed(reg):
        if ziel in [
            eintrag.get("zweiter_identifikations_link", ""),
            eintrag.get("link_zur_arbeit", ""),
            eintrag.get("seitenpfad", ""),
        ] or ziel in (eintrag.get("pdf_downloads") or []):
            return eintrag

    # 2. Treffer auf Homepage / Autor:
    for eintrag in reversed(reg):
        if ziel in [eintrag.get("homepage_autor", ""), eintrag.get("webseite", "")]:
            return eintrag
    return {}


# =====================================================================
# 4. SEPARATE JSON-DATEIEN (ABSTRACT, INTERNE NOTIZEN, PDF-CACHE & INDEX)
# =====================================================================
def lade_modul_sicher(pfad):
    daten = {}
    if not os.path.exists(pfad):
        return daten
    try:
        spec = importlib.util.spec_from_file_location("dyn_mod", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for attr in dir(mod):
            if attr.isupper():
                daten[attr] = getattr(mod, attr)
    except Exception as e:
        print(f"[Hinweis beim Lesen von {pfad}: {e}]")
    return daten


def speichere_notizordner_jsons(
    notiz_dir,
    knoten_merker,
    homepage_autor="",
    link_zur_arbeit="",
    pdfname="keine_pdf.pdf",
    abstract="",
    zitate=None,
    notizen_chronik=None,
    pdf_volltext=""
):
    """
    Schreibt im jeweiligen Notizordner die separaten JSON-Dateien:
    - abstract.json (immer im Notizordner vorhanden)
    - interne_notizen.json (für schnellen CSV-Nachschlagewerk-Zugriff ohne Ordner-Crawl)
    - pdf_volltext.json (optional gecachter PDF-Text für späteres Umschalten von pdf_kennen=True)
    """
    notiz_dir = _norm_pfad(notiz_dir)
    os.makedirs(notiz_dir, exist_ok=True)
    abs_pfad = f"{notiz_dir}/abstract.json"
    notiz_pfad = f"{notiz_dir}/interne_notizen.json"
    pdf_cache_pfad = f"{notiz_dir}/pdf_volltext.json"

    bisher_abs = _lade_json_sicher(abs_pfad, {})
    zitate_liste = list(bisher_abs.get("zitate", []))
    if isinstance(zitate, list):
        for z in zitate:
            if z and z not in zitate_liste:
                zitate_liste.append(z)

    abs_daten = {
        "stammbaum_knoten_merker": knoten_merker or bisher_abs.get("stammbaum_knoten_merker", ""),
        "notizordner": notiz_dir,
        "homepage_autor": homepage_autor or bisher_abs.get("homepage_autor", ""),
        "link_zur_arbeit": link_zur_arbeit or bisher_abs.get("link_zur_arbeit", ""),
        "pdfname": (
            pdfname
            if (pdfname and pdfname != "keine_pdf.pdf")
            else bisher_abs.get("pdfname", "keine_pdf.pdf")
        ),
        "abstract": abstract if abstract else bisher_abs.get("abstract", ""),
        "zitate": zitate_liste,
        "aktualisiert_am": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _speichere_json_sicher(abs_pfad, abs_daten)

    if notizen_chronik is not None:
        notiz_daten = {
            "stammbaum_knoten_merker": abs_daten["stammbaum_knoten_merker"],
            "notizordner": notiz_dir,
            "homepage_autor": abs_daten["homepage_autor"],
            "link_zur_arbeit": abs_daten["link_zur_arbeit"],
            "notizen_chronik": notizen_chronik,
            "aktualisiert_am": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _speichere_json_sicher(notiz_pfad, notiz_daten)
    elif not os.path.exists(notiz_pfad):
        _speichere_json_sicher(notiz_pfad, {
            "stammbaum_knoten_merker": abs_daten["stammbaum_knoten_merker"],
            "notizordner": notiz_dir,
            "homepage_autor": abs_daten["homepage_autor"],
            "link_zur_arbeit": abs_daten["link_zur_arbeit"],
            "notizen_chronik": [],
            "aktualisiert_am": time.strftime("%Y-%m-%d %H:%M:%S"),
        })

    if pdf_volltext and pdf_volltext.strip():
        _speichere_json_sicher(pdf_cache_pfad, {
            "stammbaum_knoten_merker": abs_daten["stammbaum_knoten_merker"],
            "pdfname": abs_daten["pdfname"],
            "volltext": pdf_volltext,
            "aktualisiert_am": time.strftime("%Y-%m-%d %H:%M:%S"),
        })

    return abs_pfad, notiz_pfad


def lade_pdf_text_zu_knoten(knoten_merker, max_zeichen=22000):
    """
    Lädt den Volltext des aktuell auf pdf_kennen=True gesetzten PDFs:
    1. Aus pdf_volltext.json im zugehörigen Notizordner (sofort verfügbar), oder
    2. Live per pypdf direkt aus der im Notizordner abgelegten PDF-Datei.
    """
    knoten = hole_stammbaum_knoten_per_merker(knoten_merker)
    if not knoten:
        return ""
    notiz_dir = _norm_pfad(knoten.get("notizordner", ""))
    cache_pfad = f"{notiz_dir}/pdf_volltext.json"
    cache = _lade_json_sicher(cache_pfad, {})
    if cache.get("volltext"):
        return str(cache["volltext"])[:max_zeichen]

    if not PDF_LESER_VERFUEGBAR or not os.path.isdir(notiz_dir):
        return ""

    pdfs = knoten.get("pdf_downloads") or []
    kandidaten = [os.path.join(notiz_dir, p) for p in pdfs if p and p != "keine_pdf.pdf"]
    if not kandidaten:
        kandidaten = [
            os.path.join(notiz_dir, d)
            for d in os.listdir(notiz_dir)
            if d.lower().endswith(".pdf")
        ]
    for pdf_pfad in kandidaten:
        if os.path.exists(pdf_pfad):
            try:
                reader = PdfReader(pdf_pfad)
                seiten = []
                for idx, page in enumerate(reader.pages[:15]):
                    seiten.append(f"--- PDF Seite {idx+1}/{len(reader.pages)} ---\n{page.extract_text() or ''}")
                volltext = (
                    f"[VOLLTEXT AUS PDF ({os.path.basename(pdf_pfad)}, Knoten {knoten_merker})]:\n"
                    + "\n".join(seiten)[:max_zeichen]
                )
                _speichere_json_sicher(cache_pfad, {
                    "stammbaum_knoten_merker": knoten_merker,
                    "pdfname": os.path.basename(pdf_pfad),
                    "volltext": volltext,
                    "aktualisiert_am": time.strftime("%Y-%m-%d %H:%M:%S"),
                })
                return volltext
            except Exception:
                pass
    return ""


def aktualisiere_globales_nachschlagewerk():
    """
    Durchsucht alle registrierten Stammbaumknoten sowie alle Fragenordner/Notizordner
    und pflegt 'Datenstaemme/nachschlagewerk_index.json', damit ältere Zitate,
    Abstracts und Interne Notizen jederzeit ohne Ordner-Umweg in die CSV eingebunden werden.
    """
    reg = lade_stammbaum_register()
    index_map = {}

    # 1. Aus dem Stammbaum-Register aufbauen:
    for eintrag in reg:
        merker = eintrag.get("stammbaum_knoten_merker", "")
        if not merker:
            continue
        notiz_dir = _norm_pfad(eintrag.get("notizordner", ""))
        abs_json_pfad = f"{notiz_dir}/abstract.json"
        notiz_json_pfad = f"{notiz_dir}/interne_notizen.json"

        # Migration alter Notizdokument.py-Dateien, falls JSONs dort noch fehlen:
        notiz_py = f"{notiz_dir}/Notizdokument.py"
        if os.path.exists(notiz_py) and (not os.path.exists(abs_json_pfad) or not os.path.exists(notiz_json_pfad)):
            n_mod = lade_modul_sicher(notiz_py)
            speichere_notizordner_jsons(
                notiz_dir=notiz_dir,
                knoten_merker=merker,
                homepage_autor=n_mod.get("WEBSEITE", eintrag.get("webseite", "")),
                link_zur_arbeit=n_mod.get("SEITENPFAD", eintrag.get("seitenpfad", "")),
                pdfname=n_mod.get("PDFNAME", "keine_pdf.pdf"),
                abstract=n_mod.get("ABSTRACT", ""),
                zitate=n_mod.get("ZITATE", []),
                notizen_chronik=n_mod.get("NOTIZEN_CHRONIK", []),
            )

        abs_roh = _lade_json_sicher(abs_json_pfad, {})
        _ist_eigener_abs = (
            not abs_roh.get("stammbaum_knoten_merker")
            or abs_roh.get("stammbaum_knoten_merker") == merker
        )
        abs_daten = abs_roh if _ist_eigener_abs else {}
        pdfs = eintrag.get("pdf_downloads") or []
        pdfname = abs_daten.get("pdfname") or (pdfs[-1] if pdfs else "keine_pdf.pdf")
        pdf_pfad = f"{notiz_dir}/{pdfname}" if pdfname != "keine_pdf.pdf" else ""

        index_map[merker] = {
            "stammbaum_knoten_merker": merker,
            "fragenordner": _norm_pfad(eintrag.get("fragenordner", "")),
            "notizordner": notiz_dir,
            "homepage_autor": abs_daten.get("homepage_autor") or eintrag.get("homepage_autor") or eintrag.get("webseite", ""),
            "link_zur_arbeit": (
                eintrag.get("zweiter_identifikations_link")
                or abs_daten.get("link_zur_arbeit")
                or eintrag.get("link_zur_arbeit")
                or eintrag.get("seitenpfad", "")
            ),
            "pdfname": pdfname,
            "pdf_pfad": pdf_pfad if (pdf_pfad and os.path.exists(pdf_pfad)) else pdf_pfad,
            "zitate": abs_daten.get("zitate") or eintrag.get("zitate", []),
            "abstract_json": abs_json_pfad,
            "notizen_json": notiz_json_pfad,
        }

    # 2. Zusätzlicher Scan über alle Fragenordner* im Arbeitsverzeichnis (falls ältere Ordner existieren):
    for d in sorted(os.listdir(".")):
        if os.path.isdir(d) and (d == "Fragenordner" or d.startswith("Fragenordner_")):
            for sub in sorted(os.listdir(d)):
                notiz_dir = _norm_pfad(os.path.join(d, sub))
                if os.path.isdir(notiz_dir) and sub.startswith("Notizordner_"):
                    abs_pfad = f"{notiz_dir}/abstract.json"
                    notiz_py = f"{notiz_dir}/Notizdokument.py"
                    if os.path.exists(abs_pfad):
                        ad = _lade_json_sicher(abs_pfad, {})
                        m = ad.get("stammbaum_knoten_merker", "")
                        if m and m not in index_map:
                            pdf_n = ad.get("pdfname", "keine_pdf.pdf")
                            index_map[m] = {
                                "stammbaum_knoten_merker": m,
                                "fragenordner": _norm_pfad(d),
                                "notizordner": notiz_dir,
                                "homepage_autor": ad.get("homepage_autor", ""),
                                "link_zur_arbeit": ad.get("link_zur_arbeit", ""),
                                "pdfname": pdf_n,
                                "pdf_pfad": f"{notiz_dir}/{pdf_n}" if pdf_n != "keine_pdf.pdf" else "",
                                "zitate": ad.get("zitate", []),
                                "abstract_json": abs_pfad,
                                "notizen_json": f"{notiz_dir}/interne_notizen.json",
                            }
                    elif os.path.exists(notiz_py):
                        n_mod = lade_modul_sicher(notiz_py)
                        m = n_mod.get("STAMMBAUM_KNOTEN_MERKER", "")
                        if m and m not in index_map:
                            speichere_notizordner_jsons(
                                notiz_dir=notiz_dir,
                                knoten_merker=m,
                                homepage_autor=n_mod.get("WEBSEITE", ""),
                                link_zur_arbeit=n_mod.get("SEITENPFAD", ""),
                                pdfname=n_mod.get("PDFNAME", "keine_pdf.pdf"),
                                abstract=n_mod.get("ABSTRACT", ""),
                                zitate=n_mod.get("ZITATE", []),
                                notizen_chronik=n_mod.get("NOTIZEN_CHRONIK", []),
                            )

    _speichere_json_sicher(NACHSCHLAGEWERK_INDEX, index_map)
    return index_map


# =====================================================================
# 5. SPERRLOGIK (KI-EINTRAG.PY VS. CODEHEADER.PY) & SCHALTER-STEUERUNG
# =====================================================================
def _empfehlung_meint_ki_eintrag(empfehlung_text):
    t = str(empfehlung_text or "").lower()
    return ("eintrag.py" in t or "ki-eintrag" in t) and ("codeheader" not in t)


def _empfehlung_meint_codeheader(empfehlung_text):
    t = str(empfehlung_text or "").lower()
    return "codeheader" in t


def ist_pdf_wahl_gesperrt(pfade=None):
    """
    Sperrregel laut Plan:
    - Lautet die toolbatempfehlung aus auto-Toolbat_Physik auf KI-Eintrag.py, gibt es KEIN PDF
      und die PDF-Wahl bleibt unveränderbar.
    - Sie wird erst freigeschaltet/angezeigt, sobald Codeheader.py als toolbatempfehlung beantragt wurde.
    """
    pfade = pfade or hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)
    empf = schalter.get("letzte_auto_empfehlung", "")
    codeheader_ok = bool(schalter.get("codeheader_beantragt", False))
    if _empfehlung_meint_ki_eintrag(empf):
        return True
    if not codeheader_ok and empf:
        return True
    return False


def sind_abstrakte_abwaehlbar(pfade=None):
    """Wenn die Empfehlung aus auto-Toolbat_Physik 'KI-Eintrag.py' lautet, sind Abstracts NICHT abwählbar."""
    pfade = pfade or hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)
    if _empfehlung_meint_ki_eintrag(schalter.get("letzte_auto_empfehlung", "")):
        return False
    return True


def registriere_auto_toolbat_abschluss(
    knoten_merker,
    homepage_autor="",
    link_zur_arbeit="",
    pdfname="keine_pdf.pdf",
    abstract="",
    zitate=None,
    toolbat_empfehlung="",
    pdf_volltext=""
):
    """
    Wird am Ende von auto-Toolbat_Physik aufgerufen:
    1. Speichert die spezielle 'letztes_auto_abstract.json' für den Input nach Auto.
    2. Prüft, ob 'Codeheader.py' oder 'KI-Eintrag.py' empfohlen wurde.
    3. Setzt genau dieses PDF als einziges aktives PDF (pdf_kennen=True) und seine Notiz auf True
       (außer die Empfehlung lautet KI-Eintrag.py -> dann kein PDF!).
    """
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)

    speichere_notizordner_jsons(
        notiz_dir=pfade["notiz_dir"],
        knoten_merker=knoten_merker,
        homepage_autor=homepage_autor,
        link_zur_arbeit=link_zur_arbeit,
        pdfname=pdfname,
        abstract=abstract,
        zitate=zitate,
        pdf_volltext=pdf_volltext,
    )

    # Spezielle JSON für das letzte Abstract nach auto-Toolbat_Physik:
    auto_json_daten = {
        "stammbaum_knoten_merker": knoten_merker,
        "notizordner": pfade["notiz_dir"],
        "homepage_autor": homepage_autor,
        "link_zur_arbeit": link_zur_arbeit,
        "pdfname": pdfname,
        "abstract": abstract,
        "toolbat_empfehlung": toolbat_empfehlung,
        "zeitstempel": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _speichere_json_sicher(pfade["letztes_auto_abstract_json"], auto_json_daten)

    # Wenn Codeheader.py empfohlen wurde (oder Standard-Abhandlung ohne KI-Eintrag-Sperre):
    if _empfehlung_meint_codeheader(toolbat_empfehlung) or not _empfehlung_meint_ki_eintrag(toolbat_empfehlung):
        if _empfehlung_meint_codeheader(toolbat_empfehlung) or not toolbat_empfehlung:
            schalter["codeheader_beantragt"] = True

    schalter["letzter_auto_knoten"] = knoten_merker
    schalter["letzte_auto_empfehlung"] = toolbat_empfehlung

    if _empfehlung_meint_ki_eintrag(toolbat_empfehlung):
        # Keine PDF bei KI-Eintrag.py & keine Abwahl von Abstracts:
        schalter["aktives_pdf_knoten"] = ""
        schalter["abgewaehlte_abstrakt_knoten"] = []
        cfg["pdf_vermerken_status"] = False
    else:
        # Genau das PDF aus der letzten auto-Toolbat_Physik ist True:
        schalter["aktives_pdf_knoten"] = knoten_merker if (pdfname and pdfname != "keine_pdf.pdf") else ""
        if knoten_merker and knoten_merker not in schalter["summierte_notiz_knoten"]:
            schalter["summierte_notiz_knoten"].append(knoten_merker)
        cfg["pdf_vermerken_status"] = bool(schalter["aktives_pdf_knoten"])

    speichere_quellen_schalter(schalter, pfade)

    cfg["letzter_auto_knoten"] = knoten_merker
    cfg["letzte_auto_webseite"] = homepage_autor
    cfg["letzter_auto_link_zur_arbeit"] = link_zur_arbeit
    cfg["letztes_auto_pdf"] = pdfname
    cfg["letzte_auto_toolbat_empfehlung"] = toolbat_empfehlung
    cfg["codeheader_beantragt"] = bool(schalter["codeheader_beantragt"])
    speichere_arbeitsbereich_config(cfg)
    aktualisiere_globales_nachschlagewerk()


def setze_aktives_pdf_per_link_oder_merker(ziel_link_oder_merker):
    """
    Schaltet in Toolbat_Physik das einzige aktive PDF (pdf_kennen=True) auf ein anderes
    Zitat/PDF aus der CSV um und summiert dessen 'Interne_Notiz_Kennen = True' im Fragenordner auf.
    """
    pfade = hole_aktive_pfade()
    if ist_pdf_wahl_gesperrt(pfade):
        print(
            " [Sperre aktiv]: PDF-Wahl ist bei 'KI-Eintrag.py' gesperrt, bis 'Codeheader.py' "
            "als toolbatempfehlung beantragt wurde."
        )
        return False, ""

    if not ziel_link_oder_merker or str(ziel_link_oder_merker).lower() in ["keine", "none", "false", "aus"]:
        schalter = lade_quellen_schalter(pfade)
        schalter["aktives_pdf_knoten"] = ""
        speichere_quellen_schalter(schalter, pfade)
        return True, ""

    knoten = suche_stammbaum_knoten_per_link_oder_webseite(ziel_link_oder_merker)
    if not knoten:
        print(f" [Hinweis]: Kein Stammbaumknoten zu '{ziel_link_oder_merker}' gefunden.")
        return False, ""

    merker = knoten["stammbaum_knoten_merker"]
    schalter = lade_quellen_schalter(pfade)
    bisher_aktiv = schalter.get("aktives_pdf_knoten", "")
    schalter["aktives_pdf_knoten"] = merker

    # Aufsummieren: Wenn ein anderes PDF auf True gesetzt wird, wird dessen Interne Notiz dauerhaft
    # für diesen Fragenordner auf True geschaltet!
    if merker not in schalter["summierte_notiz_knoten"]:
        schalter["summierte_notiz_knoten"].append(merker)

    speichere_quellen_schalter(schalter, pfade)
    cfg = lade_arbeitsbereich_config()
    cfg["pdf_vermerken_status"] = True
    speichere_arbeitsbereich_config(cfg)
    print(
        f" [PDF-Umschaltung]: Aktives PDF ist jetzt '{merker}' (vorher: '{bisher_aktiv or 'keines'}'). "
        f"Interne Notiz von '{merker}' im Fragenordner aufsummiert."
    )
    return True, merker


def setze_abstrakt_kennen_schalter(knoten_merker, kennen_aktiv=True):
    """Schaltet Abstrakt_Kennen für einen einzelnen Knoten in Toolbat_Physik an oder aus."""
    pfade = hole_aktive_pfade()
    if not kennen_aktiv and not sind_abstrakte_abwaehlbar(pfade):
        print(" [Sperre aktiv]: Bei Empfehlung 'KI-Eintrag.py' sind Abstracts nicht abwählbar.")
        return False

    schalter = lade_quellen_schalter(pfade)
    abgewaehlt = set(schalter.get("abgewaehlte_abstrakt_knoten", []))
    if kennen_aktiv:
        abgewaehlt.discard(knoten_merker)
    else:
        abgewaehlt.add(knoten_merker)
    schalter["abgewaehlte_abstrakt_knoten"] = sorted(abgewaehlt)
    speichere_quellen_schalter(schalter, pfade)
    return True


def berechne_knoten_schalter_status(knoten_merker, pfade=None):
    """Liefert das exakte Tupel (pdf_kennen, abstrakt_kennen, interne_notiz_kennen) für einen Knoten."""
    pfade = pfade or hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)
    empf_ist_eintrag = _empfehlung_meint_ki_eintrag(schalter.get("letzte_auto_empfehlung", ""))

    if empf_ist_eintrag:
        pdf_k = False
        abs_k = True
    else:
        pdf_k = (schalter.get("aktives_pdf_knoten", "") == knoten_merker and bool(knoten_merker))
        abs_k = (knoten_merker not in schalter.get("abgewaehlte_abstrakt_knoten", []))

    notiz_k = (
        knoten_merker == schalter.get("letzter_auto_knoten", "")
        or knoten_merker in schalter.get("summierte_notiz_knoten", [])
    )
    return pdf_k, abs_k, notiz_k


# =====================================================================
# 6. CODEHEADER.PY DUPLIZIEREN STATT ÜBERSCHREIBEN & ZITAT-PFLEGE
# =====================================================================
def dupliziere_codeheader_sicher(pfade=None):
    """
    Verhindert das Überschreiben von Codeheader.py bei neuen Läufen:
    Legt eine nummerierte Kopie in 'Codeheader_Historie/' ab und bewahrt
    alle bisherigen Teil-A-Einträge und Zitate anderer Abhandlungen.
    """
    pfade = pfade or hole_aktive_pfade()
    ch_pfad = pfade["codeheader_py"]
    if not os.path.exists(ch_pfad) or os.path.getsize(ch_pfad) == 0:
        return ""
    hist_dir = pfade["codeheader_historie_dir"]
    os.makedirs(hist_dir, exist_ok=True)
    vorhandene = sorted([d for d in os.listdir(hist_dir) if d.startswith("Codeheader_Kopie_")])
    kopie_pfad = f"{hist_dir}/Codeheader_Kopie_{len(vorhandene)+1:03d}.py"
    shutil.copy2(ch_pfad, kopie_pfad)
    return kopie_pfad


def aktualisiere_oder_erweitere_zitat_in_csv(neues_zitat, ziel_link_oder_merker="", homepage_autor=""):
    """
    Trägt ein neues Zitat (z.B. aus dem aktuell auf True gesetzten PDF oder aus Codeheader.py)
    passend zum Link / Stammbaumknoten in die JSON des Datenknotens ein und aktualisiert die CSV.
    """
    neues_zitat = str(neues_zitat or "").strip()
    if not neues_zitat:
        return ""

    pfade = hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)
    ziel = ziel_link_oder_merker or schalter.get("aktives_pdf_knoten") or schalter.get("letzter_auto_knoten")
    knoten = suche_stammbaum_knoten_per_link_oder_webseite(ziel)

    if not knoten and homepage_autor:
        merker = registriere_stammbaum_knoten(
            webseite=homepage_autor,
            seitenpfad=ziel_link_oder_merker,
            notizordner=pfade["notiz_dir"],
            link_zur_arbeit=ziel_link_oder_merker,
        )
        knoten = hole_stammbaum_knoten_per_merker(merker)

    if not knoten:
        return ""

    merker = knoten["stammbaum_knoten_merker"]
    speichere_notizordner_jsons(
        notiz_dir=knoten["notizordner"],
        knoten_merker=merker,
        homepage_autor=homepage_autor or knoten.get("homepage_autor", ""),
        link_zur_arbeit=knoten.get("link_zur_arbeit", ""),
        zitate=[neues_zitat],
    )
    kompiliere_csv_teil_b()
    return merker


# =====================================================================
# 7. ÜBERSCHREIBSICHERES ANHÄNGEN (HELIX 1, HELIX 3 + SEPARATE JSONS)
# =====================================================================
def haenge_frage_und_notiz_an(
    frage_text="",
    ki_schritt=1,
    neue_notiz="",
    webseite="",
    seitenpfad="",
    pdfname="",
    abstract="",
    neue_zitate=None,
    pdf_kennen=False,
    toolbat_empfehlung="",
    stammbaum_knoten="",
    link_zur_arbeit="",
    pdf_volltext=""
):
    """
    Pflegt überschreibsicher:
    1. Textdokument.py (Helix 3)
    2. Notizdokument.py (Helix 1)
    3. Separate abstract.json, interne_notizen.json (und optional pdf_volltext.json) im Notizordner!
    """
    pfade = hole_aktive_pfade()
    cfg = lade_arbeitsbereich_config()
    knoten = stammbaum_knoten or cfg.get("letzter_stammbaum_knoten", "KNOTEN_0001")
    arbeits_link = link_zur_arbeit or seitenpfad

    if arbeits_link and knoten and knoten != "KNOTEN_0000":
        ergaenze_zweiter_link_im_stammbaum(knoten, arbeits_link)

    # 1. Textdokument.py (Helix 3):
    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    zuordnungs_liste = t_daten.get("ZUORDNUNGS_LISTE", [])
    if not isinstance(zuordnungs_liste, list):
        zuordnungs_liste = []

    if frage_text:
        if (
            zuordnungs_liste
            and zuordnungs_liste[-1].get("frage") == frage_text
            and _norm_pfad(zuordnungs_liste[-1].get("notizordner")) == pfade["notiz_dir"]
        ):
            aktuelle_frage_nr = zuordnungs_liste[-1]["frage_nr"]
            zuordnungs_liste[-1].update({
                "stammbaum_knoten_merker": knoten,
                "seitenpfad": arbeits_link or zuordnungs_liste[-1].get("seitenpfad", ""),
                "pdfname": pdfname or zuordnungs_liste[-1].get("pdfname", "keine_pdf.pdf"),
                "pdf_kennen": pdf_kennen,
                "toolbat_empfehlung": toolbat_empfehlung or zuordnungs_liste[-1].get("toolbat_empfehlung", ""),
            })
        else:
            aktuelle_frage_nr = len(zuordnungs_liste) + 1
            zuordnungs_liste.append({
                "frage_nr": aktuelle_frage_nr,
                "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
                "frage": frage_text,
                "stammbaum_knoten_merker": knoten,
                "seitenpfad": arbeits_link,
                "pdfname": pdfname or "keine_pdf.pdf",
                "notizordner": pfade["notiz_dir"],
                "pdf_kennen": pdf_kennen,
                "toolbat_empfehlung": toolbat_empfehlung,
            })
    else:
        aktuelle_frage_nr = zuordnungs_liste[-1]["frage_nr"] if zuordnungs_liste else 1
        if zuordnungs_liste:
            zuordnungs_liste[-1]["pdf_kennen"] = pdf_kennen
            if toolbat_empfehlung:
                zuordnungs_liste[-1]["toolbat_empfehlung"] = toolbat_empfehlung
            if pdfname:
                zuordnungs_liste[-1]["pdfname"] = pdfname

    letzter_fragetext = zuordnungs_liste[-1]["frage"] if zuordnungs_liste else frage_text
    with open(pfade["textdokument_py"], "w", encoding="utf-8") as f:
        f.write(
            "# =====================================================================\n"
            f"# HELIXTERMINAL 3: TEXTDOKUMENT.PY ({pfade['fragen_dir']})\n"
            "# Alle Fragen bleiben dauerhaft in ZUORDNUNGS_LISTE erhalten (kein Überschreiben).\n"
            "# =====================================================================\n\n"
            f"AKTUELLE_FRAGE_NR = {aktuelle_frage_nr}\n"
            f"AKTUELLE_FRAGE = {json.dumps(letzter_fragetext, ensure_ascii=False)}\n\n"
            f"ZUORDNUNGS_LISTE = {pprint.pformat(zuordnungs_liste, width=100)}\n"
        )

    # 2. Notizdokument.py (Helix 1) – Zitate strikt pro Knoten halten:
    n_daten = lade_modul_sicher(pfade["notizdokument_py"])
    notizen_chronik = n_daten.get("NOTIZEN_CHRONIK", [])
    if not isinstance(notizen_chronik, list):
        notizen_chronik = []

    if neue_notiz and neue_notiz.strip():
        notizen_chronik.append({
            "frage_nr": aktuelle_frage_nr,
            "ki_schritt": ki_schritt,
            "stammbaum_knoten_merker": knoten,
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
            "notiz": neue_notiz.strip(),
        })

    bisherige_zitate = n_daten.get("ZITATE", [])
    if not isinstance(bisherige_zitate, list):
        bisherige_zitate = [str(bisherige_zitate)] if bisherige_zitate else []
    if isinstance(neue_zitate, list):
        for z in neue_zitate:
            if z and z not in bisherige_zitate:
                bisherige_zitate.append(z)

    gesamt_notizen_lesbar = "\n\n".join(
        f"[Frage #{e['frage_nr']} | KI-Schritt {e['ki_schritt']} | {e['stammbaum_knoten_merker']}]:\n{e['notiz']}"
        for e in notizen_chronik
    ) or n_daten.get("INTERNE_NOTIZEN", "")

    finale_webseite = webseite or n_daten.get("WEBSEITE", "")
    finaler_pfad = arbeits_link or n_daten.get("SEITENPFAD", "")
    finales_pdf = pdfname or n_daten.get("PDFNAME", "keine_pdf.pdf")
    finales_abstract = abstract or n_daten.get("ABSTRACT", "")

    with open(pfade["notizdokument_py"], "w", encoding="utf-8") as f:
        f.write(
            "# =====================================================================\n"
            f"# HELIXTERMINAL 1: NOTIZDOKUMENT.PY ({pfade['notiz_dir']})\n"
            "# =====================================================================\n\n"
            f"STAMMBAUM_KNOTEN_MERKER = {json.dumps(knoten)}\n"
            f"WEBSEITE = {json.dumps(finale_webseite, ensure_ascii=False)}\n"
            f"SEITENPFAD = {json.dumps(finaler_pfad, ensure_ascii=False)}\n"
            f"PDFNAME = {json.dumps(finales_pdf, ensure_ascii=False)}\n"
            f"KI_EINTRAG_PFAD = {json.dumps(pfade['ki_eintrag_py'])}\n\n"
            f"ABSTRACT = {pprint.pformat(finales_abstract)}\n\n"
            f"ZITATE = {pprint.pformat(bisherige_zitate, width=100)}\n\n"
            f"NOTIZEN_CHRONIK = {pprint.pformat(notizen_chronik, width=100)}\n\n"
            f"INTERNE_NOTIZEN = {pprint.pformat(gesamt_notizen_lesbar, width=100)}\n"
        )

    # 3. Separate JSON-Dateien im Notizordner synchron mitschreiben:
    speichere_notizordner_jsons(
        notiz_dir=pfade["notiz_dir"],
        knoten_merker=knoten,
        homepage_autor=finale_webseite,
        link_zur_arbeit=finaler_pfad,
        pdfname=finales_pdf,
        abstract=finales_abstract,
        zitate=bisherige_zitate,
        notizen_chronik=notizen_chronik,
        pdf_volltext=pdf_volltext,
    )
    aktualisiere_globales_nachschlagewerk()


# =====================================================================
# 8. SEPARATER CSV-COMPILER TEIL B (SORTIERT NACH HOMEPAGE_AUTOR)
# =====================================================================
def _lade_bisherige_csv_zeilen(csv_pfad):
    """Liest bestehende CSV-Einträge (inkl. automatischer Migration älterer Spaltennamen)."""
    eintraege = {}
    if not os.path.exists(csv_pfad):
        return eintraege
    try:
        with open(csv_pfad, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                merker = (row.get("Stammbaum_Knoten_Merker") or "").strip()
                if not merker:
                    continue
                homepage = (row.get("Homepage_Autor") or row.get("Webseite") or "").strip()
                link = (row.get("Link_Zur_Arbeit") or row.get("Seitenpfad") or "").strip()
                zitate_alt = [
                    z.strip() for z in (row.get("Zitate") or "").split("|") if z.strip()
                ]
                if merker not in eintraege:
                    eintraege[merker] = {
                        "Homepage_Autor": homepage,
                        "Stammbaum_Knoten_Merker": merker,
                        "Link_Zur_Arbeit": link,
                        "PDF_Name": row.get("PDF_Name", "keine_pdf.pdf"),
                        "PDF_Pfad": row.get("PDF_Pfad", ""),
                        "Frage_Nr": row.get("Frage_Nr", "1"),
                        "Fragenordner": row.get("Fragenordner", ""),
                        "Notizordner": row.get("Notizordner", ""),
                        "Toolbat_Empfehlung": row.get("Toolbat_Empfehlung", ""),
                        "Zitate_Liste": zitate_alt,
                        "Abstract_JSON_Pfad": row.get("Abstract_JSON_Pfad", ""),
                        "Notizen_JSON_Pfad": row.get("Notizen_JSON_Pfad", ""),
                    }
                else:
                    for z in zitate_alt:
                        if z not in eintraege[merker]["Zitate_Liste"]:
                            eintraege[merker]["Zitate_Liste"].append(z)
    except Exception:
        pass
    return eintraege


def _finde_referenzierte_knoten_in_codeheader(codeheader_pfad, nachschlagewerk):
    """
    Prüft Codeheader.py Teil A auf erwähnte KNOTEN_XXXX, Arbeitslinks oder Zitate
    aus anderen Abhandlungen/Fragenordnern und gibt deren Knoten-Merker zurück.
    """
    gefunden = set()
    if not os.path.exists(codeheader_pfad):
        return gefunden
    try:
        with open(codeheader_pfad, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return gefunden

    for m in re.findall(r"KNOTEN_\d{4}", text):
        if m in nachschlagewerk:
            gefunden.add(m)

    for merker, info in nachschlagewerk.items():
        link = info.get("link_zur_arbeit", "")
        if link and len(link) > 8 and link in text:
            gefunden.add(merker)
            continue
        for zitat in info.get("zitate", []):
            z_kurz = str(zitat).strip()
            if len(z_kurz) >= 20 and z_kurz in text:
                gefunden.add(merker)
                break
    return gefunden


def kompiliere_csv_teil_b(pdf_kennen_ueberschreibung=None, toolbat_status=""):
    """
    Kompiliert 'zitatenliste.csv' im aktiven Fragenordner:
    - Sortiert Zitate nach 'Homepage_Autor' (Webseite).
    - Trennt Zitate sauber nach ihrem echten Stammbaumknoten (filtert fremde Knoten aus)
      und bindet referenzierte Einträge aus dem globalen Nachschlagewerk ein.
    - Trägt die Pfade zu 'abstract.json' und 'interne_notizen.json' sowie die exakten
      Schalter (PDF_Kennen, Abstrakt_Kennen, Interne_Notiz_Kennen) ein.
    """
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    nachschlagewerk = aktualisiere_globales_nachschlagewerk()

    n_daten = lade_modul_sicher(pfade["notizdokument_py"])
    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    t_liste = t_daten.get("ZUORDNUNGS_LISTE", [])
    letzter_t = t_liste[-1] if t_liste else {}

    akt_frage_nr = str(letzter_t.get("frage_nr", 1))
    empfehlung = toolbat_status or letzter_t.get("toolbat_empfehlung", "")
    knoten_merker = n_daten.get("STAMMBAUM_KNOTEN_MERKER") or cfg.get("letzter_stammbaum_knoten", "KNOTEN_0000")

    if knoten_merker == "KNOTEN_0000" or not hole_stammbaum_knoten_per_merker(knoten_merker):
        knoten_merker = registriere_stammbaum_knoten(
            webseite=n_daten.get("WEBSEITE", ""),
            seitenpfad=n_daten.get("SEITENPFAD", ""),
            pdf_downloads=[n_daten.get("PDFNAME", "keine_pdf.pdf")],
            notizordner=pfade["notiz_dir"],
        )
        nachschlagewerk = aktualisiere_globales_nachschlagewerk()

    # Bisherige aktive CSV-Zeilen laden:
    eintraege_map = _lade_bisherige_csv_zeilen(pfade["zitaten_csv"])

    # Zu sammelnde Knoten: bisherige CSV + aktueller Knoten + in Codeheader.py referenzierte Abhandlungen
    relevante_knoten = set(eintraege_map.keys())
    relevante_knoten.add(knoten_merker)
    for _m_id, _m_info in nachschlagewerk.items():
        if _norm_pfad(_m_info.get('fragenordner', '')) == pfade['fragen_dir']:
            relevante_knoten.add(_m_id)
    for t_eintrag in t_liste:
        m = t_eintrag.get("stammbaum_knoten_merker", "")
        if m and m in nachschlagewerk:
            relevante_knoten.add(m)
    relevante_knoten.update(_finde_referenzierte_knoten_in_codeheader(pfade["codeheader_py"], nachschlagewerk))

    # Fremdzitate sauber ihrem Ursprungsknoten im Nachschlagewerk zuordnen:
    fremdzitat_zu_merker = {}
    for m_id, m_info in nachschlagewerk.items():
        for z in m_info.get("zitate", []):
            fremdzitat_zu_merker.setdefault(z, m_id)

    for z_roh in (n_daten.get("ZITATE") or []):
        ursprung = fremdzitat_zu_merker.get(z_roh, knoten_merker)
        relevante_knoten.add(ursprung)

    # Zeilen aus dem globalen Nachschlagewerk sauber aufbauen & nach Homepage_Autor sortieren:
    fertige_zeilen = []
    for m_id in relevante_knoten:
        info = nachschlagewerk.get(m_id, {})
        alt = eintraege_map.get(m_id, {})

        # Nur Zitate behalten, die wirklich zu diesem Datenknoten gehören:
        eigene_zitate = []
        for z in list(info.get("zitate", [])) + list(alt.get("Zitate_Liste", [])):
            echter_knoten = fremdzitat_zu_merker.get(z, m_id)
            if echter_knoten == m_id and z not in eigene_zitate:
                eigene_zitate.append(z)
        if m_id == knoten_merker:
            for z in (n_daten.get("ZITATE") or []):
                if fremdzitat_zu_merker.get(z, knoten_merker) == knoten_merker and z not in eigene_zitate:
                    eigene_zitate.append(z)

        pdf_k, abs_k, notiz_k = berechne_knoten_schalter_status(m_id, pfade)
        if m_id == knoten_merker and pdf_kennen_ueberschreibung is False:
            pdf_k = False

        notiz_dir = info.get("notizordner") or alt.get("Notizordner") or pfade["notiz_dir"]
        pdf_name = info.get("pdfname") or alt.get("PDF_Name") or "keine_pdf.pdf"
        pdf_pfad = info.get("pdf_pfad") or (f"{notiz_dir}/{pdf_name}" if pdf_name != "keine_pdf.pdf" else "")

        fertige_zeilen.append({
            "Homepage_Autor": info.get("homepage_autor") or alt.get("Homepage_Autor") or "",
            "Stammbaum_Knoten_Merker": m_id,
            "Link_Zur_Arbeit": info.get("link_zur_arbeit") or alt.get("Link_Zur_Arbeit") or "",
            "PDF_Name": pdf_name,
            "PDF_Pfad": pdf_pfad,
            "PDF_Kennen": pdf_k,
            "Abstrakt_Kennen": abs_k,
            "Interne_Notiz_Kennen": notiz_k,
            "Frage_Nr": akt_frage_nr if m_id == knoten_merker else (alt.get("Frage_Nr") or akt_frage_nr),
            "Fragenordner": info.get("fragenordner") or alt.get("Fragenordner") or pfade["fragen_dir"],
            "Notizordner": notiz_dir,
            "Toolbat_Empfehlung": empfehlung if m_id == knoten_merker else (alt.get("Toolbat_Empfehlung") or ""),
            "Zitate": " | ".join(eigene_zitate),
            "Abstract_JSON_Pfad": info.get("abstract_json") or f"{notiz_dir}/abstract.json",
            "Notizen_JSON_Pfad": info.get("notizen_json") or f"{notiz_dir}/interne_notizen.json",
        })

    # Sortierung primär nach Homepage_Autor (Webseite), sekundär nach Knoten-Merker:
    fertige_zeilen.sort(key=lambda r: (r["Homepage_Autor"].lower(), r["Stammbaum_Knoten_Merker"]))

    with open(pfade["zitaten_csv"], mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_SPALTEN, delimiter=";")
        writer.writeheader()
        for r in fertige_zeilen:
            writer.writerow(r)

    print(
        f" [CSV_Teil_B]: '{pfade['zitaten_csv']}' nach Homepage_Autor sortiert & kompiliert "
        f"({len(fertige_zeilen)} Knoten, Fokus: {knoten_merker})."
    )
    return knoten_merker


# =====================================================================
# 9. GEFILTERTER KONTEXT-BUILDER MIT SEPARATEN JSONS & KB-ANZEIGE
# =====================================================================
def baue_gefilterten_kontext_und_kb(anzahl_letzte_fragen=None, notiz_modus=None, modus_phase="verweilen"):
    """
    Baut den minimalen, präzisen KI-Input und berechnet live die Größe in KB:
    - modus_phase == "auto":
      Letzte N Fragen + deren Notizen ('alle' oder 'letzte'), NUR das aktuelle Auto-Abstract,
      KEIN KI-Eintrag.py.
    - modus_phase == "verweilen" (Standard nach Auto / in Toolbat_Physik):
      1. Letzte N Fragen + gewählter Notiz-Modus ('alle' oder 'letzte').
      2. Letztes Abstract aus 'letztes_auto_abstract.json' + alle aktiven Abstracts (Abstrakt_Kennen=True)
         aus den separaten 'abstract.json'-Dateien der CSV.
      3. Aufsummierte Interne Notizen älterer Zitate aus 'interne_notizen.json' (Interne_Notiz_Kennen=True,
         sofern nicht ohnehin gerade zuletzt in auto-Toolbat_Physik durchsucht).
      4. Genau EIN aktives PDF (PDF_Kennen=True) + CSV-Link-Übersicht (außer gesperrt durch KI-Eintrag.py!).
      5. Freigegebene Helix-Terminals (einsehen=True).
    """
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    schalter = lade_quellen_schalter(pfade)
    n_fragen = (
        anzahl_letzte_fragen
        if anzahl_letzte_fragen is not None
        else int(cfg.get("kontext_anzahl_fragen", 3))
    )
    modus = notiz_modus or cfg.get("kontext_notiz_modus", "letzte")

    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    liste = t_daten.get("ZUORDNUNGS_LISTE", [])
    gewaehlte_fragen = liste[-n_fragen:] if (n_fragen > 0 and liste) else []

    bausteine = [
        f"=== AKTIVER SPEICHER: {pfade['fragen_dir']} | PHASE: {modus_phase.upper()} | "
        f"LETZTE FRAGEN: {len(gewaehlte_fragen)} (Notiz-Modus: {modus}) ==="
    ]

    # 1. Nummerierte Auswahl der letzten Fragen + Notizen (aus interne_notizen.json):
    for nr_im_kontext, f_eintrag in enumerate(gewaehlte_fragen, start=1):
        f_nr = f_eintrag.get("frage_nr")
        notiz_ordner = _norm_pfad(f_eintrag.get("notizordner", pfade["notiz_dir"]))
        notiz_json = _lade_json_sicher(f"{notiz_ordner}/interne_notizen.json", {})
        chronik = [
            e for e in notiz_json.get("notizen_chronik", [])
            if e.get("frage_nr") == f_nr
        ]
        if not chronik:
            n_mod = lade_modul_sicher(f"{notiz_ordner}/Notizdokument.py")
            chronik = [e for e in n_mod.get("NOTIZEN_CHRONIK", []) if e.get("frage_nr") == f_nr]

        if modus == "letzte" and chronik:
            chronik = [chronik[-1]]

        notiz_text = "\n".join(
            f"  -> [KI-Schritt {c.get('ki_schritt')} | {c.get('stammbaum_knoten_merker')}]: {c.get('notiz')}"
            for c in chronik
        ) or "  (Noch keine Einzelnotiz)"

        bausteine.append(
            f"\n[Kontext-Frage {nr_im_kontext}/{len(gewaehlte_fragen)} -> Frage #{f_nr} | "
            f"Knoten: {f_eintrag.get('stammbaum_knoten_merker')}]: {f_eintrag.get('frage')}\n{notiz_text}"
        )

    # 2. Spezielle JSON des letzten Auto-Laufs:
    auto_abs = _lade_json_sicher(pfade["letztes_auto_abstract_json"], {})
    letzter_auto_knoten = schalter.get("letzter_auto_knoten") or auto_abs.get("stammbaum_knoten_merker", "")
    geladene_abstrakt_knoten = set()

    if auto_abs.get("abstract"):
        _, abs_erlaubt, _ = berechne_knoten_schalter_status(letzter_auto_knoten, pfade)
        if modus_phase == "auto" or abs_erlaubt:
            bausteine.append(
                f"\n=== LETZTES AUTO-ABSTRACT (JSON | {letzter_auto_knoten} | {auto_abs.get('link_zur_arbeit', '')}) ===\n"
                f"{auto_abs['abstract']}"
            )
            if letzter_auto_knoten:
                geladene_abstrakt_knoten.add(letzter_auto_knoten)

    # Ab hier: Nach-Auto / Toolbat_Physik-Erweiterungen (CSV-Nachschlagewerk, Einzel-PDF, Helix-Dateien)
    if modus_phase != "auto":
        csv_zeilen = []
        if os.path.exists(pfade["zitaten_csv"]):
            with open(pfade["zitaten_csv"], mode="r", encoding="utf-8") as f:
                csv_zeilen = list(csv.DictReader(f, delimiter=";"))

        # 3. Alle aktiven Abstracts aus der CSV + aufsummierte Interne Notizen älterer Zitate:
        pdf_gesperrt = ist_pdf_wahl_gesperrt(pfade)
        csv_link_uebersicht = []

        for r in csv_zeilen:
            m_id = r.get("Stammbaum_Knoten_Merker", "")
            if not m_id:
                continue
            pdf_k, abs_k, notiz_k = berechne_knoten_schalter_status(m_id, pfade)

            if not pdf_gesperrt:
                csv_link_uebersicht.append(
                    f"  - [{m_id}] Homepage: {r.get('Homepage_Autor')} | Link: {r.get('Link_Zur_Arbeit')} | "
                    f"PDF: {r.get('PDF_Name')} (PDF_Kennen={pdf_k}, Abstrakt={abs_k}, Notiz={notiz_k})"
                )

            # Abstract aus separater JSON laden (falls aktiv und nicht schon über letztes_auto_abstract geladen):
            if abs_k and m_id not in geladene_abstrakt_knoten:
                abs_pfad = r.get("Abstract_JSON_Pfad", "")
                ad = _lade_json_sicher(abs_pfad, {})
                if ad.get("abstract"):
                    bausteine.append(
                        f"\n=== CSV-NACHSCHLAGEWERK ABSTRACT ({m_id} | {r.get('Homepage_Autor')}) ===\n"
                        f"{ad['abstract']}"
                    )
                    geladene_abstrakt_knoten.add(m_id)

            # Interne Notizen älterer/anderer Zitate laden, WENN Interne_Notiz_Kennen=True UND
            # NICHT gerade erst in der letzten auto-Toolbat_Physik dort gesucht wurde:
            if notiz_k and m_id != letzter_auto_knoten:
                notiz_pfad = r.get("Notizen_JSON_Pfad", "")
                nd = _lade_json_sicher(notiz_pfad, {})
                alte_chronik = nd.get("notizen_chronik", [])
                if alte_chronik:
                    kompakt = "\n".join(
                        f"  -> [Frage #{c.get('frage_nr')} | KI {c.get('ki_schritt')}]: {c.get('notiz')}"
                        for c in alte_chronik[-3:]
                    )
                    bausteine.append(
                        f"\n=== AUFSUMMIERTE INTERNE NOTIZEN AUS DATENSTAMM ({m_id} | {r.get('Link_Zur_Arbeit')}) ===\n"
                        f"{kompakt}"
                    )

        if csv_link_uebersicht and not pdf_gesperrt:
            bausteine.append(
                "\n=== VERFÜGBARE CSV-QUELLEN & PDF-LINKS (SORTIERT NACH HOMEPAGE_AUTOR) ===\n"
                + "\n".join(csv_link_uebersicht)
            )
        elif pdf_gesperrt:
            bausteine.append(
                "\n=== HINWEIS ZU PDF-WAHL & ABSTRACTS ===\n"
                "Empfehlung steht auf KI-Eintrag.py (bzw. Codeheader.py noch nicht beantragt): "
                "Kein PDF im Input, PDF-Wahl gesperrt, alle Abstracts fest aktiv."
            )

        # 4. Genau EIN aktives PDF einspeisen (sofern nicht durch KI-Eintrag.py gesperrt):
        aktiver_pdf_merker = schalter.get("aktives_pdf_knoten", "")
        if aktiver_pdf_merker and not pdf_gesperrt:
            pdf_text = lade_pdf_text_zu_knoten(aktiver_pdf_merker)
            if pdf_text:
                bausteine.append(f"\n=== AKTIVES PDF IM INPUT ({aktiver_pdf_merker} | PDF_Kennen=True) ===\n{pdf_text}")

        # 5. Beliebig viele Helix-Terminals einspeisen (einsehen == True):
        for datei_pfad, darf_einsehen in cfg.get("helix_input_dateien", {}).items():
            if darf_einsehen and os.path.exists(datei_pfad):
                with open(datei_pfad, "r", encoding="utf-8") as f:
                    inhalt = f.read().strip()
                if inhalt:
                    bausteine.append(f"\n=== HELIX-INPUT ({datei_pfad} | einsehen=True) ===\n{inhalt}")

    if modus_phase != "auto":
        try:
            from Stammbaum_CSV_Fenster import baue_ki_orientierungs_block
            orientierung = baue_ki_orientierungs_block()
            if orientierung:
                bausteine.append("\n" + orientierung)
        except Exception as _e:
            print(f"[Hinweis Orientierungs-Block: {_e}]")

    gesamt_text = "\n".join(bausteine)
    kbyte = round(len(gesamt_text.encode("utf-8")) / 1024.0, 2)
    return gesamt_text, kbyte


# =====================================================================
# 10. CSV-PLOTTER (FÜR CODEHEADER.PY) & STAMMBAUM-INSPEKTOR
# =====================================================================
def plotte_csv_codeheader_uebersicht(starte_grafik=False):
    """
    Gibt die sortierte zitatenliste.csv übersichtlich aus und plottet sie optional
    als visuelle Tabelle (inkl. Querverweis auf KI-Eintrag.py / Codeheader.py).
    """
    pfade = hole_aktive_pfade()
    csv_pfad = pfade["zitaten_csv"]
    if not os.path.exists(csv_pfad):
        print(" [CSV-Plotter]: Noch keine zitatenliste.csv im aktiven Fragenordner vorhanden.")
        return

    with open(csv_pfad, mode="r", encoding="utf-8") as f:
        zeilen = list(csv.DictReader(f, delimiter=";"))

    print("\n" + "=" * 100)
    print(f" 📊 GEPLOTTETE CSV-ÜBERSICHT ZU CODEHEADER.PY ({csv_pfad} | Sortiert nach Homepage_Autor)")
    print(f" {LEITSATZ_CODEHEADER}")
    print("-" * 100)
    for idx, r in enumerate(zeilen, start=1):
        anz_zitate = len([z for z in (r.get("Zitate") or "").split("|") if z.strip()])
        print(
            f" [{idx}] {r.get('Stammbaum_Knoten_Merker')} | Autor/Web: {r.get('Homepage_Autor')[:34]:<34} | "
            f"PDF={r.get('PDF_Kennen'):<5} | Abs={r.get('Abstrakt_Kennen'):<5} | "
            f"Notiz={r.get('Interne_Notiz_Kennen'):<5} | Zitate: {anz_zitate}"
        )
    print("=" * 100)

    if starte_grafik:
        from Stammbaum_CSV_Fenster import oeffne_stammbaum_und_csv_fenster
        oeffne_stammbaum_und_csv_fenster()
        return
    if False and zeilen:
        try:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(11, max(3.5, 1.2 + 0.55 * len(zeilen))))
            fig.canvas.manager.set_window_title(f"CSV-Plot zu Codeheader.py ({pfade['fragen_dir']})")
            ax.axis("off")
            tab_daten = []
            for r in zeilen:
                anz_z = len([z for z in (r.get("Zitate") or "").split("|") if z.strip()])
                tab_daten.append([
                    r.get("Homepage_Autor", "")[:32],
                    r.get("Stammbaum_Knoten_Merker", ""),
                    r.get("PDF_Name", "")[:22],
                    str(r.get("PDF_Kennen", "")),
                    str(r.get("Abstrakt_Kennen", "")),
                    str(r.get("Interne_Notiz_Kennen", "")),
                    str(anz_z),
                ])
            spalten = ["Homepage (Autor)", "Knoten", "PDF", "PDF_Kennen", "Abstrakt", "Notiz", "#Zitate"]
            tabelle = ax.table(cellText=tab_daten, colLabels=spalten, loc="center", cellLoc="left")
            tabelle.auto_set_font_size(False)
            tabelle.set_fontsize(8.5)
            tabelle.scale(1, 1.35)
            ax.set_title(f"Nachschlagewerk & Schalter ({csv_pfad})", pad=14, fontsize=11, fontweight="bold")
            plt.tight_layout()
            plt.show()
        except Exception as e:
            print(f" [Hinweis beim Öffnen des CSV-Plot-Fensters: {e}]")


def inspektor_csv_und_stammbaum(direkt_knoten=""):
    """
    Interaktiver CSV-, JSON- & Schalter-Inspektor für die Toolbar:
    - Zeigt alle Knoten sortiert nach Homepage_Autor.
    - Öffnet Stammbaumknoten + separate abstract.json / interne_notizen.json.
    - Erlaubt das gezielte Umschalten des aktiven PDFs und einzelner Abstracts (unter Beachtung der Sperrlogik).
    """
    pfade = hole_aktive_pfade()
    if direkt_knoten:
        k = hole_stammbaum_knoten_per_merker(direkt_knoten)
        print(f"\n [STAMMBAUM-KNOTEN {direkt_knoten}]:\n{json.dumps(k, ensure_ascii=False, indent=2)}")
        return

    plotte_csv_codeheader_uebersicht(starte_grafik=False)
    print(
        " Aktionen: [KNOTEN_XXXX] Stammbaum & JSONs zeigen | [P] Aktives PDF wechseln | "
        "[A] Abstract an/aus | [G] CSV-Grafik plotten | [ENTER] Zurück"
    )
    wahl = input(" Auswahl: ").strip()
    if not wahl:
        return
    if wahl.lower() == "g":
        plotte_csv_codeheader_uebersicht(starte_grafik=True)
    elif wahl.lower() == "p":
        if ist_pdf_wahl_gesperrt(pfade):
            print(" [Gesperrt]: PDF-Wahl wird erst freigegeben, wenn Codeheader.py beantragt wurde (nicht bei KI-Eintrag.py).")
        else:
            ziel = input(" Knoten-Merker oder CSV-Link für PDF_Kennen=True eingeben (oder 'aus'): ").strip()
            if ziel:
                setze_aktives_pdf_per_link_oder_merker(ziel)
                kompiliere_csv_teil_b()
    elif wahl.lower() == "a":
        if not sind_abstrakte_abwaehlbar(pfade):
            print(" [Gesperrt]: Bei Empfehlung KI-Eintrag.py sind Abstracts nicht abwählbar.")
        else:
            ziel_k = input(" Knoten-Merker (z.B. KNOTEN_0001) eingeben: ").strip()
            status_w = input(" Abstrakt_Kennen auf [T]rue oder [F]alse setzen?: ").strip().lower()
            if ziel_k and status_w in ["t", "f"]:
                setze_abstrakt_kennen_schalter(ziel_k, kennen_aktiv=(status_w == "t"))
                kompiliere_csv_teil_b()
    else:
        knoten = suche_stammbaum_knoten_per_link_oder_webseite(wahl)
        if knoten:
            print(f"\n [DATENSTAMM-KNOTEN]:\n{json.dumps(knoten, ensure_ascii=False, indent=2)}")
            abs_d = _lade_json_sicher(knoten.get("abstract_json", ""), {})
            if abs_d:
                print(f"\n [SEPARATE ABSTRACT.JSON]:\n{json.dumps(abs_d, ensure_ascii=False, indent=2)}")
        else:
            print(f" Kein Knoten zu '{wahl}' in {DATENSTAEMME_REGISTER} gefunden.")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--knoten":
        inspektor_csv_und_stammbaum(direkt_knoten=sys.argv[2])
    elif "--inspektor" in sys.argv:
        inspektor_csv_und_stammbaum()
    elif "--plot" in sys.argv:
        plotte_csv_codeheader_uebersicht(starte_grafik=True)
    elif "--speicherwahl" in sys.argv:
        waehle_oder_erstelle_fragenordner_terminal()
    else:
        kompiliere_csv_teil_b()