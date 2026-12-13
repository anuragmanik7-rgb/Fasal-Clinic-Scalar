"""The result slip reads out a short summary (problem + what to do), never the whole report."""
from agents import output_agent as oa


def test_short_answer_is_read_whole(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert oa.spoken_summary("Leaf blast on rice. Remove badly hit leaves.", "en") == "Leaf blast on rice. Remove badly hit leaves."


def test_long_answer_is_cut_to_75_words_at_a_sentence(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    text = "Leaf blast found on your rice. " + " ".join(f"Step {i} keeps the field clean and dry today." for i in range(30))
    out = oa.spoken_summary(text, "en")
    assert out.startswith("Leaf blast found on your rice.") and len(out.split()) <= 75 and out.endswith(".")


def test_hindi_sentences_end_at_danda(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    text = "धान में झोंका रोग है। " + "खेत में पानी कम रखें और ज़्यादा खराब पत्ते तोड़कर नष्ट करें। " * 12
    out = oa.spoken_summary(text, "hi")
    assert out.startswith("धान में झोंका रोग है।") and len(out.split()) <= 75 and out.endswith("।")


def test_ai_summary_with_a_new_number_is_rejected(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    from utils import genai_handler
    monkeypatch.setattr(genai_handler, "generate_text", lambda p: "Leaf blast. Spray 999 ml per acre now.")
    text = "Leaf blast found on your rice. " + "Keep the field clean and drain extra water. " * 15
    out = oa.spoken_summary(text, "en")
    assert "999" not in out and out.startswith("Leaf blast found on your rice.")


def test_ai_summary_used_when_it_keeps_to_the_facts(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    from utils import genai_handler
    monkeypatch.setattr(genai_handler, "generate_text", lambda p: "Summary: Your rice has leaf blast. Drain extra water and keep the field clean.")
    text = "Leaf blast found on your rice. " + "Keep the field clean and drain extra water. " * 15
    assert oa.spoken_summary(text, "en") == "Your rice has leaf blast. Drain extra water and keep the field clean."
