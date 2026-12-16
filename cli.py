"""
cli.py
------
Ask OmniQuery a question from the terminal.

Usage
-----
  python cli.py "What is the capital of France?"
  python cli.py "I'm Priya Shah. Who won the most recent F1 race?" --verbose

The CLI runs the same agent as POST /ask, with the same privacy step:
personal details are masked before the model reads the question, and
restored in the answer on this machine. Nothing is saved to the database.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from langchain_core.messages import HumanMessage

from app.anonymizer import anonymize, deanonymize
from app.graph import run_agent_traced


def ask(query: str) -> dict:
    """Mask *query*, run the agent, and restore the answer."""
    masked_query, mapping = anonymize(query, {})
    result = run_agent_traced([HumanMessage(content=masked_query)])
    return {
        "answer": deanonymize(result.answer, mapping),
        "source": result.source,
        "model_query": masked_query,
        "masked": len(mapping),
        "searches": result.searches,
        "sources": result.sources,
    }


def run_query(query: str, verbose: bool = False) -> None:
    """Run the agent on a single query and print the result."""
    try:
        result = ask(query)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if verbose:
        print(f"Model read : {result['model_query']}")
        print(f"Masked     : {result['masked']} detail(s)")
        if result["searches"]:
            for search in result["searches"]:
                print(f"Sent       : {search}")
        else:
            print("Sent       : nothing left this machine")
        print("-" * 60)

    print(result["answer"])

    if verbose and result["sources"]:
        print("-" * 60)
        for source in result["sources"]:
            print(f"{source['title']}\n  {source['url']}")


def main() -> None:
    # Windows uses cp1252 when output is piped; force UTF-8 so answers with
    # non-ASCII characters can be redirected to a file.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Ask OmniQuery a question. Personal details are masked before the model reads it.",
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
        help="Show what the model read, what was sent, and the sources.",
    )
    args = parser.parse_args()
    run_query(args.query, verbose=args.verbose)


if __name__ == "__main__":
    main()
