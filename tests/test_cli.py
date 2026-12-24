import cli
from app.graph import AgentResult


def test_verbose_shows_what_left_and_what_stayed(monkeypatch, capsys):
    result = AgentResult("Max won.", "web_search", ["f1 race winner"], [], ["name"])
    monkeypatch.setattr(cli, "run_agent_traced", lambda messages: result)
    cli.run_query("I'm John Smith, who won?", verbose=True)
    out = capsys.readouterr().out
    assert "Sent       : f1 race winner" in out and "Held back  : name" in out and "Max won." in out
