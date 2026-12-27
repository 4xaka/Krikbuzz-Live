# Architecture

## One delivery from simulator to phone

1. The aiohttp process in `server.py` starts a 2.4-second loop. A shared asyncio lock serialises the loop with the admin simulation endpoint. `cricket.py` advances a snapshot and returns a delivery. The simulator chooses dots, singles, twos, threes, fours, sixes, wickets, wides and no-balls. Wides and no-balls add one extra each. The simplified simulator omits byes, run-outs, and additional runs off extras.
2. `Store.tick` in `storage.py` holds a SQLite BEGIN IMMEDIATE transaction for the read, change and commit. It saves the delivery with its sequence, the latest scorecard, any prediction points and a provisional innings recap. The database uses WAL mode. No HTTP calls are made inside this transaction.
3. `Hub.publish` in `hub.py` serialises a live ball once and enqueues it for each socket. A separate writer per socket handles actual sends. A slow client with 512 pending events is disconnected and can recover by sequence. The UI displays the provisional commentary immediately.
4. When configured, `enrich` runs separately and updates the stored commentary for the same seq. A commentary patch updates the line on screen without adding another ball. Chat, summary and leaderboard frames have distinct types. Consumers count only type=ball.
5. `static/app.js` renders the supplied snapshot and retains 50 recent deliveries for the visible feed. Each new game increments game and resets innings to 1. The delivery seq increases across innings, games and process restarts.

The persistent tables are users, sessions, current, balls, predictions, chat and summaries. This service hosts one match stream called demo. Unknown match IDs return 404. The game column separates individual simulated fixtures inside that stream.

## Why reconnects preserve order

Suppose a fan has seen 120 and the server has reached 124. The browser connects with since=120. The server registers the socket queue and reads the current high-water sequence before yielding control. Its only writer sends 121 through 124 from SQLite in ascending pages of 128. If 125 arrives during that replay it waits in the queue. The writer drains live events after the replay and discards duplicate sequences. A sequence gap in a live publication triggers a database read of the missing interval.

The UI requests sync=1 to receive the captured full state after replay. Compact historical balls omit the full scoreboard to save space. The app refreshes chat, rankings and highlights at sync. On first load GET state supplies a recent snapshot and the socket starts at that snapshot's sequence. A reload while offline reads the saved public scorecard. An offline label remains until sync. The service worker caches only listed static assets. The app saves the scorecard separately from authentication.

If a browser presents a sequence ahead of the server (for example, after an ephemeral database reset), the hub caps replay at its durable high-water mark and sends an authoritative sync snapshot. The client discards its newer local state, fetches the current state and reconnects from that sequence.

If the process dies after commit and before publishing, reconnecting clients still find the delivery in SQLite. A client sending since=0 requests the entire history. The REST endpoint streams large ranges rather than loading the whole log at once.

## Cricket and prediction invariants

- Legal balls determine overs. At 17 legal balls the display is 2.5. The rate is runs × 6 / 17, never runs / 2.5.
- Odd legal runs swap the strike. Six legal balls swap ends. A no-ball sets a free hit which survives further illegal deliveries. An innings ends at 60 legal deliveries, ten wickets or a successful chase.
- The allowed window is the earliest unstarted over. As soon as overBalls contains an event, even a wide, that over is closed. During the first innings' final over, fans can pick the first over of the chase. The second innings' final over has no future window until the new game.
- The prediction endpoint rechecks the window under a write transaction. The primary key is (user, game, innings, over). Two tabs racing cannot both succeed. A correct bucket scores 10, a neighbour 3, and a distance of two scores 0. A shortened final over is scored at innings end. Unplayed picks remain NULL and do not affect ranking.
- The top 100 leaderboard aggregates settled picks, ordered by points, exact answers and user ID. The UI receives the updated list after each over.

## Identity, moderation and data boundaries

The public signup handler writes role=fan regardless of the body. Passwords are salted and hashed with scrypt on worker threads with at most two concurrent hashes. Random opaque bearer tokens expire after seven days. Only token hashes are stored on the server. Each protected route resolves the current database role. Logout deletes that session. The browser keeps the token in localStorage, so script injection remains a risk. The client escapes user content and the server sets a content security policy.

Chat checks the number of accepted messages for that user over a rolling ten seconds before moderation and again inside the insert transaction. This closes the race between simultaneous moderation calls. A local filter handles common English and Hindi abuse. Configured LLM moderation reviews remaining messages. Blocked content returns 422 and never enters storage or the socket stream. If configured moderation is unavailable, the service returns 503. Rules-only moderation has limited vocabulary. There is no claim of perfect abuse detection.

## Grounded model integration

`intelligence.py` sends an instruction and untrusted JSON to the configured provider. Model calls have a four-second timeout and a concurrency limit of six. The expected response is a JSON choice from an explicit list.

- Commentary is constrained generation. The model chooses among endings constructed from that delivery's event, total and over. The server supplies the bowler and batter. Unsupported outputs and timeouts leave the immediate deterministic line intact.
- Questions are normalised and checked against a narrow grammar. A model can classify a supported intent. A conflicting classification is refused. The accepted intent selects a server-rendered statistic from the stored state at the reported seq. A wide increases the team total but never the batter total. Top scorer and boundary counts cover both innings of the current fixture. Rate, wickets and strike refer to the current innings. Historical records, forecasts, open-ended explanations and arbitrary player queries are outside the supported set. Invalid model responses use the strict local grammar.
- The initial recap chooses a significant ball in each third of the innings. With a model, each third is reviewed separately and the returned IDs must belong to that third. Only actual delivery lines appear. If an innings lasts fewer than three deliveries, there are fewer distinct highlights.

## Scale and operational limits

At 100,000 simultaneous fans, a 2 KB live payload sent every 2.4 seconds is about 83 MB/s before TLS and chat overhead. One event loop can run out of CPU, memory, file descriptors or network capacity. Slow consumers cause queue growth. SQLite serialises writes and lengthy synchronous reads can delay the event loop. The current leaderboard scans settled predictions. It is designed for the demo.

The optional two-process setup uses Redis pub/sub and unique sender IDs. Each process skips its own messages. A replica reads the same SQLite file on one machine and does not run the simulator. Redis is transient. A lost subscription triggers socket disconnects and replay. A Redis outage can stall a replica. The primary can still serve local fans.

For multiple hosts, move authoritative transactions and the outbox to PostgreSQL, elect a single writer per match, shard WebSocket gateways by match, and keep only a client's small pending queue on the gateway. Publish compact deltas, maintain indexed rankings, batch model work within provider quotas, add admission controls and monitor commit-to-receive latency, dropped sockets, replay lag and model fallback rates. Test failure recovery under realistic load before promising capacity.
