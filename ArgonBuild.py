# --- FESTE PFAD-VERANKERUNG ---
import os as _os, sys as _sys
PROJEKT_BASIS = _os.path.dirname(_os.path.abspath(__file__))
if PROJEKT_BASIS not in _sys.path:
    _sys.path.insert(0, PROJEKT_BASIS)
_os.chdir(PROJEKT_BASIS)
# ------------------------------

import os
import csv
import sys
import json
import time
import subprocess
import importlib.util
from google import genai
from google.genai import types

# 1. Gemeinsames Daten-, JSON-, Schalter- und CSV-Fundament aus Etappe 1:
from CSV_Teil_B import (
    LEITSATZ_CODEHEADER,
    LEITSATZ_KI_EINTRAG,
    lade_arbeitsbereich_config,
    speichere_arbeitsbereich_config,
    hole_aktive_pfade,
    lade_quellen_schalter,
    speichere_quellen_schalter,
    erstelle_neuen_notizordner_im_aktiven_fragenordner,
    waehle_oder_erstelle_fragenordner_terminal,
    hole_stammbaum_knoten_per_merker,
    ergaenze_zweiter_link_im_stammbaum,
    trage_verzweigungen_in_stammbaum_ein,
    lade_modul_sicher,
    lade_pdf_text_zu_knoten,
    haenge_frage_und_notiz_an,
    baue_gefilterten_kontext_und_kb,
    ist_pdf_wahl_gesperrt,
    setze_aktives_pdf_per_link_oder_merker,
    aktualisiere_oder_erweitere_zitat_in_csv,
    kompiliere_csv_teil_b,
    inspektor_csv_und_stammbaum,
)

# 2. Interaktive Physik-Tools, Kreuz-Plotter & Falstad-Liste aus Etappe 3:
from Toolbat_Physik import (
    oeffne_mit_kreuzplot_h2_und_h4,
    verwalte_falstad_programmliste,
    verwalte_kontext_integer_und_notizmodus,
    verwalte_beliebige_helix_inputs,
    abfrage_leeres_ki_eintrag2,
    haenge_entwurf_an_codeheader_teil_a_an,
)


# 3. Dynamisches Laden von 'auto-Toolbat_Physik.py' aus Etappe 2 (wegen Bindestrich im Dateinamen):
def _lade_auto_toolbat_modul():
    basis_dir = os.path.dirname(os.path.abspath(__file__))
    modul_pfad = os.path.join(basis_dir, "auto-Toolbat_Physik.py")
    spec = importlib.util.spec_from_file_location("auto_toolbat_physik", modul_pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


auto_toolbat = _lade_auto_toolbat_modul()

# =====================================================================
# 1. GRUNDEINSTELLUNGEN & VERTEX AI VERBINDUNG
# =====================================================================
_KEY_PFAD = os.path.join(PROJEKT_BASIS, '_vertex_key.txt')
MEIN_API_KEY = os.environ.get('VERTEX_API_KEY') or (
    open(_KEY_PFAD, encoding='utf-8').read().strip()
    if os.path.exists(_KEY_PFAD) else ''
)

client = genai.Client(
    vertexai=True,
    api_key=MEIN_API_KEY
)

MODELL_LISTE = [
    "gemini-3.1-pro-preview",  # Tiefenanalyse & Physik-Herleitung
    "gemini-3.5-flash",        # Schnelles Standardmodell
    "gemini-3-flash-preview",  # Alternative
    "gemini-3.5-flash-lite",   # Sparsames Backup-Modell
]

MAX_KI_WECHSEL = 3  # Maximale Wechsel KI 1 <-> KI 2 innerhalb einer Auto-Kette
HELIX_BEFEHL = "hx"

STANDARD_NOTIZEN = """
Antworte präzise, wissenschaftlich fundiert und ohne Füllwörter.
Nutze für deine innere Berechnung folgende feste Logik-Struktur:

class KontextHandover_State:
    def __init__(self):
        self.fokus_letzte_frage = True
        self.analysiere_interne_notizen_von_ki1 = True
        self.analysiere_geoeffnete_reiter_und_pdfs = True
        self.ignoriere_alten_smalltalk = True
"""

SYSTEMWISSEN_STAMMBAUM_MERKER = f"""
SYSTEM-HINWEIS ZU CSV, SEPARATEN JSONS, TOOLBAR & STAMMBAUMKNOTEN:
- In 'zitatenliste.csv' (kompiliert über Codeheader.py Teil B / CSV_Teil_B.py) ist jeder Datenknoten
  nach 'Homepage_Autor' sortiert und trägt einen 'Stammbaum_Knoten_Merker' (z.B. KNOTEN_0001) sowie 'Link_Zur_Arbeit'.
- Du kannst den Webseite-Eintrag aus auto-Toolbat_Physik jederzeit mit dem 2. Direktlink zur Arbeit
  ergänzen ('link_zur_arbeit'), damit die Arbeit im Datenstamm eindeutig identifiziert wird.
- Abstracts und Interne Notizen liegen ressourcenschonend in separaten JSON-Dateien pro Notizordner.
- Für Codeheader.py gilt: {LEITSATZ_CODEHEADER}
- Geschuetzte Python-Applets liegen in 'Applets/' (aktiv in 'Eintrag.py'); generierter KI-Analysecode ohne Zitatbloecke landet in 'KI-Eintrag1.py'..'N' ({LEITSATZ_KI_EINTRAG})
"""

# Persistenter PDF-Arbeitsspeicher in ArgonBuild (bleibt beim Verweilen im Input erhalten!):
PERSISTENTER_PDF_SPEICHER = ""
LETZTE_GELADENE_PDF = "keine_pdf.pdf"


# =====================================================================
# 2. KI-AUFRUF, SPRACHEINGABE/-AUSGABE, HELIX & PDF-SYNCHRONISATION
# =====================================================================
def frage_ki(prompt_text, als_json=False):
    """Sendet Anfragen an Vertex AI mit automatischem Modell-Fallback."""
    konfig = types.GenerateContentConfig(
        temperature=0.2,
        response_mime_type="application/json" if als_json else "text/plain"
    )
    for modell in MODELL_LISTE:
        try:
            res = client.models.generate_content(
                model=modell,
                contents=prompt_text,
                config=konfig
            )
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            print(f"[ArgonBuild | Modellwechsel nach Fehler bei {modell}: {e}]")
            time.sleep(1)
    return "{}" if als_json else "Fehler: Keine Antwort von den Modellen erhalten."


def sprich(text):
    print(f"\n[Argon]:\n{text}\n")
    clean_text = text.replace("*", "").replace("#", "").replace('"', "").replace("`", "")
    try:
        subprocess.run(["termux-tts-speak", clean_text])
    except FileNotFoundError:
        pass


def hoere_zu(eingabe_hinweis):
    try:
        ergebnis = subprocess.run(["termux-speech-to-text"], capture_output=True, text=True)
        frage = ergebnis.stdout.strip()
        print(f"[Du]: {frage}")
        return frage
    except FileNotFoundError:
        return input(eingabe_hinweis).strip()


def starte_helix(titel, dateipfad):
    os.makedirs(os.path.dirname(dateipfad) or ".", exist_ok=True)
    if not os.path.exists(dateipfad):
        open(dateipfad, "w", encoding="utf-8").close()
    print(f" -> Öffne {titel}: {dateipfad}")
    subprocess.Popen(
        f'start "{titel}" cmd /k "{HELIX_BEFEHL} \"{dateipfad}\""',
        shell=True
    )


def lese_datei_sicher(pfad, max_zeichen=12000):
    if os.path.exists(pfad):
        with open(pfad, "r", encoding="utf-8") as f:
            return f.read()[-max_zeichen:]
    return ""


def synchronisiere_persistenten_pdf_speicher():
    """
    Hält PERSISTENTER_PDF_SPEICHER im Input von ArgonBuild synchron zu den Sperr- und CSV-Regeln:
    - Wenn die Empfehlung aus auto-Toolbat_Physik 'KI-Eintrag.py' lautet (und Codeheader.py noch
      nicht beantragt wurde), wird KEIN PDF im Input gehalten.
    - Wenn in Toolbat_Physik / CSV ein einzelnes PDF auf 'PDF_Kennen = True' steht, wird genau
      dieses PDF im Input von ArgonBuild bereitgehalten (nicht gelöscht beim Verweilen!).
    """
    global PERSISTENTER_PDF_SPEICHER, LETZTE_GELADENE_PDF
    pfade = hole_aktive_pfade()

    if ist_pdf_wahl_gesperrt(pfade):
        PERSISTENTER_PDF_SPEICHER = ""
        LETZTE_GELADENE_PDF = "keine_pdf.pdf"
        return

    schalter = lade_quellen_schalter(pfade)
    aktiver_merker = schalter.get("aktives_pdf_knoten", "")
    if aktiver_merker:
        knoten = hole_stammbaum_knoten_per_merker(aktiver_merker)
        pdfs = (knoten.get("pdf_downloads") or []) if knoten else []
        neuer_text = lade_pdf_text_zu_knoten(aktiver_merker)
        if neuer_text:
            PERSISTENTER_PDF_SPEICHER = neuer_text
            LETZTE_GELADENE_PDF = pdfs[-1] if pdfs else LETZTE_GELADENE_PDF


def sichere_chat_memory_zeile(pfade, frage_nr, knoten_merker, frage, antwort, links, kb):
    """Protokolliert jeden Durchlauf kompakt in der chat_memory.csv des aktiven Fragenordners."""
    csv_pfad = pfade["chat_memory_csv"]
    neu = not os.path.exists(csv_pfad)
    with open(csv_pfad, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        if neu:
            writer.writerow([
                "Frage_Nr", "Stammbaum_Knoten_Merker", "Kontext_KB",
                "Frage", "Antwort_KI", "Besuchte_Links"
            ])
        writer.writerow([
            frage_nr,
            knoten_merker,
            kb,
            frage,
            str(antwort or "")[:15000],
            ", ".join(links or []),
        ])


def sammle_alle_aktiven_csv_abstracts(pfade):
    """Lädt alle auf Abstrakt_Kennen=True stehenden Abstracts aus den separaten JSONs der CSV."""
    csv_pfad = pfade["zitaten_csv"]
    if not os.path.exists(csv_pfad):
        return ""
    bloecke = []
    try:
        with open(csv_pfad, mode="r", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter=";"):
                if str(r.get("Abstrakt_Kennen", "True")).lower() == "true":
                    abs_pfad = r.get("Abstract_JSON_Pfad", "")
                    if abs_pfad and os.path.exists(abs_pfad):
                        with open(abs_pfad, "r", encoding="utf-8") as jf:
                            ad = json.load(jf)
                        if ad.get("abstract"):
                            bloecke.append(
                                f"[{r.get('Stammbaum_Knoten_Merker')} | {r.get('Homepage_Autor')}]: {ad['abstract']}"
                            )
    except Exception:
        pass
    return "\n\n".join(bloecke)


# =====================================================================
# 3. DIE KOMPLETTE AUTO-KETTE (KI 1 IN AUTO-TOOLBAT ⇄ KI 2 BIS VERWEILEN)
# =====================================================================
def fuehre_kette_ki1_ki2_bis_verweilen_aus(
    nutzer_frage, behalte_bisheriges_pdf=None
):
    """
    Auto-Kette KI 1 <-> KI 2:
    - Reicht Stammbaum-Verzweigungen von KI 1 an KI 2 weiter und erlaubt KI 2,
      weitere Empfehlungen/Links direkt in Stammbaum & CSV einzutragen.
    - Bei 'verweilen = true' waehlt KI 2 gezielt ['empfehlung_1', 'empfehlung_2'],
      einzelne Schritte ODER ['keine'] (bei reinen Recherche-/Stammbaum-Fragen).
    """
    global PERSISTENTER_PDF_SPEICHER, LETZTE_GELADENE_PDF
    from Toolbat_Physik import (
        aktiviere_applet_in_eintrag,
        liste_verfuegbare_applets,
    )

    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()

    if behalte_bisheriges_pdf is False:
        PERSISTENTER_PDF_SPEICHER = ""
        LETZTE_GELADENE_PDF = "keine_pdf.pdf"
        auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=False)

    cfg["pdf_vermerken_status"] = False
    cfg["verweilen_status"] = False
    speichere_arbeitsbereich_config(cfg)

    aktuelle_suchfrage = nutzer_frage
    alle_besuchten_links = []
    kumulierte_ki1_notizen = ""
    letzte_ki2_daten = {}
    letzter_knoten_merker = cfg.get("letzter_stammbaum_knoten", "KNOTEN_0001")
    chronologischer_ki_zaehler = 0

    for wechsel in range(1, MAX_KI_WECHSEL + 1):
        gefilterter_auto_kontext, aktuelle_kb = baue_gefilterten_kontext_und_kb(
            modus_phase="auto"
        )
        print(
            f"\n[AUTO-KETTE {wechsel}/{MAX_KI_WECHSEL} | "
            f"Ordner: {pfade['notiz_dir']} | {aktuelle_kb} KB]"
        )

        # SCHRITT A: KI 1 (Navigator in auto-Toolbat_Physik)
        chronologischer_ki_zaehler += 1
        start_links = auto_toolbat.argon_link_finder(
            aktuelle_suchfrage, gefilterter_auto_kontext
        )
        ki1_erg = auto_toolbat.ki1_forschungs_navigator_auto(
            such_frage=aktuelle_suchfrage,
            start_links=start_links,
            pfade=pfade,
            bisherige_ki1_notizen=kumulierte_ki1_notizen,
        )

        kumulierte_ki1_notizen = ki1_erg["ki1_notizen"]
        letzter_knoten_merker = ki1_erg["knoten_merker"]
        ki1_verzweigungen = ki1_erg.get("stammbaum_verzweigungen", [])
        for lnk in ki1_erg["besuchte_links"]:
            if lnk not in alle_besuchten_links:
                alle_besuchten_links.append(lnk)

        # SCHRITT B: KI 2 (Synthese, Stammbaum-Pflege & Toolbat-Entscheidung)
        chronologischer_ki_zaehler += 1
        gefilterter_auto_kontext, aktuelle_kb = baue_gefilterten_kontext_und_kb(
            modus_phase="auto"
        )
        aktiver_pdf_block, aktive_pdf_namen = (
            auto_toolbat.baue_aktiven_auto_pdf_input(max_zeichen_gesamt=15000)
        )
        alle_csv_abstracts = sammle_alle_aktiven_csv_abstracts(pfade)
        verfuegbare_applets = liste_verfuegbare_applets()
        aktives_applet = lade_arbeitsbereich_config().get(
            "aktives_applet_name", "Eintrag.py"
        )

        gehaltenes_pdf_zusatz = ""
        if PERSISTENTER_PDF_SPEICHER and not aktiver_pdf_block:
            gehaltenes_pdf_zusatz = PERSISTENTER_PDF_SPEICHER[:12000]

        ki2_prompt = (
            f"{STANDARD_NOTIZEN}\n{SYSTEMWISSEN_STAMMBAUM_MERKER}\n\n"
            f"=== AUTO-KONTEXT ({aktuelle_kb} KB | OHNE EINTRAG.PY) ===\n"
            f"{gefilterter_auto_kontext}\n\n"
            f"=== AKTIVE ABSTRACTS AUS NACHSCHLAGEWERK ===\n"
            f"{alle_csv_abstracts or '(Noch keine)'}\n\n"
            f"=== UEBERGABE VON KI 1 (KNOTEN: {letzter_knoten_merker}) ===\n"
            f"Homepage: {ki1_erg['homepage_autor']} | "
            f"Link: {ki1_erg['link_zur_arbeit']}\n"
            f"Bereits von KI 1 im Stammbaum eingetragene Verzweigungen: "
            f"{json.dumps(ki1_verzweigungen, ensure_ascii=False)}\n"
            f"Zitate KI 1: {json.dumps(ki1_erg['zitate_letzte_runde'], ensure_ascii=False)}\n"
            f"Abstract KI 1:\n{ki1_erg['abstract']}\n\n"
            f"Notizen KI 1:\n{kumulierte_ki1_notizen}\n\n"
            f"Aktive PDFs ({aktive_pdf_namen}):\n"
            f"{aktiver_pdf_block or gehaltenes_pdf_zusatz or '(Kein PDF)'}\n\n"
            f"=== VERFUEGBARE PYTHON-APPLETS FUER EINTRAG.PY ===\n"
            f"Vorrat in Applets/: {verfuegbare_applets} (Aktuell aktiv: {aktives_applet})\n\n"
            f"=== ANWEISUNG FUER KI 2 (WECHSEL {wechsel}/{MAX_KI_WECHSEL}) ===\n"
            f"Nutzer-Frage: '{nutzer_frage}' | Fokus: '{aktuelle_suchfrage}'\n"
            f"WICHTIG:\n"
            f"1. Du kannst Web-Empfehlungen/Links direkt ueber 'stammbaum_verzweigungen' "
            f"in den Stammbaum und die CSV eintragen (verweise dafuer NICHT erst auf manuelles Umbauen!).\n"
            f"2. Wenn 'verweilen'==true ist, entscheidet 'toolbat_auto_schritte', was sofort "
            f"ohne Stopp ausgefuehrt wird: Waehle ['keine'], wenn der Nutzer nur eine Recherche-, "
            f"Uebersichts- oder Stammbaum-Frage gestellt hat und noch keine Applet-Auswertung "
            f"oder Rechnung verlangt!\n\n"
            f"Erstelle ein JSON-Objekt mit genau diesen Feldern:\n"
            f"- 'antwort': Praezise Antwort an den Nutzer.\n"
            f"- 'interne_notiz_ki2': Strukturierte Notiz fuer Notizdokument.py.\n"
            f"- 'homepage_autor': Hauptwebseite / Homepage des Autors.\n"
            f"- 'link_zur_arbeit': 2. Direktlink zur konkreten Arbeit.\n"
            f"- 'abstract': Abstract der Arbeit.\n"
            f"- 'zitate': JSON-Liste zentraler Formeln/Zitate fuer die CSV.\n"
            f"- 'stammbaum_verzweigungen': Liste [{{'name': 'Programm/Thema -> Titel', "
            f"'homepage_autor': 'https://...', 'url': 'https://...', 'notiz': 'Kurzinfo'}}] "
            f"fuer direkte Stammbaum-/CSV-Eintraege (sonst []).\n"
            f"- 'verweilen': true (Auto beenden) oder false (KI 1 sucht weiter).\n"
            f"- 'pdf_kennen': true (PDF behalten) oder false (vor naechster Suche loeschen).\n"
            f"- 'pdf_einzel_kennen': Objekt {{'datei.pdf': true/false}} oder {{}}.\n"
            f"- 'naechste_suchfrage_fuer_ki1': Suchanweisung falls verweilen==false (sonst '').\n"
            f"- 'codeheader_teil_a_vorbereitung': Optionaler Code-Entwurf fuer Codeheader.py Teil A.\n"
            f"- 'toolbat_empfehlung': PFLICHT bei verweilen==true! Nenne z.B. "
            f"'Eintrag.py -> Empfehlung 1 & 2' (fuer Applet-Test/Vollbild, sperrt PDF-Wahl), "
            f"'Codeheader.py -> Empfehlung 2' (fuer Theorie-Rechnung, PDF-Wahl frei) ODER "
            f"'Codeheader.py (Stammbaum aktualisiert – bereit im Cockpit)' (falls keine Sofort-Rechnung).\n"
            f"- 'gewaehltes_applet': Dateiname aus {verfuegbare_applets} fuer Eintrag.py (oder 'behalten').\n"
            f"- 'toolbat_auto_schritte': ['empfehlung_1', 'empfehlung_2'], ['empfehlung_1'], "
            f"['empfehlung_2'] ODER ['keine'] (bei reinen Recherche-/Stammbaum-Fragen ohne Rechenauftrag!).\n"
            f"- 'will_resuemee_schreiben': true oder false."
        )

        print(" [KI 2]: Analysiert Ergebnisse, pflegt Stammbaum & bestimmt nahtlose Aktion...")
        roh_ki2 = frage_ki(ki2_prompt, als_json=True)
        try:
            letzte_ki2_daten = json.loads(roh_ki2)
            if isinstance(letzte_ki2_daten, list):
                letzte_ki2_daten = (
                    letzte_ki2_daten[0]
                    if (letzte_ki2_daten and isinstance(letzte_ki2_daten[0], dict))
                    else {}
                )
            if not isinstance(letzte_ki2_daten, dict):
                letzte_ki2_daten = {}
        except Exception:
            letzte_ki2_daten = {
                "antwort": roh_ki2,
                "interne_notiz_ki2": roh_ki2,
                "verweilen": True,
                "pdf_kennen": True,
                "toolbat_auto_schritte": ["keine"],
            }

        # Falls KI 2 eigene Stammbaum-Verzweigungen mitgibt, direkt vor CSV-Lauf sichern:
        ki2_verzweigungen = letzte_ki2_daten.get("stammbaum_verzweigungen", [])
        if isinstance(ki2_verzweigungen, list) and ki2_verzweigungen:
            neue_k = trage_verzweigungen_in_stammbaum_ein(
                ki2_verzweigungen, bezugs_merker=letzter_knoten_merker
            )
            print(
                f" 🌿 [KI 2 -> Stammbaum]: {len(ki2_verzweigungen)} "
                f"Verzweigung(en) ergaenzt ({neue_k})."
            )

        # Leere Schritt-Liste [] explizit als ['keine'] schuetzen:
        if (
            "toolbat_auto_schritte" in letzte_ki2_daten
            and isinstance(letzte_ki2_daten["toolbat_auto_schritte"], list)
            and len(letzte_ki2_daten["toolbat_auto_schritte"]) == 0
        ):
            letzte_ki2_daten["toolbat_auto_schritte"] = ["keine"]

        soll_verweilen = bool(letzte_ki2_daten.get("verweilen", True))
        pdf_kennen_wahl = bool(letzte_ki2_daten.get("pdf_kennen", True))
        pdf_einzel_map = letzte_ki2_daten.get("pdf_einzel_kennen", {})
        naechste_ki1_frage = str(
            letzte_ki2_daten.get("naechste_suchfrage_fuer_ki1", "")
        ).strip()

        homepage_autor = str(
            letzte_ki2_daten.get("homepage_autor") or ki1_erg["homepage_autor"]
        ).strip()
        link_zur_arbeit = str(
            letzte_ki2_daten.get("link_zur_arbeit") or ki1_erg["link_zur_arbeit"]
        ).strip()
        abstract_final = str(
            letzte_ki2_daten.get("abstract") or ki1_erg["abstract"]
        ).strip()

        zitate_kombiniert = list(ki1_erg.get("zitate_letzte_runde") or [])
        ki2_zitate = letzte_ki2_daten.get("zitate", [])
        if isinstance(ki2_zitate, list):
            for z in ki2_zitate:
                if str(z).strip() and str(z).strip() not in zitate_kombiniert:
                    zitate_kombiniert.append(str(z).strip())

        interne_notiz_ki2 = (
            str(letzte_ki2_daten.get("interne_notiz_ki2", "")).strip()
            or kumulierte_ki1_notizen
        )
        ist_ende_von_auto = bool(
            soll_verweilen or not naechste_ki1_frage or wechsel == MAX_KI_WECHSEL
        )

        if not ist_ende_von_auto:
            auto_toolbat.finalisiere_auto_schritt_oder_abschluss(
                frage_text=nutzer_frage,
                ki_schritt=chronologischer_ki_zaehler,
                interne_notiz=interne_notiz_ki2,
                homepage_autor=homepage_autor,
                link_zur_arbeit=link_zur_arbeit,
                pdfname=ki1_erg["haupt_pdf"],
                abstract=abstract_final,
                zitate_letzte_runde=zitate_kombiniert,
                ist_auto_abschluss=False,
                knoten_merker=letzter_knoten_merker,
            )
            if isinstance(pdf_einzel_map, dict) and pdf_einzel_map:
                auto_toolbat.aktualisiere_mehrere_pdfs_kennen(
                    einzel_entscheidungen=pdf_einzel_map
                )
            elif pdf_kennen_wahl:
                auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=True)
            else:
                PERSISTENTER_PDF_SPEICHER = ""
                LETZTE_GELADENE_PDF = "keine_pdf.pdf"
                auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=False)

            aktuelle_suchfrage = naechste_ki1_frage
            print(f" [KI 2 -> KI 1]: Suche weiter nach: '{aktuelle_suchfrage}'")
        else:
            if isinstance(pdf_einzel_map, dict) and pdf_einzel_map:
                auto_toolbat.aktualisiere_mehrere_pdfs_kennen(
                    einzel_entscheidungen=pdf_einzel_map
                )
            haupt_pdf_name, haupt_pdf_text = auto_toolbat.hole_haupt_auto_pdf_und_text()
            if haupt_pdf_text:
                PERSISTENTER_PDF_SPEICHER = haupt_pdf_text
                LETZTE_GELADENE_PDF = haupt_pdf_name

            schritte_akt = letzte_ki2_daten.get("toolbat_auto_schritte", [])
            ist_keine_aktion = (
                isinstance(schritte_akt, list)
                and any(str(s).lower().strip() == "keine" for s in schritte_akt)
            )

            toolbat_empf = str(letzte_ki2_daten.get("toolbat_empfehlung", "")).strip()
            if not toolbat_empf:
                toolbat_empf = (
                    "Codeheader.py (Bereit im Cockpit)"
                    if ist_keine_aktion
                    else "Eintrag.py -> Empfehlung 1 & Empfehlung 2"
                )
                letzte_ki2_daten["toolbat_empfehlung"] = toolbat_empf

            applet_wahl = str(letzte_ki2_daten.get("gewaehltes_applet", "")).strip()
            if applet_wahl:
                aktiviere_applet_in_eintrag(applet_wahl)

            teil_a_entwurf = str(
                letzte_ki2_daten.get("codeheader_teil_a_vorbereitung", "")
            ).strip()

            letzter_knoten_merker = auto_toolbat.finalisiere_auto_schritt_oder_abschluss(
                frage_text=nutzer_frage,
                ki_schritt=chronologischer_ki_zaehler,
                interne_notiz=interne_notiz_ki2,
                homepage_autor=homepage_autor,
                link_zur_arbeit=link_zur_arbeit,
                pdfname=(
                    LETZTE_GELADENE_PDF
                    if LETZTE_GELADENE_PDF != "keine_pdf.pdf"
                    else ki1_erg["haupt_pdf"]
                ),
                abstract=abstract_final,
                zitate_letzte_runde=zitate_kombiniert,
                teil_a_entwurf=teil_a_entwurf,
                toolbat_empfehlung=toolbat_empf,
                ist_auto_abschluss=True,
                erzwinge_pdf_false=False,
                knoten_merker=letzter_knoten_merker,
            )
            synchronisiere_persistenten_pdf_speicher()
            break

    cfg = lade_arbeitsbereich_config()
    cfg["verweilen_status"] = True
    cfg["letzte_auto_schritte"] = letzte_ki2_daten.get("toolbat_auto_schritte", [])
    cfg["ki_schritt_physik_tools"] = max(
        int(cfg.get("ki_schritt_physik_tools", 0)), chronologischer_ki_zaehler
    )
    speichere_arbeitsbereich_config(cfg)

    _, end_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    akt_frage_nr = t_daten.get("AKTUELLE_FRAGE_NR", 1)
    antwort_text = str(letzte_ki2_daten.get("antwort", ""))
    sichere_chat_memory_zeile(
        pfade,
        akt_frage_nr,
        letzter_knoten_merker,
        nutzer_frage,
        antwort_text,
        alle_besuchten_links,
        end_kb,
    )
    sprich(antwort_text)
    return letzte_ki2_daten, letzter_knoten_merker




# =====================================================================
# 4. WEITERARBEIT BEIM VERWEILEN IM SELBEN NOTIZDOKUMENT.PY
# =====================================================================
def verweilen_ki_weiterarbeit_im_selben_notizdokument(neue_frage):
    """
    Folgefrage beim Verweilen: Arbeitet im selben Notizdokument.py weiter,
    kann Verzweigungen direkt in den Stammbaum eintragen, das Applet in
    Eintrag.py wechseln und optional Toolbat oder (ab 3. KI) Auto starten.
    """
    global PERSISTENTER_PDF_SPEICHER, LETZTE_GELADENE_PDF
    from Toolbat_Physik import (
        aktiviere_applet_in_eintrag,
        fuehre_toolbat_nahtlos_aus,
        liste_verfuegbare_applets,
    )

    synchronisiere_persistenten_pdf_speicher()
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()

    ki_nr = int(cfg.get("ki_schritt_physik_tools", 2)) + 1
    cfg["ki_schritt_physik_tools"] = ki_nr
    speichere_arbeitsbereich_config(cfg)

    gefilterter_kontext, aktuelle_kb = baue_gefilterten_kontext_und_kb(
        modus_phase="verweilen"
    )
    n_daten = lade_modul_sicher(pfade["notizdokument_py"])
    knoten_merker = n_daten.get("STAMMBAUM_KNOTEN_MERKER") or cfg.get(
        "letzter_stammbaum_knoten", "KNOTEN_0001"
    )
    verfuegbare_applets = liste_verfuegbare_applets()
    aktives_applet = cfg.get("aktives_applet_name", "Eintrag.py")

    pdf_zusatz = ""
    if PERSISTENTER_PDF_SPEICHER and "=== AKTIVES PDF IM INPUT" not in gefilterter_kontext:
        pdf_zusatz = (
            f"\n=== GEHALTENES PDF ({LETZTE_GELADENE_PDF}) ===\n"
            f"{PERSISTENTER_PDF_SPEICHER[:14000]}"
        )

    prompt = (
        f"{STANDARD_NOTIZEN}\n{SYSTEMWISSEN_STAMMBAUM_MERKER}\n\n"
        f"[VERWEILEN | KI #{ki_nr} | {pfade['notizdokument_py']} | "
        f"Aktives Applet: {aktives_applet} | Vorrat: {verfuegbare_applets}]\n\n"
        f"=== VERWEILEN-KONTEXT ({aktuelle_kb} KB) ===\n"
        f"{gefilterter_kontext}{pdf_zusatz}\n\n"
        f"=== NEUE FRAGE ===\n'{neue_frage}'\n\n"
        f"Erstelle ein JSON-Objekt mit:\n"
        f"- 'antwort': Praezise Antwort.\n"
        f"- 'interne_notiz': Notiz fuer dasselbe Notizdokument.py.\n"
        f"- 'stammbaum_verzweigungen': Liste [{{'name': '...', 'homepage_autor': 'https://...', "
        f"'url': 'https://...', 'notiz': '...'}}], falls Links/Empfehlungen in den Stammbaum sollen (sonst []).\n"
        f"- 'gewaehltes_applet': Dateiname aus {verfuegbare_applets}, falls "
        f"das Applet in Eintrag.py gewechselt werden soll, sonst 'behalten'.\n"
        f"- 'starte_toolbat_nahtlos': true, NUR falls ausdruecklich eine Applet-Auswertung "
        f"oder numerische Rechnung jetzt sofort durchlaufen soll, sonst false.\n"
        f"- 'toolbat_auto_schritte': z.B. ['empfehlung_1', 'empfehlung_2'] falls starte_toolbat_nahtlos==true.\n"
        f"- 'neue_zitate_fuer_csv': Liste neuer Zitate (sonst []).\n"
        f"- 'link_zur_arbeit_ergaenzung': Optionaler 2. Link (sonst '').\n"
        f"- 'codeheader_teil_a_ergaenzung': Optionale Ergaenzung (sonst '').\n"
        f"- 'naechstes_pdf_aus_csv_link': Optionaler CSV-Link/Merker (sonst '').\n"
        f"- 'toolbat_empfehlung': Aktuelle Toolbat-Empfehlung.\n"
        f"- 'empfehle_auto_physiktoolbar_mit_pdf_false': true oder false.\n"
        f"- 'wechsel_zurueck_auf_ki1_ki2_kette': NUR ab KI #3 ({ki_nr >= 3}) true, sonst false.\n"
        f"- 'ruecksprung_pdf_kennen': true oder false.\n"
        f"- 'naechste_suchfrage_fuer_auto': Suchfrage bei Ruecksprung (sonst '').\n"
        f"- 'will_resuemee_schreiben': true oder false."
    )

    print(f"\n[Verweilen-KI #{ki_nr}]: Arbeitet im selben Notizdokument weiter...")
    roh_json = frage_ki(prompt, als_json=True)
    try:
        daten = json.loads(roh_json)
        if isinstance(daten, list):
            daten = daten[0] if (daten and isinstance(daten[0], dict)) else {}
        if not isinstance(daten, dict):
            daten = {}
    except Exception:
        daten = {"antwort": roh_json, "interne_notiz": roh_json}

    antwort_text = str(daten.get("antwort", ""))
    interne_notiz = str(daten.get("interne_notiz", "")).strip()
    toolbat_empf = str(daten.get("toolbat_empfehlung", "Toolbat_Physik bereit"))

    if isinstance(daten.get("stammbaum_verzweigungen"), list) and daten["stammbaum_verzweigungen"]:
        neue_k = trage_verzweigungen_in_stammbaum_ein(
            daten["stammbaum_verzweigungen"], bezugs_merker=knoten_merker
        )
        print(
            f" 🌿 [Verweilen-KI -> Stammbaum]: "
            f"{len(daten['stammbaum_verzweigungen'])} Verzweigung(en) eingetragen ({neue_k})."
        )

    if daten.get("gewaehltes_applet"):
        aktiviere_applet_in_eintrag(str(daten["gewaehltes_applet"]))

    if daten.get("link_zur_arbeit_ergaenzung"):
        ergaenze_zweiter_link_im_stammbaum(
            knoten_merker, str(daten["link_zur_arbeit_ergaenzung"]).strip()
        )

    if "codeheader" in toolbat_empf.lower():
        schalter = lade_quellen_schalter(pfade)
        schalter["codeheader_beantragt"] = True
        speichere_quellen_schalter(schalter, pfade)
        cfg["codeheader_beantragt"] = True
        speichere_arbeitsbereich_config(cfg)

    if daten.get("codeheader_teil_a_ergaenzung"):
        haenge_entwurf_an_codeheader_teil_a_an(
            pfade, daten["codeheader_teil_a_ergaenzung"]
        )

    neue_zitate = daten.get("neue_zitate_fuer_csv", [])
    if isinstance(neue_zitate, list):
        for z in neue_zitate:
            if str(z).strip():
                aktualisiere_oder_erweitere_zitat_in_csv(str(z).strip())

    if bool(daten.get("empfehle_auto_physiktoolbar_mit_pdf_false", False)):
        cfg["pdf_vermerken_status"] = False
        speichere_arbeitsbereich_config(cfg)

    haenge_frage_und_notiz_an(
        frage_text=neue_frage,
        ki_schritt=ki_nr,
        neue_notiz=interne_notiz,
        pdfname=LETZTE_GELADENE_PDF,
        neue_zitate=neue_zitate if isinstance(neue_zitate, list) else [],
        pdf_kennen=cfg.get("pdf_vermerken_status", True),
        toolbat_empfehlung=toolbat_empf,
        stammbaum_knoten=knoten_merker,
    )
    kompiliere_csv_teil_b(
        pdf_kennen_ueberschreibung=cfg.get("pdf_vermerken_status", True),
        toolbat_status=toolbat_empf,
    )

    if daten.get("naechstes_pdf_aus_csv_link"):
        erfolg, _ = setze_aktives_pdf_per_link_oder_merker(
            str(daten["naechstes_pdf_aus_csv_link"]).strip()
        )
        if erfolg:
            kompiliere_csv_teil_b()
            synchronisiere_persistenten_pdf_speicher()

    _, end_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    sichere_chat_memory_zeile(
        pfade,
        t_daten.get("AKTUELLE_FRAGE_NR", 1),
        knoten_merker,
        neue_frage,
        antwort_text,
        [],
        end_kb,
    )
    sprich(antwort_text)

    if bool(daten.get("starte_toolbat_nahtlos", False)):
        tb_erg = fuehre_toolbat_nahtlos_aus(daten)
        if isinstance(tb_erg, dict):
            daten.update(tb_erg)

    ruecksprung_info = None
    cfg_akt = lade_arbeitsbereich_config()
    if cfg_akt.get("ruecksprung_auto_angefordert", False):
        r_pdf = bool(cfg_akt.get("ruecksprung_pdf_kennen", True))
        r_fokus = str(cfg_akt.get("ruecksprung_suchfokus") or neue_frage).strip()
        cfg_akt["ruecksprung_auto_angefordert"] = False
        cfg_akt["ruecksprung_suchfokus"] = ""
        speichere_arbeitsbereich_config(cfg_akt)
        ruecksprung_info = (r_fokus, r_pdf)
    elif bool(daten.get("wechsel_zurueck_auf_ki1_ki2_kette", False)) and ki_nr >= 3:
        r_pdf = bool(daten.get("ruecksprung_pdf_kennen", True))
        r_fokus = str(daten.get("naechste_suchfrage_fuer_auto") or neue_frage).strip()
        cfg_akt["verweilen_status"] = False
        cfg_akt["pdf_vermerken_status"] = r_pdf
        speichere_arbeitsbereich_config(cfg_akt)
        erstelle_neuen_notizordner_im_aktiven_fragenordner()
        if not r_pdf:
            PERSISTENTER_PDF_SPEICHER = ""
            LETZTE_GELADENE_PDF = "keine_pdf.pdf"
            auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=False)
        ruecksprung_info = (r_fokus, r_pdf)

    return daten, knoten_merker, ruecksprung_info




# =====================================================================
# 5. LETZTE NOTIZ ALS RESÜMEE SCHREIBEN & NEUEN NOTIZORDNER STARTEN
# =====================================================================
def schreibe_letzte_notiz_als_resuemee():
    pfade = hole_aktive_pfade()
    gefilterter_kontext, kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    resuemee_pfad = os.path.join(pfade["notiz_dir"], "Letzte_Notiz_Resuemee.md").replace("\\", "/")

    print(f"\n📝 [Resümee-Synthese]: Erstelle letzte Notiz als Resümee für '{pfade['notiz_dir']}' ({kb} KB Kontext)...")
    prompt = f"""
    Verfasse die abschließende 'Letzte Notiz als Resümee' (wissenschaftlich präzise, inkl. LaTeX-Formeln,
    Stammbaumknoten-Verweisen, Zitaten und Berechnungs-/Simulationsergebnissen).

    === 1. GEFILTERTER KONTEXT, JSON-ABSTRACTS & HELIX-TERMINALS ({kb} KB) ===
    {gefilterter_kontext}

    === 2. AKTUELLES NOTIZDOKUMENT.PY ({pfade['notizdokument_py']}) ===
    {lese_datei_sicher(pfade['notizdokument_py'], 8000)}

    === 3. CODEHEADER.PY TEIL A ({pfade['codeheader_py']}) ===
    {lese_datei_sicher(pfade['codeheader_py'], 5000)}

    === 4. KOMPILIERTE ZITATENLISTE CSV ({pfade['zitaten_csv']}) ===
    {lese_datei_sicher(pfade['zitaten_csv'], 5000)}
    """
    resuemee_text = frage_ki(prompt, als_json=False)

    with open(resuemee_pfad, "w", encoding="utf-8") as f:
        f.write(resuemee_text + "\n")

    haenge_frage_und_notiz_an(
        frage_text="",
        ki_schritt=99,
        neue_notiz=f"=== LETZTE NOTIZ ALS RESÜMEE ===\n{resuemee_text}",
        pdf_kennen=True,
        toolbat_empfehlung="Resümee abgeschlossen",
    )
    kompiliere_csv_teil_b(toolbat_status="Resümee abgeschlossen")
    print(f" ✅ [Resümee gespeichert]: {resuemee_pfad}")
    starte_helix("Letzte Notiz als Resümee", resuemee_pfad)

    # Nächsten Notizordner im selben Fragenordner bereitstellen (KI-Eintrag.py bleibt immer einsehbar):
    neuer_ordner, _ = erstelle_neuen_notizordner_im_aktiven_fragenordner()
    cfg = lade_arbeitsbereich_config()
    cfg["helix_input_dateien"][pfade["ki_eintrag_py"]] = True
    speichere_arbeitsbereich_config(cfg)
    print(f"🆕 [Bereit für nächstes Notizdokument]: '{neuer_ordner}' (Eintrag.py bleibt einsehbar & CSV aktiv).")


# =====================================================================
# 6. VERWEILEN-COCKPIT & HAUPTSCHLEIFE
# =====================================================================
def verweilen_cockpit(ki_daten, knoten_merker):
    global PERSISTENTER_PDF_SPEICHER, LETZTE_GELADENE_PDF
    basis_dir = os.path.dirname(os.path.abspath(__file__))
    toolbat_skript = os.path.join(basis_dir, "Toolbat_Physik.py")
    auto_skript = os.path.join(basis_dir, "auto-Toolbat_Physik.py")

    aktuelle_daten = dict(ki_daten or {})
    aktueller_merker = knoten_merker
    zeige_experten = False

    while True:
        synchronisiere_persistenten_pdf_speicher()
        cfg = lade_arbeitsbereich_config()
        pfade = hole_aktive_pfade()
        _, aktuelle_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
        ki_stand = int(cfg.get("ki_schritt_physik_tools", 2))
        pdf_gesperrt = ist_pdf_wahl_gesperrt(pfade)

        empfehlung = str(
            aktuelle_daten.get("toolbat_empfehlung", "Toolbat_Physik [T] bereit")
        )
        will_resuemee = bool(aktuelle_daten.get("will_resuemee_schreiben", False))

        if pdf_gesperrt:
            pdf_kurz = "Gesperrt (Eintrag.py)"
        elif PERSISTENTER_PDF_SPEICHER:
            kb_pdf = round(len(PERSISTENTER_PDF_SPEICHER) / 1024, 1)
            pdf_kurz = f"{LETZTE_GELADENE_PDF} ({kb_pdf} KB)"
        else:
            pdf_kurz = "Leer"

        m_label = (
            "Experten-Menue zuklappen"
            if zeige_experten
            else "Mehr / Experten-Menue"
        )

        print("\n" + "=" * 78)
        print(
            f" VERWEILEN | {pfade['notiz_dir']} | {aktueller_merker} | "
            f"KI #{ki_stand} | Kontext: {aktuelle_kb} KB"
        )
        print(f" PDF: {pdf_kurz} | Empfehlung: {empfehlung}")
        if will_resuemee:
            print(" Hinweis: KI schlaegt Resuemee vor -> [R] druecken (oder weiterfragen)")
        print("-" * 78)
        print(" [T] Toolbat_Physik (Applet & Rechnung) | [A] Neue Websuche | [R] Resuemee")
        print(f" [M] {m_label} | [exit] Beenden | ODER direkt Frage tippen")

        if zeige_experten:
            print("-" * 78)
            print(" [H2] Codeheader (+CSV/H4) | [H4] Eintrag.py (+H2/CSV)")
            print(" [H5] energie_werte.py     | [H6] KI-Rechnung.py")
            print(" [S]  CSV & PDF-Schalter   | [I]  Helix-Inputs ('einsehen' T/F)")
            print(" [L]  Falstad-Liste        | [U]  Bat-Uebersicht | [AT] auto-Toolbat")
            print(" [Z]  KI-Eintrag1..N       | [K]  Kontext-Filter | [F]  Ordnerwahl")
        print("=" * 78)

        wahl = hoere_zu("Eingabe (Frage oder [T, A, R, M, exit]): ")
        if not wahl:
            continue
        w_low = wahl.lower()

        if w_low in ["exit", "stopp", "beenden"]:
            return ("EXIT", "", None)
        elif w_low == "m":
            zeige_experten = not zeige_experten
        elif w_low == "r":
            schreibe_letzte_notiz_als_resuemee()
            return ("NEUE_RUNDE", "", None)
        elif w_low == "t":
            subprocess.run([sys.executable, toolbat_skript])
            cfg_neu = lade_arbeitsbereich_config()
            if cfg_neu.get("ruecksprung_auto_angefordert", False):
                suchfokus = str(cfg_neu.get("ruecksprung_suchfokus", "")).strip()
                r_pdf = bool(cfg_neu.get("ruecksprung_pdf_kennen", True))
                cfg_neu["ruecksprung_auto_angefordert"] = False
                cfg_neu["ruecksprung_suchfokus"] = ""
                cfg_neu["verweilen_status"] = False
                speichere_arbeitsbereich_config(cfg_neu)
                if not r_pdf:
                    PERSISTENTER_PDF_SPEICHER = ""
                    LETZTE_GELADENE_PDF = "keine_pdf.pdf"
                    auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=False)
                ziel_f = (
                    suchfokus
                    or "Vertiefe die Untersuchung anhand der bisherigen Ergebnisse."
                )
                return ("AUTO_SUCHE", ziel_f, r_pdf)
        elif w_low == "at":
            cfg["pdf_vermerken_status"] = False
            speichere_arbeitsbereich_config(cfg)
            subprocess.run([sys.executable, auto_skript, "--pdf-false"])
        elif w_low == "a":
            neue_suche = input("Neue Suchfrage fuer Auto-Kette (KI 1 <-> KI 2): ").strip()
            if neue_suche:
                beh = input("Aktuelles PDF behalten? [J/n]: ").strip().lower() != "n"
                return ("AUTO_SUCHE", neue_suche, beh)
        elif w_low == "h2":
            oeffne_mit_kreuzplot_h2_und_h4("h2")
        elif w_low == "h4":
            oeffne_mit_kreuzplot_h2_und_h4("h4")
        elif w_low == "h5":
            starte_helix("Helix 5 - energie_werte.py", pfade["energie_werte_py"])
        elif w_low == "h6":
            starte_helix("Helix 6 - KI-Rechnung.py", pfade["ki_rechnung_py"])
        elif w_low == "l":
            verwalte_falstad_programmliste()
        elif w_low == "u":
            auto_toolbat.zeige_bat_empfehlungs_uebersicht()
        elif w_low == "s":
            inspektor_csv_und_stammbaum()
        elif w_low == "i":
            verwalte_beliebige_helix_inputs()
        elif w_low == "z":
            abfrage_leeres_ki_eintrag2()
        elif w_low == "k":
            verwalte_kontext_integer_und_notizmodus()
        elif w_low == "f":
            alter_ordner = pfade["fragen_dir"]
            neue_pfade = waehle_oder_erstelle_fragenordner_terminal()
            if neue_pfade["fragen_dir"] != alter_ordner:
                PERSISTENTER_PDF_SPEICHER = ""
                LETZTE_GELADENE_PDF = "keine_pdf.pdf"
                auto_toolbat.aktualisiere_mehrere_pdfs_kennen(global_pdf_kennen=False)
                return ("NEUE_RUNDE", "", None)
        else:
            aktuelle_daten, aktueller_merker, rueck = (
                verweilen_ki_weiterarbeit_im_selben_notizdokument(wahl)
            )
            if rueck is not None:
                return ("AUTO_SUCHE", rueck[0], rueck[1])




def hauptschleife():
    global PERSISTENTER_PDF_SPEICHER, LETZTE_GELADENE_PDF
    from Toolbat_Physik import fuehre_toolbat_nahtlos_aus

    basis_dir = os.path.dirname(os.path.abspath(__file__))
    toolbat_skript = os.path.join(basis_dir, "Toolbat_Physik.py")
    max_auto_ruecksprung = 2

    print("=" * 82)
    print(" ARGON GESAMTSYSTEM – NAHTLOSE KETTE: AUTO (KI 1/2) -> TOOLBAT -> COCKPIT")
    print("=" * 82)

    waehle_oder_erstelle_fragenordner_terminal()

    cfg = lade_arbeitsbereich_config()
    _, start_kb = baue_gefilterten_kontext_und_kb(modus_phase="verweilen")
    print(
        f"\n[Kontext bereit]: Letzte {cfg.get('kontext_anzahl_fragen', 3)} Fragen | "
        f"Modus: '{cfg.get('kontext_notiz_modus', 'letzte')}' | {start_kb} KB"
    )
    kurz_k = input("Kontext-Anzahl (Integer) anpassen? [Zahl oder ENTER]: ").strip()
    if kurz_k.isdigit():
        cfg["kontext_anzahl_fragen"] = int(kurz_k)
        modus_w = input("Notiz-Modus – [A]lle oder [L]etzte? [A/L/ENTER]: ").strip().lower()
        if modus_w == "a":
            cfg["kontext_notiz_modus"] = "alle"
        elif modus_w == "l":
            cfg["kontext_notiz_modus"] = "letzte"
        speichere_arbeitsbereich_config(cfg)

    geplante_auto_suche = ""
    geplantes_pdf_behalten = None

    while True:
        pfade = hole_aktive_pfade()
        _, aktuelle_kb = baue_gefilterten_kontext_und_kb(modus_phase="auto")
        t_daten = lade_modul_sicher(pfade["textdokument_py"])
        naechste_nr = len(t_daten.get("ZUORDNUNGS_LISTE", [])) + 1

        if geplante_auto_suche:
            letzte_frage = geplante_auto_suche
            pdf_behalten_modus = geplantes_pdf_behalten
            geplante_auto_suche = ""
            geplantes_pdf_behalten = None
        else:
            pdf_behalten_modus = None
            letzte_frage = hoere_zu(
                f"\n[Frage #{naechste_nr} | {pfade['notiz_dir']} | {aktuelle_kb} KB]\n"
                f"Frage eingeben ('speicher', 'toolbat' oder 'exit'): "
            )

        if not letzte_frage:
            continue
        if letzte_frage.lower() in ["exit", "stopp", "beenden", "schliessen"]:
            sprich("Argon wird beendet.")
            break
        if letzte_frage.lower() == "speicher":
            waehle_oder_erstelle_fragenordner_terminal()
            continue
        if letzte_frage.lower() == "toolbat":
            subprocess.run([sys.executable, toolbat_skript])
            continue

        # Durchgehende Kette OHNE Programmstopp zwischen Auto und Toolbat_Physik:
        lauf_frage = letzte_frage
        lauf_pdf_modus = pdf_behalten_modus
        ruecksprung_zaehler = 0

        while True:
            ki2_daten, knoten_merker = fuehre_kette_ki1_ki2_bis_verweilen_aus(
                lauf_frage, behalte_bisheriges_pdf=lauf_pdf_modus
            )

            # Sofortiger Weiterlauf in Toolbat_Physik gemaess Pflicht-Empfehlung von KI 2:
            tb_daten = fuehre_toolbat_nahtlos_aus(ki2_daten)
            if isinstance(tb_daten, dict) and tb_daten:
                if tb_daten.get("toolbat_empfehlung"):
                    ki2_daten["toolbat_empfehlung"] = tb_daten["toolbat_empfehlung"]
                if "will_resuemee_schreiben" in tb_daten:
                    ki2_daten["will_resuemee_schreiben"] = tb_daten["will_resuemee_schreiben"]

            # Pruefen, ob ab der 3. KI ein nahtloser Auto-Ruecksprung angefordert wurde:
            cfg_neu = lade_arbeitsbereich_config()
            if cfg_neu.get("ruecksprung_auto_angefordert", False):
                suchfokus = str(cfg_neu.get("ruecksprung_suchfokus", "")).strip()
                r_pdf = bool(cfg_neu.get("ruecksprung_pdf_kennen", True))
                cfg_neu["ruecksprung_auto_angefordert"] = False
                cfg_neu["ruecksprung_suchfokus"] = ""
                speichere_arbeitsbereich_config(cfg_neu)

                if ruecksprung_zaehler < max_auto_ruecksprung:
                    ruecksprung_zaehler += 1
                    if not r_pdf:
                        PERSISTENTER_PDF_SPEICHER = ""
                        LETZTE_GELADENE_PDF = "keine_pdf.pdf"
                        auto_toolbat.aktualisiere_mehrere_pdfs_kennen(
                            global_pdf_kennen=False
                        )
                    lauf_frage = suchfokus or letzte_frage
                    lauf_pdf_modus = r_pdf
                    print(
                        f"\n[Nahtloser 3.-KI-Ruecksprung {ruecksprung_zaehler}/"
                        f"{max_auto_ruecksprung}]: Starte direkt naechste Auto-Runde!"
                    )
                    continue
                else:
                    print("\n[Ruecksprung-Limit erreicht -> Uebersicht im Cockpit]")
            break

        # Einziger Stopp am Ende der gesamten Kette (Resuemee-Wahl oder neue Frage):
        aktion, naechste_suche, behalte_pdf_flag = verweilen_cockpit(
            ki2_daten, knoten_merker
        )
        if aktion == "EXIT":
            sprich("Argon wird beendet.")
            break
        elif aktion == "AUTO_SUCHE" and naechste_suche:
            geplante_auto_suche = naechste_suche
            geplantes_pdf_behalten = behalte_pdf_flag



if __name__ == "__main__":
    hauptschleife()