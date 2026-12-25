"""Which parameters the converter decodes and which it leaves as `?`, on synthetic streams.

A parameter is decoded only where an oracle file (a PDF print, a screenshot or a README beside a public sample, checked by hand) confirmed
the decoding; the values below are invented. The rest is `?` with the raw stored values in a comment.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_params import format_gain, format_time, time_millis  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import PKG, STR, B, Cls, In, Inst, amplifier, circuit_bytes, relay_parameter, timer  # noqa: E402


def block_of(block, *extra):
    circuit = extract_circuit(parse_stream(circuit_bytes([B("InputBlock", 1, prefix="I"), *extra, block])))
    return circuit, circuit.blocks[block.inst.values["fBlockNumber"]]


def spec_line(block, *extra):
    circuit, _ = block_of(block, *extra)
    return [ln for ln in write_logospec(circuit, "t.lsc").splitlines() if ln.startswith("B%d " % block.inst.values["fBlockNumber"])][0]


def delay(cls, unit, millis, rem=False, number=1):
    return B(cls, number, [In("Trg"), In("T", param=timer(unit, millis, rem))])


class Times(unittest.TestCase):
    def test_a_delay_in_high_resolution_seconds_is_written_in_seconds_and_hundredths(self):
        for millis, text in ((1000, "1.00s"), (5000, "5.00s"), (20000, "20.00s"), (1230, "1.23s"), (10, "0.01s"), (99990, "99.99s")):
            with self.subTest(millis):
                self.assertEqual(spec_line(delay("OnDelayBlock", "HighResolutionSeconds", millis)), "B1 ON_DELAY ; T=%s ; ret=off" % text)

    def test_a_delay_in_minutes_is_written_as_minutes_and_seconds(self):
        for millis, text in ((120000, "02:00m"), (1800000, "30:00m"), (90000, "01:30m"), (5999000, "99:59m")):
            with self.subTest(millis):
                self.assertEqual(spec_line(delay("OffDelayBlock", "Minutes", millis)), "B1 OFF_DELAY ; T=%s ; ret=off" % text)

    def test_the_stairway_switch_time_is_decoded_too(self):
        self.assertEqual(spec_line(delay("StairsSwitchBlock", "HighResolutionSeconds", 20000)).split(";")[1].strip(), "T=20.00s")

    def test_a_unit_or_value_no_oracle_confirmed_is_a_placeholder_with_the_raw_value(self):
        for unit, millis in (("Hours", 7200000), ("TenMilliSeconds", 500), ("Seconds", 5000), ("HighResolutionSeconds", 1005),
                             ("HighResolutionSeconds", 100000), ("Minutes", 90500), ("Minutes", 6000000), ("Minutes", -1)):
            with self.subTest((unit, millis)):
                circuit, block = block_of(delay("OnDelayBlock", unit, millis))
                self.assertEqual(block.params, {"T": "?"})
                self.assertIn('"%s" %d ms' % (unit, millis), block.notes[0])
                self.assertGreaterEqual(block.unknowns, 1)

    def test_a_time_taken_from_another_block_is_written_as_that_block(self):
        i1 = B("InputBlock", 1, prefix="I")
        source = B("AmplifierBlock", 4, [In("Ax", i1), In("Par", param=amplifier("Sensor0to10V", 40, 7))])
        stairs = B("StairsSwitchBlock", 1, [In("Trg", i1), In("T", param=timer("Reference", 0)), In("T", link=("T", source))])
        circuit = extract_circuit(parse_stream(circuit_bytes([i1, source, stairs])))
        self.assertEqual(circuit.blocks[1].params, {"T": "B4"})

    def test_a_time_link_to_something_that_is_not_a_block_is_reported_and_the_stored_time_is_not_written(self):
        i1 = B("InputBlock", 1, prefix="I")
        ai = B("AnalogInputBlock", 2, prefix="AI")
        delayed = B("OnDelayBlock", 1, [In("Trg", i1), In("T", param=timer("HighResolutionSeconds", 1000)), In("T", link=("T", ai))])
        _, block = block_of(delayed, ai, i1)
        self.assertEqual(block.params, {"T": "?"})
        self.assertIn('parameter "T" is taken from AI2: not carried', block.notes)

    def test_time_parsing_reads_every_form_the_spec_allows_and_nothing_else(self):
        cases = {"5s": 5000, "5.00s": 5000, "5.5s": 5500, "5:00s": 5000, "0.5s": 500, "05:30m": 330000, "5m": 300000, "12:30h": 45000000, "2h": 7200000,
                 "99.99s": 99990}
        for text, millis in cases.items():
            with self.subTest(text):
                self.assertEqual(time_millis(text), millis)
        for bad in ("5.30m", "5", "5ms", "?", "B3", "1:2s", "100s", ""):
            with self.subTest(bad):
                self.assertIsNone(time_millis(bad))

    def test_format_time_refuses_a_bool_and_a_non_integer(self):
        self.assertIsNone(format_time("HighResolutionSeconds", True))
        self.assertIsNone(format_time("HighResolutionSeconds", 1000.0))
        self.assertIsNone(format_time("HighResolutionSeconds", None))


class Retention(unittest.TestCase):
    def test_a_stored_false_is_ret_off_for_the_functions_an_oracle_showed(self):
        for cls, function in (("OnDelayBlock", "ON_DELAY"), ("StairsSwitchBlock", "STAIRWAY_SWITCH"), ("OffDelayBlock", "OFF_DELAY")):
            with self.subTest(cls):
                self.assertEqual(block_of(delay(cls, "HighResolutionSeconds", 1000))[1].retentive, "off")
        relay = B("LatchingRelayBlock", 1, [In("S"), In("R"), In("Par", param=relay_parameter(False))])
        self.assertEqual(block_of(relay)[1].retentive, "off")
        pulse = B("PulseRelayBlock", 1, [In("Trg"), In("S"), In("R"), In("Par", param=relay_parameter(False))])
        self.assertEqual(block_of(pulse)[1].retentive, "off")

    def test_a_stored_true_is_a_placeholder_because_no_oracle_shows_a_retentive_block(self):
        relay = B("LatchingRelayBlock", 1, [In("S"), In("R"), In("Par", param=relay_parameter(True))])
        _, block = block_of(relay)
        self.assertEqual(block.retentive, "?")
        self.assertIn("ret=?", block.notes[0])
        self.assertEqual(block.unknowns, 1)
        on_delay = delay("OnDelayBlock", "HighResolutionSeconds", 1000, rem=True)
        self.assertEqual(block_of(on_delay)[1].retentive, "?")

    def test_a_retentive_function_with_a_false_nobody_confirmed_is_a_placeholder(self):
        counter = B("CounterBlock", 1, [In("R"), In("Cnt"), In("Dir"), In("Par", param=relay_parameter(False))])
        self.assertEqual(block_of(counter)[1].retentive, "?")

    def test_a_retentive_function_with_no_stored_setting_is_a_placeholder(self):
        relay = B("LatchingRelayBlock", 1, [In("S"), In("R"), In("Par", param=relay_parameter(None))])
        self.assertEqual(block_of(relay)[1].retentive, "?")

    def test_a_function_with_no_retentive_setting_gets_none(self):
        self.assertIsNone(block_of(B("AndBlock", 1, [In("1")]))[1].retentive)
        self.assertNotIn("ret", spec_line(B("AndBlock", 1, [In("1")])))


class SettingsWithoutAKey(unittest.TestCase):
    FIELDS = [("Z", "fProtection", None), ("I", "fDecimalPlace", None)]

    def unknowns(self, block_class, pin, parameter, protection, places):
        """The unknowns of a block whose parameter object also stores the two settings, as the ones in the samples do."""
        cls = Cls(parameter.cls.name, list(parameter.cls.fields) + self.FIELDS)
        stored = Inst(cls, **dict(parameter.values, fProtection=protection, fDecimalPlace=places))
        _, block = block_of(B(block_class, 1, [In(pin), In("Par", param=stored)]))
        return [text for text in block.unknown_items if "sensor" not in text], block.notes

    def test_protection_and_decimal_places_are_reported_only_when_they_are_on(self):
        for block_class, pin, parameter in (("OnDelayBlock", "Trg", timer("HighResolutionSeconds", 5000)),
                                            ("AmplifierBlock", "Ax", amplifier("Sensor0to10V", 40, 7))):
            with self.subTest(block_class):
                self.assertEqual(self.unknowns(block_class, pin, parameter, False, 0)[0], [])
                found, notes = self.unknowns(block_class, pin, parameter, True, 2)
                self.assertEqual(found, ["not carried: parameter protection", "not carried: the decimal places shown"])
                self.assertIn("not carried (the spec has no key): parameter protection, stored as True", notes)
                self.assertIn("not carried (the spec has no key): the decimal places shown, stored as 2", notes)

    def test_a_setting_only_a_later_parameter_object_stores_is_reported_once(self):
        cls = Cls(PKG + "LatchingRelayParameter", self.FIELDS)
        off, on = (Inst(cls, fProtection=value, fDecimalPlace=0) for value in (False, True))
        for stored in ((off, on), (on, on)):
            _, block = block_of(B("LatchingRelayBlock", 1, [In("S")] + [In("Par", param=one) for one in stored]))
            self.assertEqual(block.unknown_items.count("not carried: parameter protection"), 1)

    def test_a_setting_of_another_type_is_reported_without_its_value(self):
        cls = Cls(PKG + "LatchingRelayParameter", [("L", "fProtection", STR)])
        _, block = block_of(B("LatchingRelayBlock", 1, [In("S"), In("Par", param=Inst(cls, fProtection="long" * 50))]))
        self.assertIn("not carried: parameter protection", block.unknown_items)
        self.assertIn("not carried (the spec has no key): parameter protection, stored as a value of another type", block.notes)


class Amplifier(unittest.TestCase):
    def test_gain_is_stored_times_100_and_offset_in_units(self):
        for sensor in ("Sensor0to10V", "SensorNoSensor"):
            for gain, offset, text in ((40, 7, "gain=0.4 ; offset=7"), (700, 0, "gain=7.0 ; offset=0"), (-65, 230, "gain=-0.65 ; offset=230"),
                                       (2000, -150, "gain=20.0 ; offset=-150"), (27, 0, "gain=0.27 ; offset=0"), (200, 0, "gain=2.0 ; offset=0")):
                with self.subTest((sensor, gain, offset)):
                    line = spec_line(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier(sensor, gain, offset))]))
                    self.assertEqual(line, "B1 AI_AMPLIFIER ; " + text)

    def test_the_sensor_kind_beside_a_decoded_gain_is_named_in_a_comment(self):
        for sensor in ("Sensor0to10V", "SensorNoSensor"):
            _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier(sensor, 40, 7))]))
            self.assertEqual(block.notes, ['not carried (the spec has no key): the sensor setting, stored as "Measurement$%s"' % sensor])

    def test_a_0_to_10_v_amplifier_whose_stored_range_does_not_agree_with_its_gain_and_offset_is_placeholders(self):
        """A stored gain of 0 beside a measured range that is not flat over the internal range is not a gain of 0.0 (the same record says so)."""
        for name, gain, offset, measured in (("zero gain", 0, 0, (0, 700)), ("offset off by one", 40, 7, (7, 408)), ("gain off by one", 41, 0, (0, 400)),
                                              ("low end only", 200, 0, (1, 2000)), ("high end only", 200, 0, (0, 1999))):
            with self.subTest(name):
                _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", gain, offset, measured))]))
                self.assertEqual((block.params, block.unknowns), ({"gain": "?", "offset": "?"}, 2))
                self.assertIn("fMaxMeasuredValue=%d" % measured[1], block.notes[0])
                self.assertIn("do not agree with the stored measured range", block.notes[0])

    def test_a_0_to_10_v_amplifier_with_no_stored_range_is_placeholders_because_nothing_confirms_it(self):
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", 40, 7, ranges=False))]))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_a_range_that_is_not_whole_numbers_is_not_a_confirmation(self):
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", 200, 0, (0, True)))]))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_the_consistency_check_is_in_whole_numbers_so_a_fraction_of_a_unit_is_not_lost(self):
        # 27 % of 1000 is 270 exactly; 27 % of 999 is 269.73: the range stored for it cannot be both 269 and 270
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", 27, 0, (0, 269), internal=(0, 999)))]))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_a_no_sensor_amplifier_keeps_decoding_whatever_its_stored_range(self):
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("SensorNoSensor", -65, 230, (230, -420)))]))
        self.assertEqual(block.params, {"gain": "-0.65", "offset": "230"})
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("SensorNoSensor", 0, 0, (0, 700)))]))
        self.assertEqual(block.params, {"gain": "0.0", "offset": "0"})

    def test_a_pt100_sensor_amplifier_is_placeholders_because_the_stored_values_are_not_the_displayed_ones(self):
        _, block = block_of(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("SensorPT100", 0, 0))]))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})
        self.assertEqual(block.unknowns, 2)
        self.assertIn("SensorPT100", block.notes[0])

    def test_format_gain(self):
        for stored, text in ((40, "0.4"), (700, "7.0"), (-200, "-2.0"), (5, "0.05"), (0, "0.0"), (1250, "12.5")):
            with self.subTest(stored):
                self.assertEqual(format_gain(stored), text)
        self.assertIsNone(format_gain(True))
        self.assertIsNone(format_gain("30"))


class Undecoded(unittest.TestCase):
    def test_every_key_of_a_function_that_is_not_decoded_is_a_placeholder_with_the_raw_values(self):
        pulse = B("AsymPulseGeneratorBlock", 1, [In("En"), In("Inv"), In("Par", param=timer("Minutes", 1800000, False))])
        circuit, block = block_of(pulse)
        self.assertEqual((block.params, block.retentive), ({"TH": "?", "TL": "?"}, "off"))
        self.assertIn('fTimer.fParamTimeUnit="Minutes"', block.notes[0])
        self.assertIn("fTime=1800000", block.notes[0])
        self.assertEqual(block.unknowns, 2)

    def test_a_stored_true_remanence_is_a_placeholder_because_no_oracle_shows_a_retentive_block(self):
        pulse = B("AsymPulseGeneratorBlock", 1, [In("En"), In("Inv"), In("Par", param=timer("Minutes", 1800000, True))])
        _, block = block_of(pulse)
        self.assertEqual(block.retentive, "?")
        self.assertIn("stored remanence True", block.notes[-1])

    def test_a_function_with_parameters_the_spec_has_no_key_for_says_so(self):
        pulse = B("PulseRelayBlock", 1, [In("Trg"), In("S"), In("R"), In("Par", param=relay_parameter(False))])
        _, block = block_of(pulse)
        self.assertEqual(block.unknowns, 1)
        self.assertIn("not carried (the spec has no key): priority RS or SR", block.notes[0])

    def test_the_counters_keys_and_the_comparators_keys_are_placeholders(self):
        _, counter = block_of(B("CounterBlock", 1, [In("R"), In("Cnt"), In("Dir"), In("Par", param=relay_parameter())]))
        self.assertEqual(counter.params, {"On": "?", "Off": "?", "StartVal": "?"})
        _, comparator = block_of(B("AnalogComparatorBlock", 1, [In("Ax"), In("Ay"), In("Par", param=relay_parameter())]))
        self.assertEqual(comparator.params, {"gain": "?", "offset": "?", "On": "?", "Off": "?"})

    def test_another_link_to_a_block_is_reported_and_not_carried(self):
        i1 = B("InputBlock", 1, prefix="I")
        counter = B("CounterBlock", 2, [In("R"), In("Cnt"), In("Dir"), In("Par", param=relay_parameter()), In("Off", link=("Off", i1))])
        _, block = block_of(counter, i1)
        self.assertIn('parameter "Off" is taken from I1: not carried', block.notes)

    def test_the_raw_summary_is_bounded_on_an_object_with_many_fields(self):
        from lscstream.circuit_params import RAW_ENTRIES, raw_values
        from lsc_circuit_synth import Cls, Graph
        from lsc_synth import Enc
        wide = Cls("demo.Wide", [("I", "f%d" % n, None) for n in range(50)])
        enc = Enc().header()
        Graph(enc).ref_or_write(Inst(wide, **{"f%d" % n: n for n in range(50)}))
        summary = raw_values(parse_stream(enc.bytes()).items[-1])
        self.assertEqual(summary.count("="), RAW_ENTRIES)


if __name__ == "__main__":
    unittest.main()
