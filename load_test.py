"""Run against an isolated local server, or pass your own deployed origin."""
import asyncio
import sys
import tempfile
import os
from unittest.mock import patch
import time
from aiohttp import ClientSession
from aiohttp.test_utils import TestServer
from server import create_app


async def measure(origin):
    async with ClientSession() as c:
        async with c.get(origin+'/api/matches/demo/state') as r:
            r.raise_for_status()
            start=(await r.json())["state"]["seq"]
        url=origin.replace('http','ws',1)+f'/ws?matchId=demo&since={start}&sync=1'
        sockets=await asyncio.gather(*(c.ws_connect(url) for _ in range(50)))
        async def synced(ws):
            while True:
                frame=await ws.receive_json(timeout=10)
                if frame["type"]=="sync":
                    return frame["state"]["seq"]
        high=max(await asyncio.gather(*(synced(ws) for ws in sockets)))
        async def listen(ws):
            delays=[]
            while len(delays)<6:
                b=await ws.receive_json(timeout=5)
                if b["type"]!="ball" or b["seq"]<=high:
                    continue
                assert b["seq"]==high+len(delays)+1, "gap or duplicate"
                delays.append(time.time()*1000-b["ts"])
            return delays
        rows=await asyncio.gather(*(listen(ws) for ws in sockets))
        await asyncio.gather(*(ws.close() for ws in sockets))
        values=sorted(v for row in rows for v in row)
        print(f"50 clients x 6 balls = {len(values)} receipts, no gaps or duplicates")
        print(f"p95 {values[284]:.1f} ms, max {values[-1]:.1f} ms")
        assert min(values)>=-5 and max(values)<1000, "check server/client clock sync and latency"


async def main():
    if len(sys.argv)>1:
        await measure(sys.argv[1].rstrip('/'))
    else:
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,dict(
                LLM_API_KEY='',ADMIN_EMAIL='',REDIS_URL='',REPLICA='')):
            async with TestServer(create_app(folder+'/test.sqlite')) as server:
                await measure(str(server.make_url('/')).rstrip('/'))


if __name__=="__main__":
    asyncio.run(main())
