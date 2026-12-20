"""Dibujo de media pista FIBA en el sistema de coordenadas de la API (cm, aro en el origen)."""
from matplotlib.patches import Arc, Circle, Rectangle

BASELINE_Y = -157.5   # el aro está a 1,575 m de la línea de fondo
HALF_COURT_Y = 1242.5
SIDELINE_X = 750
THREE_R = 675
CORNER_X = 660
CORNER_Y = (THREE_R**2 - CORNER_X**2) ** 0.5  # ~141,7 cm


def draw_court(ax, color="#8a8a8a", lw=1.2):
    kw = dict(fill=False, color=color, lw=lw)
    ax.add_patch(Circle((0, 0), 22.5, **kw))                                    # aro
    ax.plot([-90, 90], [-37.5, -37.5], color=color, lw=lw)                       # tablero
    ax.add_patch(Rectangle((-245, BASELINE_Y), 490, 580, **kw))                  # zona
    ax.add_patch(Circle((0, BASELINE_Y + 580), 180, **kw))                       # círculo TL
    ax.add_patch(Arc((0, 0), 250, 250, theta1=0, theta2=180, **kw))              # semicírculo
    ax.plot([-CORNER_X, -CORNER_X], [BASELINE_Y, CORNER_Y], color=color, lw=lw)  # triple esquina
    ax.plot([CORNER_X, CORNER_X], [BASELINE_Y, CORNER_Y], color=color, lw=lw)
    import math
    t = math.degrees(math.asin(CORNER_Y / THREE_R))
    ax.add_patch(Arc((0, 0), 2 * THREE_R, 2 * THREE_R, theta1=t, theta2=180 - t, **kw))
    ax.add_patch(Rectangle((-SIDELINE_X, BASELINE_Y), 2 * SIDELINE_X,
                           HALF_COURT_Y - BASELINE_Y, **kw))
    ax.set_xlim(-SIDELINE_X - 10, SIDELINE_X + 10)
    ax.set_ylim(BASELINE_Y - 10, 900)
    ax.set_aspect("equal")
    ax.axis("off")
    return ax
