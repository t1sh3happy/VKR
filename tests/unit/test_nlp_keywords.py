import pytest
from app.nlp.keywords import KeywordExtractor, Keyword

TEXTS  = ["срок задача нагрузка приоритет срок",
          "коммуникация команда обсуждение встреча",
          "задача срок нагрузка срок нагрузка",
          "коммуникация обратная связь информация",
          "документация код ревью инструмент"]
TOKENS = [t.split() for t in TEXTS]

@pytest.fixture
def ex():
    return KeywordExtractor(max_features=50, top_n=10)

def test_returns_keywords(ex):
    result = ex.extract(TOKENS, TEXTS)
    assert len(result) > 0
    assert all(isinstance(k, Keyword) for k in result)

def test_scores_normalized(ex):
    for k in ex.extract(TOKENS, TEXTS):
        assert 0.0 <= k.score <= 1.0

def test_top_n_limit(ex):
    assert len(ex.extract(TOKENS, TEXTS)) <= 10

def test_frequent_in_top(ex):
    top = [k.word for k in ex.extract(TOKENS, TEXTS)[:5]]
    assert "срок" in top or "нагрузка" in top

def test_empty_input(ex):
    assert ex.extract([], []) == []

def test_tfidf_returns_list(ex):
    assert isinstance(ex._tfidf_keywords(TOKENS), list)

def test_rake_returns_list(ex):
    assert isinstance(ex._rake_keywords(TEXTS), list)
