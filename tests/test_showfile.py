"""Needs a show saved by DM3 Editor right after "Initialize Memory" in fixtures/local/01-init.dm3f."""

from pathlib import Path
import tempfile
import unittest

from dm3_editor_mcp import Change, ShowFile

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
                   Change(3, "fader", -400), Change(4, "input_patch", 0)]
        edited, differences = self.show.edit(changes)
        self.assertEqual(len(differences), 5)
        self.assertEqual(self.show.value(1, "name"), "ch 1")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.dm3f"
            edited.save_as(target, {"changes": differences})
            self.assertEqual(ShowFile.open(target).channels(), edited.channels())
            self.assertRaises(FileExistsError, edited.save_as, target)

    def test_bad_batch_changes_nothing(self):
        self.assertRaises(ValueError, self.show.edit, [Change(1, "name", "A"), Change(17, "name", "B")])


if __name__ == "__main__":
    unittest.main()
