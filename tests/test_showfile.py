"""Needs a show saved by DM3 Editor right after "Initialize Memory" in fixtures/local/01-init.dm3f."""

from pathlib import Path
import tempfile
import unittest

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
        self.assertEqual(len(differences), 5)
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

    def test_every_default_decodes(self):
        for kind, settings in fx.PARAMETERS.items():
            for name, spec in settings.items():
                stored = (fx.DEFAULTS[kind] + (0,) * fx.SIZE)[spec.index]
                value = spec.decode(stored)
                self.assertEqual(spec.encode(name, value), stored, f"{kind} {name}")

    def test_bad_batch_changes_nothing(self):
        self.assertRaises(ValueError, self.show.edit, [Change(1, "name", "A"), Change(17, "name", "B")])


if __name__ == "__main__":
    unittest.main()
