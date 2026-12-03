"""
ChessAnalyzer: Improvement Study
Compare Chess.com rapid players with large rating gains against players
whose ratings remained relatively flat.

Requires: requests
Optional engine analysis: python-chess + a local Stockfish executable.
"""

import csv
import json
import os
import statistics
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
from datetime import datetime, timezone

import requests

BASE = "https://api.chess.com/pub"
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "improvement_study_cache.json")
HEADERS = {"User-Agent": "ChessAnalyzer-ImprovementStudy/1.0",
           "Accept-Encoding": "gzip"}


def _request_json(url, cache, cache_key, permanent=False):
    """Fetch JSON with a local cache and gentle request pacing."""
    saved = cache.get(cache_key)
    if saved:
        age = time.time() - saved.get("saved_at", 0)
        if permanent or age < 7 * 24 * 3600:
            return saved["data"]

    response = requests.get(url, headers=HEADERS, timeout=30)
    if response.status_code == 404:
        raise ValueError("Chess.com has no public data for this username or archive.")
    if response.status_code == 429:
        raise ValueError("Chess.com is rate-limiting requests. Wait a few minutes and retry.")
    response.raise_for_status()
    data = response.json()
    cache[cache_key] = {"saved_at": time.time(), "data": data}
    return data


def load_cache():
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def save_cache(cache):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except OSError:
        pass


def _player_side(game, username):
    white = game.get("white") or {}
    black = game.get("black") or {}
    name = username.lower()
    if str(white.get("username", "")).lower() == name:
        return white, black, "white"
    if str(black.get("username", "")).lower() == name:
        return black, white, "black"
    return None, None, None


def _result_score(result):
    result = str(result or "").lower()
    if result == "win":
        return 1.0
    if result in {"agreed", "repetition", "stalemate", "insufficient",
                  "50move", "timevsinsufficient", "draw"}:
        return 0.5
    if result in {"checkmated", "resigned", "timeout", "lose",
                  "abandoned", "kingofthehill"}:
        return 0.0
    return None


def _timestamp(game):
    try:
        return int(game.get("end_time") or game.get("start_time") or 0)
    except (TypeError, ValueError):
        return 0


def fetch_player_history(username, months=0, progress=None):
    """
    Fetch a player's rated rapid archive.
    months=0 means all monthly archives exposed by Chess.com.
    """
    username = username.strip()
    if not username:
        raise ValueError("Blank Chess.com username.")

    cache = load_cache()
    key_name = username.lower()
    encoded = requests.utils.quote(key_name, safe="")
    profile = _request_json(f"{BASE}/player/{encoded}", cache,
                             "profile:" + key_name)
    actual = profile.get("username", username)

    try:
        stats = _request_json(f"{BASE}/player/{encoded}/stats", cache,
                              "stats:" + key_name)
        rapid_stats = stats.get("chess_rapid", {})
        current_rating = (rapid_stats.get("last") or {}).get("rating")
    except (requests.RequestException, ValueError, AttributeError):
        current_rating = None

    archives_data = _request_json(
        f"{BASE}/player/{encoded}/games/archives", cache,
        "archives:" + key_name
    )
    archives = archives_data.get("archives", [])
    if months and months > 0:
        archives = archives[-months:]

    games = []
    total_archives = len(archives)
    for number, archive_url in enumerate(archives, start=1):
        if progress:
            progress(f"{actual}: downloading archive {number}/{total_archives}")
        archive = _request_json(archive_url, cache, "archive:" + archive_url,
                                permanent=False)
        for game in archive.get("games", []):
            if not isinstance(game, dict):
                continue
            if game.get("time_class") != "rapid" or game.get("rated") is False:
                continue

            player, opponent, color = _player_side(game, actual)
            if player is None:
                continue

            score = _result_score(player.get("result"))
            if score is None:
                continue

            ts = _timestamp(game)
            try:
                date = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
            except (ValueError, OSError, OverflowError):
                date = "Unknown"

            games.append({
                "username": actual,
                "timestamp": ts,
                "date": date,
                "player_rating": int(player.get("rating") or 0),
                "opponent_rating": int(opponent.get("rating") or 0),
                "score": score,
                "result": "Win" if score == 1 else "Draw" if score == .5 else "Loss",
                "color": color,
                "time_control": game.get("time_control", ""),
                "url": game.get("url", ""),
                "pgn": game.get("pgn", ""),
                "end_time": ts
            })

        # Avoid hammering Chess.com when a cache miss causes several downloads.
        time.sleep(0.12)

    games.sort(key=lambda item: item["timestamp"])
    save_cache(cache)

    if not games:
        raise ValueError(f"No rated rapid games found for {actual} in the selected period.")

    if not current_rating:
        current_rating = games[-1]["player_rating"]

    first_rating = games[0]["player_rating"]
    first_ts = games[0]["timestamp"]
    last_ts = games[-1]["timestamp"]
    elapsed_months = max(0.0, (last_ts - first_ts) / (30.4375 * 86400))
    active_months = len({
        datetime.fromtimestamp(g["timestamp"], timezone.utc).strftime("%Y-%m")
        for g in games if g["timestamp"]
    })

    ratings = [g["player_rating"] for g in games if g["player_rating"] > 0]
    rating_changes = [
        ratings[i] - ratings[i - 1] for i in range(1, len(ratings))
    ]
    rating_volatility = (statistics.pstdev(rating_changes)
                         if len(rating_changes) > 1 else 0.0)

    wins = sum(g["score"] == 1 for g in games)
    draws = sum(g["score"] == .5 for g in games)
    losses = sum(g["score"] == 0 for g in games)
    score_pct = 100 * (wins + .5 * draws) / len(games)

    return {
        "username": actual,
        "games": games,
        "first_rating": first_rating,
        "current_rating": int(current_rating),
        "rating_gain": int(current_rating) - first_rating,
        "game_count": len(games),
        "months_active": active_months,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score_pct": score_pct,
        "average_opponent": statistics.mean(g["opponent_rating"] for g in games),
        "rating_volatility": rating_volatility,
        "first_date": games[0]["date"],
        "last_date": games[-1]["date"]
    }


def classify_player(player, start_max=800, improver_rating=1500,
                    plateau_rating=1000, plateau_gain=200,
                    minimum_gain=500, min_games=300, min_months=12):
    """Classification uses observed archive start, not a claimed account-start rating."""
    enough_history = (player["game_count"] >= min_games and
                      player["months_active"] >= min_months)
    comparable_start = player["first_rating"] <= start_max
    if not enough_history or not comparable_start:
        return "Unclassified"
    if (player["current_rating"] >= improver_rating and
            player["rating_gain"] >= minimum_gain):
        return "Improver"
    if (player["current_rating"] < plateau_rating and
            player["rating_gain"] <= plateau_gain):
        return "Plateaued"
    return "Unclassified"


def _sample_rating_band(player, low=700, high=999):
    return [g for g in player["games"] if low <= g["player_rating"] <= high]


def _pgn_basic_metrics(games):
    """
    Parse PGNs if python-chess is installed.
    Without an engine, return observable move/game measures only.
    """
    try:
        import chess.pgn
        from io import StringIO
    except ImportError:
        return None, "Install python-chess to parse PGNs: pip install python-chess"

    move_counts = []
    capture_counts = []
    check_counts = []
    clock_times = []
    parsed = 0
    for item in games:
        pgn_text = item.get("pgn", "")
        if not pgn_text:
            continue
        try:
            game = chess.pgn.read_game(StringIO(pgn_text))
            if game is None:
                continue
            board = game.board()
            moves = captures = checks = 0
            player_name = item.get("username", "").lower()
            white_name = str(game.headers.get("White", "")).lower()
            black_name = str(game.headers.get("Black", "")).lower()
            target_color = (chess.WHITE if player_name == white_name else
                            chess.BLACK if player_name == black_name else None)

            # Chess.com PGNs sometimes include [%clk ...] annotations.
            # Estimate think time only when consecutive clock readings exist.
            time_control = str(game.headers.get("TimeControl") or item.get("time_control") or "")
            try:
                tc_parts = time_control.split("+")
                base_seconds = float(tc_parts[0])
                increment_seconds = float(tc_parts[1]) if len(tc_parts) > 1 else 0.0
            except (ValueError, IndexError):
                base_seconds, increment_seconds = None, 0.0
            previous_clock = {chess.WHITE: base_seconds, chess.BLACK: base_seconds}
            think_times = []

            for node in game.mainline():
                move = node.move
                mover = board.turn
                if board.is_capture(move):
                    captures += 1
                clock_after = node.clock()
                if (target_color is not None and mover == target_color
                        and clock_after is not None
                        and previous_clock[mover] is not None):
                    spent = max(0.0, previous_clock[mover] - clock_after + increment_seconds)
                    think_times.append(spent)
                previous_clock[mover] = clock_after
                board.push(move)
                if board.is_check():
                    checks += 1
                moves += 1
            move_counts.append(moves)
            capture_counts.append(captures)
            check_counts.append(checks)
            if think_times:
                clock_times.extend(think_times)
            parsed += 1
        except Exception:
            continue

    if not parsed:
        return None, "No PGNs could be parsed in the selected sample."
    return {
        "games_parsed": parsed,
        "avg_plies": statistics.mean(move_counts),
        "avg_captures": statistics.mean(capture_counts),
        "avg_checks": statistics.mean(check_counts),
        "clock_moves": len(clock_times),
        "avg_player_think_seconds": statistics.mean(clock_times) if clock_times else None
    }, None


def analyze_stockfish(games, engine_path, max_games=20, seconds_per_move=0.04,
                      progress=None):
    """
    Optional engine analysis. Returns per-player blunders / 100 own moves
    and mean centipawn loss. Requires python-chess and a local Stockfish binary.
    Analyses a bounded sample to keep runtime manageable.
    """
    try:
        import chess
        import chess.pgn
        import chess.engine
        from io import StringIO
    except ImportError:
        raise ValueError("Install python-chess first: pip install python-chess")

    if not engine_path or not os.path.isfile(engine_path):
        raise ValueError("Select the Stockfish executable file first.")

    records = []
    selected = [g for g in games if g.get("pgn")][-max_games:]
    engine = chess.engine.SimpleEngine.popen_uci(engine_path)
    try:
        for game_number, item in enumerate(selected, start=1):
            if progress:
                progress(f"Stockfish: game {game_number}/{len(selected)}")
            game = chess.pgn.read_game(StringIO(item["pgn"]))
            if game is None:
                continue
            board = game.board()
            username = item["username"].lower()
            white_name = str(game.headers.get("White", "")).lower()
            black_name = str(game.headers.get("Black", "")).lower()
            target_color = chess.WHITE if username == white_name else chess.BLACK if username == black_name else None
            if target_color is None:
                continue

            own_moves = 0
            losses = []
            blunders = 0
            blunder_pieces = {}
            for move in game.mainline_moves():
                mover = board.turn
                moved_piece = board.piece_at(move.from_square)
                piece_symbol = moved_piece.symbol().upper() if moved_piece else "?"
                before = engine.analyse(board, chess.engine.Limit(time=seconds_per_move))["score"].pov(mover).score(mate_score=10000)
                board.push(move)
                after = engine.analyse(board, chess.engine.Limit(time=seconds_per_move))["score"].pov(mover).score(mate_score=10000)
                loss = max(0, before - after)
                if mover == target_color:
                    own_moves += 1
                    losses.append(loss)
                    if loss >= 200:
                        blunders += 1
                        blunder_pieces[piece_symbol] = blunder_pieces.get(piece_symbol, 0) + 1
            if own_moves:
                records.append({
                    "own_moves": own_moves,
                    "blunders": blunders,
                    "cp_loss": statistics.mean(losses) if losses else 0,
                    "blunder_pieces": blunder_pieces
                })
    finally:
        engine.quit()

    total_moves = sum(r["own_moves"] for r in records)
    total_blunders = sum(r["blunders"] for r in records)
    if not total_moves:
        return None
    return {
        "games_engine_analyzed": len(records),
        "own_moves": total_moves,
        "blunders": total_blunders,
        "blunders_per_100": 100 * total_blunders / total_moves,
        "mean_cp_loss": statistics.mean(r["cp_loss"] for r in records),
        "blunder_pieces": {
            piece: sum(r["blunder_pieces"].get(piece, 0) for r in records)
            for piece in ("P", "N", "B", "R", "Q", "K")
        }
    }


class ImprovementStudyWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("ChessAnalyzer — Improvement Study")
        self.window.geometry("1050x820")
        self.window.minsize(760, 620)
        self.results = []
        self.queue = []
        self.running = False
        self._build()

    def _build(self):
        root = ttk.Frame(self.window, padding=14)
        root.pack(fill="both", expand=True)

        ttk.Label(root, text="Chess Improvement Study",
                  font=("Segoe UI", 21, "bold")).pack(anchor="w")
        ttk.Label(root, text=(
            "Compare players who made large rating gains with players whose ratings "
            "remained relatively flat."
        ), wraplength=950).pack(anchor="w", pady=(2, 10))

        sample = ttk.LabelFrame(root, text="Chess.com sample", padding=10)
        sample.pack(fill="x", pady=5)
        ttk.Label(sample, text=(
            "Enter one username per line. Add ', Improver' or ', Plateaued' after a comma to assign a group manually. "
            "The API does not provide a searchable list of every account, so the study analyzes a sample you supply."
        ), wraplength=930).pack(anchor="w")
        self.usernames = tk.Text(sample, height=4, font=("Consolas", 10))
        self.usernames.pack(fill="x", pady=6)
        self.usernames.insert("1.0", "yyds13232, Improver\nbofa1230, Improver\nroto2premium, Improver\ncarlito-rd, Plateaued\nretrospair, Plateaued\nleonidisao, Plateaued")

        settings = ttk.LabelFrame(root, text="Cohort rules", padding=10)
        settings.pack(fill="x", pady=5)
        self.vars = {
            "months": tk.StringVar(value="0"),
            "start_max": tk.StringVar(value="800"),
            "improver_rating": tk.StringVar(value="1500"),
            "plateau_rating": tk.StringVar(value="1000"),
            "plateau_gain": tk.StringVar(value="200"),
            "minimum_gain": tk.StringVar(value="500"),
            "min_games": tk.StringVar(value="300"),
            "min_months": tk.StringVar(value="12"),
            "rating_low": tk.StringVar(value="700"),
            "rating_high": tk.StringVar(value="999")
        }
        fields = [
            ("Months to retrieve (0 = all)", "months"),
            ("Maximum starting rating", "start_max"),
            ("Improver final rating >=", "improver_rating"),
            ("Plateau final rating <", "plateau_rating"),
            ("Plateau maximum rating gain", "plateau_gain"),
            ("Improver minimum rating gain", "minimum_gain"),
            ("Minimum rapid games", "min_games"),
            ("Minimum months active", "min_months"),
            ("Comparison rating band: low", "rating_low"),
            ("Comparison rating band: high", "rating_high")
        ]
        for index, (label, key) in enumerate(fields):
            row, col = divmod(index, 5)
            cell = ttk.Frame(settings)
            cell.grid(row=row, column=col, sticky="ew", padx=5, pady=4)
            ttk.Label(cell, text=label, wraplength=150).pack(anchor="w")
            ttk.Entry(cell, textvariable=self.vars[key], width=12).pack(anchor="w")
            settings.columnconfigure(col, weight=1)

        controls = ttk.Frame(root)
        controls.pack(fill="x", pady=8)
        self.run_button = ttk.Button(controls, text="Collect data and compare players",
                                     command=self.start)
        self.run_button.pack(side="left")
        self.export_button = ttk.Button(controls, text="Export results to CSV",
                                        command=self.export_csv, state="disabled")
        self.export_button.pack(side="left", padx=8)

        engine_row = ttk.Frame(root)
        engine_row.pack(fill="x", pady=(2, 6))
        ttk.Label(engine_row, text="Optional Stockfish executable:").pack(side="left")
        self.engine_path = tk.StringVar()
        ttk.Entry(engine_row, textvariable=self.engine_path).pack(
            side="left", fill="x", expand=True, padx=7
        )
        ttk.Button(engine_row, text="Browse", command=self.browse_engine).pack(side="left")
        ttk.Label(root, text="Leave blank to skip blunder analysis. Install python-chess and select your Stockfish program to calculate engine-based blunders.").pack(anchor="w")

        self.status = tk.StringVar(value="Ready. Start with a small sample of usernames.")
        ttk.Label(root, textvariable=self.status).pack(anchor="w", pady=4)

        self.output = ScrolledText(root, height=22, font=("Consolas", 9),
                                   wrap="word")
        self.output.pack(fill="both", expand=True)
        self._write_intro()

    def _write_intro(self):
        self._write(
            "HOW THIS STUDY WORKS\n"
            "====================\n\n"
            "1. Retrieves each supplied player's public rated rapid archives.\n"
            "2. Uses the earliest rating visible in the retrieved archives as the observed starting rating.\n"
            "3. Compares that with the current Chess.com rapid rating.\n"
            "4. Uses the cohort label after each username when supplied; otherwise applies the cohort rules above.\n"
            "5. Compares games played inside the same rating band (default 700–999).\n\n"
            "Important: Chess.com does not expose every username through a public search API. "
            "You must supply the sample. 'Observed starting rating' is not necessarily the "
            "rating when the account was created. This is an observational study, not proof of causation.\n\n"
            "Initial metrics include rating gain, game volume, score, opponent rating, rating-change "
            "volatility, and PGN-derived game length/captures/checks. Blunder frequency requires "
            "the optional Stockfish analysis workflow; time usage is only available if clock data "
            "is present in PGN comments."
        )

    def _write(self, value):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")

    def _settings(self):
        try:
            values = {key: int(var.get().strip()) for key, var in self.vars.items()}
        except ValueError:
            raise ValueError("All cohort settings must be whole numbers.")
        if values["months"] < 0 or values["min_games"] < 1 or values["min_months"] < 0:
            raise ValueError("Months, minimum games, and minimum active months must be nonnegative (games at least 1).")
        if values["rating_low"] > values["rating_high"]:
            raise ValueError("The comparison rating-band low value must not exceed its high value.")
        return values

    def start(self):
        if self.running:
            return
        entries = [x.strip() for x in self.usernames.get("1.0", "end").splitlines()
                   if x.strip()]
        names = []
        cohorts = {}
        for entry in entries:
            parts = [part.strip() for part in entry.split(",", 1)]
            username = parts[0]
            if username not in names:
                names.append(username)
            if len(parts) > 1 and parts[1]:
                label = parts[1].lower()
                if label not in ("improver", "plateaued"):
                    messagebox.showerror("Invalid cohort label",
                                         f"Use Improver or Plateaued after the comma: {entry}")
                    return
                cohorts[username.lower()] = "Improver" if label == "improver" else "Plateaued"
        if len(names) < 2:
            messagebox.showwarning("More players needed",
                                   "Enter at least two usernames to compare cohorts.")
            return
        try:
            settings = self._settings()
        except ValueError as error:
            messagebox.showerror("Invalid settings", str(error))
            return

        self.running = True
        self.run_button.configure(state="disabled")
        self.export_button.configure(state="disabled")
        self.status.set("Starting Chess.com data collection...")
        self._write("Collecting public rapid-game archives. This may take a while for accounts with long histories.\n")
        thread = threading.Thread(
            target=self._worker,
            args=(names, cohorts, settings, self.engine_path.get().strip()),
            daemon=True
        )
        thread.start()
        self.window.after(200, self._poll)

    def browse_engine(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title="Select Stockfish executable",
            filetypes=[("Programs", "*.exe"), ("All files", "*.*")]
        )
        if path:
            self.engine_path.set(path)

    def _worker(self, names, cohorts, settings, engine_path):
        results = []
        errors = []
        def progress(message):
            self.queue.append(("progress", message))

        for number, username in enumerate(names, start=1):
            progress(f"Player {number}/{len(names)}: {username}")
            try:
                player = fetch_player_history(username, settings["months"], progress)
                player["cohort"] = cohorts.get(username.lower()) or classify_player(
                    player,
                    settings["start_max"],
                    settings["improver_rating"],
                    settings["plateau_rating"],
                    settings["plateau_gain"],
                    settings["minimum_gain"],
                    settings["min_games"],
                    settings["min_months"]
                )
                band_games = _sample_rating_band(
                    player, settings["rating_low"], settings["rating_high"]
                )
                player["band_game_count"] = len(band_games)
                player["band_score_pct"] = (
                    100 * statistics.mean(g["score"] for g in band_games)
                    if band_games else None
                )
                player["band_avg_opponent"] = (
                    statistics.mean(g["opponent_rating"] for g in band_games)
                    if band_games else None
                )
                player["band_pgn_metrics"], player["pgn_warning"] = _pgn_basic_metrics(
                    band_games[-30:]
                )
                player["engine_metrics"] = None
                player["engine_error"] = ""
                if engine_path and band_games:
                    try:
                        player["engine_metrics"] = analyze_stockfish(
                            band_games, engine_path, max_games=20, progress=progress
                        )
                    except Exception as engine_error:
                        player["engine_error"] = str(engine_error)
                results.append(player)
            except Exception as error:
                errors.append(f"{username}: {error}")

        self.queue.append(("done", results, errors, settings))

    def _finish(self, results, errors, settings):
        self.running = False
        self.results = results
        self.run_button.configure(state="normal")
        self.export_button.configure(state="normal" if results else "disabled")
        self.status.set(f"Finished: {len(results)} players retrieved; {len(errors)} errors.")
        self._display(results, errors, settings)

    def _display(self, results, errors, settings):
        lines = [
            "CHESS IMPROVEMENT STUDY",
            "=" * 78,
            f"Games retrieved: all available rapid archives within selected period ({settings['months']} months; 0 = all)",
            f"Comparison rating band: {settings['rating_low']}–{settings['rating_high']}",
            "",
            "PLAYER COHORTS",
            "-" * 78
        ]
        for player in results:
            lines.append(
                f"{player['username']:<22} {player['cohort']:<13} "
                f"{player['first_rating']:>4} -> {player['current_rating']:>4} "
                f"({player['rating_gain']:+5}) | {player['game_count']:>5} games | "
                f"{player['months_active']:>5.1f} months | "
                f"{player['score_pct']:>5.1f}% score"
            )

        groups = {
            cohort: [p for p in results if p["cohort"] == cohort]
            for cohort in ("Improver", "Plateaued")
        }
        lines.extend(["", "GROUP COMPARISON", "-" * 78])
        for cohort, members in groups.items():
            lines.append(f"{cohort}: {len(members)} players")
            if not members:
                lines.append("  No players met the current cohort criteria.")
                continue
            metrics = [
                ("Average rating gain", "rating_gain"),
                ("Average rapid games", "game_count"),
                ("Average months active", "months_active"),
                ("Average score percentage", "score_pct"),
                ("Average opponent rating", "average_opponent"),
                ("Rating-change volatility", "rating_volatility"),
                ("Games in comparison rating band", "band_game_count")
            ]
            for label, key in metrics:
                lines.append(f"  {label:<34} {statistics.mean(p[key] for p in members):.2f}")
            valid_scores = [p["band_score_pct"] for p in members if p["band_score_pct"] is not None]
            if valid_scores:
                lines.append(f"  Score in comparison band             {statistics.mean(valid_scores):.2f}%")
            pgn_stats = [p["band_pgn_metrics"] for p in members if p["band_pgn_metrics"]]
            if pgn_stats:
                lines.append(f"  Average plies per game (PGN sample)   {statistics.mean(x['avg_plies'] for x in pgn_stats):.1f}")
                lines.append(f"  Average captures per game             {statistics.mean(x['avg_captures'] for x in pgn_stats):.1f}")
                lines.append(f"  Average checks per game                {statistics.mean(x['avg_checks'] for x in pgn_stats):.1f}")
                timed_stats = [x for x in pgn_stats if x.get("avg_player_think_seconds") is not None]
                if timed_stats:
                    lines.append(f"  Average think time (clock PGNs only)   {statistics.mean(x['avg_player_think_seconds'] for x in timed_stats):.2f} sec")
                    lines.append(f"  Clock-annotated own moves              {sum(x['clock_moves'] for x in timed_stats)}")
                else:
                    lines.append("  Time management                        Not available (PGNs lack clock annotations)")
            engine_stats = [p["engine_metrics"] for p in members if p.get("engine_metrics")]
            if engine_stats:
                lines.append(f"  Engine blunders / 100 own moves        {statistics.mean(x['blunders_per_100'] for x in engine_stats):.2f}")
                lines.append(f"  Mean centipawn loss                    {statistics.mean(x['mean_cp_loss'] for x in engine_stats):.1f}")
                lines.append(f"  Games engine-analyzed                  {sum(x['games_engine_analyzed'] for x in engine_stats)}")
                piece_totals = {
                    piece: sum(x["blunder_pieces"].get(piece, 0) for x in engine_stats)
                    for piece in ("P", "N", "B", "R", "Q", "K")
                }
                piece_text = ", ".join(
                    f"{piece}: {count}" for piece, count in piece_totals.items() if count
                )
                if piece_text:
                    lines.append(f"  Blunders by moved piece                 {piece_text}")
            lines.append("")

        lines.extend([
            "INTERPRETATION AND LIMITATIONS",
            "-" * 78,
            "• These are sample averages, not evidence that a metric causes improvement.",
            "• Earliest archived rating is an observed starting point, not necessarily account creation.",
            "• Players must have enough games and history to qualify; others remain unclassified.",
            "• Score, game length, captures, checks, and rating volatility are not substitutes for engine blunder analysis.",
            "• Chess.com does not consistently provide per-move clock data, so time-management comparisons may be unavailable.",
            "• To reduce bias, compare both groups' games within the same rating band.",
            "• The sample is user-supplied; this tool cannot enumerate every Chess.com account."
        ])
        if errors:
            lines.extend(["", "DATA COLLECTION ERRORS", "-" * 78] + errors)
        self._write("\n".join(lines))

    def _poll(self):
        # Drain progress messages and detect the final event without touching Tk from worker.
        done = None
        while self.queue:
            item = self.queue.pop(0)
            if item[0] == "progress":
                self.status.set(item[1])
            elif item[0] == "done":
                done = item
        if done:
            _, results, errors, settings = done
            self._finish(results, errors, settings)
            return
        if self.running:
            self.window.after(250, self._poll)

    def export_csv(self):
        if not self.results:
            return
        path = filedialog.asksaveasfilename(
            parent=self.window, defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="chess_improvement_study.csv"
        )
        if not path:
            return
        fields = [
            "username", "cohort", "first_date", "last_date",
            "first_rating", "current_rating", "rating_gain",
            "game_count", "months_active", "score_pct",
            "average_opponent", "rating_volatility",
            "band_game_count", "band_score_pct", "band_avg_opponent",
            "engine_blunders_per_100", "engine_mean_cp_loss", "engine_games_analyzed"
        ]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            export_rows = []
            for player in self.results:
                row = dict(player)
                engine = player.get("engine_metrics") or {}
                row["engine_blunders_per_100"] = engine.get("blunders_per_100")
                row["engine_mean_cp_loss"] = engine.get("mean_cp_loss")
                row["engine_games_analyzed"] = engine.get("games_engine_analyzed")
                export_rows.append(row)
            writer.writerows(export_rows)
        messagebox.showinfo("Export complete", f"Saved results to:\n{path}")


def open_improvement_study(parent):
    return ImprovementStudyWindow(parent)
