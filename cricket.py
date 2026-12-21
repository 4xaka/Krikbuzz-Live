"""Cricket rules. Overs are one-based API keys, but displayed as completed overs.balls."""
import random

OVERS = 10
BUCKETS = ("0-5", "6-10", "11+")
TEAMS = ("India", "Australia")
PLAYERS = (
    ("R. Sharma", "S. Gill", "V. Kohli", "S. Yadav", "R. Pant", "H. Pandya",
     "R. Jadeja", "A. Patel", "K. Yadav", "J. Bumrah", "M. Siraj"),
    ("T. Head", "M. Marsh", "S. Smith", "G. Maxwell", "J. Inglis", "T. David",
     "M. Stoinis", "P. Cummins", "M. Starc", "A. Zampa", "J. Hazlewood"),
)
EVENTS = ("0", "1", "2", "3", "4", "6", "W", "Wd", "Nb")


def bucket(runs):
    return BUCKETS[0 if runs <= 5 else 1 if runs <= 10 else 2]


def award(pick, runs):
    return (10, 3, 0)[abs(BUCKETS.index(pick) - BUCKETS.index(bucket(runs)))]


def overs(legal):
    return f"{legal // 6}.{legal % 6}"


def start(innings=1, game=1, seq=0, previous=None):
    return dict(game=game, innings=innings, seq=seq, runs=0, wickets=0, legal=0,
                overs="0.0", rate=0, batting=TEAMS[innings-1], batters={}, bowlers={},
                striker=0, partner=1, overRuns=0, overBalls=[], previous=previous,
                target=previous["runs"]+1 if previous else None, ended=False, result="")


def next_state(state):
    if not state["ended"]:
        return state
    if state["innings"] == 2:
        return start(1, state["game"]+1, state["seq"])
    return start(2, state["game"], state["seq"], state)


def window(state):
    """Only the earliest unstarted over is offered. An extra also locks the over."""
    s = next_state(state)
    number = s["legal"] // 6 + 1
    if s["overBalls"] and not s["complete"]:
        number += 1
    if number > OVERS:
        if s["innings"] == 2:
            return None
        return dict(game=s["game"], innings=2, over=1)
    return dict(game=s["game"], innings=s["innings"], over=number)


def deliver(state, event=None):
    s = next_state(state)
    n = s["innings"]
    over = s["legal"] // 6 + 1
    if not s["overBalls"] or s["complete"]:
        s.update(overBalls=[], overRuns=0)
    batter = PLAYERS[n-1][s["striker"]]
    bowler = PLAYERS[2-n][10 - (over-1) % 5]
    if event is None:
        event = random.choices(EVENTS, weights=[31, 33, 10, 1, 12, 5, 5, 2, 1])[0]
        if event == "W" and s.get("freeHit"):
            event = "0"
    legal = event not in ("Wd", "Nb")
    wicket = event == "W"
    runs = int(event) if event.isdigit() else int(not legal)
    s["seq"] += 1
    s["overBalls"].append(event)
    s["overRuns"] += runs
    s["runs"] += runs
    s["wickets"] += int(wicket)
    s["legal"] += int(legal)
    s["complete"] = legal and s["legal"] % 6 == 0
    s["overs"] = overs(s["legal"])
    s["rate"] = round(s["runs"]*6/s["legal"], 2) if s["legal"] else 0
    s["freeHit"] = event == "Nb" or (event == "Wd" and s.get("freeHit", False))
    bat = s["batters"].setdefault(batter, dict(runs=0, balls=0, fours=0, sixes=0, out=False))
    s["batters"].setdefault(PLAYERS[n-1][s["partner"]], dict(runs=0, balls=0, fours=0, sixes=0, out=False))
    bat["runs"] += runs if legal else 0
    bat["balls"] += int(legal)
    bat["fours"] += int(event == "4")
    bat["sixes"] += int(event == "6")
    bat["out"] = wicket
    figures = s["bowlers"].setdefault(bowler, dict(runs=0, legal=0, wickets=0))
    figures["runs"] += runs
    figures["legal"] += int(legal)
    figures["wickets"] += int(wicket)
    if wicket and s["wickets"] < 10:
        s["striker"] = s["wickets"]+1
    if legal and runs % 2:
        s["striker"], s["partner"] = s["partner"], s["striker"]
    if s["complete"]:
        s["striker"], s["partner"] = s["partner"], s["striker"]
    s["ended"] = s["wickets"] == 10 or s["legal"] == OVERS*6 or (n == 2 and s["runs"] >= s["target"])
    if s["ended"] and n == 2:
        margin = s["target"] - 1 - s["runs"]
        s["result"] = (f"Australia won by {10-s['wickets']} wicket(s)" if margin < 0 else
                       f"India won by {margin} run(s)" if margin else "Match tied")
    s["onStrike"] = None if s["ended"] else PLAYERS[n-1][s["striker"]]
    ball = dict(type="ball", matchId="demo", seq=s["seq"], game=s["game"], innings=n,
                over=over, ball=s["legal"]-(over-1)*6, overs=s["overs"], event=event,
                legal=legal, wicket=wicket, runs=runs, batter=batter, bowler=bowler,
                total=s["runs"], wickets=s["wickets"], rate=s["rate"],
                overRuns=s["overRuns"], complete=s["complete"], ended=s["ended"])
    return s, ball
