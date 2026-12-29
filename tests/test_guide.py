"""The build guide, and its example show applied through the server's tools."""

import json
from pathlib import Path
import tempfile
import unittest

try:
    from dm3_editor_mcp import server
except ImportError:
    server = None

FIXTURE = Path(__file__).parent.parent / "fixtures" / "local" / "01-init.dm3f"
MODELS = {"set_bus_setup": "BusPairChange", "set_channels": "ChannelChange", "set_inputs": "InputChange",
          "set_buses": "BusChange"}


@unittest.skipUnless(server, "mcp package missing")
class GuideTest(unittest.TestCase):
    def test_topics(self):
        topics = server.get_build_guide()["topics"]
        self.assertEqual(topics, ["anleitung", "band-beispiel", "fragenkatalog", "startwerte"])
        for topic in topics:
            self.assertTrue(server.get_build_guide(topic)["text"])
        self.assertIn("get_build_guide", server.server.instructions)

    @unittest.skipUnless(FIXTURE.exists(), "no local fixture")
    def test_example_band(self):
        steps = json.loads(server.get_build_guide("band-beispiel")["text"])["schritte"]
        server.open_show(str(FIXTURE))
        for step in steps:
            args = dict(step["args"])
            if step["tool"] in MODELS:
                args["changes"] = [getattr(server, MODELS[step["tool"]])(**c) for c in args["changes"]]
            getattr(server, step["tool"])(**args)
        show = server._show()
        self.assertEqual(show.value(8, "hpf_freq"), 145)  # copied by the link
        self.assertEqual(show.value(13, "send_mix1_level"), -10)
        self.assertTrue(show.value(1, "send_mix5_pre"))
        self.assertEqual([s["title"] for s in show.scenes()], ["Initial Data", "Basis"])
        with tempfile.TemporaryDirectory() as folder:
            server.save_show_as(str(Path(folder) / "band.dm3f"))


if __name__ == "__main__":
    unittest.main()
