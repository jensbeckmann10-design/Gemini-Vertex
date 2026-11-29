# --- FESTE PFAD-VERANKERUNG ---
import os as _os
import sys as _sys

PROJEKT_BASIS = _os.path.dirname(_os.path.abspath(__file__))
if PROJEKT_BASIS not in _sys.path:
    _sys.path.insert(0, PROJEKT_BASIS)
_os.chdir(PROJEKT_BASIS)
# ------------------------------

import os
import re
import sys
import json
import time
import runpy
import shutil
import py_compile
import subprocess

VOLLBILD_ZOLL_B = 19.2
VOLLBILD_ZOLL_H = 10.8
VOLLBILD_DPI = 100  # Exakt 1920x1080 Pixel (Full-HD)


def _lese_tk_regler_rekursiv(widget, ziel_liste, tab_prefix=""):
    # Liest auch verdeckte Reiter und Schieberegler aus einem Tkinter-Baum aus.
    try:
        kinder = widget.winfo_children()
    except Exception:
        return

    klasse = widget.winfo_class()
    if klasse == "TNotebook":
        for tab_id in widget.tabs():
            try:
                tab_titel = widget.tab(tab_id, "text")
                tab_widget = widget.nametowidget(tab_id)
                _lese_tk_regler_rekursiv(tab_widget, ziel_liste, f"[{tab_titel}] ")
            except Exception:
                pass
        return

    for kind in kinder:
        k_cls = kind.winfo_class()
        try:
            if k_cls in ("Scale", "TScale"):
                lbl = kind.cget("label") if k_cls == "Scale" else "Regler"
                ziel_liste.append(f"{tab_prefix}{lbl}: {kind.get()}")
            elif k_cls in ("Radiobutton", "TRadiobutton"):
                var_name = str(kind.cget("variable"))
                wert = str(kind.cget("value"))
                akt = str(kind.tk.globalgetvar(var_name)) if var_name else ""
                if var_name and akt == wert:
                    ziel_liste.append(f"{tab_prefix}Aktiv: {kind.cget('text')} ({wert})")
        except Exception:
            pass
        _lese_tk_regler_rekursiv(kind, ziel_liste, tab_prefix)


def _headless_worker_lauf(applet_pfad, ziel_png):
    # Rendert sowohl Matplotlib- (inkl. blit=True) als auch Tkinter-Applets in 1920x1080.
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["ARGON_AUTOSHOT_PFAD"] = ziel_png
    gespeichert = {"ok": False}

    # 1. Matplotlib-Abfaenger (inkl. Fix fuer FuncAnimation mit blit=True)
    import matplotlib
    matplotlib.use("Agg", force=True)
    matplotlib.rcParams["figure.figsize"] = [VOLLBILD_ZOLL_B, VOLLBILD_ZOLL_H]
    matplotlib.rcParams["figure.dpi"] = VOLLBILD_DPI
    matplotlib.rcParams["savefig.dpi"] = VOLLBILD_DPI
    matplotlib.use = lambda *_a, **_kw: None

    import matplotlib.backend_bases as _bb

    class _DummyWindow:
        def __getattr__(self, _name):
            return lambda *_a, **_kw: None

    if not hasattr(_bb.FigureManagerBase, "window"):
        _bb.FigureManagerBase.window = _DummyWindow()

    import matplotlib.pyplot as plt
    import matplotlib.animation as mpl_anim

    anim_callbacks = []
    OrigFuncAnim = mpl_anim.FuncAnimation

    class _HeadlessFuncAnim(OrigFuncAnim):
        def __init__(self, fig, func, *args, **kwargs):
            frames_arg = kwargs.get("frames", args[0] if args else None)
            fargs = kwargs.get("fargs", ())
            anim_callbacks.append((func, frames_arg, fargs))
            kwargs["blit"] = False
            try:
                super().__init__(fig, func, *args, **kwargs)
            except Exception:
                pass

    mpl_anim.FuncAnimation = _HeadlessFuncAnim

    def _speichere_mpl_vollbild(*_a, **_kw):
        for func, frames_arg, fargs in anim_callbacks:
            if frames_arg is None or isinstance(frames_arg, int):
                test_frames = list(range(1, 51))
            else:
                try:
                    it = iter(frames_arg)
                    test_frames = [next(it) for _ in range(50)]
                except Exception:
                    test_frames = list(range(1, 51))
            for fr in test_frames:
                try:
                    func(fr, *(fargs or ()))
                except Exception:
                    break

        if not plt.get_fignums():
            return
        fig = plt.gcf()
        for art in fig.findobj():
            if hasattr(art, "set_animated"):
                art.set_animated(False)

        fig.set_size_inches(VOLLBILD_ZOLL_B, VOLLBILD_ZOLL_H, forward=True)
        fig.set_dpi(VOLLBILD_DPI)
        fig.canvas.draw()
        os.makedirs(os.path.dirname(ziel_png) or ".", exist_ok=True)
        fig.savefig(
            ziel_png, dpi=VOLLBILD_DPI, facecolor=fig.get_facecolor()
        )
        gespeichert["ok"] = True
        plt.close("all")

    plt.show = _speichere_mpl_vollbild

    # 2. Tkinter- & PIL-Abfaenger (fuer Tkinter-Applets wie wellenwanne.py)
    tk_state = {"pil_img": None, "after_fn": None, "titel": "Tkinter-Applet"}
    try:
        import tkinter as tk
        from PIL import Image, ImageDraw, ImageTk

        OrigPhoto = ImageTk.PhotoImage

        class _CapturePhoto(OrigPhoto):
            def __init__(self, image=None, size=None, **kw):
                if image is not None and hasattr(image, "copy"):
                    tk_state["pil_img"] = image.copy()
                super().__init__(image=image, size=size, **kw)

        ImageTk.PhotoImage = _CapturePhoto
        OrigTk = tk.Tk

        class _HeadlessTk(OrigTk):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self.withdraw()

            def title(self, string=None):
                if string is not None:
                    tk_state["titel"] = str(string)
                return super().title(string)

            def after(self, ms, func=None, *args):
                if callable(func):
                    tk_state["after_fn"] = (func, args)
                return "after#headless"

            def mainloop(self, n=0):
                for _ in range(90):
                    cb = tk_state.get("after_fn")
                    if not cb:
                        break
                    try:
                        cb[0](*cb[1])
                    except Exception:
                        break

                regler_zeilen = []
                _lese_tk_regler_rekursiv(self, regler_zeilen)
                voll = Image.new("RGB", (1920, 1080), (20, 24, 30))
                if tk_state["pil_img"] is not None:
                    sim_bild = tk_state["pil_img"].convert("RGB").resize((960, 960))
                    voll.paste(sim_bild, (60, 60))

                draw = ImageDraw.Draw(voll)
                draw.rectangle([59, 59, 1021, 1021], outline=(90, 180, 200), width=2)
                draw.rectangle([1080, 60, 1860, 1020], fill=(34, 39, 46), outline=(90, 100, 115), width=2)
                draw.text((1115, 95), f"{tk_state['titel']} (1920x1080)", fill=(235, 245, 250))
                y = 155
                for zeile in regler_zeilen[:18]:
                    draw.text((1115, y), str(zeile), fill=(215, 230, 240))
                    y += 44

                os.makedirs(os.path.dirname(ziel_png) or ".", exist_ok=True)
                voll.save(ziel_png, "PNG")
                gespeichert["ok"] = True
                try:
                    self.destroy()
                except Exception:
                    pass
                raise SystemExit(0)

        tk.Tk = _HeadlessTk
    except Exception:
        pass

    sys.argv = [applet_pfad, "--autoshot"]
    try:
        runpy.run_path(applet_pfad, run_name="__main__")
    except SystemExit:
        pass
    finally:
        if not gespeichert["ok"] and not os.path.exists(ziel_png):
            if plt.get_fignums():
                _speichere_mpl_vollbild()


if len(sys.argv) >= 4 and sys.argv[1] == "--internal-headless-run":
    _headless_worker_lauf(sys.argv[2], sys.argv[3])
    sys.exit(0)


from CSV_Teil_B import DATENSTAEMME_DIR, hole_aktive_pfade

AKTUELLER_SCREENSHOT = os.path.join(
    PROJEKT_BASIS, DATENSTAEMME_DIR, "Screenshot1.png"
).replace("\\", "/")

STATUS_JSON = os.path.join(
    PROJEKT_BASIS, DATENSTAEMME_DIR, "screenshot_status.json"
).replace("\\", "/")


def _naechster_png_pfad(notiz_dir):
    abs_notiz = (
        notiz_dir
        if os.path.isabs(notiz_dir)
        else os.path.join(PROJEKT_BASIS, notiz_dir)
    )
    os.makedirs(abs_notiz, exist_ok=True)
    max_nr = 0
    for datei in os.listdir(abs_notiz):
        treffer = re.match(r"^png(\d+)\.png$", datei, re.IGNORECASE)
        if treffer:
            max_nr = max(max_nr, int(treffer.group(1)))
    nr = max_nr + 1
    rel_notiz = os.path.relpath(abs_notiz, PROJEKT_BASIS).replace("\\", "/")
    return f"{rel_notiz}/png{nr}.png", os.path.join(abs_notiz, f"png{nr}.png"), nr


def _archiviere_in_notizordner(quelle_art, detail_info):
    pfade = hole_aktive_pfade()
    rel_png, abs_png, png_nr = _naechster_png_pfad(pfade["notiz_dir"])
    shutil.copy2(AKTUELLER_SCREENSHOT, abs_png)
    kb = round(os.path.getsize(abs_png) / 1024.0, 1)

    status = {
        "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
        "quelle": quelle_art,
        "aktueller_puffer": AKTUELLER_SCREENSHOT,
        "notizordner_png": rel_png,
        "png_nummer": png_nr,
        "detail": detail_info,
        "groesse_kb": kb,
    }
    with open(STATUS_JSON, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)

    return True, rel_png, f"{detail_info}, {kb} KB"


def erfasse_applet_vollbild_unsichtbar(applet_pfad="Eintrag.py"):
    abs_daten = os.path.join(PROJEKT_BASIS, DATENSTAEMME_DIR)
    os.makedirs(abs_daten, exist_ok=True)
    abs_applet = (
        applet_pfad
        if os.path.isabs(applet_pfad)
        else os.path.join(PROJEKT_BASIS, applet_pfad)
    )
    if not os.path.exists(abs_applet) or os.path.getsize(abs_applet) == 0:
        return False, "", f"'{abs_applet}' ist leer oder fehlt."

    try:
        py_compile.compile(abs_applet, doraise=True)
    except Exception as e:
        return False, "", f"Syntaxfehler in {applet_pfad}: {e}"

    tmp_png = os.path.join(abs_daten, "_tmp_autoshot.png")
    if os.path.exists(tmp_png):
        os.remove(tmp_png)

    umgebung = os.environ.copy()
    umgebung["MPLBACKEND"] = "Agg"

    try:
        lauf = subprocess.run(
            [
                sys.executable,
                os.path.abspath(__file__),
                "--internal-headless-run",
                abs_applet,
                tmp_png,
            ],
            capture_output=True,
            text=True,
            cwd=PROJEKT_BASIS,
            env=umgebung,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return False, "", f"Timeout beim Hintergrund-Rendering von {applet_pfad}."

    if not os.path.exists(tmp_png) or os.path.getsize(tmp_png) == 0:
        err = (lauf.stderr or lauf.stdout or "").strip()[-350:]
        return False, "", f"Kein PNG aus {applet_pfad} erzeugt. Detail: {err}"

    os.replace(tmp_png, AKTUELLER_SCREENSHOT)
    return _archiviere_in_notizordner(
        quelle_art="headless_vollbild",
        detail_info="1920x1080 px (unsichtbares Vollbild)",
    )


def erfasse_win_shift_s_screenshot():
    os.makedirs(os.path.dirname(AKTUELLER_SCREENSHOT), exist_ok=True)
    ziel_sicher = AKTUELLER_SCREENSHOT.replace("/", "\\").replace("'", "''")
    ps_code = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$img = [System.Windows.Forms.Clipboard]::GetImage(); "
        "if ($img -ne $null) { "
        f"$img.Save('{ziel_sicher}', "
        "[System.Drawing.Imaging.ImageFormat]::Png); "
        "Write-Output ($img.Width.ToString() + 'x' + $img.Height.ToString()) "
        "}"
    )
    lauf = subprocess.run(
        ["powershell", "-NoProfile", "-STA", "-Command", ps_code],
        capture_output=True,
        text=True,
    )
    info = (lauf.stdout or "").strip()
    if info and os.path.exists(AKTUELLER_SCREENSHOT):
        return _archiviere_in_notizordner("win_shift_s", f"{info} px (Clipboard)")
    return False, "", "Kein Bild in der Zwischenablage gefunden."


def erfasse_screenshot_automatisch(erzwinge_clipboard=False):
    if not erzwinge_clipboard:
        pfade = hole_aktive_pfade()
        applet = pfade["ki_eintrag_py"]
        ok, pfad, info = erfasse_applet_vollbild_unsichtbar(applet)
        if ok:
            return ok, pfad, info
        print(f" [Auto-Vollbild Warnung]: {info}")
    return erfasse_win_shift_s_screenshot()


if __name__ == "__main__":
    nur_clip = "--clipboard" in sys.argv
    ok, archiv_pfad, meldung = erfasse_screenshot_automatisch(nur_clip)
    if ok:
        print(f"Vollbild-Screenshot erfolgreich erstellt ({meldung}):")
        print(f" -> Puffer : {AKTUELLER_SCREENSHOT}")
        print(f" -> Archiv : {archiv_pfad}")
    else:
        print(f"Fehler: {meldung}")