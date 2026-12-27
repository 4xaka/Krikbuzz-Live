# Krikbuzz Live

An India vs Australia match centre. The demo plays back-to-back simulated T10 games under the permanent match ID `demo`. The public page includes a live score, over strip, recent commentary, batting and bowling tables, highlights, predictions, rankings, fan chat and Ask AI.

## Run on Windows

Install Python 3.11 or newer with the Python launcher. Extract the ZIP before starting. Double-click **start-windows.bat** in the project folder or run these commands in PowerShell there.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Keep the terminal open and visit [localhost:8000](http://localhost:8000). Stop with Ctrl+C. Change the port with `$env:PORT="8001"` before starting if 8000 is busy.

## Run on macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

No build step, database service or key is needed for local rules mode. The server creates `data/krikbuzz.sqlite`. Run one server unless using the explicit Redis replica setup. The simulator writes a delivery every 2.4 seconds even without a browser connected.

## Try the demo

1. Open two tabs. Both show the same deliveries. In **Sign in → New here? Create account**, enter a display name, email and password of at least eight characters. Use test data.
2. Select a range and lock it. Once that over starts, the panel advances. Check **Leaderboard** after the predicted over ends. Fan chat requires sign-in. Public viewers can read it.
3. In **Ask AI**, try “Who is the top scorer?”, “How many sixes?” or “What is the current run rate?” Compare with the scorecard. Try “Who will win?” to see a refusal. Voice input appears only if the browser exposes speech recognition.
4. After one online load on localhost or HTTPS, disconnect and reload. The scorecard is available from browser storage with an offline label. Reconnect for replay. The bell enables wicket notifications while a connected page is open. Background Web Push to a closed browser is outside this build.
5. A completed innings appears under **Highlights**. Matches loop and the delivery sequence never resets. Rankings span all demo games.

## Enable the LLM before submission

**Rules mode alone does not demonstrate the mandatory LLM features.** Set the server environment variables in [DEPLOYMENT.md](DEPLOYMENT.md). The app reads process environment values, not a local .env file. With a key and model, the provider chooses supported commentary, classifies supported questions, moderates chat and selects highlights. Untrusted model text is never displayed directly. In rules mode, commentary and answers come from templates and chat uses a limited abuse filter. See [ARCHITECTURE.md](ARCHITECTURE.md) for failure behaviour and scope.

## Tests

From the repository root, use the virtual environment Python. In Windows PowerShell substitute `.\.venv\Scripts\python.exe` for `python`.

```bash
python -m unittest discover -s tests -v
python load_test.py
```

The tests use isolated databases and a local fake model endpoint. One test deliberately returns fabricated commentary, so a model warning is expected. The load test starts a temporary server and checks 50 real WebSocket clients over six deliveries, with a one-second limit. Run `python load_test.py https://YOUR-SERVICE` against your own deployment with synchronised clocks.

Optional client checks use Node.js 22+ for the in-memory smoke test, or Playwright Chromium for a real browser. The latter creates an isolated local database and test account.

```bash
node tests/client_smoke.cjs
python -m pip install playwright
python -m playwright install chromium
python browser_smoke.py
```

## HTTP and WebSocket contract

JSON bodies use Content-Type application/json. For authenticated routes send `Authorization: Bearer TOKEN`. Error bodies contain an `error` string.

| Route | Request and result |
| --- | --- |
| GET /api/health | Returns {"status":"ok"} |
| POST /api/auth/signup | email, password, name → token, user. Public signups always have the fan role. |
| POST /api/auth/login | email, password → token, user |
| POST /api/auth/logout | Revoke the presented token |
| GET /api/matches | matches array with match state and current prediction window |
| GET /api/matches/demo/state | Initial state, recent 50 balls, chat, leaderboard, highlights and model configuration flag |
| GET /api/matches/demo/balls?since=8 | balls array containing every delivery strictly after 8 in order |
| WS /ws?matchId=demo&since=8 | Replay followed by live frames. Add sync=1 to request a snapshot after replay. |
| POST /api/matches/demo/predictions | Fan token and {"innings":1,"over":2,"bucket":"6-10"}. Optional game prevents stale submissions. Use the current window values. |
| GET /api/matches/demo/predictions | Signed-in user's recent picks |
| GET /api/matches/demo/leaderboard | leaderboard array with id, name, correct, played and points |
| POST /api/matches/demo/chat | Fan token and {"text":"Great shot!"}. 422 for abuse, 429 after five accepted messages within ten seconds. |
| GET /api/matches/demo/chat | Last 50 messages |
| POST /api/matches/demo/ask | {"question":"Who is the top scorer?"} → answer, seq, source |
| POST /api/matches/demo/simulate | Admin token. Commit an additional delivery immediately. |

Overs and innings use one-based integer keys. The scoreboard uses completed overs plus legal deliveries, so the sixth ball of over 2 is displayed as 2.0 on the scoreboard and 1.6 in the feed. Choose exactly one of `0-5`, `6-10`, `11+`. Missing credentials return 401, insufficient role 403, invalid input 400, unknown match 404 and locked or duplicate predictions 409.

## Project map

- [ARCHITECTURE.md](ARCHITECTURE.md) explains state transitions, ordering, model guardrails and scaling.
- [DEPLOYMENT.md](DEPLOYMENT.md) covers GitHub, Render, Docker, credentials and hosted checks.
- [WALKTHROUGH.md](WALKTHROUGH.md) contains a rehearsal and a three-line application draft.
- Inter font subsets are distributed with their [SIL Open Font License](static/OFL.txt). The stadium backdrop was generated for this project. All players' scores and results are simulated.
