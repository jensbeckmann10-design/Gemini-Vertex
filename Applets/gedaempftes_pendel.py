# Die Erkenntnis liegt da, wo du keine Vorlieben mehr hast, wo du keinen mehr brauchst.
import sys
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider

STAMMBAUM_KNOTEN_MERKER = "KNOTEN_0001"

KANTEN_UND_TEXTUREN = {
    "kurve": "gedaempfte_schwingung",
    "hintergrund": "white",
    "linien_farbe": "royalblue",
    "gitter": True,
}

REITER_WERTE_DATENSTAMM = {
    "laenge_m": 1.0,
    "daempfung": 0.15,
    "start_winkel_rad": 0.8,
}

TOOLBAT_EMPFEHLUNG = "Empfehlung 1 & Empfehlung 2"


def main():
    if "--selftest" in sys.argv:
        omega_test = np.sqrt(9.81 / REITER_WERTE_DATENSTAMM["laenge_m"])
        _ = REITER_WERTE_DATENSTAMM["start_winkel_rad"] * np.cos(omega_test * 0.1)
        print(REITER_WERTE_DATENSTAMM)
        sys.exit(0)

    t = np.linspace(0.0, 12.0, 600)
    omega0 = np.sqrt(9.81 / REITER_WERTE_DATENSTAMM["laenge_m"])
    phi = (
        REITER_WERTE_DATENSTAMM["start_winkel_rad"]
        * np.exp(-REITER_WERTE_DATENSTAMM["daempfung"] * t)
        * np.cos(omega0 * t)
    )

    fig, ax = plt.subplots(figsize=(12, 7))
    fig.canvas.manager.set_window_title("Gedaempftes Einzelpendel")
    plt.subplots_adjust(bottom=0.25)
    (linie,) = ax.plot(
        t,
        phi,
        lw=2.0,
        color=KANTEN_UND_TEXTUREN["linien_farbe"],
        label="Auslenkung phi(t)",
    )
    ax.set_title("Gedaempftes Pendel (Eintrag.py)")
    ax.set_xlabel("Zeit t [s]")
    ax.set_ylabel("Winkel [rad]")
    ax.grid(True, alpha=0.4)
    ax.legend()

    ax_l = plt.axes([0.2, 0.12, 0.65, 0.03])
    ax_d = plt.axes([0.2, 0.06, 0.65, 0.03])
    s_l = Slider(
        ax_l, "Laenge [m]", 0.2, 3.0, valinit=REITER_WERTE_DATENSTAMM["laenge_m"]
    )
    s_d = Slider(
        ax_d, "Daempfung", 0.0, 0.8, valinit=REITER_WERTE_DATENSTAMM["daempfung"]
    )

    def _upd(_val):
        w = np.sqrt(9.81 / s_l.val)
        neu = (
            REITER_WERTE_DATENSTAMM["start_winkel_rad"]
            * np.exp(-s_d.val * t)
            * np.cos(w * t)
        )
        linie.set_ydata(neu)
        fig.canvas.draw_idle()

    s_l.on_changed(_upd)
    s_d.on_changed(_upd)
    plt.show()


if __name__ == "__main__":
    main()