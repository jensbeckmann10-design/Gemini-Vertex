import sys
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider, RadioButtons

STAMMBAUM_KNOTEN_MERKER = "KNOTEN_0002"

KANTEN_UND_TEXTUREN = {
    "links_kennlinie": "Nichtlineare und lineare Seebeck-Kennlinien U_th(Delta_T)",
    "rechts_feld": "2D-Temperaturfeld T(x,y) im Thermoschenkel (Inferno-Textur)",
    "kanten_konturen": "Aequipotentiallinien phi(x) in Cyan gestrichelt",
    "arbeitspunkt": "Leuchtender Marker bei aktueller Differenz Delta_T",
}

REITER_WERTE_DATENSTAMM = {
    "material": "Typ K (NiCr-Ni)",
    "T_heiss_K": 480.0,
    "T_kalt_K": 300.0,
    "lastfaktor_RL_Ri": 1.0,
    "innenwiderstand_ohm": 2.5,
    "schenkel_laenge_mm": 40.0,
}

TOOLBAT_EMPFEHLUNG = "Empfehlung 1 & Empfehlung 2"

# Materialdaten: S0 [uV/K] bei 300 K und Temperaturkoeffizient alpha [uV/K^2]
MATERIAL_DATEN = {
    "Typ K (NiCr-Ni)": {"S0": 41.0, "alpha": 0.018, "farbe": "#d95f02"},
    "Typ J (Fe-CuNi)": {"S0": 51.7, "alpha": 0.022, "farbe": "#1b9e77"},
    "Typ T (Cu-CuNi)": {"S0": 42.8, "alpha": 0.045, "farbe": "#e6ab02"},
    "Bi2Te3 (Halbleiter)": {"S0": 210.0, "alpha": -0.12, "farbe": "#7570b3"},
}


def berechne_leerlauf_mv(t_kalt, t_heiss, s0_uv, alpha_uv, t_ref=300.0):
    # Integriert S(T) = S0 + alpha * (T - T_ref) von T_kalt bis T_heiss [in mV]
    dt = t_heiss - t_kalt
    nichtlinear = 0.5 * alpha_uv * ((t_heiss - t_ref) ** 2 - (t_kalt - t_ref) ** 2)
    return (s0_uv * dt + nichtlinear) * 1e-3


def berechne_klemmenspannung_und_leistung(u_leer_mv, rl_zu_ri, r_innen_ohm):
    # Spannungsteiler am Lastwiderstand R_L = rl_zu_ri * R_i
    faktor = rl_zu_ri / (1.0 + rl_zu_ri)
    u_last_mv = u_leer_mv * faktor
    r_last = max(1e-6, rl_zu_ri * r_innen_ohm)
    p_uw = ((u_last_mv * 1e-3) ** 2 / r_last) * 1e6
    return u_last_mv, p_uw


def main():
    p = REITER_WERTE_DATENSTAMM

    if "--selftest" in sys.argv:
        m0 = MATERIAL_DATEN[p["material"]]
        u_test = berechne_leerlauf_mv(
            p["T_kalt_K"], p["T_heiss_K"], m0["S0"], m0["alpha"]
        )
        u_kl, p_el = berechne_klemmenspannung_und_leistung(
            u_test, p["lastfaktor_RL_Ri"], p["innenwiderstand_ohm"]
        )
        ausgabe = dict(p)
        ausgabe["U_leerlauf_mV"] = round(float(u_test), 4)
        ausgabe["U_klemme_mV"] = round(float(u_kl), 4)
        ausgabe["P_elektrisch_uW"] = round(float(p_el), 4)
        print(ausgabe)
        sys.exit(0)

    fig, (ax_kurve, ax_stab) = plt.subplots(1, 2, figsize=(13.5, 7.5))
    fig.patch.set_facecolor("#f4f6f9")
    try:
        fig.canvas.manager.set_window_title(
            "Seebeck-Effekt: Thermospannung & Temperaturfeld"
        )
    except Exception:
        pass

    plt.subplots_adjust(left=0.07, right=0.96, top=0.90, bottom=0.30, wspace=0.24)

    # Ortsgitter fuer den 2D-Thermoschenkel (Rechte Seite)
    nx, ny = 120, 48
    x_mm = np.linspace(0.0, p["schenkel_laenge_mm"], nx)
    y_mm = np.linspace(0.0, 12.0, ny)
    xx, yy = np.meshgrid(x_mm, y_mm)

    zustand = {"material": p["material"]}

    # GUI-Achsen (unten: Materialwahl links, 3 Regler rechts)
    ax_radio = plt.axes([0.07, 0.05, 0.22, 0.17], facecolor="#e9edf2")
    ax_th = plt.axes([0.40, 0.17, 0.52, 0.032])
    ax_tk = plt.axes([0.40, 0.11, 0.52, 0.032])
    ax_rl = plt.axes([0.40, 0.05, 0.52, 0.032])

    mat_namen = list(MATERIAL_DATEN.keys())
    radio_mat = RadioButtons(ax_radio, mat_namen, active=0)
    ax_radio.set_title("Thermopaar / Material", fontsize=9.5, fontweight="bold")

    s_th = Slider(ax_th, "T_heiss [K]", 250.0, 900.0, valinit=p["T_heiss_K"])
    s_tk = Slider(ax_tk, "T_kalt [K]", 200.0, 500.0, valinit=p["T_kalt_K"])
    s_rl = Slider(ax_rl, "Lastfaktor R_L/R_i", 0.1, 10.0, valinit=p["lastfaktor_RL_Ri"])

    # Fester Farbbalken fuer das Temperaturfeld (200 K bis 900 K)
    dummy_im = ax_stab.imshow(
        np.linspace(200.0, 900.0, nx * ny).reshape(ny, nx),
         extent=[0.0, p["schenkel_laenge_mm"], 0.0, 12.0],
        cmap="inferno",
        vmin=200.0,
        vmax=900.0,
        origin="lower",
        aspect="auto",
    )
    cbar = fig.colorbar(dummy_im, ax=ax_stab, pad=0.02)
    cbar.set_label("Lokale Temperatur T(x) [K]")

    def zeichne_ansicht():
        t_h = float(s_th.val)
        t_k = float(s_tk.val)
        rl_fak = float(s_rl.val)
        akt_name = zustand["material"]
        akt_mat = MATERIAL_DATEN[akt_name]

        dt_spanne = np.linspace(-200.0, 650.0, 300)
        t_ende_arr = t_k + dt_spanne

        # 1. Linkes Feld: Kennlinien aller Materialien + Arbeitspunkt
        ax_kurve.clear()
        for m_name, m_info in MATERIAL_DATEN.items():
            u_arr = berechne_leerlauf_mv(
                t_k, t_ende_arr, m_info["S0"], m_info["alpha"]
            )
            ist_aktiv = m_name == akt_name
            ax_kurve.plot(
                dt_spanne,
                u_arr,
                color=m_info["farbe"],
                lw=2.8 if ist_aktiv else 1.3,
                alpha=1.0 if ist_aktiv else 0.45,
                label=f"{m_name} (S0={m_info['S0']} uV/K)",
            )

        # Lineare Tangenten-Naeherung U = S0 * Delta_T zum Vergleich
        u_lin = akt_mat["S0"] * dt_spanne * 1e-3
        ax_kurve.plot(
            dt_spanne,
            u_lin,
            "--",
            color="#333333",
            lw=1.2,
            alpha=0.7,
            label="Lineare Naeherung S0 * dT",
        )

        dt_akt = t_h - t_k
        u_leer = berechne_leerlauf_mv(t_k, t_h, akt_mat["S0"], akt_mat["alpha"])
        u_klemme, p_el = berechne_klemmenspannung_und_leistung(
            u_leer, rl_fak, p["innenwiderstand_ohm"]
        )
        s_eff = (u_leer * 1e3 / dt_akt) if abs(dt_akt) > 1e-4 else akt_mat["S0"]

        ax_kurve.plot(
            dt_akt,
            u_leer,
            "o",
            color=akt_mat["farbe"],
            markersize=10,
            markeredgecolor="black",
            zorder=5,
        )
        ax_kurve.plot(
            dt_akt,
            u_klemme,
            "s",
            color="#0077b6",
            markersize=8,
            markeredgecolor="black",
            zorder=5,
            label=f"Klemmenspannung U_L = {u_klemme:.2f} mV",
        )

        info_text = (
            f"Material   : {akt_name}\n"
            f"Delta T    : {dt_akt:.1f} K ({t_h:.0f} K -> {t_k:.0f} K)\n"
            f"S_eff      : {s_eff:.1f} uV/K\n"
            f"U_Leerlauf : {u_leer:.2f} mV\n"
            f"U_Klemme   : {u_klemme:.2f} mV  |  P_el : {p_el:.1f} uW"
        )
        ax_kurve.text(
            0.03,
            0.96,
            info_text,
            transform=ax_kurve.transAxes,
            va="top",
            ha="left",
            fontsize=8.8,
            family="monospace",
            bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "alpha": 0.9},
        )
        ax_kurve.axhline(0.0, color="gray", lw=0.8)
        ax_kurve.axvline(0.0, color="gray", lw=0.8)
        ax_kurve.set_title("Seebeck-Kennlinie U_th(Delta T)", fontweight="bold")
        ax_kurve.set_xlabel("Temperaturdifferenz Delta T = T_heiss - T_kalt [K]")
        ax_kurve.set_ylabel("Thermospannung U [mV]")
        ax_kurve.grid(True, linestyle=":", alpha=0.6)
        ax_kurve.legend(loc="lower right", fontsize=8)

        # 2. Rechtes Feld: 2D-Temperaturprofil & Aequipotentiallinien phi(x)
        ax_stab.clear()
        norm_x = xx / p["schenkel_laenge_mm"]
        # Leicht gekruemmtes Waermeleitprofil inklusive transversaler Randkuehlung
        quer_profil = 1.0 - 0.03 * ((yy - 6.0) / 6.0) ** 2
        t_feld = (t_h + (t_k - t_h) * norm_x) * quer_profil
        phi_feld = berechne_leerlauf_mv(t_h, t_feld, akt_mat["S0"], akt_mat["alpha"])

        ax_stab.imshow(
            t_feld,
            extent=[0.0, p["schenkel_laenge_mm"], 0.0, 12.0],
            cmap="inferno",
            vmin=200.0,
            vmax=900.0,
            origin="lower",
            aspect="auto",
        )

        spanne_phi = float(np.max(phi_feld) - np.min(phi_feld))
        if spanne_phi > 0.05:
            stufen = np.linspace(
                float(np.min(phi_feld)) + 0.12 * spanne_phi,
                float(np.max(phi_feld)) - 0.12 * spanne_phi,
                6,
            )
            konturen = ax_stab.contour(
                xx, yy, phi_feld, levels=stufen, colors="cyan", linestyles="--", linewidths=1.4
            )
            ax_stab.clabel(konturen, fmt="%.1f mV", fontsize=8, colors="cyan")

        # Diffusionsrichtung der Ladungstraeger einzeichnen
        if abs(dt_akt) > 5.0:
            x_start = 7.0 if dt_akt > 0 else 33.0
            dx_pfeil = 26.0 if dt_akt > 0 else -26.0
            ax_stab.annotate(
                "",
                xy=(x_start + dx_pfeil, 6.0),
                xytext=(x_start, 6.0),
                arrowprops={"arrowstyle": "->", "color": "white", "lw": 2.2},
            )
            ax_stab.text(
                20.0,
                6.8,
                "Thermodiffusion (Wissens-/Ladungsstrom)",
                color="white",
                ha="center",
                fontsize=8.5,
                fontweight="bold",
            )

        ax_stab.set_title(
            "Thermoschenkel: Temperaturtextur & Potentialkanten", fontweight="bold"
        )
        ax_stab.set_xlabel("Position entlang des Schenkels x [mm]")
        ax_stab.set_ylabel("Schenkelbreite y [mm]")
        fig.canvas.draw_idle()

    def _bei_regler(_val):
        zeichne_ansicht()

    def _bei_material(label):
        zustand["material"] = str(label)
        zeichne_ansicht()

    s_th.on_changed(_bei_regler)
    s_tk.on_changed(_bei_regler)
    s_rl.on_changed(_bei_regler)
    radio_mat.on_clicked(_bei_material)

    fig.suptitle(
        "Seebeck-Effekt Applet (Thermospannung, Kennlinien & 2D-Potentialfeld)",
        fontsize=13,
        fontweight="bold",
    )
    zeichne_ansicht()
    plt.show()


if __name__ == "__main__":
    main()