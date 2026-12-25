"""
cli.py
------
Ask OmniQuery a question from the terminal.

Usage
-----
  python cli.py "What is the capital of France?"
  python cli.py "I'm Bruce Wayne. Who won the most recent F1 race?" --verbose

The CLI runs the same agent as POST /ask, behind the same border: private
details are kept out of every web search. Nothing is saved to the database.
"""

import argparse
import sys

from langchain_core.messages import HumanMessage

from app.graph import run_agent_traced


def run_query(query: str, verbose: bool = False) -> None:
    """Run the agent on a single query and print the result."""
    try:
        result = run_agent_traced([HumanMessage(content=query)])
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if verbose:
        for search in result.searches or ["nothing left this machine"]:
            print(f"Sent       : {search}")
        if result.held:
            print(f"Held back  : {', '.join(result.held)}")
        print("-" * 60)

    print(result.answer)

    if verbose and result.sources:
        print("-" * 60)
        for source in result.sources:
            print(f"{source['title']}\n  {source['url']}")


def main() -> None:
    # Windows uses cp1252 when output is piped; force UTF-8 so answers with
    # non-ASCII characters can be redirected to a file.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Ask OmniQuery a question. Private details are kept out of web searches.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            '  python cli.py "What is Python?"\n'
            '  python cli.py "Latest AI news" --verbose\n'
        ),
    )
    parser.add_argument("query", help="The question to answer.")
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show what was sent, what was held back, and the sources.",
    )
    args = parser.parse_args()
    run_query(args.query, verbose=args.verbose)


if __name__ == "__main__":
    main()
