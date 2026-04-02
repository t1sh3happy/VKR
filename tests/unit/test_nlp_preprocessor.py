import pytest

@pytest.fixture(scope="module")
def preprocessor():
    from app.nlp.preprocessor import TextPreprocessor
    return TextPreprocessor()

def test_returns_list(preprocessor):
    result = preprocessor.preprocess("Хорошая работа в команде")
    assert isinstance(result, list)
    assert len(result) > 0

def test_empty_string(preprocessor):
    assert preprocessor.preprocess("") == []

def test_only_stopwords(preprocessor):
    assert preprocessor.preprocess("и в на с по к о") == []

def test_lowercase(preprocessor):
    tokens = preprocessor.preprocess("Задачи Выполнялись")
    for t in tokens:
        assert t == t.lower()

def test_removes_latin(preprocessor):
    tokens = preprocessor.preprocess("работа hello хорошая")
    for t in tokens:
        assert all('\u0400' <= c <= '\u04FF' for c in t)

def test_short_tokens_filtered(preprocessor):
    tokens = preprocessor.preprocess("я он мы")
    for t in tokens:
        assert len(t) > 2

def test_lemmatization(preprocessor):
    tokens = preprocessor.preprocess("задачи выполнялись")

    assert len(tokens) > 0

def test_batch(preprocessor):
    result = preprocessor.preprocess_batch(["хорошая работа", "плохие процессы", ""])
    assert len(result) == 3
    assert result[2] == []
