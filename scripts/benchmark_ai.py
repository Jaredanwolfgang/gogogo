"""可复现的 AI 强度评估；双方交换颜色，使用未训练的随机开局。"""
import argparse
import json
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gogogo.ai import make_strategy
from gogogo.model import Stone
from gogogo.rules import GameFactory


def benchmark(stronger, weaker, games, seed):
    results = {"stronger": stronger, "weaker": weaker, "games": games,
               "seed": seed, "random_opening_plies": 6, "wins": 0, "draws": 0, "losses": 0,
               "by_color": {"black": [0, 0, 0], "white": [0, 0, 0]}}
    start = time.monotonic()
    for index in range(games):
        game = GameFactory().create("reversi", 8)
        rng = random.Random(seed + index // 2)
        for _ in range(6):
            game.play(*rng.choice(game.legal_moves()))
        strong_color = Stone.BLACK if index % 2 == 0 else Stone.WHITE
        strategies = {strong_color: make_strategy(stronger, seed + index),
                      strong_color.opponent: make_strategy(weaker, seed + index + 10000)}
        while game.state.outcome is None:
            game.play(*strategies[game.state.turn].choose(game))
        winner = game.state.outcome.winner
        result = 0 if winner == strong_color else 1 if winner is None else 2
        results[("wins", "draws", "losses")[result]] += 1
        results["by_color"]["black" if strong_color == Stone.BLACK else "white"][result] += 1
        print(f"{stronger} vs {weaker}: {index + 1}/{games} W/D/L "
              f"{results['wins']}/{results['draws']}/{results['losses']}", file=sys.stderr, flush=True)
    results["win_rate"] = results["wins"] / games
    results["score_rate"] = (results["wins"] + results["draws"] / 2) / games
    results["seconds"] = round(time.monotonic() - start, 2)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stronger", choices=("heuristic", "mcts"), default="heuristic")
    parser.add_argument("--games", type=int, default=40)
    parser.add_argument("--seed", type=int, default=20261201)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.games < 2 or args.games % 2:
        parser.error("games 须为不小于 2 的偶数，保证双方交换颜色")
    result = benchmark(args.stronger, "random" if args.stronger == "heuristic" else "heuristic", args.games, args.seed)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text)
