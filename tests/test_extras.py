import asyncio
import os
import unittest
from unittest.mock import patch, AsyncMock
from aiohttp.test_utils import TestServer, TestClient
from intelligence import Model
from server import create_app, recap, enrich
from storage import Store
from hub import Hub


class Extras(unittest.IsolatedAsyncioTestCase):
    async def test_ai_highlights_and_patch(self):
        with patch.dict(os.environ,{"LLM_API_KEY":"","ADMIN_EMAIL":"","REDIS_URL":"","REPLICA":""}):
            app = create_app(":memory:",interval=0)
            async with TestClient(TestServer(app)) as c:
                db = app["store"]
                model = app["model"]
                b,_ = db.tick("4")
                async with c.ws_connect("/ws?matchId=demo&since=1") as ws:
                    model.comment = AsyncMock(return_value="A boundary for four.")
                    await enrich(app,b)
                    self.assertEqual((await ws.receive_json(timeout=1))["type"],"commentary")
                    self.assertEqual(db.balls(0)[0]["source"],"model")
                    for _ in range(59):
                        db.tick("1")
                    async def first(task,events,choices):
                        return choices[0]
                    model.choose = first
                    await recap(app,db.summaries()[0])
                    msg = await ws.receive_json(timeout=1)
                    self.assertEqual(msg["summary"]["source"],"model")
                    self.assertEqual(len(msg["summary"]["highlights"]),3)
                    self.assertIn("A boundary for four.",msg["summary"]["highlights"][0])

    async def test_missing_ai_verdict_fails_closed(self):
        m = Model(None)
        m.enabled=True
        m.choose=AsyncMock(return_value=None)
        self.assertIsNone(await m.moderate("Great shot"))

    async def test_redis_message_routing_with_fake_bus(self):
        # Exercise the relay logic independently of any installed Redis daemon.
        class Bus:
            def __init__(self):
                self.q=asyncio.Queue()
            def pubsub(self):
                return self
            async def __aenter__(self):
                return self
            async def __aexit__(self,*args):
                pass
            async def subscribe(self, channel):
                self.channel=channel
            async def listen(self):
                while True:
                    yield {"type":"message","data":await self.q.get()}
            async def publish(self,channel,data):
                await self.q.put(data)
        a,b=Hub(None),Hub(None)
        a.redis=b.redis=Bus()
        queue=asyncio.Queue()
        b.clients[object()]=queue
        task=asyncio.create_task(b.relay())
        try:
            await a.publish(dict(type="ball",seq=8))
            seq,_=await asyncio.wait_for(queue.get(),1)
            self.assertEqual(seq,8)
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
