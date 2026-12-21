import asyncio
import json
import logging
import os
from pathlib import Path

from aiohttp import web, ClientSession

import auth
import cricket
from hub import Hub, since_value, snapshot
from intelligence import Model, line
from storage import Store, Problem

STATIC = Path(__file__).parent / "static"


@web.middleware
async def errors(request, handler):
    try:
        if request.match_info.get("id","demo") != "demo":
            raise Problem(404, "Unknown match.")
        response = await handler(request)
    except Problem as err:
        response = web.json_response({"error":err.message},status=err.status)
    except web.HTTPException as err:
        response = web.json_response({"error":err.reason},status=err.status)
    if not response.prepared:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = ("default-src 'self'; connect-src 'self' ws: wss:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        response.headers["Cache-Control"] = "no-store" if request.path.startswith("/api") else "no-cache"
    return response


async def body(request):
    try:
        data = await request.json()
    except (ValueError,UnicodeError):
        raise Problem(400, "Expected JSON.")
    if not isinstance(data,dict):
        raise Problem(400, "Expected a JSON object.")
    return data


def field(data, key, size):
    value = data.get(key)
    if not isinstance(value,str) or not 1<=len(value.strip())<=size:
        raise Problem(400, f"Enter 1–{size} characters.")
    return value.strip()


async def auth_route(request):
    app = request.app
    action = request.match_info["action"]
    if action=="logout":
        auth.current_user(request)
        app["store"].db.execute("DELETE FROM sessions WHERE token=?",
                                (auth.token_hash(request.headers["Authorization"][7:]),))
        return web.json_response({"ok":True})
    return web.json_response(await auth.authenticate(app,await body(request),action=="signup"))


async def read(request):
    store = request.app["store"]
    action = request.match_info.get("action")
    if action == "health":
        return web.json_response({"status":"ok"})
    if action == "balls":
        since = since_value(request)
        high = store.state()["seq"]
        if high-since < 1000:
            return web.json_response({"balls":store.balls(since,high)})
        res = web.StreamResponse(headers={"Content-Type":"application/json","Cache-Control":"no-store"})
        await res.prepare(request)
        await res.write(b'{"balls":[')
        comma = b""
        while since < high:
            batch = store.balls(since,high,256)
            await res.write(comma+json.dumps(batch)[1:-1].encode())
            comma = b","
            since = batch[-1]["seq"]
            await asyncio.sleep(0)
        await res.write(b"]}")
        return res
    if action=="leaderboard":
        return web.json_response({"leaderboard":store.board()})
    if action=="chat":
        return web.json_response({"chat":store.messages()})
    if action=="predictions":
        return web.json_response({"predictions":store.picks(auth.current_user(request)["id"])})
    s = store.state()
    match = dict(id="demo", teams=cricket.TEAMS, overs=cricket.OVERS, status="live", **snapshot(s))
    if action=="matches":
        return web.json_response({"matches":[match]})
    return web.json_response(dict(match, balls=store.balls(max(0,s["seq"]-50),s["seq"]),
        leaderboard=store.board(),chat=store.messages(),summaries=store.summaries(),
        ai=request.app["model"].enabled))


def background(app, coro):
    task = asyncio.create_task(coro)
    app["tasks"].add(task)
    task.add_done_callback(app["tasks"].discard)


async def enrich(app, ball):
    phrase = await app["model"].comment(ball)
    if phrase:
        b = dict(ball,commentary=line(ball,phrase),source="model")
        app["store"].db.execute("UPDATE balls SET payload=? WHERE seq=?", (json.dumps(b),b["seq"]))
        await app["hub"].publish(dict(type="commentary",seq=b["seq"],commentary=b["commentary"]))


async def recap(app, summary):
    rows = app["store"].db.execute("SELECT payload FROM balls WHERE game=? AND innings=? ORDER BY seq",
                                   (summary["game"],summary["innings"]))
    clips = await app["model"].summary([json.loads(row[0]) for row in rows])
    if clips:
        updated = dict(summary,highlights=clips,heading="AI innings highlights",source="model")
        app["store"].save_summary(updated)
        await app["hub"].publish(dict(type="summary",summary=updated))


async def tick(app):
    async with app["ticks"]:
        b, s = app["store"].tick()
        await app["hub"].publish(dict(b,**snapshot(s)))
        if app["model"].enabled:
            background(app,enrich(app,b))
        if b["complete"] or b["ended"]:
            await app["hub"].publish(dict(type="leaderboard",leaderboard=app["store"].board()))
        if b["ended"]:
            summary = app["store"].summaries()[0]
            await app["hub"].publish(dict(type="summary",summary=summary))
            if app["model"].enabled:
                background(app,recap(app,summary))
        return b


async def write(request):
    app = request.app
    store = app["store"]
    action = request.match_info["action"]
    if action=="ask":
        question = field(await body(request),"question",240)
        s = store.state()
        last = store.balls(max(0,s["seq"]-1),s["seq"])
        answer, source = await app["model"].answer(question,s,last[0] if last else None)
        return web.json_response(dict(answer=answer,seq=s["seq"],source=source))
    user = auth.current_user(request)
    if action=="simulate":
        if user["role"]!="admin":
            raise Problem(403,"Admin access required.")
        if app["replica"]:
            raise Problem(409,"Use the primary for simulation.")
        return web.json_response(await tick(app))
    data = await body(request)
    if action=="predictions":
        if type(data.get("innings")) is not int or type(data.get("over")) is not int or data.get("bucket") not in cricket.BUCKETS:
            raise Problem(400, "Use integer innings and over with bucket 0-5, 6-10 or 11+.")
        return web.json_response(store.predict(user["id"],data))
    text = field(data,"text",280)
    store.check_rate(user["id"])
    verdict = await app["model"].moderate(text)
    if verdict is None:
        raise Problem(503, "Moderation is temporarily unavailable. Try again in a moment.")
    if not verdict:
        raise Problem(422, "Message blocked. Keep chat friendly and try again.")
    message = store.chat(user,text)
    await app["hub"].publish(dict(type="chat",message=message))
    return web.json_response(message)


async def loop(app):
    while True:
        started = asyncio.get_running_loop().time()
        try:
            await tick(app)
        except Exception:
            logging.exception("Delivery failed")
        await asyncio.sleep(max(.1, app["interval"] - (asyncio.get_running_loop().time()-started)))


async def lifetime(app):
    hub = app["hub"]
    session = ClientSession()
    app["model"] = Model(session)
    print("Commentary and Q&A:", "LLM configured" if app["model"].enabled else "local rules")
    if not app["replica"]:
        auth.bootstrap(app["store"])
    if os.getenv("REDIS_URL"):
        from redis.asyncio import from_url
        hub.redis = from_url(os.environ["REDIS_URL"],socket_connect_timeout=.2,
                            socket_timeout=None, retry_on_timeout=False)
        background(app,hub.relay())
    elif app["replica"]:
        raise ValueError("Replica requires REDIS_URL")
    if app["interval"] and not app["replica"]:
        background(app,loop(app))
    yield
    for task in list(app["tasks"]):
        task.cancel()
    await asyncio.gather(*app["tasks"],return_exceptions=True)
    if hub.redis:
        await hub.redis.aclose()
    await session.close()
    app["store"].db.close()


async def stop(app):
    app["hub"].closed = True
    await app["hub"].disconnect()


async def assets(request):
    name = request.match_info.get("file","index.html")
    if not (STATIC/name).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(STATIC/name)


def create_app(path=None, interval=2.4):
    app = web.Application(middlewares=[errors],client_max_size=16384)
    store = Store(path or os.getenv("DB_PATH","data/krikbuzz.sqlite"))
    app.update(store=store,hub=Hub(store),tasks=set(),ticks=asyncio.Lock(),hashers=asyncio.Semaphore(2),
               interval=interval,replica=os.getenv("REPLICA")=="1")
    app.cleanup_ctx.append(lifetime)
    app.on_shutdown.append(stop)
    app.router.add_get("/api/{action:health|matches}",read)
    app.router.add_post("/api/auth/{action:signup|login|logout}",auth_route)
    base = "/api/matches/{id}/"
    app.router.add_get(base+"{action:balls|leaderboard|state|predictions|chat}",read)
    app.router.add_post(base+"{action:predictions|chat|ask|simulate}",write)
    app.router.add_get("/ws",app["hub"].stream)
    app.router.add_get("/",assets)
    app.router.add_get(r"/{file:[a-zA-Z0-9_.-]+}",assets)
    return app


if __name__=="__main__":
    web.run_app(create_app(),host="0.0.0.0",port=int(os.getenv("PORT","8000")))
