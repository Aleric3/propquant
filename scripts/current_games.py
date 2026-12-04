"""Supplement the historical feed with completed ESPN box scores.
NBA identities are retained only for unique name matches in the historical feed.
"""
from datetime import timedelta
import json
from urllib.request import urlopen
import pandas as pd


def read(url):
    with urlopen(url, timeout=30) as response:
        return json.load(response)


def supplement(games, day, normalize):
    latest = games.game_date.max().date()
    if (day - latest).days > 14:
        raise RuntimeError('Historical feed more than 14 days behind; refusing partial recovery')
    identities = {}
    for row in games[['player_id', 'player_name']].drop_duplicates().itertuples(index=False):
        identities.setdefault(normalize(row.player_name), set()).add(int(row.player_id))
    rows = []
    unknown = set()
    date = latest + timedelta(days=1)
    while date < day:
        board = read('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=' + date.strftime('%Y%m%d'))
        for event in board['events']:
            if not event['status']['type'].get('completed'):
                continue
            box = read('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=' + event['id'])['boxscore']['players']
            if len(box) != 2:
                raise RuntimeError('Incomplete completed-game box score')
            teams = [p['team']['abbreviation'] for p in box]
            aliases = {'NY': 'NYK', 'GS': 'GSW', 'SA': 'SAS', 'NO': 'NOP', 'UTAH': 'UTA', 'WSH': 'WAS'}
            teams = [aliases.get(t, t) for t in teams]
            for index, side in enumerate(box):
                stats = side['statistics'][0]
                labels = stats['labels']
                for athlete in stats['athletes']:
                    if athlete.get('didNotPlay') or not athlete.get('stats'):
                        continue
                    values = dict(zip(labels, athlete['stats']))
                    minute = values['MIN']
                    if minute in {'--', '', '-'}:
                        continue
                    minutes = sum(float(v) / (60 ** i) for i, v in enumerate(minute.split(':')))
                    if minutes <= 0:
                        continue
                    name = athlete['athlete']['displayName']
                    ids = identities.get(normalize(name), set())
                    if len(ids) != 1:
                        unknown.add(name)
                        continue
                    rows.append(dict(game_id='espn:' + event['id'], game_date=pd.Timestamp(date),
                                     player_id=next(iter(ids)), player_name=name, team=teams[index],
                                     opponent=teams[1-index], minutes=minutes, pts=int(values['PTS'])))
        date += timedelta(days=1)
    print(f'ESPN supplement: {len(rows)} player-games; {len(unknown)} unmatched identities excluded (no new forecasts)')
    if rows:
        games = pd.concat([games, pd.DataFrame(rows)], ignore_index=True)
    return games
