import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from cryptrading import bridge

LAN = "10.20.30.40"
TAIL = "100.70.0.10"
TAGS = {"models":[{"name":bridge.MODEL},{"name":"local:7b"},{"name":"some:cloud"},
                  {"name":"remote:1","remote_host":"https://example.org"}]}


@patch.dict(os.environ, OLLAMA_LAN_IP=LAN, OLLAMA_TAIL_IP=TAIL)
class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.api = self.enterContext(patch("cryptrading.bridge.api",return_value=TAGS))
        self.settings = dict(enabled=True, lan=LAN, tail=TAIL, model="local:7b")

    @patch.dict(os.environ, OLLAMA_LAN_IP="", OLLAMA_TAIL_IP="", CRYPTRADING_ROUTER_DIR="/router")
    def test_fresh_server_without_local_model(self):
        self.assertFalse(bridge.status(self.root)["enabled"])
        bridge.refresh(self.root)
        self.api.assert_not_called()
        bridge.refresh(self.root, self.settings | {"lan": ""})
        self.assertTrue(bridge.status(self.root)["preferred"])

    def test_only_local_models(self):
        bridge.refresh(self.root)
        self.api.assert_called_once_with(LAN)
        self.assertEqual(bridge.status(self.root)["models"], [bridge.MODEL,"local:7b"])
        with self.assertRaises(ValueError):
            bridge.refresh(self.root, self.settings | dict(model="unlisted"))
        self.assertEqual(bridge.status(self.root)["model"],bridge.MODEL)

    def test_fallback_and_recovery(self):
        self.api.side_effect=[TimeoutError(),TAGS]
        bridge.refresh(self.root,self.settings)
        self.assertEqual(bridge.status(self.root)["host"],TAIL)
        self.api.side_effect=TimeoutError()
        self.assertIsNone(bridge.ask(["test"],["SOL"],self.root))
        bridge.refresh(self.root)
        self.assertFalse(bridge.status(self.root)["preferred"])
        self.api.side_effect=None
        bridge.refresh(self.root)
        state=bridge.status(self.root)
        self.assertEqual(state["model"],"local:7b")
        self.assertEqual(state["host"],LAN)
        self.assertTrue(state["preferred"])

    def test_ask_selected_model_and_disable(self):
        bridge.refresh(self.root,self.settings)
        answer=dict(assets=["SOL"],tone="negative",impact="high",hours=3)
        with patch("cryptrading.bridge.classify",return_value=[answer]) as call:
            self.api.side_effect=[TimeoutError(),TAGS]
            self.assertEqual(bridge.ask(["test"],["SOL"],self.root),[(["SOL"],"negative","high",3)])
            call.assert_called_once_with(TAIL,["test"],["SOL"],"local:7b")
            self.api.side_effect=None
            call.return_value=[{}]
            self.assertIsNone(bridge.ask(["test"],["SOL"],self.root))
        bridge.refresh(self.root,self.settings | dict(enabled=False))
        self.api.reset_mock()
        self.assertIsNone(bridge.ask(["test"],["SOL"],self.root))
        self.api.assert_not_called()

    def test_restrict_addresses(self):
        for pair in [("",""),("127.0.0.1",""),("169.254.169.254",""),
                     ("8.8.8.8",TAIL),("host:123",""),(LAN,"192.168.1.2")]:
            with self.assertRaises(ValueError):
                bridge.probe(*pair)
        self.api.assert_not_called()
        self.assertEqual(len(bridge.probe(LAN,TAIL,both=True)),2)

    def test_tailnet_dns_restricted_and_pinned(self):
        for name in ["inference","inference.example.ts.net"]:
            with patch("socket.gethostbyname",return_value=TAIL):
                self.assertIn(name,bridge.probe("",name))
                self.api.assert_called_with(TAIL)
            self.api.reset_mock()
            for ip in [LAN,"127.0.0.1","1.1.1.1","169.254.169.254"]:
                with patch("socket.gethostbyname",return_value=ip):
                    self.assertIsNone(bridge.probe("",name)[name])
            self.api.assert_not_called()
        for bad in ["https://inference","user@host","host:11434","a..b","127.1"]:
            with self.assertRaises(ValueError):
                bridge.probe("",bad)
