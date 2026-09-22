"""Corrected offline player-points calculations. No network or import-time writes."""
import pandas as pd
import numpy as np

def normalize_name(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = s.lower()
    for ch in [".", ",", "'", '"']:
        s = s.replace(ch, "")
    for suf in [" jr", " sr", " ii", " iii", " iv"]:
        if s.endswith(suf):
            s = s[: -len(suf)]
    s = " ".join(s.split())
    return s

def ewma(series: pd.Series, span: int, minp: int):
    return series.ewm(span=span, adjust=False, min_periods=minp).mean()

def prepare_games(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and order completed games, preserving the original eligibility rules."""
    keep = ["GAME_ID","GAME_DATE","PLAYER_ID","PLAYER_NAME","TEAM_ID","MATCHUP","MIN","PTS"]
    df = df[keep].copy()

    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df["MIN"] = pd.to_numeric(df["MIN"], errors="coerce")
    df["PTS"] = pd.to_numeric(df["PTS"], errors="coerce")

    df = df.dropna(subset=["PLAYER_ID","PLAYER_NAME","GAME_ID","GAME_DATE","MIN","PTS"]).copy()
    df = df[df["MIN"] > 0].copy()

    df["PTS_PER_MIN"] = df["PTS"] / df["MIN"]

    df = df.sort_values(["PLAYER_ID","GAME_DATE","GAME_ID"]).reset_index(drop=True)

    # games played to date
    df["GAMES_PLAYED"] = df.groupby("PLAYER_ID").cumcount() + 1

    return df

def window_features(df: pd.DataFrame, lag: int) -> pd.DataFrame:
    """lag=1 describes a historical pregame; lag=0 describes the next game."""
    df = df.copy()
    grp = df.groupby("PLAYER_ID", group_keys=False)
    for name, window, minp, operation in [
        ("MIN_L10", 10, 3, "mean"),
        ("MIN_STD_L10", 10, 3, "std"),
        ("MIN_L3", 3, 2, "mean"),
    ]:
        df[name] = grp["MIN"].transform(
            lambda s: getattr(s.shift(lag).rolling(window, min_periods=minp), operation)()
        )
    df["PPM_EWMA10"] = grp["PTS_PER_MIN"].transform(
        lambda s: ewma(s.shift(lag), span=10, minp=3)
    )
    return df

def historical_features(raw: pd.DataFrame) -> pd.DataFrame:
    """Each game's features use only that player's strictly earlier games."""
    df = window_features(prepare_games(raw), lag=1)
    df["MU_GAME"] = df["MIN_L10"] * df["PPM_EWMA10"]
    df["RESID"] = df["PTS"] - df["MU_GAME"]
    df["SIGMA_L20"] = df.groupby("PLAYER_ID")["RESID"].transform(
        lambda s: s.shift(1).rolling(20, min_periods=8).std()
    )
    return df

def next_game_projections(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Consume historical_features; GAME_DATE remains the last observed date."""
    df = window_features(df, lag=0)
    # Residuals remain honest historical errors; include the latest observed error.
    df["SIGMA_L20"] = df.groupby("PLAYER_ID")["RESID"].transform(
        lambda s: s.rolling(20, min_periods=8).std()
    )
    # --- Add minutes uncertainty into points sigma ---
    # If points ~ MIN * PPM, then Var from MIN approx (PPM^2 * Var(MIN)).
    df["SIGMA_PTS_FROM_MIN"] = (df["PPM_EWMA10"] * df["MIN_STD_L10"]).abs()
    df["SIGMA_COMBINED"] = np.sqrt(df["SIGMA_L20"]**2 + df["SIGMA_PTS_FROM_MIN"]**2)
    league_sigma = df["RESID"].dropna().std()
    if pd.isna(league_sigma):
        league_sigma = 6.0

    latest = df.groupby("PLAYER_ID").tail(1).copy()


    # minutes surge detector
    latest["MIN_SURGE"] = latest["MIN_L3"] - latest["MIN_L10"]

    # minutes projection: blend recent (L3) and baseline (L10)
    # if player recently got more minutes, L3 responds faster
    latest["MIN_PROJ"] = 0.7 * latest["MIN_L3"] + 0.3 * latest["MIN_L10"]

    # if recent minutes are missing (early season), fall back
    latest["MIN_PROJ"] = latest["MIN_PROJ"].fillna(latest["MIN_L10"])

    # conservative: if minutes are very volatile or surging, inflate sigma a bit
    latest["SIGMA_MULT"] = 1.0
    latest.loc[latest["MIN_STD_L10"] > 8, "SIGMA_MULT"] = 1.10
    latest.loc[latest["MIN_SURGE"] > 6, "SIGMA_MULT"] = 1.15

    latest["MU"] = latest["MIN_PROJ"] * latest["PPM_EWMA10"]

    latest["SIGMA"] = latest["SIGMA_COMBINED"].fillna(league_sigma)
    latest["SIGMA"] = latest["SIGMA"].clip(lower=3.0, upper=12.0).clip(lower=2.5, upper=20.0)
    latest["SIGMA"] = (latest["SIGMA"] * latest["SIGMA_MULT"]).clip(lower=2.5, upper=25.0)

    out = latest[[
        "PLAYER_ID","PLAYER_NAME","TEAM_ID","GAME_DATE",
        "GAMES_PLAYED","MIN_L10","MIN_L3","MIN_STD_L10",
        "PPM_EWMA10","MIN_PROJ","MIN_SURGE","SIGMA_MULT","MU","SIGMA"
    ]].copy()

    out["PLAYER_NORM"] = out["PLAYER_NAME"].apply(normalize_name)

    return out, float(league_sigma)
