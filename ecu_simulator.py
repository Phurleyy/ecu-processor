cu simulator
 · PY
"""
Phase 2 - ECU physics engine and calibration hash tables.
 
Models a 2.0 L naturally aspirated four-cylinder running repeated
full-throttle pulls on a dyno. Calibration data lives in Python dicts:
 
* VE_TABLE  - (rpm, throttle %) tuple keys -> volumetric efficiency
* AFR_TABLE - throttle % -> target air-fuel ratio
* DTC_CODES - diagnostic trouble code -> (description, priority)
 
Every lookup is an O(1) average-case hash. Rolling sensor history is stored in
the Phase 1 CircularBuffer, and faults go through the Phase 3 EventQueue.
"""
 
import math
import random
from dataclasses import dataclass, field
 
from circular_buffer import CircularBuffer
from event_queue import EventQueue, Priority
 
# ------------------------------------------------------------------ constants
DISPLACEMENT_M3 = 0.002       # 2.0 litres
AIR_DENSITY = 1.2             # kg/m^3 at sea level, ~20 C
STOICH_AFR = 14.7             # chemically ideal air-fuel ratio for gasoline
FUEL_LHV = 44e6               # J/kg released by burning gasoline
THERMAL_EFFICIENCY = 0.33     # share of fuel energy that becomes crank work
WATTS_PER_HP = 745.7
 
IDLE_RPM = 1000
REDLINE_RPM = 7000
OVERSPEED_RPM = 7200
SWEEP_RATE = 600              # rpm gained per simulated second during a pull
 
COOLANT_WARN = 105.0          # C  -> WARNING event
COOLANT_CRITICAL = 110.0      # C  -> P0217, emergency stop
COOLANT_RESUME = 95.0         # C  -> safe to restart after a stop
OIL_MIN_PSI = 10.0            # below this above 2000 rpm -> P0524
 
RPM_BREAKPOINTS = tuple(range(IDLE_RPM, REDLINE_RPM + 1, 500))  # 13 columns
THROTTLE_BREAKPOINTS = (0, 25, 50, 75, 100)                      # 5 rows
 
 
# ------------------------------------------------------- calibration tables
def build_ve_table(peak_rpm=4500):
    """Build the VE grid as a dict: {(rpm, throttle): ve}.
 
    VE peaks near peak_rpm, where the intake is tuned, and scales with
    throttle opening. A production ECU would load these values from a
    calibration file instead of a formula.
    """
    table = {}
    for rpm in RPM_BREAKPOINTS:
        rpm_shape = 0.6 + 0.4 * math.exp(-((rpm - peak_rpm) / 2000) ** 2)
        for throttle in THROTTLE_BREAKPOINTS:
            table[(rpm, throttle)] = round(rpm_shape * (0.2 + 0.8 * throttle / 100), 4)
    return table
 
 
VE_TABLE = build_ve_table()
 
 
@dataclass
class Tuning:
    """Engine parameters that can be changed while the simulation runs.
 
    The dashboard sliders edit these fields directly. The defaults match the
    module-level constants, so VE_TABLE is the table for the default tuning.
    """
    displacement_m3: float = DISPLACEMENT_M3
    thermal_efficiency: float = THERMAL_EFFICIENCY
    ve_peak_rpm: float = 4500.0
    cooling: float = 0.02          # radiator strength (1/s)
    sweep_rate: float = SWEEP_RATE
    _cache: tuple = field(default=None, init=False, repr=False, compare=False)
 
    def ve_table(self):
        """VE grid for the current peak; rebuilt only when the peak changes."""
        if self._cache is None or self._cache[0] != self.ve_peak_rpm:
            self._cache = (self.ve_peak_rpm, build_ve_table(self.ve_peak_rpm))
        return self._cache[1]
 
 
DEFAULT_TUNING = Tuning()
 
# Richer mixtures (lower AFR) at high load keep the engine cool and knock-free.
AFR_TABLE = {0: 14.7, 25: 14.7, 50: 14.0, 75: 13.2, 100: 12.5}
 
DTC_CODES = {
    "P0217": ("Engine Coolant Over Temperature Condition", Priority.CRITICAL),
    "P0219": ("Engine Overspeed Condition", Priority.CRITICAL),
    "P0524": ("Engine Oil Pressure Too Low", Priority.CRITICAL),
}
 
 
def _bracket(value, points):
    """Clamp value to the grid and return (low, high, clamped_value).
 
    Breakpoints are evenly spaced, so the index is found with arithmetic
    in O(1) rather than by searching.
    """
    value = min(max(value, points[0]), points[-1])
    step = points[1] - points[0]
    i = min(int((value - points[0]) // step), len(points) - 2)
    return points[i], points[i + 1], value
 
 
def lookup_ve(rpm, throttle, table=None):
    """Bilinear interpolation over a VE table: four O(1) hash lookups."""
    table = VE_TABLE if table is None else table
    r0, r1, rpm = _bracket(rpm, RPM_BREAKPOINTS)
    t0, t1, throttle = _bracket(throttle, THROTTLE_BREAKPOINTS)
    fr = (rpm - r0) / (r1 - r0)
    ft = (throttle - t0) / (t1 - t0)
    return (table[(r0, t0)] * (1 - fr) * (1 - ft)
            + table[(r1, t0)] * fr * (1 - ft)
            + table[(r0, t1)] * (1 - fr) * ft
            + table[(r1, t1)] * fr * ft)
 
 
def lookup_afr(throttle):
    """Linear interpolation between two AFR_TABLE entries."""
    t0, t1, throttle = _bracket(throttle, THROTTLE_BREAKPOINTS)
    f = (throttle - t0) / (t1 - t0)
    return AFR_TABLE[t0] * (1 - f) + AFR_TABLE[t1] * f
 
 
# ----------------------------------------------------------- engine physics
def compute_output(rpm, throttle, tune=None):
    """Horsepower, torque and fuel flow at one operating point."""
    tune = DEFAULT_TUNING if tune is None else tune
    ve = lookup_ve(rpm, throttle, tune.ve_table())
    afr = lookup_afr(throttle)
    # A four-stroke fills its displacement once every two revolutions.
    air_kg_s = tune.displacement_m3 * (rpm / 60) / 2 * ve * AIR_DENSITY
    fuel_kg_s = air_kg_s / afr                          # injected fuel
    burned_kg_s = min(fuel_kg_s, air_kg_s / STOICH_AFR)  # air limits combustion
    power_w = burned_kg_s * FUEL_LHV * tune.thermal_efficiency
    hp = power_w / WATTS_PER_HP
    torque_lbft = hp * 5252 / rpm if rpm > 0 else 0.0
    return {"rpm": rpm, "throttle": throttle, "ve": ve, "afr": afr,
            "hp": hp, "torque_lbft": torque_lbft, "fuel_g_s": fuel_kg_s * 1000}
 
 
def dyno_curve(throttle=100, step=100, tune=None):
    """Sweep the full RPM range and return (rpms, hp, torque) lists."""
    rpms = list(range(IDLE_RPM, REDLINE_RPM + 1, step))
    outputs = [compute_output(rpm, throttle, tune) for rpm in rpms]
    return rpms, [o["hp"] for o in outputs], [o["torque_lbft"] for o in outputs]
 
 
# -------------------------------------------------------------- simulator
class ECUSimulator:
    """Runs repeated full-throttle dyno pulls and monitors the sensors."""
 
    def __init__(self, history_size=300, seed=None, noise=0.3, tuning=None):
        self.tune = tuning if tuning is not None else Tuning()
        self.time_s = 0.0
        self.rpm = float(IDLE_RPM)
        self.throttle = 0.0
        self.coolant_c = 90.0
        self.oil_psi = 25.0
        self.emergency_stop = False
        self.coolant_warned = False
        self.active_dtcs = set()
        self.events = EventQueue()
        self.latest = compute_output(self.rpm, self.throttle, self.tune)
        self._rng = random.Random(seed)
        self._noise = noise
        # Phase 1: bounded rolling history, O(1) append, O(capacity) memory.
        self.history = {name: CircularBuffer(history_size)
                        for name in ("time", "rpm", "coolant", "oil")}
 
    def step(self, dt):
        """Advance the simulation by dt seconds and return the engine output."""
        self.time_s += dt
 
        # 1. Dyno controller: pull at full throttle unless the ECU stopped it.
        if self.emergency_stop:
            self.throttle = 0.0
            self.rpm = max(float(IDLE_RPM), self.rpm - 3000 * dt)
        else:
            self.throttle = 100.0
            self.rpm += self.tune.sweep_rate * dt
 
        # 2. Engine physics (hash-table lookups).
        self.latest = compute_output(self.rpm, self.throttle, self.tune)
 
        # 3. Sensor models: first-order lag toward a target value.
        heat_in = 0.025 * self.latest["hp"]
        heat_out = self.tune.cooling * (self.coolant_c - 20.0)
        self.coolant_c += (heat_in - heat_out) * dt
        oil_target = min(75.0, 10.0 + 9.0 * self.rpm / 1000)
        self.oil_psi += (oil_target - self.oil_psi) * min(1.0, 3.0 * dt)
 
        # 4. Diagnostics: queue faults; process_events() acts on them.
        self._check_faults()
 
        # 5. End of a pull: drop back to idle and start the next one.
        if not self.emergency_stop and self.rpm >= REDLINE_RPM:
            self.rpm = float(IDLE_RPM)
            self.events.push(Priority.INFO, self.time_s, "SWEEP_COMPLETE")
 
        # 6. Record readings (with a little sensor noise) in the ring buffers.
        jitter = self._rng.uniform
        self.history["time"].append(self.time_s)
        self.history["rpm"].append(self.rpm)
        self.history["coolant"].append(self.coolant_c + jitter(-self._noise, self._noise))
        self.history["oil"].append(self.oil_psi + jitter(-self._noise, self._noise))
        return self.latest
 
    def _check_faults(self):
        if self.coolant_c >= COOLANT_CRITICAL:
            self.raise_dtc("P0217")
        elif self.coolant_c >= COOLANT_WARN and not self.coolant_warned:
            self.coolant_warned = True
            self.events.push(Priority.WARNING, self.time_s, "COOLANT_HIGH",
                             {"coolant_c": round(self.coolant_c, 1)})
        if self.rpm > OVERSPEED_RPM:
            self.raise_dtc("P0219")
        if self.rpm > 2000 and self.oil_psi < OIL_MIN_PSI:
            self.raise_dtc("P0524")
 
        # Restart once the engine has cooled and wound down to idle.
        if (self.emergency_stop and self.coolant_c < COOLANT_RESUME
                and self.rpm <= IDLE_RPM):
            self.emergency_stop = False
            self.coolant_warned = False
            self.active_dtcs.clear()
            self.events.push(Priority.INFO, self.time_s, "RESUME")
 
    def raise_dtc(self, code):
        """Look up a DTC (O(1) dict access) and queue it as an event."""
        if code in self.active_dtcs:
            return  # already reported; don't flood the queue
        description, priority = DTC_CODES[code]
        self.active_dtcs.add(code)
        self.events.push(priority, self.time_s, "DTC",
                         {"code": code, "description": description})
 
    def process_events(self):
        """Pop every pending event in priority order and act on it.
 
        Critical faults come out first even if routine events were queued
        earlier, so an emergency stop is never delayed behind log messages.
        """
        handled = []
        while self.events:
            event = self.events.pop()
            if event.priority == Priority.CRITICAL:
                self.emergency_stop = True
            handled.append(event)
        return handled