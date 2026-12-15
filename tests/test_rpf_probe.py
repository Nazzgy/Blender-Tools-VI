from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.rpf_probe.audit import audit, requests


class TraceTests(TestCase):
    def test_plugin_open_does_not_count_as_title_request(self):
        lines = [
            r"ASI header_ok=1 host=G:\pack\btvi\btvi.rpf",
            r"larp_hle::modules::files: title path: passed to the host path=G:\COMMON.RPF host=other",
            r"larp_hle::modules::files: title path: passed to the host path=G:\pack\btvi\btvi.rpf.bak host=other",
        ]
        self.assertEqual(requests(lines), {"common.rpf": 1})

    @patch("tools.rpf_probe.audit.load_pack", return_value={"path": "pack/btvi/btvi.rpf"})
    def test_trace_controls_and_explicit_request(self, _):
        with TemporaryDirectory() as folder:
            log = Path(folder) / "trace"
            log.write_text("No trace")
            with self.assertRaises(ValueError):
                audit(Path(folder), log, "btvi")
            paths = ["appdata0.rpf", "common.rpf", "pack/btvi/btvi.rpf"]
            log.write_text("".join(
                f"larp_hle::modules::files: title path: passed to the host path=G:/{path} host=test\n"
                for path in paths))
            result = audit(Path(folder), log, "btvi")
            self.assertEqual(result["candidate_requests"], 1)
            self.assertEqual(result["engine_mount"], "unverified")
