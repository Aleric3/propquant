"""Deterministic fictional data, independent of NBA records and source datasets."""
import pandas as pd


def synthetic_games():
    rows=[]
    for player in range(4):
        for game in range(30):
            minutes=18+3*player+(game*(player+1))%7-3
            points=max(0,round(minutes*(0.4+0.1*player))+(game%5)-2)
            rows.append(dict(PLAYER_ID=101+player,PLAYER_NAME=f'Synthetic Player {player+1}',
                TEAM_ID=1+player%2,GAME_ID=f'SYN{game:03}',GAME_DATE=f'2025-01-{game+1:02}',
                MATCHUP='SYN_A vs SYN_B',MIN=minutes,PTS=points))
    for day in [29,30]:
        rows.append(dict(PLAYER_ID=105,PLAYER_NAME='Synthetic New Player',TEAM_ID=1,
            GAME_ID=f'SYN{day-1:03}',GAME_DATE=f'2025-01-{day}',MATCHUP='SYN_A vs SYN_B',MIN=12,PTS=5))
    rows.append(dict(PLAYER_ID=106,PLAYER_NAME='Synthetic Zero Minutes',TEAM_ID=2,
        GAME_ID='SYN029',GAME_DATE='2025-01-30',MATCHUP='SYN_A vs SYN_B',MIN=0,PTS=0))
    return pd.DataFrame(rows)


def demo_config():
    return dict(dataset_kind='synthetic',development_start='2025-01-01',development_end='2025-01-15',
                evaluation_start='2025-01-16',evaluation_end='2025-01-30')
