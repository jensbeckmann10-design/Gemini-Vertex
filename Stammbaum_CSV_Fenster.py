import os
import csv
import json
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

PROJEKT_BASIS = os.path.dirname(os.path.abspath(__file__))
CONFIG_PFAD = os.path.join(PROJEKT_BASIS, "aktiver_arbeitsbereich.json")
DATENSTAEMME_DIR = os.path.join(PROJEKT_BASIS, "Datenstaemme")
REGISTER_PFAD = os.path.join(DATENSTAEMME_DIR, "datenstamm_register.json")
EIGENE_BAUM_PFAD = os.path.join(DATENSTAEMME_DIR, "eigene_verzweigungen.json")
OSINT_IMPORT_PFAD = os.path.join(PROJEKT_BASIS, "my_osint_tree.json")


def _lade_json(pfad, standard):
    if os.path.exists(pfad):
        try:
            with open(pfad, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return standard


def _speichere_json(pfad, daten):
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)


def lade_aktuellen_zustand():
    cfg = _lade_json(CONFIG_PFAD, {})
    fragen_dir = cfg.get("aktiver_fragenordner", "Fragenordner")
    notiz_dir = cfg.get("aktiver_notizordner", f"{fragen_dir}/Notizordner_01")
    akt_knoten = cfg.get("letzter_stammbaum_knoten", "KNOTEN_0001")

    abs_pfad = os.path.join(PROJEKT_BASIS, notiz_dir, "abstract.json")
    abs_daten = _lade_json(abs_pfad, {})
    if abs_daten.get("stammbaum_knoten_merker"):
        akt_knoten = abs_daten["stammbaum_knoten_merker"]

    schalter_pfad = os.path.join(PROJEKT_BASIS, fragen_dir, "quellen_schalter.json")
    schalter = _lade_json(schalter_pfad, {})
    empf = str(schalter.get("letzte_auto_empfehlung", "")).lower()
    gesperrt = ("eintrag.py" in empf or "ki-eintrag" in empf) and (
        "codeheader" not in empf
    )
    if not schalter.get("codeheader_beantragt", False) and empf and gesperrt:
        codeheader_aktiv = False
    else:
        codeheader_aktiv = not gesperrt

    csv_pfad = os.path.join(PROJEKT_BASIS, fragen_dir, "zitatenliste.csv")
    csv_zeilen = []
    if os.path.exists(csv_pfad):
        try:
            with open(csv_pfad, mode="r", encoding="utf-8") as f:
                csv_zeilen = list(csv.DictReader(f, delimiter=";"))
        except Exception:
            csv_zeilen = []

    register = _lade_json(REGISTER_PFAD, [])
    eigene = _lade_json(EIGENE_BAUM_PFAD, {})
    return {
        "cfg": cfg,
        "fragen_dir": fragen_dir,
        "notiz_dir": notiz_dir,
        "akt_knoten": akt_knoten,
        "codeheader_aktiv": codeheader_aktiv,
        "csv_pfad": csv_pfad,
        "csv_zeilen": csv_zeilen,
        "register": register if isinstance(register, list) else [],
        "eigene": eigene if isinstance(eigene, dict) else {},
    }


def baue_ki_orientierungs_block():
    """
    Erzeugt den Text-Stammbaum (inkl. Markierung des aktuellen Knotens),
    die komplette CSV-Tabelle und den gespeicherten Codeheader.py-Inhalt (hx),
    damit die Vertex-Modelle waehrend aktivem Codeheader volle Orientierung haben.
    """
    z = lade_aktuellen_zustand()
    akt_k = z["akt_knoten"]
    fragen_dir = z["fragen_dir"]
    bloecke = []

    # 1. Verzweigungs-Baum bis zum aktuellen Knotenpunkt als Text-Struktur:
    baum_zeilen = [
        "=== STAMMBAUM-VERZWEIGUNGEN & AKTUELLER KNOTENPUNKT ==="
    ]
    nach_ordner = {}
    for e in z["register"]:
        f_dir = e.get("fragenordner", fragen_dir)
        home = e.get("homepage_autor") or e.get("webseite") or "Unbekannte_Quelle"
        nach_ordner.setdefault(f_dir, {}).setdefault(home, []).append(e)

    for f_dir, home_map in sorted(nach_ordner.items()):
        fokus_ordner = " (AKTIVER SPEICHER)" if f_dir == fragen_dir else ""
        baum_zeilen.append(f"[{f_dir}]{fokus_ordner}")
        for home, knoten_liste in sorted(home_map.items()):
            baum_zeilen.append(f"  +-- Homepage/Autor: {home}")
            for k in knoten_liste:
                m_id = k.get("stammbaum_knoten_merker", "")
                marke = " ★ <-- AKTUELLER KNOTENPUNKT" if m_id == akt_k else ""
                n_dir = k.get("notizordner", "")
                link = k.get("link_zur_arbeit") or k.get("seitenpfad") or ""
                pdfs = ", ".join(k.get("pdf_downloads") or []) or "keine_pdf.pdf"
                baum_zeilen.append(
                    f"        +-- [{m_id}] ({n_dir}){marke}"
                )
                if link:
                    baum_zeilen.append(f"              |-- Link: {link}")
                baum_zeilen.append(f"              |-- PDFs: {pdfs}")
                for u in z["eigene"].get(m_id, []):
                    baum_zeilen.append(
                        f"              |-- Verzweigung: {u.get('name')} ({u.get('url', '')})"
                    )

    if z["eigene"].get("FREIE_WURZELN"):
        baum_zeilen.append("[Eigene Zusatz-Stammbaeume]")
        for w in z["eigene"]["FREIE_WURZELN"]:
            baum_zeilen.append(f"  +-- {w.get('name')} ({w.get('url', '')})")

    bloecke.append("\n".join(baum_zeilen))

    # 2. Vollstaendige CSV-Tabelle + Codeheader.py (aus hx gespeichert), wenn aktiv:
    if z["codeheader_aktiv"]:
        if z["csv_zeilen"]:
            tab = [
                "\n=== KOMPLETTE ORIENTIERUNGS-TABELLE (zitatenliste.csv) ===",
                "Knoten | Homepage_Autor | PDF_Name | PDF_Kennen | Abstrakt | Notiz | Empfehlung | Zitate",
                "-" * 95,
            ]
            for r in z["csv_zeilen"]:
                m_id = r.get("Stammbaum_Knoten_Merker", "")
                stern = "★ " if m_id == akt_k else ""
                zitate_kurz = (r.get("Zitate") or "")[:240]
                tab.append(
                    f"{stern}{m_id} | {r.get('Homepage_Autor', '')} | "
                    f"{r.get('PDF_Name', '')} | PDF={r.get('PDF_Kennen')} | "
                    f"Abs={r.get('Abstrakt_Kennen')} | Notiz={r.get('Interne_Notiz_Kennen')} | "
                    f"{r.get('Toolbat_Empfehlung', '')} | {zitate_kurz}"
                )
            bloecke.append("\n".join(tab))

        # Gespeicherten Codeheader.py (Helix 2) automatisch mitschicken:
        ch_rel = f"{fragen_dir}/Codeheader.py"
        ch_voll = os.path.join(PROJEKT_BASIS, ch_rel)
        hx_map = z["cfg"].get("helix_input_dateien", {})
        if os.path.exists(ch_voll) and not hx_map.get(ch_rel, False):
            with open(ch_voll, "r", encoding="utf-8") as f:
                ch_text = f.read().strip()
            if ch_text:
                bloecke.append(
                    f"\n=== AKTIVER CODEHEADER.PY (HELIX 2 - GESPEICHERTER STAND) ===\n"
                    f"{ch_text[:6000]}"
                )

    return "\n\n".join(bloecke)


class StammbaumUndCSVApp:
    """Kombiniert Dateistaemme-Baum und zitatenliste.csv in einem Fenster."""

    def __init__(self, root):
        self.root = root
        self.root.title("ArgonBuild Orientierung: Stammbaum-Verzweigungen & CSV-Tabelle")
        self.root.geometry("1120x740")
        self.knoten_zu_tree_id = {}

        # 1. Info-Banner oben: Zeigt transparent, was die KI gerade im Input sieht
        self.info_var = tk.StringVar()
        info_lbl = tk.Label(
            self.root,
            textvariable=self.info_var,
            bg="#eef2ff",
            fg="#1e3a8a",
            anchor="w",
            padx=10,
            pady=6,
            font=("Segoe UI", 9, "bold"),
        )
        info_lbl.pack(fill=tk.X)

        # 2. Geteiltes Hauptfenster (Oben: Stammbaum / Unten: CSV-Tabelle)
        paned = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        # --- OBERER BEREICH: STAMMBAUM (wie Dateistaemme.py) ---
        oben_frame = ttk.LabelFrame(
            paned,
            text="1. Stammbaum & Verzweigungen zum aktuellen Knotenpunkt (Doppelklick öffnet Link/PDF)",
            padding=6,
        )
        paned.add(oben_frame, weight=3)

        self.tree = ttk.Treeview(
            oben_frame, columns=("url", "status"), selectmode="browse"
        )
        self.tree.heading("#0", text="Verzweigung / Knotenpunkt", anchor=tk.W)
        self.tree.heading("url", text="Weblink / Dateipfad", anchor=tk.W)
        self.tree.heading("status", text="Rolle / Schalter", anchor=tk.W)
        self.tree.column("#0", width=430)
        self.tree.column("url", width=430)
        self.tree.column("status", width=200)

        self.tree.tag_configure(
            "aktuell", background="#d1fae5", foreground="#065f46"
        )
        self.tree.tag_configure("ordner", foreground="#1d4ed8")

        sb_oben = ttk.Scrollbar(
            oben_frame, orient=tk.VERTICAL, command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=sb_oben.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_oben.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<Double-1>", self.oeffne_eintrag)

        # --- UNTERER BEREICH: CSV-TABELLE (zitatenliste.csv) ---
        unten_frame = ttk.LabelFrame(
            paned,
            text="2. Orientierungs-Tabelle: zitatenliste.csv (Klick fokussiert Knoten oben im Baum)",
            padding=6,
        )
        paned.add(unten_frame, weight=2)

        spalten = (
            "Knoten",
            "Homepage_Autor",
            "PDF_Name",
            "PDF_Kennen",
            "Abstrakt",
            "Notiz",
            "Empfehlung",
            "Zitate",
        )
        self.csv_view = ttk.Treeview(
            unten_frame, columns=spalten, show="headings", selectmode="browse"
        )
        breiten = {
            "Knoten": 95,
            "Homepage_Autor": 210,
            "PDF_Name": 140,
            "PDF_Kennen": 80,
            "Abstrakt": 70,
            "Notiz": 70,
            "Empfehlung": 160,
            "Zitate": 260,
        }
        for sp in spalten:
            self.csv_view.heading(sp, text=sp, anchor=tk.W)
            self.csv_view.column(sp, width=breiten[sp], anchor=tk.W)

        self.csv_view.tag_configure("aktuell_csv", background="#d1fae5")
        self.csv_view.tag_configure("pdf_aktiv", background="#fef3c7")

        sb_u_y = ttk.Scrollbar(
            unten_frame, orient=tk.VERTICAL, command=self.csv_view.yview
        )
        sb_u_x = ttk.Scrollbar(
            unten_frame, orient=tk.HORIZONTAL, command=self.csv_view.xview
        )
        self.csv_view.configure(
            yscrollcommand=sb_u_y.set, xscrollcommand=sb_u_x.set
        )
        sb_u_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.csv_view.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_u_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.csv_view.bind("<<TreeviewSelect>>", self.csv_zeile_geklickt)

        # 3. Bearbeitungsleiste (aus Dateistaemme.py uebernommen & erweitert)
        edit_frame = ttk.LabelFrame(
            self.root,
            text="Eigene Verzweigung / Notiz-Link am gewählten Knoten anfügen (wird der KI mitgeschickt)",
            padding=8,
        )
        edit_frame.pack(fill=tk.X, padx=8, pady=4)

        ttk.Label(edit_frame, text="Name:").pack(side=tk.LEFT, padx=4)
        self.entry_name = ttk.Entry(edit_frame, width=26)
        self.entry_name.pack(side=tk.LEFT, padx=4)

        ttk.Label(edit_frame, text="URL / Pfad:").pack(side=tk.LEFT, padx=4)
        self.entry_url = ttk.Entry(edit_frame, width=34)
        self.entry_url.pack(side=tk.LEFT, padx=4)

        ttk.Button(
            edit_frame, text="Unterknoten anfügen", command=self.unterknoten_anfuegen
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(
            edit_frame, text="Eigene löschen", command=self.eigene_loeschen
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(
            edit_frame, text="my_osint_tree.json importieren", command=self.importiere_osint
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(
            edit_frame, text="Aktualisieren (hx/CSV)", command=self.lade_alles_neu
        ).pack(side=tk.RIGHT, padx=4)

        self.lade_alles_neu()

    def lade_alles_neu(self):
        self.zustand = lade_aktuellen_zustand()
        z = self.zustand
        akt_k = z["akt_knoten"]

        # Sichtbarkeits-Anzeige oben aktualisieren:
        hx_aktive = [
            k for k, v in z["cfg"].get("helix_input_dateien", {}).items() if v
        ]
        ch_status = (
            "JA (Baum + komplette CSV + gespeicherter Codeheader.py)"
            if z["codeheader_aktiv"]
            else "Nur Baum (CSV/PDF warten auf Codeheader-Freigabe)"
        )
        self.info_var.set(
            f"👁️ KI-Input-Status | Aktueller Knoten: {akt_k} | "
            f"Orientierung an KI: {ch_status} | "
            f"hx (einsehen=True, nach ':w'): {', '.join(hx_aktive) or 'Keine'}"
        )

        # Baum aufbauen:
        self.tree.delete(*self.tree.get_children())
        self.knoten_zu_tree_id.clear()

        csv_map = {
            r.get("Stammbaum_Knoten_Merker", ""): r for r in z["csv_zeilen"]
        }
        nach_ordner = {}
        for e in z["register"]:
            f_dir = e.get("fragenordner", z["fragen_dir"])
            home = e.get("homepage_autor") or e.get("webseite") or "Standard-Quelle"
            nach_ordner.setdefault(f_dir, {}).setdefault(home, []).append(e)

        fokus_item = ""
        for f_dir, home_map in sorted(nach_ordner.items()):
            ist_akt_ordner = f_dir == z["fragen_dir"]
            ordner_id = self.tree.insert(
                "",
                tk.END,
                text=f"📂 {f_dir}" + (" [AKTIV]" if ist_akt_ordner else ""),
                values=("", "Fragenordner"),
                open=ist_akt_ordner,
                tags=("ordner",),
            )
            for home, knoten_liste in sorted(home_map.items()):
                home_id = self.tree.insert(
                    ordner_id,
                    tk.END,
                    text=f"🌐 {home}",
                    values=(home, "Homepage / Autor"),
                    open=ist_akt_ordner,
                )
                for k in knoten_liste:
                    m_id = k.get("stammbaum_knoten_merker", "")
                    ist_akt = m_id == akt_k
                    csv_r = csv_map.get(m_id, {})
                    schalter_kurz = (
                        f"PDF={csv_r.get('PDF_Kennen', '-')} | "
                        f"Abs={csv_r.get('Abstrakt_Kennen', '-')}"
                    )
                    titel = (
                        f"★ {m_id} [AKTUELLER KNOTEN] ({k.get('notizordner', '')})"
                        if ist_akt
                        else f"● {m_id} ({k.get('notizordner', '')})"
                    )
                    k_item = self.tree.insert(
                        home_id,
                        tk.END,
                        text=titel,
                        values=(k.get("link_zur_arbeit", ""), schalter_kurz),
                        open=ist_akt,
                        tags=("aktuell",) if ist_akt else (),
                    )
                    self.knoten_zu_tree_id[m_id] = k_item
                    if ist_akt:
                        fokus_item = k_item

                    link = k.get("link_zur_arbeit") or k.get("seitenpfad") or ""
                    if link:
                        self.tree.insert(
                            k_item, tk.END, text="🔗 Direktlink zur Arbeit", values=(link, "Weblink")
                        )
                    for p in k.get("pdf_downloads") or []:
                        p_voll = os.path.join(PROJEKT_BASIS, k.get("notizordner", ""), p)
                        self.tree.insert(
                            k_item, tk.END, text=f"📄 {p}", values=(p_voll, "Lokales PDF")
                        )
                    for u in z["eigene"].get(m_id, []):
                        self.tree.insert(
                            k_item,
                            tk.END,
                            text=f"↳ {u.get('name', '')}",
                            values=(u.get("url", ""), f"EIGEN:{m_id}"),
                            open=True,
                        )

        # Freie Wurzeln (z.B. aus Dateistaemme.py / my_osint_tree.json):
        if z["eigene"].get("FREIE_WURZELN"):
            w_root = self.tree.insert(
                "", tk.END, text="🌿 Eigene Dateistämme / OSINT-Bäume", values=("", "Zusatz"), open=True
            )
            self._fuege_rekursiv_ein(w_root, z["eigene"]["FREIE_WURZELN"])

        if fokus_item:
            self.tree.see(fokus_item)
            self.tree.selection_set(fokus_item)
            self.tree.focus(fokus_item)

        # CSV-Tabelle unten befuellen:
        self.csv_view.delete(*self.csv_view.get_children())
        for r in z["csv_zeilen"]:
            m_id = r.get("Stammbaum_Knoten_Merker", "")
            tags = []
            if m_id == akt_k:
                tags.append("aktuell_csv")
            elif str(r.get("PDF_Kennen", "")).lower() == "true":
                tags.append("pdf_aktiv")

            self.csv_view.insert(
                "",
                tk.END,
                iid=f"CSV_{m_id}" if m_id else None,
                values=(
                    f"★ {m_id}" if m_id == akt_k else m_id,
                    r.get("Homepage_Autor", ""),
                    r.get("PDF_Name", ""),
                    r.get("PDF_Kennen", ""),
                    r.get("Abstrakt_Kennen", ""),
                    r.get("Interne_Notiz_Kennen", ""),
                    r.get("Toolbat_Empfehlung", ""),
                    r.get("Zitate", ""),
                ),
                tags=tuple(tags),
            )

    def _fuege_rekursiv_ein(self, parent_id, knoten_liste):
        for el in knoten_liste:
            cid = self.tree.insert(
                parent_id,
                tk.END,
                text=el.get("name", ""),
                values=(el.get("url", ""), "EIGEN:FREIE_WURZELN"),
                open=True,
            )
            if el.get("children"):
                self._fuege_rekursiv_ein(cid, el["children"])

    def csv_zeile_geklickt(self, _event):
        ausw = self.csv_view.focus()
        if not ausw:
            return
        werte = self.csv_view.item(ausw, "values")
        if not werte:
            return
        merker = str(werte[0]).replace("★", "").strip()
        ziel_item = self.knoten_zu_tree_id.get(merker)
        if ziel_item:
            self.tree.item(ziel_item, open=True)
            self.tree.see(ziel_item)
            self.tree.selection_set(ziel_item)
            self.tree.focus(ziel_item)

    def oeffne_eintrag(self, _event):
        sel = self.tree.focus()
        if not sel:
            return
        werte = self.tree.item(sel, "values")
        ziel = werte[0] if werte else ""
        if not ziel:
            return
        if ziel.startswith(("http://", "https://")):
            webbrowser.open(ziel)
        elif os.path.exists(ziel) and hasattr(os, "startfile"):
            os.startfile(ziel)

    def _ermittle_ziel_knoten_merker(self):
        sel = self.tree.focus()
        while sel:
            txt = self.tree.item(sel, "text")
            for k_id in self.knoten_zu_tree_id:
                if k_id in txt:
                    return k_id
            sel = self.tree.parent(sel)
        return self.zustand["akt_knoten"]

    def unterknoten_anfuegen(self):
        name = self.entry_name.get().strip()
        url = self.entry_url.get().strip()
        if not name:
            messagebox.showwarning("Hinweis", "Bitte mindestens einen Namen eingeben.")
            return
        ziel_merker = self._ermittle_ziel_knoten_merker()
        eigene = _lade_json(EIGENE_BAUM_PFAD, {})
        eigene.setdefault(ziel_merker, []).append({"name": name, "url": url})
        _speichere_json(EIGENE_BAUM_PFAD, eigene)
        self.entry_name.delete(0, tk.END)
        self.entry_url.delete(0, tk.END)
        self.lade_alles_neu()

    def eigene_loeschen(self):
        sel = self.tree.focus()
        if not sel:
            return
        werte = self.tree.item(sel, "values")
        status = werte[1] if len(werte) > 1 else ""
        if not str(status).startswith("EIGEN:"):
            messagebox.showinfo(
                "Geschützt",
                "System-Stammbaumknoten sind geschützt. Eigene Unterknoten (↳) können gelöscht werden.",
            )
            return
        schluessel = status.split(":", 1)[1]
        name_rein = self.tree.item(sel, "text").replace("↳ ", "").strip()
        eigene = _lade_json(EIGENE_BAUM_PFAD, {})
        eigene[schluessel] = [
            e for e in eigene.get(schluessel, []) if e.get("name") != name_rein
        ]
        _speichere_json(EIGENE_BAUM_PFAD, eigene)
        self.lade_alles_neu()

    def importiere_osint(self):
        if not os.path.exists(OSINT_IMPORT_PFAD):
            messagebox.showinfo(
                "Hinweis", f"Keine '{OSINT_IMPORT_PFAD}' im Hauptordner gefunden."
            )
            return
        daten = _lade_json(OSINT_IMPORT_PFAD, [])
        if isinstance(daten, list):
            eigene = _lade_json(EIGENE_BAUM_PFAD, {})
            eigene["FREIE_WURZELN"] = daten
            _speichere_json(EIGENE_BAUM_PFAD, eigene)
            self.lade_alles_neu()
            messagebox.showinfo("Importiert", "Baum aus 'my_osint_tree.json' eingebunden.")


def oeffne_stammbaum_und_csv_fenster():
    root = tk.Tk()
    StammbaumUndCSVApp(root)
    root.mainloop()


if __name__ == "__main__":
    oeffne_stammbaum_und_csv_fenster()