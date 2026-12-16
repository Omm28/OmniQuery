from langchain_core.messages import AIMessage, HumanMessage

from app.nodes import _detect_topic_shift, _keywords


def test_keywords_drop_stopwords_and_short_words():
    assert _keywords("What is the latest IPL score today?") == {"ipl", "score", "today"}


def test_single_turn_is_never_a_shift():
    assert _detect_topic_shift([HumanMessage(content="Who won the IPL match?")]) is False


def test_follow_up_on_same_topic_is_not_a_shift():
    msgs = [
        HumanMessage(content="Who won the IPL match yesterday?"),
        AIMessage(content="Chennai beat Mumbai by 5 wickets."),
        HumanMessage(content="Who was player of the IPL match?"),
    ]
    assert _detect_topic_shift(msgs) is False


def test_unrelated_question_is_a_shift():
    msgs = [
        HumanMessage(content="Who won the IPL match yesterday?"),
        AIMessage(content="Chennai beat Mumbai by 5 wickets."),
        HumanMessage(content="Current bitcoin price in dollars"),
    ]
    assert _detect_topic_shift(msgs) is True


def test_compares_against_prior_human_turn_not_ai_answer():
    # The AI answer shares words with the new query, but the human turns don't.
    msgs = [
        HumanMessage(content="Weather forecast Bangalore"),
        AIMessage(content="Bitcoin is unrelated, but Bangalore will be sunny."),
        HumanMessage(content="Bitcoin price"),
    ]
    assert _detect_topic_shift(msgs) is True
