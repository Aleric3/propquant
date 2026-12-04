"""Scheduled paper research workflow. Only derived records are published."""
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import pandas as pd
from propquant.model import historical_features, next_game_projections

PACIFIC = ZoneInfo("America/Los_Angeles")
DATA = "https://huggingface.co/datasets/cbratkovics/nba-game-logs/resolve/main/game_logs"
ODDS = "https://api.the-odds-api.com/v4/sports/basketball_nba/events"
BOOKS = "draftkings,fanduel,betmgm"
LEDGER = Path("docs/daily-paper.json")
TEAM = dict(zip(
    "Atlanta Boston Brooklyn Charlotte Chicago Cleveland Dallas Denver Detroit Golden Houston Indiana LA Los Memphis Miami Milwaukee Minnesota New_Orleans New_York Oklahoma Orlando Philadelphia Phoenix Portland Sacramento San Toronto Utah Washington".split(),
    "ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split()
))


def team(name):
    if name.endswith(" Clippers"):
        return "LAC"
    key = "_".join(name.split()[:2]) if name.startswith(("New Orleans", "New York")) else name.split()[0]
    return TEAM.get(key)


def normalized(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+(jr|sr|ii|iii|iv)\.?$", "", plain))


def fetch(url, **params):
    try:
        with urlopen(f"{url}?{urlencode(params)}", timeout=25) as response:
            return json.load(response)
    except HTTPError as exc:
        raise SystemExit(f"Odds service returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError):
        raise SystemExit("Could not reach the odds service.") from None


def game_logs(day):
    year = day.year if day.month >= 10 else day.year - 1
    source = f"{DATA}/game_logs_{year}-{(year + 1) % 100:02d}.parquet"
    games = pd.read_parquet(source)
    games["game_date"] = pd.to_datetime(games["game_date"])
    games = games[games.game_date < pd.Timestamp(day)].copy()
    if games.empty:
        raise SystemExit("No prior completed games in the source.")
    from current_games import supplement
    return supplement(games, day, normalized)


def projections(games):
    raw = games.rename(columns={
        "game_id": "GAME_ID", "game_date": "GAME_DATE", "player_id": "PLAYER_ID",
        "player_name": "PLAYER_NAME", "team": "TEAM_ID", "minutes": "MIN", "pts": "PTS"
    }).assign(MATCHUP=games.team + " vs " + games.opponent)
    history = historical_features(raw)
    forecast, _ = next_game_projections(history)
    # Fit one candidate to earlier completed games and test it on the next 14 dates.
    samples = history.dropna(subset=["MU_GAME", "RESID"])
    dates = sorted(samples.GAME_DATE.unique())
    bias = 0.0
    if len(dates) >= 28:
        validation = samples.GAME_DATE >= dates[-14]
        train, check = samples[~validation], samples[validation]
        candidate = float(train.RESID.median())
        if len(check) >= 300 and (check.RESID - candidate).abs().mean() + .01 < check.RESID.abs().mean():
            bias = candidate
    return forecast.dropna(subset=["MU", "SIGMA"]), bias


def candidates(games, day, now):
    key = os.environ.get("ODDS_API_KEY")
    if not key:
        raise SystemExit("ODDS_API_KEY is not set.")
    if (day - games.game_date.max().date()).days > 3:
        raise SystemExit("Completed-game feed is stale.")
    predicted, bias = projections(games)
    players = {}
    for row in predicted.itertuples():
        players.setdefault(normalized(row.PLAYER_NAME), []).append(row)
    events = fetch(ODDS, apiKey=key)
    picks = {}
    for event in events:
        tip = datetime.fromisoformat(event["commence_time"].replace("Z", "+00:00"))
        if tip.astimezone(PACIFIC).date() != day or tip <= now + timedelta(minutes=15):
            continue
        teams = sorted(filter(None, (team(event["home_team"]), team(event["away_team"]))))
        if len(teams) != 2:
            continue
        quotes = fetch(f'{ODDS}/{event["id"]}/odds', apiKey=key, markets="player_points",
                       bookmakers=BOOKS, oddsFormat="decimal")
        for book in quotes["bookmakers"]:
            for market in book["markets"]:
                updated = datetime.fromisoformat(market["last_update"].replace("Z", "+00:00"))
                if not timedelta() <= datetime.now(timezone.utc) - updated <= timedelta(minutes=30):
                    continue
                for outcome in market["outcomes"]:
                    line, price = float(outcome["point"]), float(outcome["price"])
                    side = outcome["name"]
                    if line % 1 != .5 or not 1.65 <= price <= 2.25 or side not in {"Over", "Under"}:
                        continue
                    pool = [r for r in players.get(normalized(outcome["description"]), []) if r.TEAM_ID in teams]
                    if len(pool) != 1:
                        continue
                    row = pool[0]
                    mu, sigma = float(row.MU) + bias, float(row.SIGMA)
                    if not math.isfinite(mu) or not math.isfinite(sigma) or sigma <= 0:
                        continue
                    over = .5 * math.erfc((line - mu) / (sigma * math.sqrt(2)))
                    probability = over if side == "Over" else 1 - over
                    edge = probability * price - 1
                    if edge < .05:
                        continue
                    player = int(row.PLAYER_ID)
                    quote = dict(event=event["id"], player_id=player, player=row.PLAYER_NAME,
                                 teams=teams, side=side, line=line, decimal_odds=price,
                                 book=book["title"], quote_at=updated.isoformat(), tip=tip.isoformat(),
                                 projection=round(mu, 3), estimated_ev=round(edge, 4),
                                 model="base" if bias == 0 else "base+bias", result="pending")
                    if player not in picks or edge > picks[player][0]:
                        picks[player] = (edge, quote)
    selected = [quote for _, quote in sorted(picks.values(), key=lambda item: -item[0])[:5]]
    return [quote for quote in selected if datetime.fromisoformat(quote["tip"]) > datetime.now(timezone.utc)]


def settle(cards, games):
    for card in cards:
        for pick in card["picks"]:
            if pick["result"] != "pending":
                continue
            dates = {card["date"], datetime.fromisoformat(pick["tip"]).date().isoformat()}
            match = games[(games.game_date.dt.strftime("%Y-%m-%d").isin(dates))
                          & games.team.isin(pick["teams"]) & games.opponent.isin(pick["teams"])]
            if match.game_id.nunique() != 1:
                continue
            found = match[match.player_id == pick["player_id"]]
            if len(found) != 1:
                continue
            points = int(found.iloc[0].pts)
            pick["actual_points"] = points
            if points == pick["line"]:
                pick.update(result="push", units=0)
            elif (points > pick["line"]) == (pick["side"] == "Over"):
                pick.update(result="win", units=round(pick["decimal_odds"] - 1, 5))
            else:
                pick.update(result="loss", units=-1)


def main():
    now = datetime.now(timezone.utc)
    day = now.astimezone(PACIFIC).date()
    cards = json.loads(LEDGER.read_text())["cards"] if LEDGER.exists() else []
    games = game_logs(day)
    settle(cards, games)
    if "--settle-only" not in sys.argv and all(card["date"] != day.isoformat() for card in cards):
        picks = candidates(games, day, now)
        cards.append(dict(date=day.isoformat(), published_at=datetime.now(timezone.utc).isoformat(),
                          data_through=games.game_date.max().date().isoformat(), picks=picks))
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    temp = LEDGER.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(cards=cards), indent=2, allow_nan=False) + "\n")
    temp.replace(LEDGER)


if __name__ == "__main__":
    main()
