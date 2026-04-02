from __future__ import annotations

import re

import nltk
import pymorphy3 as pymorphy2
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

class TextPreprocessor:

    EXTRA_STOPWORDS = {"это", "весь", "который", "свой", "наш", "ваш", "такой"}

    CYRILLIC_RE = re.compile(r"[^\u0400-\u04FF\s]")

    def __init__(self) -> None:
        self.morph = pymorphy2.MorphAnalyzer()
        try:
            self.stop_words = set(stopwords.words("russian")) | self.EXTRA_STOPWORDS
        except LookupError:
            nltk.download("stopwords", quiet=True)
            self.stop_words = set(stopwords.words("russian")) | self.EXTRA_STOPWORDS

    def preprocess(self, text: str) -> list[str]:
        if not text or not text.strip():
            return []

        text = text.lower()
        text = self.CYRILLIC_RE.sub(" ", text)

        try:
            tokens = word_tokenize(text, language="russian")
        except LookupError:
            nltk.download("punkt", quiet=True)
            nltk.download("punkt_tab", quiet=True)
            tokens = word_tokenize(text, language="russian")

        tokens = [t for t in tokens if t not in self.stop_words and len(t) > 2]
        return [self.morph.parse(t)[0].normal_form for t in tokens]

    def preprocess_batch(self, texts: list[str]) -> list[list[str]]:
        return [self.preprocess(t) for t in texts]
