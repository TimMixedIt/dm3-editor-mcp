"""Needs a show saved by DM3 Editor right after "Initialize Memory" in fixtures/local/01-init.dm3f."""

from pathlib import Path
import tempfile
import unittest

from dm3_editor_mcp import Change, ShowFile, params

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
            self.assertEqual(len(self.show.strip(target, entry.count)), len(entry.specs) + 1)
        self.assertEqual(len(self.show.inputs()), 16)

    def test_bad_batch_changes_nothing(self):
        self.assertRaises(ValueError, self.show.edit, [Change(1, "name", "A"), Change(17, "name", "B")])


if __name__ == "__main__":
    unittest.main()
