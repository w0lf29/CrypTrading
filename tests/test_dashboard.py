"""L'API de pilotage est testée en mémoire, sans réseau ni serveur Ollama."""

import io
import json
import signal
import time
import unittest
from contextlib import closing, redirect_stdout
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from cryptrading import campaign, monitor
from tests.markets import MARKETS
from cryptrading.dashboard import Control, make_app
from cryptrading.engine import PAIRS, Quote, Settings
from cryptrading.experiment import experiment
from cryptrading.ml import Options
from cryptrading.tailnet import Tailnet
from tests.test_ai import T, UP, model


class DashboardTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name)
        self.control = Control(data, Path("tests/prudent.toml"), Path("tests/providers.toml"))
        self.root = data / "ai"
        model().save(self.root / "model.json")
        origin = "http://127.0.0.1:8765"
        client = httpx.AsyncClient(base_url=origin,
                                  transport=httpx.ASGITransport(app=make_app(self.control, 8765)))
        self.client = await self.enterAsyncContext(client)
        self.control.admin.sessions["test-browser"] = time.monotonic()+3600
        client.cookies.set("ct_session", "test-browser")
        state = (await client.get("/api/state")).json()
        self.assertFalse(state["sessions"])
        self.assertFalse(state["active"])
        self.headers = {"origin": origin, "x-ct-token": state["token"]}
        self.payload = dict(name="test", strategy="cassure", risk=dict(
            capital=1200, max_eur=1000, profile="modere", trade_pct=.5, total_risk_pct=1,
            exposure_pct=40, asset_pct=20, stop_pct=4, daily_pct=2, drawdown_pct=8))

    async def create(self):
        resp = await self.client.post("/api/sessions", headers=self.headers, json=self.payload)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["key"], "test/cassure")

    async def command(self, action):
        return await self.client.post("/api/command", headers=self.headers,
                                      json=dict(key="test/cassure", action=action))

    async def test_custom_markets(self):
        import asyncio
        def prepare(path,currency,symbols,mode,progress):
            self.assertEqual(currency,"USD")
            model().save(path/"model.json")
            (path/"validation.json").write_text("{}")
            (path/"selection.json").write_text(json.dumps(dict(mode=mode,markets={
                s+"/USD":{"code":s+"USD"} for s in symbols})))
            for sym in symbols:
                (path/(sym+"USD_60.parquet")).touch()
        with patch("cryptrading.universe.prepare_selection",side_effect=prepare):
            for mode,symbols in [("multi",["SOL"]),("duo",["BTC","ETH"])]:
                resp=await self.client.post("/api/sessions",headers=self.headers,
                     json=self.payload|dict(mode=mode,currency="USD",symbols=symbols))
                job=resp.json()["job"]
                for _ in range(100):
                    result=(await self.client.get("/api/preparation/"+job)).json()
                    if "progress" not in result:
                        break
                    await asyncio.sleep(.01)
                state=self.control.state(result["key"])
                self.assertEqual(state["mode"],mode)
                self.assertEqual(state["currency"],"USD")
                self.assertEqual(state["pairs"],[s+"/USD" for s in symbols])
                self.assertEqual(len(state["portfolios"]),5)
            for symbols in [[],["SOL","SOL"],["../BTC"],["BTC/USD"]]:
                resp=await self.client.post("/api/sessions",headers=self.headers,
                     json=self.payload|dict(mode="multi",currency="USD",symbols=symbols))
                self.assertEqual(resp.status_code,422)

    async def test_local_only(self):
        self.assertEqual((await self.client.get("/", headers={"host": "other.example"})).status_code, 403)
        for headers in ({}, self.headers | {"origin": "http://other.example"},
                        self.headers | {"x-ct-token": "wrong"}):
            resp = await self.client.post("/api/sessions", json=self.payload, headers=headers)
            self.assertEqual(resp.status_code, 403)
        self.assertFalse(self.control.sessions())
        self.assertEqual((await self.client.get("/api/state?key=../bad")).status_code, 404)
        self.assertEqual((await self.client.get("/static/../config.toml")).status_code, 404)
        self.assertEqual((await self.client.get("/")).status_code, 200)

    @patch("cryptrading.tailnet.status")
    async def test_tailnet_access(self, status):
        status.return_value = {
            "Self": dict(UserID=7, DNSName="node.example.ts.net.", TailscaleIPs=["100.70.0.1"]),
            "Peer": {
                "phone": dict(UserID=7, TailscaleIPs=["100.70.0.2"]),
                "other": dict(UserID=8, TailscaleIPs=["100.70.0.3"]),
                "tagged": dict(UserID=7, TailscaleIPs=["100.70.0.4"], Tags=["tag:test"]),
            },
        }
        net = Tailnet(8765)
        app = make_app(self.control, 8765, net)
        origin = "http://node.example.ts.net:8765"
        self.assertEqual((await self.client.get(origin + "/")).status_code, 403)
        for ip in ("100.70.0.3", "100.70.0.4", "192.168.1.3"):
            transport = httpx.ASGITransport(app=app, client=(ip, 1234))
            async with httpx.AsyncClient(transport=transport, base_url=origin, cookies={"ct_session":"test-browser"}) as client:
                for host in ("127.0.0.1:8765", "node:8765"):
                    response = await client.get("/api/state", headers={
                        "host": host, "x-forwarded-for": "100.70.0.2"})
                    self.assertEqual(response.status_code, 403)
        transport = httpx.ASGITransport(app=app, client=("100.70.0.2", 1234))
        async with httpx.AsyncClient(transport=transport, base_url=origin, cookies={"ct_session":"test-browser"}) as client:
            for url in ("/api/state", "http://100.70.0.1:8765/", "http://node:8765/static/logo.svg"):
                self.assertEqual((await client.get(url)).status_code, 200)
            valid = self.headers | {"origin": origin}
            for headers in (self.headers, valid | {"x-ct-token": "wrong"}):
                response = await client.post("/api/sessions", headers=headers, json=self.payload)
                self.assertEqual(response.status_code, 403)
            response = await client.post("/api/sessions", headers=valid, json=self.payload)
            self.assertEqual(response.status_code, 200)
            net.expires = 0
            status.side_effect = ValueError("Tailscale indisponible")
            self.assertEqual((await client.get("/api/state")).status_code, 403)

    async def test_settings_isolated_and_validated(self):
        for req in (self.payload | {"name": "../x"}, self.payload | {"strategy": "real"},
                    self.payload | {"risk": self.payload["risk"] | {"trade_pct": -1}}):
            resp = await self.client.post("/api/sessions", headers=self.headers, json=req)
            self.assertEqual(resp.status_code, 422)
        await self.create()
        duplicate = await self.client.post("/api/sessions", headers=self.headers, json=self.payload)
        self.assertEqual(duplicate.status_code, 409)
        state = (await self.client.get("/api/state")).json()
        self.assertEqual(len(state["portfolios"]), 5)
        for p in state["portfolios"]:
            self.assertEqual(D(p["equity"]), 1200)
            self.assertEqual(p["settings"]["profile"], "modere")
        self.assertEqual(Settings.load(Path("tests/prudent.toml")).capital, 1000)
        self.assertFalse(state["active"])
        self.assertEqual((await self.client.get("/api/market")).json()["BTC/EUR"], [])

    async def test_pause_resume_and_stops(self):
        await self.create()
        folder = self.root / "test" / "cassure"
        cfg = Settings.load(folder / "risque.toml")
        opts = Options.load(Path("tests/providers.toml"))
        rules = MARKETS
        points = dict.fromkeys(PAIRS, UP)
        def prices(now, bid):
            return dict.fromkeys(PAIRS, Quote(D(bid), D(bid+1), now))

        with experiment(cfg, opts, "cassure", root=self.root, session="test") as group, redirect_stdout(io.StringIO()):
            self.assertTrue((await self.client.get("/api/state")).json()["active"])
            self.assertEqual((await self.command("stop")).status_code, 409)
            await self.command("pause")
            group.update(T, prices(T, 2000), rules, points, hour=T)
            state = (await self.client.get("/api/state")).json()
            self.assertTrue(state["paused"])
            self.assertEqual(state["portfolios"][0]["decisions"][0]["detail"]["BTC/EUR"]["blocked"],
                             "pause manuelle")
            self.assertFalse(any(p["positions"] for p in state["portfolios"]))
            await self.command("resume")
            group.update(T+3600, prices(T+3600, 2000), rules, points, hour=T+3600)
            self.assertTrue(group.sims["référence"].state["positions"])
            await self.command("pause")
            events = group.update(T+3603, prices(T+3603, 1500), rules, {})
            self.assertGreater(sum(e[3] == "stop" for e in events), 0)
            self.assertFalse(group.sims["référence"].state["positions"])
            self.assertEqual((await self.client.get("/api/state")).json()["quotes"]["BTC/EUR"]["bid"], "1500")
        logs = [json.loads(line)["action"] for line in (folder / "commandes.jsonl").read_text().splitlines()]
        self.assertEqual(logs, ["create", "pause", "resume", "pause"])

    @patch("cryptrading.dashboard.subprocess.Popen")
    async def test_dashboard_manages_only_its_worker(self, popen):
        await self.create()
        popen.return_value.poll.return_value = None
        self.assertEqual((await self.command("start")).status_code, 200)
        self.assertEqual((await self.command("start")).status_code, 409)
        cmd = popen.call_args.args[0]
        self.assertIn("ai-run", cmd)
        self.assertTrue(cmd[cmd.index("--config")+1].endswith("risque.toml"))
        self.assertEqual((await self.command("stop")).status_code, 200)
        popen.return_value.send_signal.assert_called_once_with(signal.SIGINT)

    @patch("cryptrading.dashboard.subprocess.Popen")
    async def test_duration_from_first_start(self, popen):
        popen.return_value.poll.return_value=None
        self.payload["hours"]=48
        await self.create()
        key="test/cassure"
        folder=self.root/key
        self.assertIsNone(monitor.manual_end(folder))
        with patch("time.time",return_value=T):
            await self.command("start")
            await self.command("pause")
            self.assertEqual(monitor.manual_end(folder),T+48*3600)
            resp=await self.client.post("/api/sessions/duration",headers=self.headers,
                 json=dict(key=key,hours=1,previous_end=T+48*3600))
            self.assertEqual(resp.status_code,200)
            self.assertTrue((folder/"pause").exists())
            self.assertFalse(monitor.manual_expired(folder,T+3599))
            self.assertTrue(monitor.manual_expired(folder,T+3600))
        popen.return_value.poll.return_value=0
        with patch("time.time",return_value=T+3601):
            self.assertEqual((await self.command("start")).status_code,409)
            resp=await self.client.post("/api/sessions/duration",headers=self.headers,
                 json=dict(key=key,hours=None,previous_end=T+3600))
            self.assertEqual(resp.status_code,200)
            self.assertIsNone(monitor.manual_end(folder))
            self.assertEqual(monitor.manual_schedule(folder)["start"],T)

    async def test_campaign_deadline_reloaded_and_finished_locked(self):
        key="phase5/croisement"
        folder=self.root/key
        start=int(time.time())-7200
        old=campaign.prepare(self.root,start)
        async def edit(hours,previous):
            return await self.client.post("/api/sessions/duration",headers=self.headers,
                 json=dict(key=key,hours=hours,previous_end=previous))
        for hours in (None,1):
            self.assertEqual((await edit(hours,old["end"])).status_code,422)
        self.assertEqual((await edit(960,old["end"])).status_code,200)
        self.assertEqual(monitor.end_time(folder,old),start+960*3600)
        self.assertEqual((await edit(24,old["end"])).status_code,409)
        self.assertEqual((await edit(24,start+960*3600)).status_code,200)
        self.assertEqual(monitor.end_time(folder,old),start+86400)
        self.assertEqual(self.control.state(key)["timing"]["seconds"],86400)
        monitor.request_stop(folder)
        self.assertEqual((await edit(48,start+86400)).status_code,409)

    async def test_campaign_stop_is_persistent(self):
        key = "phase5/croisement"
        folder = self.root / key
        now = int(time.time())
        plan = campaign.prepare(self.root, now-30)
        with closing(monitor.open_log(folder)) as log:
            monitor.publish(folder, log, plan, now)
        state = (await self.client.get("/api/state")).json()
        name = state["campaign"]["reports"][0]
        params = dict(key=key, name=name)
        original = await self.client.get("/api/report", params=params)
        self.assertEqual(original.status_code, 200)
        self.assertEqual(original.headers["Content-Language"], "fr")
        self.assertIn("Simulation uniquement", original.text)
        translated = await self.client.get("/api/report", params={**params, "lang": "en"})
        self.assertEqual(translated.status_code, 200)
        self.assertEqual(translated.headers["Content-Language"], "en")
        self.assertIn("Simulation only", translated.text)
        self.assertIn("Incidents and recoveries", translated.text)
        self.assertIn("| reference |", translated.text)
        self.assertIn(" · provisional", translated.text)
        self.assertEqual((folder / "bilans" / f"{name}.md").read_text(), original.text)
        for bad in ["../risque", "../../model", name+".md"]:
            resp = await self.client.get("/api/report", params=dict(key=key, name=bad))
            self.assertEqual(resp.status_code, 404)
        for action, code in [("start",409), ("pause",200), ("resume",200), ("stop",200), ("start",409)]:
            resp = await self.client.post("/api/command", headers=self.headers,
                                          json=dict(key=key, action=action))
            self.assertEqual(resp.status_code, code)
        self.assertTrue((folder / "arret").exists())
        self.assertTrue((await self.client.get("/api/state")).json()["campaign"]["finished"])

    async def test_openai_key_not_exposed_and_session_pinned(self):
        req = self.payload | {"provider": "openai"}
        with patch("cryptrading.openai_provider.api_key", return_value=""):
            fail = await self.client.post("/api/sessions", headers=self.headers, json=req)
            self.assertEqual(fail.status_code, 409)
            self.assertFalse(self.control.sessions())
        with patch("cryptrading.openai_provider.api_key", return_value="test-sentinel"):
            resp = await self.client.post("/api/sessions", headers=self.headers, json=req)
            self.assertEqual(resp.status_code, 200)
            state = await self.client.get("/api/state")
            self.assertEqual(state.json()["provider"], "openai")
            self.assertNotIn("test-sentinel", state.text)
            path = self.root / "test" / "cassure" / "ai.toml"
            self.assertNotIn("test-sentinel", path.read_text())
            self.assertEqual(Options.load(path).provider, "openai")

    async def test_openrouter_session_and_secret(self):
        req = self.payload | {"provider": "openrouter"}
        with patch("cryptrading.openrouter_provider.api_key", return_value=""):
            fail = await self.client.post("/api/sessions", headers=self.headers, json=req)
            self.assertEqual(fail.status_code, 409)
        with patch("cryptrading.openrouter_provider.api_key", return_value="router-sentinel"):
            response = await self.client.post("/api/sessions", headers=self.headers, json=req)
            self.assertEqual(response.status_code, 200)
            state = await self.client.get("/api/state")
            self.assertEqual(state.json()["provider"], "openrouter")
            self.assertTrue(state.json()["openrouter_configured"])
            self.assertNotIn("router-sentinel", state.text)
            path = self.root / "test" / "cassure" / "ai.toml"
            self.assertEqual(Options.load(path).provider, "openrouter")
            self.assertNotIn("router-sentinel", path.read_text())

    async def test_proxy_access(self):
        origin = "https://trading.example.org"
        proxy = "192.168.1.12"
        with patch.dict("os.environ", CRYPTRADING_PROXY_IP=proxy,
                        CRYPTRADING_PROXY_ORIGIN=origin, CRYPTRADING_DOCKER_GATEWAY="172.18.0.1"):
            app = make_app(self.control, 8766, container=True)
        for ip in (proxy, "192.168.1.55", "172.18.0.1", "127.0.0.1"):
            transport = httpx.ASGITransport(app=app, client=(ip, 1234))
            async with httpx.AsyncClient(transport=transport, base_url=origin, cookies={"ct_session":"test-browser"}) as client:
                headers = {"x-forwarded-proto": "https", "x-forwarded-for": proxy,
                           "x-real-ip": "192.168.1.55"}
                local = await client.get("http://127.0.0.1:8766/api/state", headers=headers)
                self.assertEqual(local.status_code, 200 if ip in ("127.0.0.1", "172.18.0.1") else 403)
                response = await client.get("/api/state", headers=headers)
                self.assertEqual(response.status_code, 200 if ip == proxy else 403)
                if ip == proxy:
                    for denied in ("203.0.113.1", "invalid", ""):
                        resp = await client.get("/api/state", headers=headers | {"x-real-ip": denied})
                        self.assertEqual(resp.status_code, 403)
                    self.assertEqual((await client.get("/api/state")).status_code, 403)
                    valid = headers | self.headers | {"origin": origin}
                    for bad in ({"origin": "http://trading.example.org"}, {"x-ct-token": "bad"},
                                {"host": "other.example.org"}, {"x-forwarded-proto": "http"}):
                        result = await client.post("/api/sessions", headers=valid | bad, json=self.payload)
                        self.assertEqual(result.status_code, 403)
                    result = await client.post("/api/sessions", headers=valid, json=self.payload)
                    self.assertEqual(result.status_code, 200)

    @patch("cryptrading.dashboard.subprocess.Popen")
    async def test_parallel_modes(self, popen):
        await self.create()
        seed = self.root / "multidevises/croisement"
        (seed / "history").mkdir(parents=True)
        model().save(seed / "model.json")
        (seed / "selection.json").write_text(json.dumps({"markets":{"SOL/EUR":{"code":"SOLEUR"}}}))
        (seed / "history/SOLEUR_60.parquet").touch()
        resp = await self.client.post("/api/sessions", headers=self.headers,
                                      json=self.payload | dict(mode="multi"))
        self.assertEqual(resp.status_code, 200, resp.text)
        key = resp.json()["key"]
        state = (await self.client.get("/api/state", params=dict(key=key))).json()
        self.assertEqual(state["modes"], {"test/cassure":"duo", key:"multi"})
        self.assertEqual(state["pairs"], ["SOL/EUR"])
        self.assertEqual(len(state["portfolios"]), 5)
        self.assertIsNone(state["campaign"])
        popen.return_value.poll.return_value = None
        self.assertEqual((await self.command("start")).status_code, 200)
        resp = await self.client.post("/api/command", headers=self.headers, json=dict(key=key,action="start"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(popen.call_count, 2)

    async def test_no_legacy_relay(self):
        resp = await self.client.post("/api/mac-relay", headers=self.headers, json={"ready":True})
        self.assertEqual(resp.status_code, 404)
        resp = await self.client.post("/api/ollama", headers={"x-ct-relay":"wrong"}, json={"enabled":True})
        self.assertEqual(resp.status_code, 403)

    async def test_rename_keeps_session_and_data(self):
        await self.create()
        key="test/cassure"
        folder=self.root/key
        before=(folder/"référence.sqlite3").read_bytes()
        async def rename(name, target=key, auth=True):
            return await self.client.post("/api/sessions/rename", headers=self.headers if auth else {},
                                          json=dict(key=target,name=name))
        self.assertEqual((await rename("   ")).status_code,422)
        self.assertEqual((await rename("autre","../test")).status_code,404)
        self.assertEqual((await rename("autre",auth=False)).status_code,403)
        self.assertEqual((await rename("  Été  ·  2026  ")).status_code,200)
        reloaded=Control(self.root.parent,self.control.config,self.control.ai_config)
        self.assertEqual(reloaded.state(key)["names"][key],"Été · 2026")
        self.assertEqual(before,(folder/"référence.sqlite3").read_bytes())
        self.assertEqual((await self.client.post("/api/sessions",headers=self.headers,
            json=self.payload|{"name":"ÉTÉ · 2026"})).status_code,409)
        response=await self.client.post("/api/sessions",headers=self.headers,json=self.payload)
        self.assertEqual(response.status_code,200)
        self.assertNotEqual(response.json()["key"],key)
        self.assertEqual((await rename("test")).status_code,409)

    async def test_rename_campaign(self):
        campaign.prepare(self.root,int(time.time()))
        key="phase5/croisement"
        plan=(self.root/key/"campagne.json").read_bytes()
        response=await self.client.post("/api/sessions/rename",headers=self.headers,
            json=dict(key=key,name="Duo prudent"))
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.control.state(key)["names"][key],"Duo prudent")
        self.assertEqual((self.root/key/"campagne.json").read_bytes(),plan)

    async def test_router_api_never_returns_key(self):
        import os
        from cryptrading import openrouter_provider as provider
        from unittest.mock import patch
        await self.create()
        self.control.options=Options.load(Path("ai.toml"))
        with patch.dict(os.environ,CRYPTRADING_ROUTER_DIR=str(self.root)), patch.object(provider,"get_data",return_value={}):
            payload=dict(key="sk-or-mock-123456",model=provider.ROUTER)
            path="/api/openrouter"
            self.assertEqual((await self.client.post(path,json=payload)).status_code,403)
            resp=await self.client.post(path,json=payload,headers=self.headers)
            self.assertEqual(resp.status_code,200)
            self.assertEqual(provider.api_key(),payload["key"])
            self.assertNotIn(payload["key"],resp.text)
            self.assertNotIn(payload["key"],(await self.client.get("/api/state")).text)
            resp=await self.client.post(path,json=payload|{"model":"test/paid"},headers=self.headers)
            self.assertEqual(resp.status_code,422)
            self.assertNotIn(payload["key"],resp.text)
            self.assertFalse(provider.public_settings("other")["paid"])

    @patch("cryptrading.dashboard.subprocess.Popen")
    async def test_restart_pause_stop_and_archive(self, popen):
        await self.create()
        popen.return_value.poll.return_value = None
        await self.command("pause")
        await self.command("start")
        self.assertEqual((await self.command("archive")).status_code, 409)
        self.control.processes.clear()
        self.control.recover()
        self.assertEqual(popen.call_count, 2)
        self.assertTrue((self.root / "test/cassure/pause").exists())
        await self.command("stop")
        self.control.processes.clear()
        self.control.recover()
        self.assertEqual(popen.call_count, 2)
        self.assertEqual((await self.command("archive")).status_code, 200)
        state = self.control.state("test/cassure")
        self.assertEqual(state["sessions"], [])
        self.assertEqual(state["archived"], ["test/cassure"])
        self.assertEqual((await self.command("start")).status_code, 409)
        await self.command("restore")
        self.assertEqual(self.control.state("")["key"], "test/cassure")
        self.assertEqual(popen.call_count, 2)

    @patch("cryptrading.dashboard.subprocess.Popen")
    async def test_no_recovery_after_expiry(self, popen):
        await self.create()
        folder = self.root / "test/cassure"
        (folder / "reprise").touch()
        monitor.write(folder / "duree.json", json.dumps(dict(start=1, seconds=3600)))
        self.control.recover()
        popen.assert_not_called()
        self.assertFalse((folder / "reprise").exists())

    async def test_impact_matches_only_closed_reference_trades(self):
        import sqlite3
        await self.create()
        folder = self.root / "test/cassure"
        with closing(sqlite3.connect(folder / "référence.sqlite3")) as db, db:
            db.executemany("INSERT INTO journal(ts,pair,action,price,qty,fee) VALUES (?,'BTC/EUR',?,?,'1','1')",
                           [(3601,"achat",100),(3610,"vente",112),(7250,"achat",100),(7260,"vente",95)])
        with closing(sqlite3.connect(folder / "direction.sqlite3")) as db, db:
            detail = json.dumps({"BTC/EUR":{"blocked":"probabilité"}, "ETH/EUR":{"blocked":"pause manuelle"}})
            db.executemany("INSERT INTO decisions(hour,detail) VALUES (?,?)",
                           [(hour,detail) for hour in (3600,7200,10800)])
        row = (await self.client.get("/api/impact?key=test/cassure")).json()[1]
        self.assertEqual((row["matched"],row["vetoes"],row["missed"],row["avoided"]), (2,3,10,7))

    @patch("cryptrading.notifications.send")
    async def test_notifications_private_and_incremental(self, send):
        import sqlite3
        from cryptrading.notifications import poll
        await self.create()
        (self.root / "destinations.json").write_text('{"ntfy":{"url":"https://example.org/private-topic"}}')
        path = self.root / "test/cassure/direction.sqlite3"
        def trade():
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO journal(pair,action,qty,price) VALUES ('BTC/EUR','achat','1','10')")
        trade()
        poll(self.control)
        resp = await self.client.post("/api/notifications", json={"channel":"ntfy"}, headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("private-topic", resp.text)
        poll(self.control)
        send.assert_not_called()
        trade()
        send.side_effect = OSError()
        poll(self.control)
        self.assertTrue((await self.client.get("/api/notifications")).json()["error"])
        send.side_effect = None
        poll(self.control)
        poll(self.control)
        self.assertEqual(send.call_count, 2)
        self.assertIn("BTC/EUR", send.call_args.args[-1])

    async def test_manage_notification_destinations(self):
        path = "/api/notifications"
        targets = {
            "telegram": {"token":"123:dummy_secret", "chat_id":"-123"},
            "discord": {"url":"https://discord.com/api/webhooks/123/dummy_secret"},
            "gotify": {"url":"https://server.example/message", "token":"dummy_secret"},
            "ntfy": {"url":"https://server.example/dummy_secret"},
        }
        async def submit(**data):
            response = await self.client.post(path, headers=self.headers, json=data)
            self.assertNotIn("dummy_secret",response.text)
            return response
        for channel, destination in targets.items():
            response = await submit(channel=channel, destination=destination)
            self.assertEqual(response.status_code,200)
            self.assertIn(channel,response.json()["options"])
        file = self.root / "destinations.json"
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(file.read_text()),targets)
        self.assertNotIn("dummy_secret",(await self.client.get(path)).text)
        for channel, value in [("telegram",{"token":"dummy_secret"}),("discord",{"url":"https://other.example/dummy_secret"}),
                               ("ntfy",{"url":"http://example.org/dummy_secret"}),("gotify",{"url":"https://example.org/message"})]:
            self.assertEqual((await submit(channel=channel,destination=value)).status_code,422)
        self.assertEqual((await submit(channel="dummy_secret")).status_code,422)
        self.assertEqual(json.loads(file.read_text()),targets)
        self.assertEqual((await submit(channel="")).status_code,200)
        self.assertEqual(json.loads(file.read_text()),targets)
        self.assertEqual((await submit(channel="telegram",remove="ntfy")).status_code,200)
        self.assertNotIn("ntfy",json.loads(file.read_text()))
        updated = {"token":"456:dummy_secret","chat_id":"123"}
        self.assertEqual((await submit(channel="telegram",destination=updated)).status_code,200)
        self.assertEqual(json.loads(file.read_text())["telegram"],updated)


    async def test_admin_setup_and_revocation(self):
        self.client.cookies.clear()
        code = self.control.admin.code.read_text()
        secret = "sample password for test"
        headers = {"origin":self.headers["origin"]}
        post = self.client.post
        self.assertEqual((await self.client.get("/health")).status_code,200)
        for url in ("/api/state","/api/backups","/api/sources","/api/notifications","/api/transactions"):
            self.assertEqual((await self.client.get(url)).status_code,401)
        self.assertEqual((await post("/api/auth",json=dict(password=secret,code=code))).status_code,403)
        self.assertEqual((await post("/api/auth",headers=headers,json=dict(password=secret))).status_code,401)
        resp = await post("/api/auth",headers=headers,json=dict(password=secret,code=code))
        self.assertEqual(resp.status_code,200)
        self.assertIn("HttpOnly", resp.headers["set-cookie"])
        self.assertFalse(self.control.admin.code.exists())
        self.assertNotIn(secret,self.control.admin.file.read_text())
        self.assertEqual((await self.client.get("/api/state")).status_code,200)
        token=self.client.cookies.get("ct_session")
        self.assertEqual((await post("/api/logout",headers=self.headers)).status_code,200)
        self.assertFalse(self.control.admin.valid(token))
        self.assertEqual((await post("/api/auth",headers=headers,json=dict(password=secret+"X",code=code))).status_code,401)
        self.assertEqual((await post("/api/auth",headers=headers,json=dict(password=secret))).status_code,200)
        self.control.admin.sessions[self.client.cookies.get("ct_session")] = 0
        self.assertEqual((await self.client.get("/api/state")).status_code,401)

    async def test_login_throttle(self):
        for i in range(7):
            response = await self.client.post("/api/auth",headers=self.headers,json={"password":"bad"})
            self.assertEqual(response.status_code,429 if i==6 else 422)

    async def test_backups_and_csv(self):
        from cryptrading import backups
        import sqlite3, zipfile
        await self.create()
        folder=self.root/"test/cassure"
        with closing(sqlite3.connect(folder/"direction.sqlite3")) as db, db:
            db.execute("INSERT INTO journal(ts,pair,action,price,qty) VALUES (10,'ETH/EUR','achat','10','2')")
        (folder/"suivi.log").write_text("private")
        (folder/"reprise").touch()
        url="/api/backups"
        params={"key":"test/cassure"}
        self.assertIn("ETH/EUR",(await self.client.get("/api/transactions",params=params)).text)
        backups.daily(self.control)
        backups.daily(self.control)
        items=(await self.client.get(url,params=params)).json()["items"]
        self.assertEqual(len(items),1)
        await self.client.post(url+"/policy",headers=self.headers,json=dict(enabled=False,keep=1))
        resp=await self.client.post(url,params=params,headers=self.headers)
        self.assertEqual(resp.status_code,200)
        self.assertEqual(len(backups.files(self.control,"test/cassure")),1)
        query=params|{"name":resp.json()["id"]}
        archive=(await self.client.get(url+"/download",params=query)).content
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            self.assertNotIn("suivi.log",z.namelist())
            self.assertNotIn("reprise",z.namelist())
        for data in (archive[:-1],b"bad"):
            response=await self.client.post(url+"/restore",headers=self.headers,content=data)
            self.assertEqual(response.status_code,422)
        for args in (dict(content=archive),dict(params=query)):
            response=await self.client.post(url+"/restore",headers=self.headers,**args)
            self.assertEqual(response.status_code,200,response.text)
            key=response.json()["key"]
            self.assertNotEqual(key,"test/cassure")
            state=self.control.state(key)
            self.assertTrue(state["paused"])
            self.assertFalse(state["active"])
            self.assertFalse((self.control.selected(key)/"reprise").exists())
            self.assertEqual(state["portfolios"][1]["history"][0]["pair"],"ETH/EUR")
        self.assertEqual(len(self.control.sessions()),3)

    async def test_campaign_restore_is_closed(self):
        from cryptrading import backups
        campaign.prepare(self.root,int(time.time())-600)
        original=campaign.SESSION+"/"+campaign.STRATEGY
        result=backups.restore(self.control,backups.snapshot(self.control,original))
        self.assertTrue(self.control.state(result["key"])["campaign"]["finished"])
        self.assertFalse(self.control.state(original)["campaign"]["finished"])


class DocumentationTests(unittest.TestCase):
    def test_chapters_and_links(self):
        import re
        chapters = {}
        for language in ("fr", "en"):
            identifiers = []
            for name in ("guide", "docker"):
                path = Path(f"docs/{name}.{language}.md")
                text = path.read_text()
                sections = re.findall(r"^## .+\n<!-- chapter: (\w+) -->$", text, re.M)
                self.assertEqual(len(sections), text.count("\n## "), path)
                identifiers.extend(sections)
                for link in re.findall(r"\]\(([^:)]+\.md)\)", text):
                    self.assertTrue((path.parent / link).is_file(), link)
            self.assertEqual(len(set(identifiers)), len(identifiers))
            chapters[language] = identifiers
        self.assertEqual(chapters["fr"], chapters["en"])
        app = Path("dashboard/app.jsx").read_text()
        for topic in re.findall(r"#documentation/(\w+)", app):
            self.assertIn(topic, chapters["fr"])

    def test_literal_translations(self):
        import re
        translations = json.loads(Path("dashboard/en.json").read_text())
        for file in Path("dashboard").glob("*.jsx"):
            for key in re.findall(r'\bt\("([^"]+)"\)', file.read_text()):
                self.assertTrue(translations.get(key.strip()),key)
