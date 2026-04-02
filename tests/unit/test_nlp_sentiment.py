import pytest
from unittest.mock import patch
from app.nlp.sentiment import SentimentAnalyzer, SentimentResult

@pytest.fixture
def analyzer(tmp_path):
    lex = tmp_path / "lex.csv"
    lex.write_text(
        "хороший,A,d,positive\nплохой,A,d,negative\n"
        "отличный,A,d,positive\nужасный,A,d,negative\nnормальный,A,d,neutral\n",
        encoding="utf-8",
    )
    return SentimentAnalyzer(lexicon_path=str(lex))

def test_lexicon_loaded(analyzer):
    assert len(analyzer.lexicon) == 5
    assert analyzer.lexicon["хороший"] == 1.0
    assert analyzer.lexicon["плохой"] == -1.0

def test_lexicon_positive(analyzer):
    assert analyzer._analyze_lexicon(["хороший", "отличный"]) > 0

def test_lexicon_negative(analyzer):
    assert analyzer._analyze_lexicon(["плохой", "ужасный"]) < 0

def test_lexicon_empty(analyzer):
    assert analyzer._analyze_lexicon([]) == 0.0

def test_lexicon_unknown(analyzer):
    assert analyzer._analyze_lexicon(["неизвестный"]) == 0.0

def test_adaptive_weight_high_conf(analyzer):
    with patch.object(analyzer, "_analyze_ml", return_value=(0.9, 0.8)):
        with patch.object(analyzer, "_analyze_lexicon", return_value=0.1):
            r = analyzer.analyze(["тест"], "тест")

            assert r.label == "positive"

def test_adaptive_weight_low_conf(analyzer):
    with patch.object(analyzer, "_analyze_ml", return_value=(-0.5, 0.3)):
        with patch.object(analyzer, "_analyze_lexicon", return_value=0.8):
            r = analyzer.analyze(["тест"], "тест")

            assert r.label == "positive"

def test_neutral_label(analyzer):
    with patch.object(analyzer, "_analyze_ml", return_value=(0.0, 0.5)):
        with patch.object(analyzer, "_analyze_lexicon", return_value=0.0):
            r = analyzer.analyze(["тест"], "тест")
            assert r.label == "neutral"

def test_negative_label(analyzer):
    with patch.object(analyzer, "_analyze_ml", return_value=(-0.9, 0.9)):
        with patch.object(analyzer, "_analyze_lexicon", return_value=-0.5):
            r = analyzer.analyze(["тест"], "тест")
            assert r.label == "negative"

def test_batch(analyzer):
    with patch.object(analyzer, "_analyze_ml", return_value=(0.5, 0.7)):
        with patch.object(analyzer, "_analyze_lexicon", return_value=0.3):
            results = analyzer.analyze_batch([["t1"], ["t2"]], ["t1", "t2"])
            assert len(results) == 2
            assert all(isinstance(r, SentimentResult) for r in results)
