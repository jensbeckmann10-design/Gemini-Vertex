# --- FESTE PFAD-VERANKERUNG ---
import os as _os, sys as _sys
PROJEKT_BASIS = _os.path.dirname(_os.path.abspath(__file__))
if PROJEKT_BASIS not in _sys.path:
    _sys.path.insert(0, PROJEKT_BASIS)
_os.chdir(PROJEKT_BASIS)
# ------------------------------

import os
import io
import re
import sys
import json
import time
import shutil
import subprocess
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from google import genai
from google.genai import types

# Bindet das neue Daten-, JSON- und CSV-Fundament aus Etappe 1 ein:
from CSV_Teil_B import (
    LEITSATZ_CODEHEADER,
    DATENSTAEMME_DIR,
    DATENSTAEMME_REGISTER,
    lade_arbeitsbereich_config,
    speichere_arbeitsbereich_config,
    hole_aktive_pfade,
    erstelle_neuen_notizordner_im_aktiven_fragenordner,
    lade_stammbaum_register,
    registriere_stammbaum_knoten,
    trage_verzweigungen_in_stammbaum_ein,
    ergaenze_zweiter_link_im_stammbaum,
    lade_modul_sicher,
    speichere_notizordner_jsons,
    registriere_auto_toolbat_abschluss,
    dupliziere_codeheader_sicher,
    haenge_frage_und_notiz_an,
    baue_gefilterten_kontext_und_kb,
)

try:
    from pypdf import PdfReader
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False
    print("[Hinweis]: Für PDF-Support bitte einmal 'pip install pypdf' im Terminal ausführen!")

# =====================================================================
# 1. VERTEX AI VERBINDUNG & GRUNDEINSTELLUNGEN FÜR AUTO-TOOLBAT (INKL. KI 1)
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
    "gemini-3.1-pro-preview",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
]

# Standard während 'auto': pdf_vermerken = False (wird nach 'auto' auf True geschaltet,
# sofern nicht 'KI-Eintrag.py' oder explizit auto-Toolbat mit False gewählt wurde)
STANDARD_PDF_VERMERKEN_AUTO = False
MAX_SUCH_TIEFE = 3

STANDARD_LINKS = [
    "https://pure.bit.edu.cn/en/persons/yanxia-xing"
]

AUTO_PDF_SPEICHER_PFAD = os.path.join(DATENSTAEMME_DIR, "auto_pdf_speicher.json")


# =====================================================================
# 2. KI-AUFRUF & MEHRFACH-PDF-SPEICHER (EINZELN TRUE ODER FALSE KENNEN)
# =====================================================================
def frage_ki(prompt_text, als_json=False, temperatur=0.15):
    """Sendet Anfragen mit automatischem Modell-Fallback an Vertex AI."""
    konfig = types.GenerateContentConfig(
        temperature=temperatur,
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
            print(f"[auto-Toolbat | Modellwechsel nach Fehler bei {modell}: {e}]")
            time.sleep(1)
    return "{}" if als_json else ""


def lese_datei(pfad, max_zeichen=None):
    if os.path.exists(pfad):
        with open(pfad, "r", encoding="utf-8") as f:
            inhalt = f.read()
        return inhalt[-max_zeichen:] if max_zeichen else inhalt
    return ""


def extrahiere_reine_url(roh_eintrag):
    """Schneidet Pfeil- oder Zusatztext ab und gibt nur die reine https://-URL zurück."""
    if not isinstance(roh_eintrag, str):
        return ""
    treffer = re.search(r"https?://[^\s|\"'>]+", roh_eintrag.strip())
    return treffer.group(0) if treffer else ""


def lade_auto_pdf_speicher():
    """
    Verwaltet mehrere geladene PDFs während 'auto' einzeln mit True/False-Schalter:
    { "paper_1.pdf": {"pdfname": ..., "url": ..., "kennen": True/False, "volltext": ...} }
    """
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    if os.path.exists(AUTO_PDF_SPEICHER_PFAD):
        try:
            with open(AUTO_PDF_SPEICHER_PFAD, "r", encoding="utf-8") as f:
                daten = json.load(f)
            if isinstance(daten, dict):
                return daten
        except Exception:
            pass
    return {}


def speichere_auto_pdf_speicher(speicher_dict):
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    with open(AUTO_PDF_SPEICHER_PFAD, "w", encoding="utf-8") as f:
        json.dump(speicher_dict, f, ensure_ascii=False, indent=2)


def aktualisiere_mehrere_pdfs_kennen(einzel_entscheidungen=None, global_pdf_kennen=None):
    """
    Setzt für mehrere geladene PDFs einzeln 'kennen = True' oder 'kennen = False'.
    Wird ein PDF auf False gesetzt, wird sein Volltext VOR dem nächsten Auto-Lauf
    aus dem aktiven Arbeitsspeicher geleert.
    """
    speicher = lade_auto_pdf_speicher()
    if global_pdf_kennen is False and not einzel_entscheidungen:
        # Komplettes Leeren aller PDFs vor erneutem Auto-Start:
        speichere_auto_pdf_speicher({})
        print(" [Auto-PDF-Speicher]: Alle PDFs vor neuem Auto-Suchlauf aus dem Speicher entfernt.")
        return {}

    if isinstance(einzel_entscheidungen, dict):
        for pdf_name, soll_kennen in einzel_entscheidungen.items():
            if pdf_name in speicher:
                ist_aktiv = bool(soll_kennen)
                speicher[pdf_name]["kennen"] = ist_aktiv
                if not ist_aktiv:
                    speicher[pdf_name]["volltext"] = ""
                    print(f" [Auto-PDF einzeln False]: '{pdf_name}' aus dem aktiven Speicher geleert.")
                else:
                    print(f" [Auto-PDF einzeln True]: '{pdf_name}' bleibt im Speicher gehalten.")

    if global_pdf_kennen is True and not einzel_entscheidungen:
        for pdf_name in speicher:
            if speicher[pdf_name].get("volltext"):
                speicher[pdf_name]["kennen"] = True

    speichere_auto_pdf_speicher(speicher)
    return speicher


def baue_aktiven_auto_pdf_input(max_zeichen_gesamt=18000):
    """Liefert den kombinierten Volltext aller PDFs, die aktuell auf 'kennen = True' stehen."""
    speicher = lade_auto_pdf_speicher()
    aktive = [
        e for e in speicher.values()
        if e.get("kennen", False) and e.get("volltext")
    ]
    if not aktive:
        return "", []

    budget_pro_pdf = max(4000, max_zeichen_gesamt // len(aktive))
    bloecke = []
    aktive_namen = []
    for eintrag in aktive:
        name = eintrag.get("pdfname", "unbekannt.pdf")
        aktive_namen.append(name)
        bloecke.append(
            f"=== AKTIVES AUTO-PDF ({name} | kennen=True | Quelle: {eintrag.get('url', '')}) ===\n"
            f"{str(eintrag.get('volltext', ''))[:budget_pro_pdf]}"
        )
    return "\n\n".join(bloecke), aktive_namen


def hole_haupt_auto_pdf_und_text():
    """Gibt das zuletzt aktiv gehaltene Haupt-PDF und dessen Volltext für den Auto-Abschluss zurück."""
    speicher = lade_auto_pdf_speicher()
    aktive = [e for e in speicher.values() if e.get("kennen", False) and e.get("volltext")]
    if aktive:
        letzter = aktive[-1]
        return letzter.get("pdfname", "keine_pdf.pdf"), letzter.get("volltext", "")
    alle = list(speicher.values())
    if alle:
        letzter = alle[-1]
        return letzter.get("pdfname", "keine_pdf.pdf"), letzter.get("volltext", "")
    return "keine_pdf.pdf", ""


# =====================================================================
# 3. FORSCHUNGS-NAVIGATOR FÜR KI 1 IN AUTO-TOOLBAT_PHYSIK
# =====================================================================
def lese_applets_uebersicht_fuer_ki1():
    """Liest passiv (ohne Ausfuehrung) alle Programme, Titel & Regler aus Applets/."""
    applet_dir = os.path.join(PROJEKT_BASIS, "Applets")
    os.makedirs(applet_dir, exist_ok=True)
    dateien = sorted([
        d for d in os.listdir(applet_dir)
        if d.lower().endswith(".py") and not d.startswith("_")
    ])
    cfg = lade_arbeitsbereich_config()
    aktiv = cfg.get("aktives_applet_name", "Eintrag.py")

    if not dateien:
        return [], "(Noch keine .py-Programme im Ordner Applets/ vorhanden)"

    zeilen = []
    for name in dateien:
        pfad = os.path.join(applet_dir, name)
        try:
            with open(pfad, "r", encoding="utf-8", errors="ignore") as f:
                quell_ausschnitt = f.read(10000)
        except Exception:
            quell_ausschnitt = ""

        titel_m = re.search(
            r"(?:title|set_window_title)\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]\s*\)",
            quell_ausschnitt,
        )
        titel = titel_m.group(1) if titel_m else os.path.splitext(name)[0]

        regler = re.findall(
            r"Slider\([^,]+,\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]", quell_ausschnitt
        )
        regler += re.findall(
            r"label\s*=\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]", quell_ausschnitt
        )
        regler_sauber = []
        for r in regler:
            if (
                r not in regler_sauber
                and "Auslenkung" not in r
                and "Snapshot" not in r
                and "ENERGIE_WERTE" not in r
            ):
                regler_sauber.append(r)

        zusatz = f" | Regler: {', '.join(regler_sauber[:6])}" if regler_sauber else ""
        zeilen.append(f"  - {name} (Thema: {titel}{zusatz})")

    zeilen.append(f"  -> Aktuell in Eintrag.py geladen: {aktiv}")
    return dateien, "\n".join(zeilen)


def argon_link_finder(frage, gefilterter_kontext=""):
    """Ermittelt passende Start-URLs unter voller Kenntnis des Ordners Applets/."""
    applet_dateien, applet_info = lese_applets_uebersicht_fuer_ki1()
    prompt = (
        f"Gefilterter Kontext (Auszug): {gefilterter_kontext[-2000:]}\n\n"
        f"Lokale Python-Programme im Ordner Applets/ ({len(applet_dateien)} Programme):\n"
        f"{applet_info}\n\n"
        f"Aktuelle Nutzer-Frage: {json.dumps(frage, ensure_ascii=False)}\n"
        f"Spezial-Standardseite (NUR fuer Yanxia Xing / Spintronik): {STANDARD_LINKS}\n\n"
        f"Aufgabe:\n"
        f"1. Bezieht sich die Frage auf die lokalen Programme/Applets in Applets/ "
        f"(z.B. 'die 3 Programme', Pendel, gekoppelte Oszillatoren, Wellenwanne) oder "
        f"allgemeine Physik-Simulationen, waehle 1 bis 3 direkt passende Physik-Webseiten "
        f"(z.B. 'https://www.falstad.com/mathphysics.html', "
        f"'https://phet.colorado.edu/en/simulations/filter?subjects=physics' oder "
        f"spezifische Fach-/Vorlesungsseiten zu genau diesen Themen) – NICHT die Yanxia-Xing-Seite!\n"
        f"2. Fragt der Nutzer gezielt nach Yanxia Xing oder der Standardseite, gib "
        f"{json.dumps(STANDARD_LINKS)} zurueck.\n"
        f"3. Fragt der Nutzer nach arXiv oder wissenschaftlichen Papern, gib eine passende "
        f"'https://arxiv.org/search/?query=...&searchtype=all'-URL zurueck.\n"
        f"4. Nennt der Nutzer selbst eine Webseite oder URL, gib deren vollstaendige "
        f"https://-URL zurueck.\n"
        f"Antworte NUR als JSON-Liste mit Strings, z.B. [\x22https://...\x22]."
    )
    antwort = frage_ki(prompt, als_json=True)
    try:
        roh_links = json.loads(antwort)
        if isinstance(roh_links, dict):
            for v in roh_links.values():
                if isinstance(v, list):
                    roh_links = v
                    break
        if isinstance(roh_links, list):
            sauber = [
                extrahiere_reine_url(u)
                for u in roh_links
                if extrahiere_reine_url(u)
            ]
            if sauber:
                return sauber
    except Exception:
        pass
    return list(STANDARD_LINKS)



def erzeuge_sicheren_pdf_namen(url):
    pfad = urlparse(url).path.strip("/")
    basis = pfad.split("/")[-1] if pfad else f"paper_{int(time.time())}"
    basis = re.sub(r"[^a-zA-Z0-9_.-]", "_", basis)
    if not basis.lower().endswith(".pdf"):
        basis += ".pdf"
    return basis


def lade_seite_oder_pdf(url):
    """
    Lädt Webseiten & PDFs live:
    - Speichert heruntergeladene PDFs zunächst in 'Datenstaemme/'.
    - Trägt jedes PDF einzeln mit 'kennen = True' in den Auto-PDF-Speicher ein.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    try:
        r = requests.get(url, headers=headers, timeout=15)
        content_type = r.headers.get("Content-Type", "").lower()

        ist_pdf = (
            "application/pdf" in content_type
            or url.lower().split("?")[0].endswith(".pdf")
            or r.content[:4] == b"%PDF"
        )

        if ist_pdf:
            os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
            pdf_dateiname = erzeuge_sicheren_pdf_namen(url)
            speicher_pfad = os.path.join(DATENSTAEMME_DIR, pdf_dateiname)
            with open(speicher_pfad, "wb") as f_pdf:
                f_pdf.write(r.content)
            print(f"   💾 [KI 1 | PDF in Datenstaemme gesichert]: {speicher_pfad}")

            if not PDF_SUPPORT:
                hinweis = f"[PDF in {speicher_pfad} gespeichert, aber 'pypdf' fehlt zum Auslesen.]"
                return hinweis, [], pdf_dateiname

            reader = PdfReader(io.BytesIO(r.content))
            anzahl_seiten = len(reader.pages)
            pdf_text_liste = []
            for i, page in enumerate(reader.pages[:15]):
                seiten_text = page.extract_text() or ""
                pdf_text_liste.append(f"--- PDF Seite {i+1}/{anzahl_seiten} ---\n{seiten_text}")
            voller_pdf_text = (
                f"[VOLLTEXT AUS PDF-DATEI ({pdf_dateiname}, {anzahl_seiten} Seiten)]:\n"
                + "\n".join(pdf_text_liste)[:22000]
            )

            speicher = lade_auto_pdf_speicher()
            speicher[pdf_dateiname] = {
                "pdfname": pdf_dateiname,
                "url": url,
                "kennen": True,
                "volltext": voller_pdf_text,
                "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            speichere_auto_pdf_speicher(speicher)
            return voller_pdf_text, [], pdf_dateiname

        soup = BeautifulSoup(r.text, "html.parser")
        gefunden_links = []
        for a in soup.find_all("a", href=True):
            txt = a.get_text(strip=True)
            echte_url = urljoin(url, a["href"])
            if echte_url.startswith("http"):
                if ".pdf" in echte_url.lower() or "pdf" in txt.lower() or "/pdf/" in echte_url.lower():
                    gefunden_links.append(f"[PDF-LINK] {txt or 'Download'} -> {echte_url}")
                elif txt and len(txt) > 2:
                    gefunden_links.append(f"{txt[:60]} -> {echte_url}")

        for script in soup(["script", "style"]):
            script.extract()

        seiten_text = " ".join(soup.stripped_strings)[:15000]
        return seiten_text, gefunden_links[:60], ""
    except Exception as e:
        return f"Fehler beim Laden von {url}: {e}", [], ""


def ki1_forschungs_navigator_auto(such_frage, start_links=None, pfade=None, bisherige_ki1_notizen=""):
    """
    Navigator für KI 1 in auto-Toolbat_Physik.py:
    - Navigiert über Webseiten, Autoren-Homepages und PDF-Links (vorwärts & rückwärts).
    - Erfasst Abstract, Zitate der letzten Runde, Homepage (Autor) und den 2. Link zur Arbeit.
    - Registriert den Stammbaumknoten in 'Datenstaemme/datenstamm_register.json' und verlegt PDFs.
    """
    pfade = pfade or hole_aktive_pfade()
    _app_liste, _applet_uebersicht = lese_applets_uebersicht_fuer_ki1()
    print(f" 🧩 [KI 1 sieht Applets/ ({len(_app_liste)})]: {', '.join(_app_liste) or 'Keine'}")
    if not start_links:
        gefilterter_kontext, _ = baue_gefilterten_kontext_und_kb(modus_phase="auto")
        start_links = argon_link_finder(such_frage, gefilterter_kontext)

    besuchte_urls = []
    alle_seiten_inhalte = ""
    bekannte_reiter_pool = []
    laufende_notizen = bisherige_ki1_notizen or "Noch keine Notizen vorhanden."
    aktuelle_ziel_urls = list(start_links)
    geladene_pdfs_dieser_suche = []
    letztes_abstract_ki1 = ""
    zitate_letzte_runde = []
    homepage_autor_ki1 = ""
    link_zur_arbeit_ki1 = ""
    stammbaum_verzweigungen_ki1 = []

    for runde in range(1, MAX_SUCH_TIEFE + 1):
        neue_inhalte_dieser_runde = ""
        for url in aktuelle_ziel_urls:
            if url in besuchte_urls:
                continue
            besuchte_urls.append(url)
            print(f"\n🌐 [auto-Toolbat KI 1 | Runde {runde}/{MAX_SUCH_TIEFE} – Öffne live]: {url}")
            text, neue_links, neuer_pdf_name = lade_seite_oder_pdf(url)
            if neuer_pdf_name and neuer_pdf_name not in geladene_pdfs_dieser_suche:
                geladene_pdfs_dieser_suche.append(neuer_pdf_name)

            neue_inhalte_dieser_runde += f"\n=== QUELLE ({url}) ===\n{text}\n"
            for lnk in neue_links:
                if lnk not in bekannte_reiter_pool:
                    bekannte_reiter_pool.append(lnk)

        alle_seiten_inhalte += neue_inhalte_dieser_runde
        aktiver_pdf_block, aktive_pdf_liste = baue_aktiven_auto_pdf_input(max_zeichen_gesamt=8000)

        offene_reiter = [
            lnk for lnk in bekannte_reiter_pool
            if not any(besucht in lnk for besucht in besuchte_urls)
        ][:80]

        entscheidungs_prompt = f"""
        Frage des Nutzers: "{such_frage}"
        Vorhandene lokale Python-Programme im Ordner Applets/:
        {_applet_uebersicht}

        Bisherige Forschungsnotizen:
        {laufende_notizen}

        Aktuell im Speicher auf kennen=True stehende PDFs ({aktive_pdf_liste}):
        {aktiver_pdf_block}

        Neu geladener Seiten-/PDF-Inhalt in Runde {runde}:
        {neue_inhalte_dieser_runde[:18000]}

        Verfügbare Reiter & PDF-Links (du kannst vorwärts und rückwärts springen):
        {" | ".join(offene_reiter)}

        Forschungs-Navigator (KI 1 in auto-Toolbat_Physik) – Erstelle ein JSON-Objekt mit diesen Feldern:
        1. "interne_notizen": Detaillierte Forschungsnotizen für KI 2 (Fakten, Formeln, Parameter, DOIs, Ergebnisse).
        2. "abstract": Das gefundene Abstract der aktuellen Abhandlung (für abstract.json im Notizordner).
        3. "zitate_letzte_runde": Liste wörtlicher Zitate oder zentraler Gleichungen aus dieser Runde als JSON-Liste von Strings (wird direkt in die CSV übernommen).
        4. "homepage_autor": Hauptwebseite / Autoren-Homepage der Quelle (z.B. Startseite oder Institutsprofil).
        5. "link_zur_arbeit": Spezifischer Direktlink zur konkreten Abhandlung / zum Paper (als 2. Identifikationslink im Stammbaum).
        6. "pdf_einzel_kennen": Optionales Objekt {{"datei.pdf": true/false}}, falls mehrere PDFs geladen wurden und einzelne unpassende PDFs sofort auf false gesetzt werden sollen.
        7. "fertig": true, wenn alle Infos (inkl. Abstract/PDF) vorliegen; false, wenn ein weiterer Reiter/PDF-Link geöffnet werden soll (Runde {runde}/{MAX_SUCH_TIEFE}).
        8. "naechste_urls": Reine https://-URLs für die nächste Runde, falls "fertig" == false, sonst [].
        9. "stammbaum_verzweigungen": Falls Web-Empfehlungen, Programm-Referenzen oder Stammbaum-Einträge gesucht werden, gib eine Liste an: [{{"name": "Programm/Thema -> Seitentitel", "homepage_autor": "https://...", "url": "https://...", "notiz": "Kurze Empfehlungs-Notiz"}}], sonst [].
        """

        print(f"🔍 [auto-Toolbat KI 1 | Runde {runde}]: Aktualisiere Notizen, Abstract, Zitate & Reiter...")
        json_antwort = frage_ki(entscheidungs_prompt, als_json=True)

        ist_fertig = True
        naechste_urls = []
        try:
            daten = json.loads(json_antwort)
            if isinstance(daten, list):
                daten = daten[0] if (daten and isinstance(daten[0], dict)) else {}
            if not isinstance(daten, dict):
                daten = {}
            notiz_neu = daten.get("interne_notizen", "")
            if isinstance(notiz_neu, list):
                notiz_neu = "\n".join(str(x) for x in notiz_neu)
            if notiz_neu:
                laufende_notizen = notiz_neu
            if daten.get("abstract"):
                letztes_abstract_ki1 = str(daten["abstract"]).strip()
            roh_zitate = daten.get("zitate_letzte_runde", [])
            if isinstance(roh_zitate, list) and roh_zitate:
                zitate_letzte_runde = [str(z).strip() for z in roh_zitate if str(z).strip()]
            if daten.get("homepage_autor"):
                homepage_autor_ki1 = extrahiere_reine_url(str(daten["homepage_autor"])) or str(daten["homepage_autor"]).strip()
            if daten.get("link_zur_arbeit"):
                link_zur_arbeit_ki1 = extrahiere_reine_url(str(daten["link_zur_arbeit"]))
            if isinstance(daten.get("pdf_einzel_kennen"), dict):
                aktualisiere_mehrere_pdfs_kennen(einzel_entscheidungen=daten["pdf_einzel_kennen"])
            if isinstance(daten.get("stammbaum_verzweigungen"), list):
                for _v in daten["stammbaum_verzweigungen"]:
                    if isinstance(_v, dict) and _v not in stammbaum_verzweigungen_ki1:
                        stammbaum_verzweigungen_ki1.append(_v)

            ist_fertig = bool(daten.get("fertig", True))
            roh_urls = daten.get("naechste_urls", [])
            if isinstance(roh_urls, str):
                roh_urls = [roh_urls]
            naechste_urls = [extrahiere_reine_url(u) for u in roh_urls if extrahiere_reine_url(u)]
        except Exception:
            laufende_notizen += f"\n(Roh-Notiz Runde {runde}): {json_antwort}"

        print("\n" + "=" * 78)
        print(f"📋 [KI-1 NAVIGATOR NOTIZEN (RUNDE {runde}) | Aktive Zitate: {len(zitate_letzte_runde)}]:")
        print("-" * 78)
        print(laufende_notizen[:2200] + ("\n...[gekürzt]..." if len(laufende_notizen) > 2200 else ""))
        print("=" * 78)

        if ist_fertig or not naechste_urls or runde == MAX_SUCH_TIEFE:
            break
        aktuelle_ziel_urls = naechste_urls[:2]

    erste_url = besuchte_urls[0] if besuchte_urls else STANDARD_LINKS[0]
    letzte_url = link_zur_arbeit_ki1 or (besuchte_urls[-1] if besuchte_urls else erste_url)
    parsed = urlparse(erste_url)
    standard_homepage = homepage_autor_ki1 or (f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme else STANDARD_LINKS[0])

    # 1. Stammbaumknoten durch KI 1 in Datenstaemme/datenstamm_register.json anlegen:
    knoten_merker = registriere_stammbaum_knoten(
        webseite=standard_homepage,
        seitenpfad=letzte_url,
        pdf_downloads=geladene_pdfs_dieser_suche,
        notizordner=pfade["notiz_dir"],
        link_zur_arbeit=letzte_url,
    )
    zusatz_knoten = []
    if stammbaum_verzweigungen_ki1:
        zusatz_knoten = trage_verzweigungen_in_stammbaum_ein(
            stammbaum_verzweigungen_ki1, bezugs_merker=knoten_merker
        )
        print(
            f" 🌿 [KI 1 -> Stammbaum]: {len(stammbaum_verzweigungen_ki1)} "
            f"Verzweigung(en) eingetragen ({zusatz_knoten})."
        )

    # 2. PDFs direkt in den aktiven Notizordner verlegen und separate JSONs im Notizordner pflegen:
    haupt_pdf, knoten_merker = synchronisiere_pdfs_und_stammbaum(
        pfade=pfade,
        webseite_hint=standard_homepage,
        link_zur_arbeit_hint=letzte_url,
    )
    _, haupt_pdf_volltext = hole_haupt_auto_pdf_und_text()
    speichere_notizordner_jsons(
        notiz_dir=pfade["notiz_dir"],
        knoten_merker=knoten_merker,
        homepage_autor=standard_homepage,
        link_zur_arbeit=letzte_url,
        pdfname=haupt_pdf,
        abstract=letztes_abstract_ki1,
        zitate=zitate_letzte_runde,
        pdf_volltext=haupt_pdf_volltext,
    )

    return {
        "ki1_notizen": laufende_notizen,
        "abstract": letztes_abstract_ki1,
        "zitate_letzte_runde": zitate_letzte_runde,
        "homepage_autor": standard_homepage,
        "link_zur_arbeit": letzte_url,
        "roh_extrakt": alle_seiten_inhalte[-18000:],
        "besuchte_links": besuchte_urls,
        "geladene_pdfs": geladene_pdfs_dieser_suche,
        "haupt_pdf": haupt_pdf,
        "knoten_merker": knoten_merker,
        "stammbaum_verzweigungen": stammbaum_verzweigungen_ki1,
        "zusatz_knoten": zusatz_knoten,
    }


# =====================================================================
# 4. PDF-VERLEGUNG & STAMMBAUMKNOTEN-SYNCHRONISATION (OHNE KI-EINTRAG.PY!)
# =====================================================================
def synchronisiere_pdfs_und_stammbaum(pfade, webseite_hint="", link_zur_arbeit_hint=""):
    """
    Verlegt alle heruntergeladenen PDFs aus 'Datenstaemme/' in den aktiven Notizordner
    und ergänzt sie samt 2. Arbeitslink im Stammbaumknoten.
    (WICHTIG: KI-Eintrag.py wird in auto-Toolbat_Physik NICHT angefasst!)
    """
    notizordner = pfade["notiz_dir"]
    notiz_pfad = pfade["notizdokument_py"]
    os.makedirs(DATENSTAEMME_DIR, exist_ok=True)
    os.makedirs(notizordner, exist_ok=True)

    verlegte_pdfs = []
    for datei in sorted(os.listdir(DATENSTAEMME_DIR)):
        if datei.lower().endswith(".pdf"):
            quelle = os.path.join(DATENSTAEMME_DIR, datei)
            ziel = os.path.join(notizordner, datei)
            shutil.copy2(quelle, ziel)
            os.remove(quelle)
            verlegte_pdfs.append(datei)
            print(f" 📁 [auto-Toolbat | PDF in Notizordner verlegt]: {quelle} -> {ziel}")

    n_daten = lade_modul_sicher(notiz_pfad)
    webseite = webseite_hint or n_daten.get("WEBSEITE", "")
    arbeits_link = link_zur_arbeit_hint or n_daten.get("SEITENPFAD", "")
    speicher_pdf, _ = hole_haupt_auto_pdf_und_text()
    bekannter_pdfname = (
        verlegte_pdfs[-1]
        if verlegte_pdfs
        else (speicher_pdf if speicher_pdf != "keine_pdf.pdf" else n_daten.get("PDFNAME", "keine_pdf.pdf"))
    )

    reg = lade_stammbaum_register()
    cfg = lade_arbeitsbereich_config()
    gefundener_merker = ""

    for eintrag in reversed(reg):
        if eintrag.get("notizordner") == notizordner:
            gefundener_merker = eintrag.get("stammbaum_knoten_merker", "")
            if webseite and not eintrag.get("webseite"):
                eintrag["webseite"] = webseite
                eintrag["homepage_autor"] = webseite
            if arbeits_link:
                eintrag["seitenpfad"] = arbeits_link
                eintrag["link_zur_arbeit"] = arbeits_link
                eintrag["zweiter_identifikations_link"] = arbeits_link
            bisherige_pdfs = eintrag.get("pdf_downloads", [])
            if not isinstance(bisherige_pdfs, list):
                bisherige_pdfs = []
            for p in verlegte_pdfs:
                if p not in bisherige_pdfs:
                    bisherige_pdfs.append(p)
            eintrag["pdf_downloads"] = bisherige_pdfs
            with open(DATENSTAEMME_REGISTER, "w", encoding="utf-8") as f:
                json.dump(reg, f, ensure_ascii=False, indent=2)
            cfg["letzter_stammbaum_knoten"] = gefundener_merker
            speichere_arbeitsbereich_config(cfg)
            break

    if not gefundener_merker:
        pdf_liste = verlegte_pdfs if verlegte_pdfs else (
            [bekannter_pdfname] if bekannter_pdfname != "keine_pdf.pdf" else []
        )
        gefundener_merker = registriere_stammbaum_knoten(
            webseite=webseite,
            seitenpfad=arbeits_link,
            pdf_downloads=pdf_liste,
            notizordner=notizordner,
            link_zur_arbeit=arbeits_link,
        )
    elif arbeits_link:
        ergaenze_zweiter_link_im_stammbaum(gefundener_merker, arbeits_link)

    return bekannter_pdfname, gefundener_merker


# =====================================================================
# 5. CODEHEADER.PY DUPLIZIEREN, TEIL A/B PFLEGEN & ZITATE IN CSV SCHREIBEN
# =====================================================================
def schreibe_vorbereitung_in_codeheader_teil_a(pfade, teil_a_entwurf):
    """
    Dupliziert zuerst den bisherigen Codeheader.py sicher in 'Codeheader_Historie/'
    und hängt neue Vorbereitungen / Zitate in Teil A (innerhalb von \"\"\"...\"\"\") an,
    ohne ältere Zitate oder Vorbereitungen zu überschreiben.
    """
    if not teil_a_entwurf or not str(teil_a_entwurf).strip():
        return

    codeheader_pfad = pfade["codeheader_py"]
    dupliziere_codeheader_sicher(pfade)
    bisheriger_inhalt = lese_datei(codeheader_pfad, max_zeichen=40000)
    sauberer_entwurf = str(teil_a_entwurf).replace('"""', "'''").strip()

    if '"""' in bisheriger_inhalt:
        segmente = bisheriger_inhalt.split('"""')
        bisher_teil_a = segmente[1].strip() if len(segmente) >= 2 else ""
        rest_teil_b = segmente[2] if len(segmente) >= 3 else ""
        if sauberer_entwurf not in bisher_teil_a:
            kombinierter_teil_a = f"{bisher_teil_a}\n\n# --- NEUE VORBEREITUNG / ZITATE ---\n{sauberer_entwurf}".strip()
        else:
            kombinierter_teil_a = bisher_teil_a
        neuer_inhalt = f'"""\n{kombinierter_teil_a}\n"""{rest_teil_b}'
    else:
        neuer_inhalt = f'"""\n{LEITSATZ_CODEHEADER}\n\n# --- VORBEREITUNG IN ZITATEN (TEIL A) ---\n{sauberer_entwurf}\n"""\n'

    with open(codeheader_pfad, "w", encoding="utf-8") as f:
        f.write(neuer_inhalt)


def aktualisiere_codeheader_und_kompiliere_csv(
    pfade,
    pdfname,
    stammbaum_merker,
    pdf_vermerken_aktiv,
    toolbat_status=""
):
    """
    Dupliziert Codeheader.py vor dem Schreiben (kein Überschreiben alter Zitate!),
    pflegt Teil A in Zitaten inkl. Leitsatz und führt Teil B aus, sodass die Zitate
    der letzten Runde sofort in 'zitatenliste.csv' kompiliert werden.
    """
    codeheader_pfad = pfade["codeheader_py"]
    notizordner = pfade["notiz_dir"]
    zitaten_csv = pfade["zitaten_csv"]
    bisheriger_inhalt = lese_datei(codeheader_pfad)

    if bisheriger_inhalt.strip():
        dupliziere_codeheader_sicher(pfade)

    notiz_zeile = f"#Notizordner: {notizordner} (PDF: {pdfname} | Merker: {stammbaum_merker})"
    stammbaum_hinweis = (
        f"#Stammbaum_Knoten_Merker: {stammbaum_merker} "
        f"(In '{zitaten_csv}' nach Homepage_Autor sortiert -> über Toolbat_Physik einsehbar)"
    )

    standard_teil_a = (
        "=====================================================================\n"
        "HELIXTERMINAL 2: CODEHEADER.PY – TEIL A (NUR VORBEREITUNG -> IN ZITATEN)\n"
        f"{LEITSATZ_CODEHEADER}\n"
        f"{notiz_zeile}\n"
        f"#Zitatenlisten: {zitaten_csv}\n"
        f"{stammbaum_hinweis}\n"
        "=====================================================================\n\n"
        "# --- IMPORTE (VORBEREITUNG) ---\n"
        "import numpy as np\n"
        "import scipy.linalg as la\n\n"
        "# --- KLASSEN (VORBEREITUNG) ---\n\n"
        "# --- FUNKTIONEN (VORBEREITUNG) ---\n\n"
        "# --- BERECHNUNGEN & ZITATE ANDERER ABHANDLUNGEN (VORBEREITUNG) ---"
    )

    teil_a_text = standard_teil_a
    if '"""' in bisheriger_inhalt:
        teile = bisheriger_inhalt.split('"""')
        if len(teile) >= 2 and teile[1].strip():
            teil_a_text = teile[1].strip()
            if LEITSATZ_CODEHEADER not in teil_a_text:
                teil_a_text = f"{LEITSATZ_CODEHEADER}\n" + teil_a_text
            if notiz_zeile not in teil_a_text:
                teil_a_text = f"{notiz_zeile}\n{stammbaum_hinweis}\n" + teil_a_text

    teil_a_sicher = teil_a_text.replace('"""', "'''")

    codeheader_gesamt = f'''"""
{teil_a_sicher}
"""

# =====================================================================
# TEIL B (NICHT IM ZITAT): SEPARATER CSV-COMPILER AUFRUF FÜR DIE NÄCHSTE KI
# =====================================================================
import os
import sys

AKTUELLES_VERZEICHNIS = os.path.dirname(os.path.abspath(__file__))
PROJEKT_HAUPTVERZEICHNIS = os.path.abspath(os.path.join(AKTUELLES_VERZEICHNIS, ".."))
for pfad_eintrag in [AKTUELLES_VERZEICHNIS, PROJEKT_HAUPTVERZEICHNIS, os.getcwd()]:
    if pfad_eintrag not in sys.path:
        sys.path.insert(0, pfad_eintrag)

from CSV_Teil_B import kompiliere_csv_teil_b

if __name__ == "__main__":
    kompiliere_csv_teil_b(
        pdf_kennen_ueberschreibung={repr(pdf_vermerken_aktiv)},
        toolbat_status={json.dumps(toolbat_status, ensure_ascii=False)}
    )
'''

    with open(codeheader_pfad, "w", encoding="utf-8") as f:
        f.write(codeheader_gesamt)

    lauf = subprocess.run([sys.executable, codeheader_pfad], capture_output=True, text=True)
    if lauf.stdout:
        print(lauf.stdout.strip())
    if lauf.stderr:
        print(f" ⚠️ [Fehler beim Ausführen von Codeheader Teil B]: {lauf.stderr}")


def finalisiere_auto_schritt_oder_abschluss(
    frage_text="",
    ki_schritt=2,
    interne_notiz="",
    homepage_autor="",
    link_zur_arbeit="",
    pdfname="keine_pdf.pdf",
    abstract="",
    zitate_letzte_runde=None,
    teil_a_entwurf="",
    toolbat_empfehlung="",
    ist_auto_abschluss=False,
    erzwinge_pdf_false=False,
    knoten_merker=""
):
    """
    Zentrale Übergabefunktion für Zwischenrunden und das Ende von 'auto-Toolbat_Physik':
    - Schreibt Zitate aus der letzten Runde direkt über Notizordner-JSON & Codeheader Teil B in die CSV.
    - Bei 'ist_auto_abschluss == True': Legt 'letztes_auto_abstract.json' an, setzt nach Auto
      automatisch pdf_vermerken = True (außer bei Empfehlung KI-Eintrag.py oder erzwinge_pdf_false)
      und bereitet Codeheader.py Teil A vor.
    """
    pfade = hole_aktive_pfade()
    haupt_pdf, haupt_volltext = hole_haupt_auto_pdf_und_text()
    akt_pdf = pdfname if (pdfname and pdfname != "keine_pdf.pdf") else haupt_pdf

    verlegtes_pdf, sync_merker = synchronisiere_pdfs_und_stammbaum(
        pfade, webseite_hint=homepage_autor, link_zur_arbeit_hint=link_zur_arbeit
    )
    if verlegtes_pdf != "keine_pdf.pdf":
        akt_pdf = verlegtes_pdf
    merker = knoten_merker or sync_merker

    if not ist_auto_abschluss:
        # Während 'auto' läuft: pdf_vermerken bleibt False!
        pdf_flag = STANDARD_PDF_VERMERKEN_AUTO
        haenge_frage_und_notiz_an(
            frage_text=frage_text,
            ki_schritt=ki_schritt,
            neue_notiz=interne_notiz,
            webseite=homepage_autor,
            seitenpfad=link_zur_arbeit,
            pdfname=akt_pdf,
            abstract=abstract,
            neue_zitate=zitate_letzte_runde or [],
            pdf_kennen=pdf_flag,
            toolbat_empfehlung="Auto-Kette aktiv",
            stammbaum_knoten=merker,
            link_zur_arbeit=link_zur_arbeit,
            pdf_volltext=haupt_volltext,
        )
        aktualisiere_codeheader_und_kompiliere_csv(
            pfade, akt_pdf, merker, pdf_vermerken_aktiv=False, toolbat_status="Auto-Kette aktiv"
        )
        return merker

    # Ende von 'auto-Toolbat_Physik' erreicht -> Übergabe an Verweilen / Toolbat_Physik:
    if teil_a_entwurf:
        schreibe_vorbereitung_in_codeheader_teil_a(pfade, teil_a_entwurf)

    registriere_auto_toolbat_abschluss(
        knoten_merker=merker,
        homepage_autor=homepage_autor,
        link_zur_arbeit=link_zur_arbeit,
        pdfname=akt_pdf,
        abstract=abstract,
        zitate=zitate_letzte_runde or [],
        toolbat_empfehlung=toolbat_empfehlung,
        pdf_volltext=haupt_volltext,
    )

    cfg = lade_arbeitsbereich_config()
    finales_pdf_flag = False if erzwinge_pdf_false else bool(cfg.get("pdf_vermerken_status", True))
    cfg["pdf_vermerken_status"] = finales_pdf_flag
    speichere_arbeitsbereich_config(cfg)

    haenge_frage_und_notiz_an(
        frage_text=frage_text,
        ki_schritt=ki_schritt,
        neue_notiz=interne_notiz,
        webseite=homepage_autor,
        seitenpfad=link_zur_arbeit,
        pdfname=akt_pdf,
        abstract=abstract,
        neue_zitate=zitate_letzte_runde or [],
        pdf_kennen=finales_pdf_flag,
        toolbat_empfehlung=toolbat_empfehlung,
        stammbaum_knoten=merker,
        link_zur_arbeit=link_zur_arbeit,
        pdf_volltext=haupt_volltext,
    )

    # Schreibt die Zitate der letzten Runde direkt in die CSV (Codeheader Teil B):
    aktualisiere_codeheader_und_kompiliere_csv(
        pfade,
        akt_pdf,
        merker,
        pdf_vermerken_aktiv=finales_pdf_flag,
        toolbat_status=toolbat_empfehlung,
    )
    return merker


# =====================================================================
# 6. BAT-EMPFEHLUNGS-ÜBERSICHT & REITER/WERTE-DATENSTAMM FÜR DIE BAT
# =====================================================================
def zeige_bat_empfehlungs_uebersicht():
    """
    Gibt in der Konsole / .bat die komplette Übersicht der Bat-Empfehlungen für
    auto-Toolbat_Physik vs. Toolbat_Physik sowie den aktuellen Reiter/Werte-Datenstamm aus.
    """
    cfg = lade_arbeitsbereich_config()
    pfade = hole_aktive_pfade()
    speicher = lade_auto_pdf_speicher()
    t_daten = lade_modul_sicher(pfade["textdokument_py"])
    letzte_empf = cfg.get("letzte_auto_toolbat_empfehlung") or (
        t_daten.get("ZUORDNUNGS_LISTE", [{}])[-1].get("toolbat_empfehlung", "Noch keine Empfehlung")
        if t_daten.get("ZUORDNUNGS_LISTE") else "Noch keine Empfehlung"
    )

    print("\n" + "=" * 92)
    print(" 📋 ÜBERSICHT DER BAT-EMPFEHLUNGEN (AUTO-TOOLBAT_PHYSIK <-> TOOLBAT_PHYSIK)")
    print("=" * 92)
    print(f" Aktiver Fragenordner : {pfade['fragen_dir']} | Aktiver Notizordner: {pfade['notiz_dir']}")
    print(f" Letzter Auto-Knoten  : {cfg.get('letzter_auto_knoten')} | Codeheader beantragt: {cfg.get('codeheader_beantragt')}")
    print(f" Aktuelle Empfehlung  : {letzte_empf}")
    print("-" * 92)
    print(" 1) autotoolbat.bat (auto-Toolbat_Physik.py):")
    print("    - Führt KI-1-Forschungs-Navigator aus, pflegt datenstamm_register.json & verlegt PDFs.")
    print("    - Verwaltet mehrere PDFs einzeln (kennen = True/False), OHNE KI-Eintrag.py anzufassen.")
    print("    - Schreibt Zitate der letzten Runde über Codeheader.py (Teil B) direkt in zitatenliste.csv.")
    print(" 2) toolbat.bat (Toolbat_Physik.py – erst wenn Auto vorbei ist / Verweilen = True):")
    print("    - Empfehlung 1: Kanten, Texturen & Reiter/Werte-Datenstamm + Screenshot -> KI-Eintrag.py")
    print("      (Falstad-Java-Applet als Python-Programm + Toolbat-Programmliste).")
    print("    - Empfehlung 2: KI-Rechnung.py (Helix 6) -> energie_werte.py (Helix 5) -> Spektrum/Parameter-Ablets.")
    print("    - Empfehlung 3: Error-Reporting-Schreiber & Self-Healing (automatische Traceback-Reparatur).")
    print("-" * 92)
    print(" 🗂️ AUTO-PDF-SPEICHER (EINZELN TRUE/FALSE):")
    if not speicher:
        print("    (Aktuell keine PDFs im Auto-Zwischenspeicher)")
    else:
        for p_name, p_info in speicher.items():
            print(f"    - {p_name}: kennen = {p_info.get('kennen')} | Quelle: {p_info.get('url', '')}")

    # Reiter/Werte-Datenstamm aus KI-Eintrag.py anzeigen, falls nach Auto bereits befüllt:
    eintrag_daten = lade_modul_sicher(pfade["ki_eintrag_py"])
    if eintrag_daten.get("REITER_WERTE_DATENSTAMM") or eintrag_daten.get("KANTEN_UND_TEXTUREN"):
        print("-" * 92)
        print(" 🎛️ AKTIVER REITER- / WERTE-DATENSTAMM (AUS HELIX 4 / KI-EINTRAG.PY):")
        print(f"    Reiter/Werte : {json.dumps(eintrag_daten.get('REITER_WERTE_DATENSTAMM', {}), ensure_ascii=False)}")
        print(f"    Kanten/Textur: {json.dumps(eintrag_daten.get('KANTEN_UND_TEXTUREN', {}), ensure_ascii=False)}")
    print("=" * 92 + "\n")


# =====================================================================
# 7. CLI-HAUPTABLAUF FÜR AUTOTOOLBAT.BAT & SUBPROCESS-AUFRUFE
# =====================================================================
def starte_auto_toolbat():
    if "--uebersicht" in sys.argv:
        zeige_bat_empfehlungs_uebersicht()
        return

    pdf_vermerken_aktiv = True if "--pdf-true" in sys.argv else STANDARD_PDF_VERMERKEN_AUTO
    if "--pdf-false" in sys.argv:
        pdf_vermerken_aktiv = False

    if "--neues-notizdokument" in sys.argv:
        erstelle_neuen_notizordner_im_aktiven_fragenordner()

    pfade = hole_aktive_pfade()
    print(
        f"\n⚡ [auto-Toolbat_Physik.py]: Starte im Speicher '{pfade['fragen_dir']}' "
        f"(Notizordner: {pfade['notiz_dir']} | pdf_vermerken={pdf_vermerken_aktiv} | ohne KI-Eintrag.py)..."
    )

    # Optionaler Direktlauf des KI-1-Navigators per '--frage "..."' aus der .bat:
    if "--frage" in sys.argv:
        idx = sys.argv.index("--frage")
        such_frage = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        if such_frage:
            erg = ki1_forschungs_navigator_auto(such_frage=such_frage, pfade=pfade)
            finalisiere_auto_schritt_oder_abschluss(
                frage_text=such_frage,
                ki_schritt=1,
                interne_notiz=erg["ki1_notizen"],
                homepage_autor=erg["homepage_autor"],
                link_zur_arbeit=erg["link_zur_arbeit"],
                pdfname=erg["haupt_pdf"],
                abstract=erg["abstract"],
                zitate_letzte_runde=erg["zitate_letzte_runde"],
                ist_auto_abschluss=pdf_vermerken_aktiv,
                erzwinge_pdf_false=not pdf_vermerken_aktiv,
                knoten_merker=erg["knoten_merker"],
            )
            print("✅ [auto-Toolbat_Physik.py]: KI-1-Navigation & CSV-Direkteintrag abgeschlossen.\n")
            return

    # Standard-Synchronisation: PDFs verlegen, Notizordner-JSONs pflegen & Zitate direkt in CSV schreiben
    aktueller_pdfname, stammbaum_merker = synchronisiere_pdfs_und_stammbaum(pfade)
    n_daten = lade_modul_sicher(pfade["notizdokument_py"])
    _, haupt_volltext = hole_haupt_auto_pdf_und_text()

    haenge_frage_und_notiz_an(
        frage_text="",
        ki_schritt=0,
        neue_notiz="",
        webseite=n_daten.get("WEBSEITE", ""),
        seitenpfad=n_daten.get("SEITENPFAD", ""),
        pdfname=aktueller_pdfname,
        abstract=n_daten.get("ABSTRACT", ""),
        neue_zitate=n_daten.get("ZITATE", []),
        pdf_kennen=pdf_vermerken_aktiv,
        toolbat_empfehlung="auto-Toolbat synchronisiert",
        stammbaum_knoten=stammbaum_merker,
        pdf_volltext=haupt_volltext,
    )

    aktualisiere_codeheader_und_kompiliere_csv(
        pfade=pfade,
        pdfname=aktueller_pdfname,
        stammbaum_merker=stammbaum_merker,
        pdf_vermerken_aktiv=pdf_vermerken_aktiv,
        toolbat_status="auto-Toolbat synchronisiert",
    )
    print("✅ [auto-Toolbat_Physik.py]: Synchronisation & CSV-Eintrag abgeschlossen.\n")


if __name__ == "__main__":
    starte_auto_toolbat()