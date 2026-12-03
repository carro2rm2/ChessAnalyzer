# Chess Improvement Study

This tool is part of the desktop Python ChessAnalyzer application.

## Run it

1. Download or clone the ChessAnalyzer repository.
2. Open a terminal in the project folder.
3. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Run `main.py` in Thonny.
5. Click **Open Chess Improvement Study**.
6. Enter at least two public Chess.com usernames, one per line.
7. Start with a small sample. The first run may take a while because it retrieves public monthly rapid archives. Downloaded data is cached locally in `improvement_study_cache.json`.

## Cohort definitions

The initial defaults are deliberately explicit and editable:

- Both groups must have an earliest observed rapid rating at or below 800.
- Improvers must have a current rapid rating of at least 1500 and a gain of at least 500 points.
- Plateaued players must have a current rapid rating below 1000 and a gain of no more than 200 points.
- Both groups must have at least 300 rated rapid games and 12 months between their first and last archived games.

The earliest available archived rating is an observed starting point, not necessarily the player's rating when the account was created. Players who do not meet either definition remain unclassified.

## Comparison

The tool compares both cohorts using their games played in the same rating band (default 700–999). It reports rating change, game volume, score, opponent ratings, rating-change volatility, and PGN-derived move counts, captures, and checks.

## Optional Stockfish analysis

For engine-based blunder estimates:

1. Install Stockfish from https://stockfishchess.org/download/
2. In the Improvement Study window, browse to the Stockfish executable (on Windows this is usually `stockfish.exe`).
3. The tool analyzes up to 20 PGNs per player in the selected rating band.
4. A blunder is provisionally defined as a move losing at least 200 centipawns relative to the engine's evaluation before the move.

This is a computationally expensive sample analysis, not a full review of every game. The engine depth/time setting and threshold are experimental and should be documented in any published results.

## Important limitations

- Chess.com's public API does not provide a searchable list of every account. Usernames must be supplied by the researcher.
- Only rated rapid games are included.
- Chess.com archive availability and the earliest available game vary by account.
- PGN files do not consistently include clock annotations, so reliable time-management metrics are not always available.
- The study is observational. Associations do not establish that a behavior causes improvement.
- Rating trajectories can be affected by inactivity, account resets, rating pools, and incomplete archives.
- Do not describe a small convenience sample as representative of all Chess.com players.
