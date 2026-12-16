import cli
from app.graph import AgentResult


def test_cli_masks_the_question_and_restores_the_answer(monkeypatch):
    seen = []

    def fake_agent(messages):
        seen.append(messages[-1].content)
        return AgentResult("Hello <PERSON_1>", "llm", [])

    monkeypatch.setattr(cli, "run_agent_traced", fake_agent)
    result = cli.ask("I'm John Smith, say hi")

    assert seen == ["I'm <PERSON_1>, say hi"]
    assert result["answer"] == "Hello John Smith"
    assert result["masked"] == 1 and result["searches"] == []
