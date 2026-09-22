# Data inputs and distribution

The repository includes only a deterministic fictional fixture. Real NBA game logs and player-level historical predictions are not bundled. No redistribution license accompanied the saved dataset. [NBA.com's terms](https://www.nba.com/termsofuse) restrict statistics reuse; redistribution permission was not established during this review. Checked September 21, 2026. This release does not grant permission to acquire, use or redistribute third-party data.

Historical source attribution: **NBA.com**, player game logs for the 2018–19 regular season. The original local collection script used the LeagueGameLog player endpoint. API-client software licensing does not establish rights to the returned data. No collector or credentials are included.

To use real data, obtain a player-game CSV through a source/export you are authorized to use, review its terms, and convert the columns below. Supply the file explicitly to `propquant project` or `propquant evaluate`. Use NBA.com's data-access options or an appropriately licensed provider; this project neither downloads data nor promises a particular export is available. Obtaining data is outside the offline commands.

## Required CSV schema

One row per player-game, with a stable player ID and game ID:

| Column | Required representation |
| --- | --- |
| `PLAYER_ID` | Stable, nonmissing numeric player identifier |
| `PLAYER_NAME` | Nonempty display name |
| `TEAM_ID` | Team identifier; kept as metadata |
| `GAME_ID` | Stable string identifier; preserve leading zeros |
| `GAME_DATE` | Completed-game date, ISO `YYYY-MM-DD` |
| `MATCHUP` | Matchup description; kept as metadata |
| `MIN` | Numeric minutes, not a `MM:SS` string |
| `PTS` | Numeric actual points |

Additional columns are ignored. Required-field gaps/nonpositive minutes are reported as exclusions; infinite MIN/PTS and duplicate player-game keys are rejected. Historical replay also rejects multiple same-date appearances for a player because intraday ordering is unspecified. Only earlier-date information is used for a target's prediction.

Inputs must contain completed games. Eligibility is conditional on observed positive-minute appearances; this does not model whether a player will participate. Stable names alone are not identity keys. Inputs are local files and must remain available for artifact hash verification.

## Exact historical reproduction

The published aggregate findings use an existing saved snapshot with SHA-256:

`666a05602cd58836532ce691ed1a5a1c843a106d65692f56589aa139bf209f98`

The default historical configuration requires that exact file hash. It is not distributed. A newly obtained or reformatted CSV may contain equivalent records yet have a different hash; that is a different reproduction input and will be rejected by the strict default. Do not claim exact reproduction from a different snapshot.

For a separate user-supplied-data run, use a JSON configuration modeled on `examples/demo_config.json`, set `dataset_kind` to `user_supplied`, and specify nonoverlapping development/evaluation dates. Omit the historical expected input hash and stability reference cutoffs; the command records your file's actual hash and derives development-only cutoffs. That run is separate from the published findings. No command changes model parameters.

Synthetic demo data uses January 2025 dates and `Synthetic ...` names. Its scores demonstrate software behavior only and must not be mixed with the 2018–19 empirical results.
