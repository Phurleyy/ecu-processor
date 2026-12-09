"""Phase 5 - Unit tests for the ECU physics, calibration tables and safety logic."""

import unittest

from ecu_simulator import (COOLANT_RESUME, DTC_CODES, IDLE_RPM, OVERSPEED_RPM,
                           RPM_BREAKPOINTS, THROTTLE_BREAKPOINTS, VE_TABLE,
                           ECUSimulator, Tuning, compute_output, lookup_ve)
from event_queue import Priority


class TestCalibrationTables(unittest.TestCase):
    def test_ve_table_covers_full_grid(self):
        self.assertEqual(len(VE_TABLE), len(RPM_BREAKPOINTS) * len(THROTTLE_BREAKPOINTS))
        for rpm in RPM_BREAKPOINTS:
            for throttle in THROTTLE_BREAKPOINTS:
                self.assertIn((rpm, throttle), VE_TABLE)

    def test_lookup_on_grid_point_matches_table(self):
        self.assertAlmostEqual(lookup_ve(4500, 100), VE_TABLE[(4500, 100)])

    def test_lookup_interpolates_between_grid_points(self):
        expected = (VE_TABLE[(4000, 50)] + VE_TABLE[(4500, 50)]) / 2
        self.assertAlmostEqual(lookup_ve(4250, 50), expected)

    def test_lookup_clamps_outside_grid(self):
        self.assertAlmostEqual(lookup_ve(9000, 150), VE_TABLE[(7000, 100)])
        self.assertAlmostEqual(lookup_ve(0, -10), VE_TABLE[(1000, 0)])

    def test_dtc_lookup(self):
        description, priority = DTC_CODES["P0217"]
        self.assertIn("Over Temperature", description)
        self.assertEqual(priority, Priority.CRITICAL)


class TestEnginePhysics(unittest.TestCase):
    def test_more_throttle_means_more_power(self):
        self.assertGreater(compute_output(4000, 100)["hp"], compute_output(4000, 50)["hp"])

    def test_hp_equals_torque_at_5252_rpm(self):
        out = compute_output(5252, 100)
        self.assertAlmostEqual(out["hp"], out["torque_lbft"], places=6)


class TestTuning(unittest.TestCase):
    def test_default_tuning_matches_default_table(self):
        self.assertEqual(Tuning().ve_table(), VE_TABLE)

    def test_power_scales_with_displacement(self):
        base = compute_output(4000, 100)["hp"]
        big = compute_output(4000, 100, Tuning(displacement_m3=0.004))["hp"]
        self.assertAlmostEqual(big, 2 * base)

    def test_ve_table_rebuilds_when_peak_changes(self):
        tune = Tuning()
        self.assertLess(tune.ve_table()[(3000, 100)], 1.0)
        tune.ve_peak_rpm = 3000.0
        self.assertEqual(tune.ve_table()[(3000, 100)], 1.0)

    def test_simulator_uses_its_tuning(self):
        sim = ECUSimulator(tuning=Tuning(sweep_rate=1200))
        sim.step(1.0)
        self.assertAlmostEqual(sim.rpm, 1000 + 1200)

    def test_changing_tuning_mid_run_takes_effect(self):
        sim = ECUSimulator()
        before = sim.step(0.1)["hp"]
        sim.tune.displacement_m3 *= 2
        after = sim.step(0.001)["hp"]
        self.assertGreater(after, 1.5 * before)


class TestSafetySystem(unittest.TestCase):
    def setUp(self):
        self.sim = ECUSimulator(history_size=50, seed=0)

    def test_overheat_triggers_emergency_stop(self):
        self.sim.coolant_c = 120.0
        self.sim.step(0.1)
        events = self.sim.process_events()
        self.assertEqual(events[0].payload["code"], "P0217")
        self.assertTrue(self.sim.emergency_stop)
        self.sim.step(0.1)
        self.assertEqual(self.sim.throttle, 0.0)

    def test_critical_fault_jumps_ahead_of_routine_events(self):
        self.sim.events.push(Priority.INFO, 0.0, "SWEEP_COMPLETE")
        self.sim.events.push(Priority.WARNING, 0.0, "COOLANT_HIGH")
        self.sim.raise_dtc("P0219")  # queued last, popped first
        order = [event.priority for event in self.sim.process_events()]
        self.assertEqual(order, [Priority.CRITICAL, Priority.WARNING, Priority.INFO])

    def test_overspeed_detected(self):
        self.sim.rpm = OVERSPEED_RPM + 300
        self.sim.step(0.1)
        codes = [event.payload.get("code") for event in self.sim.process_events()]
        self.assertIn("P0219", codes)

    def test_low_oil_pressure_detected(self):
        self.sim.rpm = 3000
        self.sim.oil_psi = 2.0  # simulate a failing oil pump
        self.sim.step(0.01)
        codes = [event.payload.get("code") for event in self.sim.process_events()]
        self.assertIn("P0524", codes)

    def test_duplicate_faults_are_not_requeued(self):
        self.sim.raise_dtc("P0217")
        self.sim.raise_dtc("P0217")
        self.assertEqual(len(self.sim.events), 1)

    def test_restarts_after_cooling_down(self):
        self.sim.coolant_c = 120.0
        self.sim.step(0.1)
        self.sim.process_events()
        self.sim.coolant_c = COOLANT_RESUME - 5
        self.sim.rpm = IDLE_RPM
        self.sim.step(0.1)
        self.assertFalse(self.sim.emergency_stop)
        self.assertEqual(self.sim.active_dtcs, set())

    def test_sensor_history_is_bounded(self):
        for _ in range(200):
            self.sim.step(0.1)
        self.assertEqual(self.sim.history["coolant"].count, 50)
        times = self.sim.history["time"].to_list()
        self.assertAlmostEqual(times[-1], 20.0)
        self.assertEqual(times, sorted(times))


if __name__ == "__main__":
    unittest.main()
