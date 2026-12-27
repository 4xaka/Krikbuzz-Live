"""WebSocket catch-up, bounded live queues and optional same-host Redis fan-out."""
import asyncio
import json
import logging
import os
from contextlib import suppress

from aiohttp import web

from storage import Problem


def since_value(request, default=0):
    raw = request.query.get("since", str(default))
    if not raw.isascii() or not raw.isdigit() or len(raw)>18:
        raise Problem(400, "since must be a non-negative integer.")
    return int(raw)


def snapshot(s):
    from cricket import window
    return dict(state=s, window=window(s))


class Hub:
    def __init__(self, store):
        self.store = store
        self.clients = {}
        self.redis = None
        self.channel = os.getenv("REDIS_CHANNEL","krikbuzz:demo")
        self.closed = False
        self.origin = os.urandom(8).hex()

    def local(self, event):
        encoded = json.dumps(event, separators=(",",":"))
        for ws, queue in list(self.clients.items()):
            try:
                queue.put_nowait((event.get("seq",0) if event["type"]=="ball" else 0,encoded))
            except asyncio.QueueFull:
                self.clients.pop(ws, None)
                asyncio.create_task(ws.close(code=1013,message=b"Reconnect with since"))

    async def publish(self, event):
        self.local(event)
        if self.redis:
            try:
                async with asyncio.timeout(.3):
                    await self.redis.publish(self.channel,json.dumps([self.origin,event]))
            except Exception:
                logging.exception("Redis unavailable, primary clients still receive live updates")

    async def relay(self):
        # One primary writes and publishes. Replica processes use the same local SQLite file.
        while not self.closed:
            try:
                async with self.redis.pubsub() as sub:
                    await sub.subscribe(self.channel)
                    async for m in sub.listen():
                        if m["type"] == "message":
                            sender, event = json.loads(m["data"])
                            if sender != self.origin:
                                self.local(event)
            except Exception:
                logging.exception("Subscription lost")
            # Force clients to resume from durable seq after a pub/sub interruption.
            await self.disconnect()
            await asyncio.sleep(1)

    async def disconnect(self):
        await asyncio.gather(*(ws.close(code=1001) for ws in list(self.clients)),return_exceptions=True)

    async def stream(self, request):
        if request.query.get("matchId") != "demo":
            raise Problem(404,"Unknown match.")
        since = since_value(request)
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=2048)
        await ws.prepare(request)
        # No await between registration and high-water read. Later deliveries wait in this queue.
        queue = asyncio.Queue(maxsize=512)
        self.clients[ws] = queue
        state = self.store.state()
        high = state["seq"]
        # A client can outlive a non-persistent deployment and present a seq
        # from a newer database. The sync frame below lets it replace that
        # stale local state with this server's authoritative snapshot.
        since = min(since, high)

        async def write():
            cursor = since
            try:
                while cursor < high:
                    batch = self.store.balls(cursor,high,128)
                    if not batch:
                        break
                    for b in batch:
                        await ws.send_json(b)
                        cursor = b["seq"]
                    await asyncio.sleep(0)
                if request.query.get("sync") == "1":
                    await ws.send_json(dict(type="sync", **snapshot(state),
                        chat=self.store.messages(), leaderboard=self.store.board(),summaries=self.store.summaries()))
                while True:
                    seq, encoded = await queue.get()
                    if seq and seq <= cursor:
                        continue
                    if seq and seq != cursor+1:
                        # A lost publication is recoverable even if Redis reconnects silently.
                        for b in self.store.balls(cursor,seq-1):
                            await ws.send_json(b)
                    await ws.send_str(encoded)
                    if seq:
                        cursor = seq
            except (ConnectionError, RuntimeError):
                pass
            finally:
                await ws.close()

        writer = asyncio.create_task(write())
        try:
            async for _ in ws:
                pass
        finally:
            self.clients.pop(ws,None)
            writer.cancel()
            with suppress(asyncio.CancelledError):
                await writer
        return ws
