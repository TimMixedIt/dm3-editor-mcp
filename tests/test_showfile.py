"""Needs a show saved by DM3 Editor right after "Initialize Memory" in fixtures/local/01-init.dm3f."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from dm3_editor_mcp import Change, ShowFile, fx, params

FIXTURE = Path(__file__).parent.parent / "fixtures" / "local" / "01-init.dm3f"


@unittest.skipUnless(FIXTURE.exists(), "no local fixture")
class ShowFileTest(unittest.TestCase):
    def setUp(self):
        self.show = ShowFile.open(FIXTURE)

    def test_read(self):
        self.assertEqual(self.show.channel_count, 16)
        self.assertEqual(self.show.value(1, "name"), "ch 1")
        self.assertEqual(self.show.value(1, "input_patch"), 1)

    def test_edit_and_save(self):
        changes = [Change(1, "name", "Kick"), Change(1, "color", "Red"), Change(2, "on", False),
                   Change(3, "fader", -4.0), Change(4, "input_patch", 0)]
        edited, differences = self.show.edit(changes)
        self.assertEqual(len(differences), 5)
        self.assertEqual(self.show.value(1, "name"), "ch 1")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.dm3f"
            edited.save_as(target, {"changes": differences})
            self.assertEqual(ShowFile.open(target).channels(), edited.channels())
            self.assertRaises(FileExistsError, edited.save_as, target)

    def test_processing(self):
        changes = [Change(1, "eq_low_gain", 3.5), Change(1, "hpf_freq", 100), Change(1, "comp_ratio", 4),
                   Change(1, "gate_hold", 50), Change(1, "gain", 32, "input"), Change(1, "phantom", True, "input")]
        edited, differences = self.show.edit(changes)
        self.assertEqual(len(differences), 6)
        self.assertEqual(edited.value(1, "eq_low_gain"), 3.5)
        self.assertEqual(edited.value(1, "gain", "input"), 32)
        self.assertEqual(edited.value(2, "eq_low_gain"), 0)

    def test_buses_and_copy_fx(self):
        changes = [Change(1, "send_mix1_level", -5), Change(1, "mute_group2", True), Change(1, "name", "Mon", "mix"),
                   Change(2, "eq_low_gain", -3, "stereo"), Change(1, "mix_balance", 80, "fx")]
        edited, differences = self.show.edit(changes)
        self.assertEqual(len(differences), 6)  # stereo L and R
        self.assertEqual(edited.value(1, "name", "mix"), "Mon")
        self.assertEqual(edited.value(1, "name"), "ch 1")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.dm3f"
            self.show.save_as(source)
            copied, difference = edited.copy_fx(source, 2, 1)
            self.assertEqual(copied.fx()[0]["type"], self.show.fx()[1]["type"])
            self.assertEqual(difference["after"], copied.fx()[0]["type"])

    def test_limits(self):
        for change in (Change(1, "eq_low_gain", 3.55), Change(1, "comp_threshold", -60),
                       Change(1, "gain", 65, "input"), Change(1, "fader", "loud")):
            self.assertRaises(ValueError, self.show.edit, [change])

    def test_every_parameter_is_readable(self):
        for number in (1, 16):
            self.assertEqual(len(self.show.channel(number)), len(params.CHANNEL) + 1)
        for target, entry in params.TARGETS.items():
            extra = 4 if target == "fx" else 1  # fx also reports type, preset and settings
            self.assertEqual(len(self.show.strip(target, entry.count)), len(entry.specs) + extra)
        self.assertEqual(len(self.show.inputs()), 16)

    def test_effect_type_and_settings(self):
        changes = [Change(1, "reverb_time", 2.4, "fx"), Change(1, "type", "R3Plate", "fx"),
                   Change(2, "delay", 375, "fx"), Change(2, "hpf", "thru", "fx")]
        edited, differences = self.show.edit(changes)
        self.assertEqual(differences[0]["parameter"], "type")  # applied first, or it would reset the settings
        self.assertEqual(edited.strip("fx", 1)["settings"]["reverb_time"], 2.4)
        self.assertEqual(edited.value(2, "delay", "fx"), 375)
        self.assertEqual(edited.value(2, "hpf", "fx"), "thru")
        for current in edited._current:  # .bup and .old both carry the new type
            self.assertEqual(current.fx_type(1), "R3Plate")

    def test_effect_limits(self):
        for changes in ([Change(1, "type", "Spring", "fx")], [Change(1, "room_size", 5, "fx")],
                        [Change(1, "delay", 100, "fx")], [Change(2, "delay", 2701, "fx")],
                        [Change(1, "type", "Chorus", "fx"), Change(1, "lpf", 8000, "fx")]):
            self.assertRaises(ValueError, self.show.edit, changes)

    def test_modulation_and_pitch_settings(self):
        edited, _ = self.show.edit([Change(1, "type", "Chorus", "fx"), Change(1, "frequency", 5.22, "fx"),
                                    Change(1, "note", "1/8.", "fx"), Change(2, "type", "DualPitch", "fx"),
                                    Change(2, "delay1", 315, "fx"), Change(2, "note1", "none", "fx")])
        current = edited._current[0]
        self.assertEqual([current.fx_value(1, i).read(current.data) for i in (0, 5)], [85, 8])
        self.assertEqual([current.fx_value(2, i).read(current.data) for i in (8, 13)], [100, 0])
        self.assertRaises(ValueError, self.show.edit,
                          [Change(1, "type", "Flange", "fx"), Change(1, "note", "1/32T", "fx")])

    def test_tables_match_the_editor(self):
        for table, raw, shown in (("lfo_frequency", 14, 0.59), ("lfo_frequency", 100, 9.76), ("mod_delay", 105, 15.5),
                                  ("mod_delay", 115, 31.2), ("mod_delay", 127, 50.0), ("pitch_delay", 110, 346.5),
                                  ("room_size", 44, 7.0)):
            self.assertEqual(fx.TABLES[table][raw], shown, f"{table} {raw}")

    def test_every_type_has_settings(self):
        self.assertEqual(set(fx.PARAMETERS), set(fx.DEFAULTS))

    def test_every_default_decodes(self):
        for kind, settings in fx.PARAMETERS.items():
            for name, spec in settings.items():
                stored = (fx.DEFAULTS[kind] + (0,) * fx.SIZE)[spec.index]
                value = spec.decode(stored)
                self.assertEqual(spec.encode(name, value), stored, f"{kind} {name}")

    def test_save_without_hard_links(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("os.link", side_effect=OSError(95, "unsupported")):
            target = self.show.save_as(Path(folder) / "out.dm3f")
            self.assertEqual(target.read_bytes(), self.show.to_bytes())
            self.assertRaises(FileExistsError, self.show.save_as, target)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["out.dm3f"])

    def test_output_patch(self):
        self.assertEqual(self.show.outputs()["omni_out"],
                         ["mix1", "mix2", "mix3", "mix4", "mix5", "mix6", "stereo_l", "stereo_r"])
        self.assertEqual(self.show.outputs()["dante_out"][8:13],
                         ["matrix1", "matrix2", "monitor_l", "monitor_r", "none"])
        edited, differences = self.show.edit([Change(1, "source", "insert_ch16", "omni_out"),
                                              Change(16, "source", "osc", "dante_out")])
        self.assertEqual(len(differences), 2)
        self.assertEqual(edited.value(1, "source", "omni_out"), "insert_ch16")
        for change in (Change(9, "source", "mix1", "omni_out"), Change(1, "source", "mix7", "omni_out")):
            self.assertRaises(ValueError, self.show.edit, [change])

    def test_bus_setup(self):
        setup = self.show.bus_setup()
        self.assertEqual(setup["mix1_2"], {"stereo": False, "pan_link": False, "send_point": "pre_fader"})
        show, _ = self.show.edit([Change(1, "fader", -5, "mix"), Change(2, "fader", -20, "mix"),
                                  Change(1, "name", "L", "mix"), Change(1, "send_mix1_level", -3)])
        show, differences = show.set_bus_setup("mix1_2", stereo=True)
        self.assertEqual([d["parameter"] for d in differences], ["stereo"])
        self.assertEqual(show.value(2, "fader", "mix"), -5)
        self.assertNotEqual(show.value(2, "name", "mix"), "L")
        self.assertEqual(show.value(1, "send_mix2_level"), -3)
        self.assertEqual(show.value(2, "send_mix1_pan", "stereo_input"), 63)
        show, differences = show.edit([Change(2, "fader", -7, "mix"), Change(3, "send_mix2_level", -9)])
        self.assertEqual(len(differences), 4)
        self.assertEqual((show.value(1, "fader", "mix"), show.value(3, "send_mix1_level")), (-7, -9))
        self.assertRaises(ValueError, show.edit, [Change(1, "fader", 0, "mix"), Change(2, "fader", -1, "mix")])
        fixed, _ = show.set_bus_setup("mix5_6", send_point="fixed")
        self.assertEqual(fixed.bus_setup()["mix5_6"]["send_point"], "fixed")
        self.assertEqual((fixed.value(4, "send_mix5_level"), fixed.value(4, "send_mix6_on")), (0, False))
        self.assertRaises(ValueError, show.set_bus_setup, "matrix1_2", send_point="fixed")

    def test_pan_link(self):
        self.assertRaises(ValueError, self.show.set_bus_setup, "mix1_2", pan_link=True)
        show, _ = self.show.edit([Change(1, "pan", -30)])
        show, _ = show.set_bus_setup("mix1_2", stereo=True, pan_link=True)
        self.assertEqual((show.value(1, "send_mix1_pan"), show.value(1, "send_mix2_pan")), (-30, -30))
        show, _ = show.edit([Change(2, "pan", 40)])
        self.assertEqual((show.value(2, "send_mix2_pan"), show.value(2, "send_mix3_pan")), (40, 0))
        self.assertRaises(ValueError, show.edit, [Change(2, "send_mix1_pan", 0)])
        off, _ = show.set_bus_setup("mix1_2", pan_link=False)
        self.assertEqual(off.value(2, "send_mix1_pan"), 40)

    def test_channel_link(self):
        show, _ = self.show.edit([Change(1, "eq_low_gain", 3), Change(1, "fader", -5), Change(1, "pan", -20)])
        show, _ = show.set_channel_link([1, 2])
        self.assertEqual(show.channel_links(), [[1, 2]])
        self.assertEqual((show.value(2, "eq_low_gain"), show.value(2, "fader"), show.value(2, "pan")), (3, "off", 0))
        show, differences = show.edit([Change(2, "comp_threshold", -12), Change(2, "fader", -7)])
        self.assertEqual(len(differences), 3)
        self.assertEqual(show.value(1, "comp_threshold"), -12)
        self.assertRaises(ValueError, show.set_channel_link, [2, 3])
        show, _ = show.set_channel_link([3, 4])
        show, _ = show.set_channel_link([2], linked=False)
        self.assertEqual(show.channel_links(), [[3, 4]])
        show, _ = show.set_channel_link([5, 6])
        self.assertEqual(show.channel_links(), [[5, 6], [3, 4]])

    def test_delay_and_stereo_master(self):
        show, _ = self.show.edit([Change(1, "delay_ms", 12.34), Change(1, "fader", -10, "stereo"),
                                  Change(2, "delay_ms", 5, "stereo"), Change(1, "delay_ms", 1, "mix")])
        self.assertEqual(show.value(1, "delay_ms"), 12.34)
        self.assertEqual((show.value(2, "fader", "stereo"), show.value(1, "delay_ms", "stereo")), (-10, 5))
        show, _ = show.set_channel_link([1, 2])
        self.assertEqual(show.value(2, "delay_ms"), 0)
        show, _ = show.set_bus_setup("mix1_2", stereo=True)
        self.assertEqual(show.value(2, "delay_ms", "mix"), 0)
        self.assertRaises(ValueError, show.edit, [Change(1, "delay_ms", 1001)])

    def test_graphic_eq(self):
        show, _ = self.show.edit([Change(1, "geq_20", 15, "mix"), Change(1, "geq_20k", -4.5, "stereo")])
        self.assertEqual((show.value(1, "geq_20", "mix"), show.value(2, "geq_20", "mix")), (15, 0))
        self.assertEqual(show.value(2, "geq_20k", "stereo"), -4.5)
        show, _ = show.set_bus_setup("mix1_2", stereo=True)
        self.assertEqual(show.value(2, "geq_20", "mix"), 15)
        bands = params.GEQ_BANDS[:16]
        self.assertRaises(ValueError, self.show.edit, [Change(3, f"geq_{b}", 1, "mix") for b in bands])
        self.show.edit([Change(3, f"geq_{b}", 1, "mix") for b in bands[:15]])
        self.assertRaises(ValueError, self.show.edit, [Change(3, "geq_40", 0.25, "mix")])

    def test_inserts(self):
        show, _ = self.show.edit([Change(1, "insert_on", True), Change(1, "insert_point", "post_on"),
                                  Change(1, "insert_return", "dante3"),
                                  Change(13, "source", "insert_ch1", "dante_out"),
                                  Change(6, "source", "insert_ch2", "usb_out")])
        self.assertEqual([show.value(1, n) for n in ("insert_on", "insert_point", "insert_return")],
                         [True, "post_on", "dante3"])
        self.assertEqual(show.outputs()["usb_out"][5], "insert_ch2")
        self.assertRaises(ValueError, show.edit, [Change(1, "insert_point", "post_on", "matrix")])
        self.assertRaises(ValueError, show.edit, [Change(1, "insert_return", "in1")])
        linked, _ = show.set_channel_link([1, 2])
        self.assertEqual((linked.value(2, "insert_on"), linked.value(2, "insert_return")), (True, "none"))
        stereo, _ = self.show.set_bus_setup("mix1_2", True)
        stereo, _ = stereo.edit([Change(1, "insert_on", True, "mix"), Change(1, "insert_return", "usb1", "mix")])
        self.assertEqual((stereo.value(2, "insert_on", "mix"), stereo.value(2, "insert_return", "mix")),
                         (True, "none"))
        master, _ = self.show.edit([Change(1, "insert_on", True, "stereo")])
        self.assertTrue(master.value(2, "insert_on", "stereo"))

    def test_input_sources(self):
        show, _ = self.show.edit([Change(1, "input_patch", "dante16"), Change(2, "input_patch", "usb18"),
                                  Change(3, "input_patch", "pb_l"), Change(4, "input_patch", "none"),
                                  Change(1, "input_patch", "dante2", "stereo_input"),
                                  Change(4, "input_patch", "fx2_r", "fx_return")])
        self.assertEqual([show.value(n, "input_patch") for n in (1, 2, 3, 4)], ["dante16", "usb18", "pb_l", 0])
        self.assertEqual(show.value(1, "input_patch", "stereo_input"), "dante2")
        self.assertEqual(self.show.value(2, "input_patch", "fx_return"), "fx1_r")
        for bad in (17, True, "dante17", "in1"):
            self.assertRaises(ValueError, show.edit, [Change(1, "input_patch", bad)])

    def test_custom_faders(self):
        before = self.show.custom_faders()
        self.assertEqual(before["custom2"][0], "ch9")
        self.assertEqual(before["main"], {"mixer": "main", "custom1": "main", "custom2": "main", "remote": "stereo"})
        show, _ = self.show.edit([Change(1, "source", "mix1", "custom1"), Change(8, "source", "none", "custom2"),
                                  Change(1, "custom2", "fx_bus2", "custom_main")])
        after = show.custom_faders()
        self.assertEqual((after["custom1"][0], after["custom2"][7], after["main"]["custom2"]),
                         ("mix1", "none", "fx_bus2"))
        self.assertRaises(ValueError, show.edit, [Change(1, "source", "main", "custom1")])
        self.assertRaises(ValueError, show.edit, [Change(9, "source", "ch1", "custom1")])

    def test_user_keys(self):
        self.assertEqual(self.show.user_keys()[0], {"key": 1, "function": "bookmark"})
        self.assertEqual(self.show.user_keys()[5], {"key": 6, "function": "tap_tempo"})
        entries = [(1, "mute_group", 6, False), (2, "sends_on_fader", "mix6", True), (3, "ch_on", "ch12", False),
                   (4, "scene", "inc_recall", False), (5, "cue", "mix1", False), (6, "none", None, False)]
        show, differences = self.show.set_user_keys(entries)
        self.assertEqual(len(differences), 6)
        self.assertEqual([(k["function"], k.get("target")) for k in show.user_keys()],
                         [(f, t) for _, f, t, _ in entries])
        self.assertEqual(show.value(2, "parameter1", "user_key"), "609386684")
        for bad in ((7, "tap_tempo", None, False), (1, "mute_group", 7, False), (1, "ch_on", "ch17", False),
                    (1, "cue", "ch1", True)):
            self.assertRaises(ValueError, self.show.set_user_keys, [bad])

    def test_monitor(self):
        before = self.show.monitor()
        self.assertEqual((before["cue"]["mode"], before["cue"]["output_point"]), ("mix_cue", "afl"))
        self.assertEqual((before["monitor"]["level"], before["monitor"]["source_stereo"]), (0.0, True))
        show, _ = self.show.edit([Change(1, "input_point", "post_pan", "cue"), Change(1, "input_trim", -12, "cue"),
                                  Change(1, "level", "off", "monitor"), Change(1, "delay_ms", 5.005, "monitor"),
                                  Change(1, "source_stereo", False, "monitor")])
        after = show.monitor()
        self.assertEqual((after["cue"]["input_point"], after["cue"]["input_trim"]), ("post_pan", -12.0))
        self.assertEqual((after["monitor"]["level"], after["monitor"]["delay_ms"]), ("off", 5.005))
        self.assertFalse(show.value(1, "source_stereo_r", "monitor"))
        paired, _ = self.show.edit([Change(1, "source_mix5", True, "monitor")])
        paired, _ = paired.set_bus_setup("mix5_6", stereo=True)
        self.assertTrue(paired.value(1, "source_mix6", "monitor"))
        paired, _ = self.show.set_bus_setup("mix1_2", stereo=True)
        paired, _ = paired.edit([Change(1, "source_mix2", True, "monitor")])
        self.assertTrue(paired.value(1, "source_mix1", "monitor"))
        for bad in (("input_point", "afl", "cue"), ("input_trim", 21, "cue"), ("delay_ms", 0.001, "monitor")):
            self.assertRaises(ValueError, self.show.edit, [Change(1, *bad)])

    def test_automixer(self):
        self.assertEqual(self.show.automixer(), {"bypass_a": False, "bypass_b": False, "channels": []})
        show, _ = self.show.edit([Change(1, "automix_on", True), Change(2, "automix_group", "b"),
                                  Change(3, "automix_weight", 6), Change(1, "bypass_b", True, "automixer")])
        self.assertEqual([c["number"] for c in show.automixer()["channels"]], [1])
        self.assertEqual((show.value(2, "automix_group"), show.value(3, "automix_weight"),
                          show.value(1, "bypass_b", "automixer")), ("b", 6.0, True))
        for bad in (Change(9, "automix_on", True), Change(1, "automix_group", "c"), Change(1, "automix_weight", 16)):
            self.assertRaises(ValueError, self.show.edit, [bad])

    def test_scenes(self):
        self.assertEqual([s["number"] for s in self.show.scenes()], [0])
        show, _ = self.show.edit([Change(1, "name", "Voc")])
        show, _ = show.store_scene(3, "Song A", "first")
        show, _ = show.edit([Change(1, "name", "Git")])
        show, _ = show.store_scene(4, "Song B")
        self.assertEqual([(s["number"], s["title"]) for s in show.scenes()],
                         [(0, "Initial Data"), (3, "Song A"), (4, "Song B")])
        self.assertEqual(show.value(1, "name"), "Git")
        self.assertRaises(ValueError, show.store_scene, 3, "Again")
        again, _ = show.store_scene(3, "Again", overwrite=True)
        self.assertEqual(again.scenes()[1]["title"], "Again")
        for bad in ((100, "x"), (1, ""), (1, "x" * 65)):
            self.assertRaises(ValueError, show.store_scene, *bad)

    def test_bad_batch_changes_nothing(self):
        self.assertRaises(ValueError, self.show.edit, [Change(1, "name", "A"), Change(17, "name", "B")])


if __name__ == "__main__":
    unittest.main()
