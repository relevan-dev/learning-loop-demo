"""The command line: setup, agent, loop, test, ship, rollback, reset, serve."""

import argparse
import asyncio
import json


def main() -> None:
    parser = argparse.ArgumentParser(prog="loop")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="build the baseline index, point the alias, and create the UBI indexes")
    agent = commands.add_parser("agent", help="run the shopping agent over every customer request")
    agent.add_argument("--replay", action="store_true", help="replay fixed search sequences, no language model")
    commands.add_parser("dashboards", help="load the UBI dashboard into OpenSearch Dashboards")
    commands.add_parser("loop", help="build the scorecard, write TRIAGE.md, and test the candidate")
    fix = commands.add_parser("fix", help="play back a recorded coding-agent fix and apply it to the candidate")
    fix.add_argument("name", nargs="?", help="a folder in presenter/recordings; defaults to the next one")
    fix.add_argument("--speed", type=float, default=1.0, help="playback speed; 2 is twice as fast")
    commands.add_parser("test", help="test the candidate against the live config on the judged queries")
    ship_parser = commands.add_parser("ship", help="promote the candidate to live")
    ship_parser.add_argument("--reason", default="")
    commands.add_parser("rollback", help="undo the last promotion")
    commands.add_parser("reset", help="start over: baseline config, no UBI data, empty ledger")
    serve = commands.add_parser("serve", help="run the web app")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    from loop import configs, evaluate, learning_loop, opensearch, ship

    if args.command == "setup":
        if not configs.exists("live"):
            configs.copy("baseline", "live")
        if not configs.exists("candidate"):
            configs.copy("live", "candidate")
        index = opensearch.ensure_index(configs.load("live"))
        opensearch.point_alias(index)
        opensearch.init_ubi()
        print(f"live index {index} is behind the alias '{opensearch.ALIAS}'. UBI indexes are ready.")
    elif args.command == "dashboards":
        from loop import dashboards

        print(f"dashboard: {dashboards.install()}")
    elif args.command == "agent":
        from loop import agent as agent_module

        sessions = asyncio.run(agent_module.run(replay=args.replay))
        found = sum(s.outcome != "gave up" for s in sessions)
        searches = sum(len(s.searches) for s in sessions)
        print(f"\n{found}/{len(sessions)} requests found, {searches} searches")
    elif args.command == "loop":
        result = learning_loop.run()
        print(open("TRIAGE.md").read())
        if result["fix"]["status"] == "waiting":
            print("The candidate matches live. Hand TRIAGE.md to your agent.")
        else:
            print_test(result["test"])
    elif args.command == "fix":
        from loop import replay_fix

        replay_fix.play(args.name, args.speed)
    elif args.command == "test":
        print(configs.diff("live", "candidate") or "The candidate matches live.")
        print_test(evaluate.test_candidate())
    elif args.command == "ship":
        row = ship.ship(args.reason)
        print(f"shipped {row['from']} → {row['to']}: nDCG@10 {row['ndcg_before']} → {row['ndcg_after']}")
    elif args.command == "rollback":
        print(json.dumps(ship.rollback(), indent=2))
    elif args.command == "reset":
        ship.reset()
        print("reset: baseline config is live, UBI data and ledger are empty")
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("loop.server:app", port=args.port)


def print_test(result: dict) -> None:
    live, candidate = result["live"], result["candidate"]
    print(f"\n{'':24}{'live':>10}{'candidate':>12}")
    for label, key in [("nDCG@10", "ndcg"), ("success@10", "success"), ("zero-result queries", "zero_results"),
                       ("no-answer with results", "wrong_results")]:
        print(f"{label:24}{live[key]:>10}{candidate[key]:>12}")
    for title, rows in (("Wins", result["wins"]), ("Losses", result["losses"])):
        print(f"\n{title}:")
        for c in rows:
            print(f"  {c['query']:24} {c['before']:.2f} → {c['after']:.2f}   now: {c['top_after'][0] if c['top_after'] else 'no results'}")
        if not rows:
            print("  none")
    print(f"\nSign test p = {result['p_value']} ({len(result['wins'])} wins, {len(result['losses'])} losses)")
    for check in result["checks"]:
        print(f"  {'PASS' if check['passed'] else 'FAIL'}  {check['name']}: {check['detail']}")
    print(f"\nGate: {'PASS, ready to ship' if result['passed'] else 'FAIL'}")
