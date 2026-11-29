# Die Erkenntnis liegt da, wo du keine Vorlieben mehr hast, wo du keinen mehr brauchst.
import sys
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.widgets import Slider

STAMMBAUM_KNOTEN_MERKER = "KNOTEN_0002"

KANTEN_UND_TEXTUREN = {
    "hintergrund": "black",
    "pendel_farbe_1": "cyan",
    "pendel_farbe_2": "magenta",
    "feder_farbe": "yellow",
    "linien_dicke": 2,
    "knoten_radius": 8
}

REITER_WERTE_DATENSTAMM = {
    "g": 9.81,
    "L": 1.0,
    "m": 1.0,
    "k_kopplung": 5.0,
    "daempfung": 0.1,
    "theta1_start": 0.5,
    "theta2_start": -0.5,
    "dt": 0.02
}

TOOLBAT_EMPFEHLUNG = "Empfehlung 2"

# Differentialgleichungssystem fuer gekoppelte Pendel mit Daempfung
def deriv(state, g, L, m, k, gamma):
    th1, w1, th2, w2 = state
    dth1 = w1
    dw1 = -(g/L)*np.sin(th1) - (k/m)*(th1 - th2) - gamma*w1
    dth2 = w2
    dw2 = -(g/L)*np.sin(th2) - (k/m)*(th2 - th1) - gamma*w2
    return np.array([dth1, dw1, dth2, dw2])

def main():
    state = np.array([
        REITER_WERTE_DATENSTAMM["theta1_start"], 0.0,
        REITER_WERTE_DATENSTAMM["theta2_start"], 0.0
    ])
    
    g = REITER_WERTE_DATENSTAMM["g"]
    L = REITER_WERTE_DATENSTAMM["L"]
    m = REITER_WERTE_DATENSTAMM["m"]
    dt = REITER_WERTE_DATENSTAMM["dt"]
    
    if "--selftest" in sys.argv:
        k_val = REITER_WERTE_DATENSTAMM["k_kopplung"]
        gamma_val = REITER_WERTE_DATENSTAMM["daempfung"]
        k1 = deriv(state, g, L, m, k_val, gamma_val)
        state = state + dt * k1
        print(REITER_WERTE_DATENSTAMM)
        sys.exit(0)
        
    fig, ax = plt.subplots(figsize=(8, 6))
    fig.canvas.manager.set_window_title("Falstad-Klon: Gekoppelte Pendel")
    plt.subplots_adjust(bottom=0.35)
    ax.set_aspect("equal")
    ax.set_xlim(-2.0, 2.0)
    ax.set_ylim(-1.5, 0.5)
    ax.set_facecolor(KANTEN_UND_TEXTUREN["hintergrund"])
    ax.grid(True, color="gray", linestyle="--", alpha=0.5)
    
    # Aufhaengepunkte
    x_aufhaengung_1 = -0.5
    x_aufhaengung_2 = 0.5
    
    line1, = ax.plot([], [], "o-", color=KANTEN_UND_TEXTUREN["pendel_farbe_1"], lw=KANTEN_UND_TEXTUREN["linien_dicke"], markersize=KANTEN_UND_TEXTUREN["knoten_radius"])
    line2, = ax.plot([], [], "o-", color=KANTEN_UND_TEXTUREN["pendel_farbe_2"], lw=KANTEN_UND_TEXTUREN["linien_dicke"], markersize=KANTEN_UND_TEXTUREN["knoten_radius"])
    spring, = ax.plot([], [], "--", color=KANTEN_UND_TEXTUREN["feder_farbe"], lw=1)
    
    ax_k = plt.axes([0.2, 0.2, 0.6, 0.03])
    ax_gamma = plt.axes([0.2, 0.1, 0.6, 0.03])
    
    slider_k = Slider(ax_k, "Kopplung k", 0.0, 20.0, valinit=REITER_WERTE_DATENSTAMM["k_kopplung"])
    slider_gamma = Slider(ax_gamma, "Daempfung", 0.0, 1.0, valinit=REITER_WERTE_DATENSTAMM["daempfung"])
    
    def update(frame):
        nonlocal state
        k_val = slider_k.val
        gamma_val = slider_gamma.val
        
        # RK4 Integration
        k1 = deriv(state, g, L, m, k_val, gamma_val)
        k2 = deriv(state + 0.5*dt*k1, g, L, m, k_val, gamma_val)
        k3 = deriv(state + 0.5*dt*k2, g, L, m, k_val, gamma_val)
        k4 = deriv(state + dt*k3, g, L, m, k_val, gamma_val)
        state = state + (dt/6.0)*(k1 + 2*k2 + 2*k3 + k4)
        
        x1 = x_aufhaengung_1 + L * np.sin(state[0])
        y1 = -L * np.cos(state[0])
        x2 = x_aufhaengung_2 + L * np.sin(state[2])
        y2 = -L * np.cos(state[2])
        
        line1.set_data([x_aufhaengung_1, x1], [0, y1])
        line2.set_data([x_aufhaengung_2, x2], [0, y2])
        spring.set_data([x1, x2], [y1, y2])
        
        return line1, line2, spring
        
    ani = animation.FuncAnimation(fig, update, interval=20, blit=False, cache_frame_data=False)
    plt.show()

if __name__ == "__main__":
    main()
