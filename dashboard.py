"""
Phase 4 - Dark-mode dyno dashboard.

Top panel:    horsepower and torque vs RPM (twin y-axes) with live markers.
Bottom panel: rolling coolant temp and oil pressure, read from CircularBuffers.
Banner:       live status driven by the EventQueue.

Run:
    python3 dashboard.py                    # live window (needs a desktop)
    python3 dashboard.py --save demo.gif    # render a GIF (works in Codespaces)
"""

import argparse

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.widgets import Button, Slider

from circular_buffer import CircularBuffer
from ecu_simulator import (COOLANT_CRITICAL, COOLANT_WARN, IDLE_RPM,
                           REDLINE_RPM, ECUSimulator, dyno_curve)
from event_queue import Priority

SIM_DT = 0.2      # simulated seconds per frame
FRAME_MS = 50     # 20 frames per second

HP_COLOR = "#ff6b35"
TORQUE_COLOR = "#4cc9f0"
COOLANT_COLOR = "#f72585"
OIL_COLOR = "#80ed99"
# (label, Tuning attribute, min, max, step, display factor, number format)
# The display factor converts the stored value to the slider's units
# (displacement is stored in m^3 but shown in litres).
SLIDERS = [
    ("Displacement (L)", "displacement_m3", 1.0, 6.0, 0.1, 1000, "%.1f"),
    ("Thermal efficiency", "thermal_efficiency", 0.20, 0.40, 0.01, 1, "%.2f"),
    ("Torque peak (RPM)", "ve_peak_rpm", 3000, 6500, 100, 1, "%d"),
    ("Radiator strength", "cooling", 0.01, 0.06, 0.005, 1, "%.3f"),
    ("Pull speed (RPM/s)", "sweep_rate", 200, 1500, 50, 1, "%d"),
]
BANNER_COLORS = {Priority.CRITICAL: "#d00000",
                 Priority.WARNING: "#c77d00",
                 Priority.INFO: "#2d6a4f"}


def build_dashboard(sim):
    plt.style.use("dark_background")
    fig, (ax_dyno, ax_temp) = plt.subplots(
        2, 1, figsize=(11, 9.5), gridspec_kw={"height_ratios": [3, 2]})
    fig.subplots_adjust(top=0.85, bottom=0.30, hspace=0.45)

    # ---- Top panel: dyno curves on twin y-axes
    rpms, hp, torque = dyno_curve(throttle=100)
    hp_line, = ax_dyno.plot(rpms, hp, color=HP_COLOR, lw=2.5, label="Horsepower")
    ax_dyno.set(xlim=(IDLE_RPM, REDLINE_RPM), ylim=(0, max(hp) * 1.15),
                xlabel="Engine speed (RPM)")
    ax_dyno.set_ylabel("Horsepower (hp)", color=HP_COLOR)
    ax_dyno.set_title("Dyno: full-throttle power and torque", loc="left")
    ax_dyno.grid(alpha=0.15)

    ax_torque = ax_dyno.twinx()
    torque_line, = ax_torque.plot(rpms, torque, color=TORQUE_COLOR, lw=2.5,
                                  label="Torque")
    ax_torque.set_ylim(0, max(torque) * 1.15)
    ax_torque.set_ylabel("Torque (lb-ft)", color=TORQUE_COLOR)
    ax_dyno.legend(handles=[hp_line, torque_line], loc="upper left")

    rpm_cursor = ax_dyno.axvline(IDLE_RPM, color="white", ls="--", alpha=0.4)
    hp_dot, = ax_dyno.plot([], [], "o", color=HP_COLOR, ms=10)
    torque_dot, = ax_torque.plot([], [], "o", color=TORQUE_COLOR, ms=10)
    log_box = ax_dyno.text(
        0.98, 0.04, "", transform=ax_dyno.transAxes, ha="right", va="bottom", multialignment="left",
        fontsize=8.5, family="monospace", color="#cccccc",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#1b1b1b", edgecolor="#444444"))

    # ---- Bottom panel: rolling sensor timeline from the CircularBuffers
    capacity = sim.history["time"].capacity
    window_s = capacity * SIM_DT
    coolant_line, = ax_temp.plot([], [], color=COOLANT_COLOR, lw=2, label="Coolant (°C)")
    ax_temp.axhline(COOLANT_WARN, color=BANNER_COLORS[Priority.WARNING], ls=":", lw=1)
    ax_temp.axhline(COOLANT_CRITICAL, color=BANNER_COLORS[Priority.CRITICAL], ls=":", lw=1)
    ax_temp.set(ylim=(60, 130), xlim=(0, window_s), xlabel="Time (s)")
    ax_temp.set_ylabel("Coolant (°C)", color=COOLANT_COLOR)
    ax_temp.set_title(f"Sensors: last {capacity} samples (CircularBuffer)", loc="left")
    ax_temp.grid(alpha=0.15)

    ax_oil = ax_temp.twinx()
    oil_line, = ax_oil.plot([], [], color=OIL_COLOR, lw=2, label="Oil pressure (psi)")
    ax_oil.set_ylim(0, 100)
    ax_oil.set_ylabel("Oil pressure (psi)", color=OIL_COLOR)
    ax_temp.legend(handles=[coolant_line, oil_line], loc="upper center", ncol=2)

    # ---- Status banner and live readout
    banner = fig.text(0.5, 0.95, "", ha="center", va="center", fontsize=14,
                      weight="bold", color="white",
                      bbox=dict(boxstyle="round,pad=0.6", edgecolor="none",
                                facecolor=BANNER_COLORS[Priority.INFO]))
    readout = fig.text(0.5, 0.89, "", ha="center", fontsize=10, family="monospace")
    event_log = CircularBuffer(4)   # keep only the 4 most recent events

    # ---- Sliders: edit sim.tune live; the simulator reads it every step
    def refresh_curves():
        new_rpms, new_hp, new_torque = dyno_curve(throttle=100, tune=sim.tune)
        hp_line.set_data(new_rpms, new_hp)
        torque_line.set_data(new_rpms, new_torque)
        ax_dyno.set_ylim(0, max(new_hp) * 1.15)
        ax_torque.set_ylim(0, max(new_torque) * 1.15)

    def make_handler(attribute, factor):
        def on_change(value):
            setattr(sim.tune, attribute, value / factor)
            refresh_curves()
        return on_change

    widgets = []
    for i, (label, attribute, lo, hi, step, factor, fmt) in enumerate(SLIDERS):
        slider_ax = fig.add_axes([0.22, 0.20 - i * 0.04, 0.55, 0.022], facecolor="#262626")
        slider = Slider(slider_ax, label, lo, hi, valinit=getattr(sim.tune, attribute) * factor,
                        valstep=step, valfmt=fmt, color=HP_COLOR)
        slider.on_changed(make_handler(attribute, factor))
        widgets.append(slider)

    reset_ax = fig.add_axes([0.84, 0.10, 0.12, 0.05])
    reset_button = Button(reset_ax, "Reset", color="#333333", hovercolor="#555555")
    reset_button.on_clicked(lambda _event: [w.reset() for w in widgets])
    widgets.append(reset_button)   # keep references so they aren't garbage collected
    fig.widgets = widgets

    def update(_frame):
        sim.step(SIM_DT)
        for event in sim.process_events():
            label = event.payload.get("code", event.event_type)
            event_log.append(f"t={event.timestamp:6.1f}s  {event.priority.name:<8} {label}")

        out = sim.latest
        rpm_cursor.set_xdata([sim.rpm, sim.rpm])
        hp_dot.set_data([sim.rpm], [out["hp"]])
        torque_dot.set_data([sim.rpm], [out["torque_lbft"]])

        times = sim.history["time"].to_list()
        coolant_line.set_data(times, sim.history["coolant"].to_list())
        oil_line.set_data(times, sim.history["oil"].to_list())
        ax_temp.set_xlim(max(0.0, times[-1] - window_s), max(window_s, times[-1]))

        level, message = sim.status()
        banner.set_text(message)
        banner.get_bbox_patch().set_facecolor(BANNER_COLORS[level])
        readout.set_text(
            f"RPM {sim.rpm:5.0f} | Throttle {sim.throttle:3.0f}% | "
            f"{out['hp']:5.1f} hp | {out['torque_lbft']:5.1f} lb-ft | "
            f"Fuel {out['fuel_g_s']:4.1f} g/s | VE {out['ve']:.2f}")
        log_box.set_text("Event log (priority queue)\n" + "\n".join(event_log.to_list()))
        return ()

    return fig, update


def main():
    parser = argparse.ArgumentParser(description="ECU dyno dashboard")
    parser.add_argument("--save", metavar="FILE.gif",
                        help="render to a GIF instead of opening a window")
    parser.add_argument("--frames", type=int, default=500,
                        help="number of frames to render with --save")
    parser.add_argument("--seed", type=int, default=7, help="sensor noise seed")
    args = parser.parse_args()

    sim = ECUSimulator(history_size=300, seed=args.seed)
    fig, update = build_dashboard(sim)

    if args.save:
        anim = FuncAnimation(fig, update, frames=args.frames, interval=FRAME_MS)
        anim.save(args.save, writer=PillowWriter(fps=1000 // FRAME_MS), dpi=72)
        print(f"Saved {args.frames} frames to {args.save}")
    else:
        anim = FuncAnimation(fig, update, interval=FRAME_MS, cache_frame_data=False)
        plt.show()
    return anim


if __name__ == "__main__":
    main()
