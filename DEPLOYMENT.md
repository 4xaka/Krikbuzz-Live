# Deployment guide

The submission needs an accessible public GitHub repository and a live HTTPS service with persistent storage. The brief specifies a deadline of 27 December 2026 at 11:59 PM IST and uptime through 31 January 2027. Review the code, customise it and practise explaining it before signing any declaration.

## 1. Prepare a public repository

The ZIP includes the working source and a Git bundle of local development commits. To preserve history, open PowerShell at the extracted folder containing the bundle and run the following. The clone creates a new folder beside the supplied source.

```powershell
git clone .\krikbuzz-history.bundle krikbuzz-repo
Set-Location .\krikbuzz-repo
git remote remove origin
git log --oneline
```

Create an empty public repository called **krikbuzz-live** in your own GitHub account after the competition start. Leave GitHub's optional starter files unchecked. Review the files and changes before pushing. Replace YOUR-USERNAME in the commands.

```powershell
git remote add origin https://github.com/YOUR-USERNAME/krikbuzz-live.git
git status
git push -u origin main
```

If you edited the supplied source folder, copy those changes into the clone and commit them before pushing. The bundle contains the original local author label Krikbuzz Live. Use your own Git identity for your subsequent commits. Keep credentials, databases, test accounts and .env files out of the repository.

## 2. Configure the provider

Use an OpenAI-compatible chat completions endpoint with Bearer authentication. Choose a fast instruct model available to your account that can return short JSON objects. The following is a PowerShell example for [Groq's compatible endpoint](https://console.groq.com/docs/openai). For deployment, put the values in the hosting dashboard. No key goes in JavaScript.

```powershell
$env:LLM_URL="https://api.groq.com/openai/v1/chat/completions"
$env:LLM_MODEL="REPLACE_WITH_AN_AVAILABLE_MODEL_ID"
$env:LLM_API_KEY=[System.Net.NetworkCredential]::new("",(Read-Host "Provider key" -AsSecureString)).Password
.\.venv\Scripts\python.exe server.py
```

There are 25 scheduled deliveries per minute, about **36,000 commentary calls per day** if continuously configured. Allow extra headroom for three recap calls per innings, questions and messages. Check quota, cost and spending limits before enabling the key. Chat text and supported questions may be sent to the provider. Use test data. On a public deployment, apply rate and spend limits upstream, especially for public Ask AI traffic.

Set both ADMIN_EMAIL and ADMIN_PASSWORD to bootstrap an operator for testing. Choose a unique password of at least 12 characters. On each primary startup this replaces the credentials and revokes existing sessions for that email. Use an address you control. Omitting the settings later leaves the stored role intact. The demo starts on its own without an admin.

## 3. Render web service

1. In [Render](https://dashboard.render.com/) choose **New → Web Service**, connect the GitHub repository and select main. Choose the Python runtime with the repository root containing server.py. Use one always-on instance.
2. Build with `python -m pip install -r requirements.txt` and start with `python server.py`. Set the health check path to `/api/health`. The app binds to 0.0.0.0 and reads PORT.
3. Choose a paid instance with a [persistent disk](https://render.com/docs/disks). Mount the disk at `/var/data` and set `DB_PATH=/var/data/krikbuzz.sqlite`. Plan several GB of headroom and monitor usage. Ordinary ephemeral storage loses match history on replacement. Mount only the data directory.
4. Add LLM_URL, LLM_MODEL and LLM_API_KEY and optionally the two admin secrets. Leave REDIS_URL and REPLICA unset. Deploy. Open the HTTPS origin in a private browser. The page selects WSS automatically.
5. Review [web service setup](https://render.com/docs/web-services) and [WebSocket support](https://render.com/docs/websocket) for platform details. Keep the instance funded and running through the evaluation period.

## Docker alternative

On a machine with Docker, build the image and run the container with a persistent named volume. Export the three provider settings first. The Docker image runs a single server as a non-root user.

```bash
docker build -t krikbuzz .
docker run -d --name krikbuzz --restart unless-stopped -p 127.0.0.1:8000:8000 -v krikbuzz-data:/data -e LLM_URL -e LLM_MODEL -e LLM_API_KEY krikbuzz
docker logs krikbuzz
```

For public access put an HTTPS reverse proxy with WebSocket upgrades in front of localhost:8000. Keep /data writable by the container user. Back up the database with SQLite's backup interface and monitor disk capacity.

## Optional two-process Redis setup

This setup is for **one machine** with two server processes sharing one local SQLite file. Use a private Redis service. Install the optional client with `python -m pip install -r requirements-redis.txt`. Run from the same directory in two Linux shells with the virtual environment activated.

```bash
# Primary
REDIS_URL=redis://127.0.0.1:6379 PORT=8000 python server.py
# Second shell
REDIS_URL=redis://127.0.0.1:6379 PORT=8001 REPLICA=1 python server.py
```

Use identical provider settings in both. Open one browser per port, compare sequences, send chat across ports and run the load test against both. Route admin simulation to port 8000. Never start two simulator primaries. A separate host requires a shared transactional database migration. The single-instance Render instructions above do not require Redis.

## 4. Check the public build

- Check /api/health and /api/matches/demo/state. Verify that seq increases after three seconds and survives a restart. Use a recent since value when checking replay.
- Run `python load_test.py https://YOUR-SERVICE` from a machine with a synchronised clock. It should report 300 receipts, zero gaps and a maximum under 1,000 ms.
- In the state JSON, ai=true means credentials were supplied. Confirm actual model use by looking for recent balls with source=model and an Ask AI reply with source=model. Inspect provider logs if these stay on rules. A model timeout during chat returns 503.
- Create a test fan, verify /simulate returns 403 for the fan, try a harmless message and a targeted insult, lock a prediction and wait for its points. Check reconnect, offline scorecard, keyboard navigation and microphone permissions on a phone.
- Verify the public source contains README.md and ARCHITECTURE.md. Enter the public repo and live root URLs in the submission form only when both are ready. The brief says links lock on submission.
