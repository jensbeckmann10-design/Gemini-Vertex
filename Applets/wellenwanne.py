# Die Erkenntnis liegt da, wo du keine Vorlieben mehr hast, wo du keinen mehr brauchst.
import os
import sys
import numpy as np
from PIL import Image, ImageDraw

STAMMBAUM_KNOTEN_MERKER = "KNOTEN_0001"

KANTEN_UND_TEXTUREN = {
    "darstellung": "2D-Wellenwanne (Cyan-Intensitaet auf Schwarz)",
    "rand_absorption": "Schwamm-Daempfungszone (15 Gitterpunkte)",
    "hindernisse": "Zeichenbare graue Reflexionswaende",
    "gitter_aufloesung": "180x180 skaliert auf 540x540 Pixel",
}

REITER_WERTE_DATENSTAMM = {
    "wellenquelle": "single",
    "frequenz": 4,
    "daempfung": 1,
    "maus_modus": "wave",
    "tempo": 2,
    "helligkeit": 5,
    "gitter_n": 180,
    "skalierung": 3,
}

TOOLBAT_EMPFEHLUNG = "Empfehlung 1 & Empfehlung 2"

# Gittergroesse (Physik) und Skalierung (Fenstergroesse: 540x540 Pixel)
N = 180
SCALE = 3
SIZE = N * SCALE


def erzeuge_absorptions_maske(n_gitter):
    dist = np.minimum(np.arange(n_gitter), np.arange(n_gitter)[::-1])
    sponge = 0.82 + 0.18 * np.clip(dist / 15.0, 0.0, 1.0)
    return np.minimum(sponge[:, None], sponge[None, :]).astype(np.float32)


def simuliere_schritte(u, u_prev, walls, absorb, phase, steps, freq_val, damp_val, mode):
    damp = 1.0 - damp_val * 0.004
    omega = freq_val * 0.045

    for _ in range(steps):
        phase += omega
        val = float(np.sin(phase) * 2.0)

        if mode == "single":
            u[24:26, N // 2 - 1 : N // 2 + 1] = val
        elif mode == "double":
            u[24:26, N // 2 - 22 : N // 2 - 20] = val
            u[24:26, N // 2 + 20 : N // 2 + 22] = val

        u_next = np.zeros_like(u)
        laplacian = (
            u[:-2, 1:-1]
            + u[2:, 1:-1]
            + u[1:-1, :-2]
            + u[1:-1, 2:]
            - 4.0 * u[1:-1, 1:-1]
        )
        vel = (u[1:-1, 1:-1] - u_prev[1:-1, 1:-1]) * damp * absorb[1:-1, 1:-1]
        u_next[1:-1, 1:-1] = u[1:-1, 1:-1] + vel + 0.25 * laplacian
        u_next[walls] = 0.0
        u_prev, u = u, u_next

    return u, u_prev, phase


def berechne_rgb_bild(u, walls, bright_val, ziel_groesse):
    contrast = bright_val * 0.5
    intensity = np.clip((0.5 + u * contrast) * 255.0, 0, 255).astype(np.uint8)
    rgb = np.zeros((N, N, 3), dtype=np.uint8)
    rgb[..., 1] = intensity
    rgb[..., 2] = intensity
    rgb[walls] = [210, 210, 210]
    return Image.fromarray(rgb).resize((ziel_groesse, ziel_groesse), Image.BILINEAR)


def speichere_unsichtbares_vollbild(ziel_pfad):
    # Rechnet die Wellenausbreitung lautlos im RAM vor und speichert 1920x1080 Full-HD
    u = np.zeros((N, N), dtype=np.float32)
    u_prev = np.zeros((N, N), dtype=np.float32)
    walls = np.zeros((N, N), dtype=bool)
    absorb = erzeuge_absorptions_maske(N)
    phase = 0.0

    p = REITER_WERTE_DATENSTAMM
    u, u_prev, phase = simuliere_schritte(
        u, u_prev, walls, absorb, phase,
        steps=140,
        freq_val=p["frequenz"],
        damp_val=p["daempfung"],
        mode=p["wellenquelle"],
    )

    vollbild = Image.new("RGB", (1920, 1080), (20, 24, 30))
    wellen_img = berechne_rgb_bild(u, walls, p["helligkeit"], 960)
    vollbild.paste(wellen_img, (60, 60))

    draw = ImageDraw.Draw(vollbild)
    draw.rectangle([59, 59, 1021, 1021], outline=(100, 180, 200), width=2)
    draw.rectangle([1080, 60, 1860, 1020], fill=(34, 39, 46), outline=(90, 100, 115), width=2)

    zeilen = [
        "MINI-WELLENWANNE (1920x1080 VOLLBILD-SNAPSHOT)",
        "--------------------------------------------------",
        "[Reiter 1: Physik & Quelle]",
        f"  Wellenquelle : {p['wellenquelle']} (Einzel/Doppel/Aus)",
        f"  Frequenz     : {p['frequenz']} (Skala 1 bis 10)",
        f"  Daempfung    : {p['daempfung']} (Skala 0 bis 10)",
        "",
        "[Reiter 2: Ansicht & Maus]",
        f"  Maustaste    : {p['maus_modus']} (Welle / Wand)",
        f"  Tempo        : {p['tempo']} Schritte/Frame (0 bis 6)",
        f"  Helligkeit   : {p['helligkeit']} (Skala 1 bis 10)",
        "",
        "[Numerik & Randbedingung]",
        f"  Gitter       : {N}x{N} Finite Differenzen (2D-Wellengl.)",
        "  Rand         : Absorbierender Schwamm-Rand aktiv",
    ]
    y_pos = 100
    for z in zeilen:
        draw.text((1120, y_pos), z, fill=(230, 240, 245))
        y_pos += 48

    os.makedirs(os.path.dirname(ziel_pfad) or ".", exist_ok=True)
    vollbild.save(ziel_pfad, "PNG")


def starte_interaktive_gui():
    import tkinter as tk
    from tkinter import ttk
    from PIL import ImageTk

    u = np.zeros((N, N), dtype=np.float32)
    u_prev = np.zeros((N, N), dtype=np.float32)
    walls = np.zeros((N, N), dtype=bool)
    absorb = erzeuge_absorptions_maske(N)
    zustand = {"u": u, "u_prev": u_prev, "phase": 0.0}

    root = tk.Tk()
    root.title("Mini-Wellenwanne")
    root.resizable(False, False)

    canvas = tk.Canvas(root, width=SIZE, height=SIZE, highlightthickness=0, bg="black")
    canvas.pack(side="left")
    img_id = canvas.create_image(0, 0, anchor="nw")

    notebook = ttk.Notebook(root, width=230)
    notebook.pack(side="right", fill="y", padx=8, pady=8)

    tab_physik = ttk.Frame(notebook, padding=10)
    tab_ansicht = ttk.Frame(notebook, padding=10)
    notebook.add(tab_physik, text="Physik & Quelle")
    notebook.add(tab_ansicht, text="Ansicht & Maus")

    source_mode = tk.StringVar(value=REITER_WERTE_DATENSTAMM["wellenquelle"])
    ttk.Label(tab_physik, text="Wellenquelle:").pack(anchor="w")
    quellen_optionen = [
        ("Einzelquelle", "single"),
        ("Doppelquelle (Interferenz)", "double"),
        ("Aus (nur Maus)", "off"),
    ]
    for label, val in quellen_optionen:
        ttk.Radiobutton(tab_physik, text=label, variable=source_mode, value=val).pack(anchor="w")

    freq_slider = tk.Scale(tab_physik, from_=1, to=10, orient="horizontal", label="Frequenz")
    freq_slider.set(REITER_WERTE_DATENSTAMM["frequenz"])
    freq_slider.pack(fill="x", pady=(12, 4))

    damp_slider = tk.Scale(tab_physik, from_=0, to=10, orient="horizontal", label="Daempfung")
    damp_slider.set(REITER_WERTE_DATENSTAMM["daempfung"])
    damp_slider.pack(fill="x", pady=4)

    def clear_waves():
        zustand["u"].fill(0.0)
        zustand["u_prev"].fill(0.0)

    ttk.Button(tab_physik, text="Wellen loeschen", command=clear_waves).pack(fill="x", pady=(16, 0))

    mouse_mode = tk.StringVar(value=REITER_WERTE_DATENSTAMM["maus_modus"])
    ttk.Label(tab_ansicht, text="Linke Maustaste:").pack(anchor="w")
    for label, val in [("Welle antippen", "wave"), ("Wand zeichnen", "wall")]:
        ttk.Radiobutton(tab_ansicht, text=label, variable=mouse_mode, value=val).pack(anchor="w")

    speed_slider = tk.Scale(tab_ansicht, from_=0, to=6, orient="horizontal", label="Tempo (0 = Pause)")
    speed_slider.set(REITER_WERTE_DATENSTAMM["tempo"])
    speed_slider.pack(fill="x", pady=(12, 4))

    bright_slider = tk.Scale(tab_ansicht, from_=1, to=10, orient="horizontal", label="Helligkeit")
    bright_slider.set(REITER_WERTE_DATENSTAMM["helligkeit"])
    bright_slider.pack(fill="x", pady=4)

    def clear_walls():
        walls.fill(False)

    ttk.Button(tab_ansicht, text="Waende loeschen", command=clear_walls).pack(fill="x", pady=(16, 0))

    def on_mouse(event):
        gx, gy = event.x // SCALE, event.y // SCALE
        if 3 <= gx < N - 3 and 3 <= gy < N - 3:
            if mouse_mode.get() == "wave":
                zustand["u"][gy - 1 : gy + 2, gx - 1 : gx + 2] = 2.0
            else:
                walls[gy - 2 : gy + 3, gx - 2 : gx + 3] = True

    canvas.bind("<Button-1>", on_mouse)
    canvas.bind("<B1-Motion>", on_mouse)

    def update():
        zustand["u"], zustand["u_prev"], zustand["phase"] = simuliere_schritte(
            zustand["u"],
            zustand["u_prev"],
            walls,
            absorb,
            zustand["phase"],
            steps=speed_slider.get(),
            freq_val=freq_slider.get(),
            damp_val=damp_slider.get(),
            mode=source_mode.get(),
        )
        img = berechne_rgb_bild(zustand["u"], walls, bright_slider.get(), SIZE)
        photo = ImageTk.PhotoImage(img)
        canvas.photo = photo
        canvas.itemconfig(img_id, image=photo)
        root.after(16, update)

    update()
    root.mainloop()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _u = np.zeros((N, N), dtype=np.float32)
        _up = np.zeros((N, N), dtype=np.float32)
        _w = np.zeros((N, N), dtype=bool)
        _ab = erzeuge_absorptions_maske(N)
        simuliere_schritte(_u, _up, _w, _ab, 0.0, 5, 4, 1, "single")
        print(REITER_WERTE_DATENSTAMM)
        sys.exit(0)
    elif "--autoshot" in sys.argv or os.environ.get("ARGON_AUTOSHOT_PFAD"):
        ziel = os.environ.get("ARGON_AUTOSHOT_PFAD", "Datenstaemme/Screenshot1.png")
        speichere_unsichtbares_vollbild(ziel)
        sys.exit(0)
    else:
        starte_interaktive_gui()