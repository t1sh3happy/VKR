from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

@dataclass
class Keyword:
    word: str
    score: float

class KeywordExtractor:

    def __init__(
        self,
        max_features: int = 100,
        top_n: int = 15,
    ) -> None:
        self.max_features = max_features
        self.top_n = top_n

    def extract(self, token_lists: list[list[str]], raw_texts: list[str]) -> list[Keyword]:
        if not raw_texts:
            return []

        tfidf_kws = self._tfidf_keywords(token_lists)
        rake_kws  = self._rake_keywords(raw_texts)

        all_words = set(k.word for k in tfidf_kws) | set(k.word for k in rake_kws)
        tfidf_map = {k.word: k.score for k in tfidf_kws}
        rake_map  = {k.word: k.score for k in rake_kws}

        combined: list[Keyword] = []
        for w in all_words:
            t = tfidf_map.get(w, 0.0)
            r = rake_map.get(w, 0.0)
            combined.append(Keyword(word=w, score=round((t + r) / 2, 4)))

        combined.sort(key=lambda x: x.score, reverse=True)
        return combined[: self.top_n]

    def _tfidf_keywords(self, token_lists: list[list[str]]) -> list[Keyword]:
        from sklearn.feature_extraction.text import TfidfVectorizer

        docs = [" ".join(t) for t in token_lists]
        if not any(docs):
            return []
        try:
            tfidf = TfidfVectorizer(
                max_features=self.max_features,
                ngram_range=(1, 2),
                min_df=1,
            )
            X = tfidf.fit_transform(docs)
            scores = X.mean(axis=0).A1
            feature_names = tfidf.get_feature_names_out()

            max_score = scores.max() or 1.0
            return [
                Keyword(word=feature_names[i], score=float(scores[i] / max_score))
                for i in scores.argsort()[-self.top_n:][::-1]
            ]
        except Exception:
            return []

    def _rake_keywords(self, raw_texts: list[str]) -> list[Keyword]:

        STOP = {
            "и", "в", "на", "с", "по", "к", "о", "из", "для", "не",
            "но", "а", "или", "что", "как", "то", "это", "при", "до",
        }
        phrase_scores: dict[str, float] = defaultdict(float)
        word_freq: dict[str, int] = defaultdict(int)
        word_degree: dict[str, int] = defaultdict(int)

        for text in raw_texts:
            text = text.lower()
            text = re.sub(r"[^\u0400-\u04FF\s]", " ", text)

            phrases = re.split(r"\s+", text)
            current: list[str] = []
            for word in phrases:
                if word in STOP or not word:
                    if current:
                        for w in current:
                            word_freq[w] += 1
                            word_degree[w] += len(current) - 1
                    current = []
                else:
                    current.append(word)
            if current:
                for w in current:
                    word_freq[w] += 1
                    word_degree[w] += len(current) - 1

        word_score = {
            w: (word_degree[w] + word_freq[w]) / max(word_freq[w], 1)
            for w in word_freq
        }

        keywords = [Keyword(word=w, score=round(s, 4)) for w, s in word_score.items()]
        if not keywords:
            return []
        max_s = max(k.score for k in keywords) or 1.0
        for k in keywords:
            k.score /= max_s
        keywords.sort(key=lambda x: x.score, reverse=True)
        return keywords[: self.top_n]
