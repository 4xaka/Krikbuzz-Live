# Round 2 walkthrough rehearsal

Use the application with two tabs. Make one prediction and a chat post before the interview so there is real data to show. Review the code and explain it in your own words. The brief permits AI assistance and requires you to understand the submitted implementation.

## Twenty-minute route

| Minutes | Demo | Explain |
| --- | --- | --- |
| 0–3 | Live scoreboard, over strip and scorecard | Trace one delivery through server.tick, Store.tick and cricket.deliver. Explain legal balls and the strike. |
| 3–6 | Disconnect one tab for several balls | Locate the high-water read in Hub.stream. Show how replay and the per-socket queue meet. |
| 6–9 | Pick a bucket, try a duplicate and watch points | Show cricket.window, the composite primary key, and the points update in the same transaction as the last ball. |
| 9–12 | Fan signup, chat and an admin-only denial | Show role assignment, token hashes, the rolling rate limit and moderation before insert. |
| 12–16 | Ask for top scorer, then ask who will win | Trace Model.answer and compare with the stored scorecard. Show an actual model-sourced ball or disclose rules mode. |
| 16–18 | Run the 50-client check | Explain what the measured sample covers and why public-network latency differs. |
| 18–20 | Discuss scale and trade-offs | Identify SQLite write contention, socket memory, bandwidth, Redis durability limits and model quota. |

## Questions to practise

**What if two fans get the same delivery twice?** The server's writer ignores sequences already sent to that connection. The UI also discards a sequence it has already processed. Updates to commentary carry a distinct event type.

**How does a wide affect a prediction?** It locks the over and adds to the runs bucket. Six legal balls are still required to complete a normal over. Test this in test_prediction_race_and_lock_on_wide.

**Can the model invent a plausible number?** Its answer cannot be printed directly. The intent must match the allowed question grammar. The server formats the statistic from a consistent stored snapshot and returns its sequence. Show the test where a mocked provider attempts a fabricated score.

**What if the provider stops responding?** A delivery already has a provisional line. Local rules can still answer supported questions. Configured moderation refuses to accept a message without a verdict. Inspect provider quota and logs if this persists.

**What should be verified before claiming results?** Run the local contract suite, fake provider and bus coverage, local socket load check, and browser smoke check. Then run the hosted checks separately; local results do not establish public-network latency or deployment uptime.

## Three-line application draft

Use after configuring and verifying the hosted features. Adjust it to reflect your final work.

Krikbuzz Live is a mobile-first simulated T10 match centre with live scores, ball-by-ball commentary, predictions, rankings and fan chat.<br>
Python, aiohttp, SQLite and WebSockets provide persistent replay; a configurable LLM adds constrained commentary, moderation, highlights and scorecard Q&A.<br>
Next I would move shared state to PostgreSQL and load-test multiple WebSocket gateways across regions.
