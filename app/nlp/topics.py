from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

MIN_DOCS_FOR_LDA = 10
MAX_TOPICS = 8

@dataclass
class Topic:
    id: int
    label: str
    keywords: list[str]
    doc_count: int
    coherence: float = 0.0

class TopicModeler:

    def __init__(self) -> None:
        self._model = None
        self._dictionary = None

    def build_model(self, token_lists: list[list[str]]) -> list[Topic]:
        if not token_lists:
            return []

        if len(token_lists) < MIN_DOCS_FOR_LDA:
            logger.info("Too few docs (%d), using K-means fallback", len(token_lists))
            return self._kmeans_fallback(token_lists)

        try:
            return self._lda_model(token_lists)
        except Exception as e:
            logger.error("LDA failed: %s, falling back to K-means", e)
            return self._kmeans_fallback(token_lists)

    def _lda_model(self, token_lists: list[list[str]]) -> list[Topic]:
        from gensim import corpora
        from gensim.models import CoherenceModel, LdaModel

        dictionary = corpora.Dictionary(token_lists)
        dictionary.filter_extremes(no_below=2, no_above=0.9)
        corpus = [dictionary.doc2bow(t) for t in token_lists]

        if not dictionary:
            return []

        max_k = min(MAX_TOPICS + 1, len(token_lists) // 2 + 1)
        best_model, best_score, best_k = None, -1.0, 2

        for k in range(2, max(3, max_k)):
            try:
                model = LdaModel(
                    corpus=corpus,
                    id2word=dictionary,
                    num_topics=k,
                    passes=10,
                    alpha="auto",
                    eta="auto",
                    random_state=42,
                )
                cm = CoherenceModel(
                    model=model,
                    texts=token_lists,
                    dictionary=dictionary,
                    coherence="c_v",
                )
                score = cm.get_coherence()
                if score > best_score:
                    best_score, best_model, best_k = score, model, k
            except Exception:
                continue

        if best_model is None:
            return []

        final = LdaModel(
            corpus=corpus,
            id2word=dictionary,
            num_topics=best_k,
            passes=15,
            alpha="auto",
            eta="auto",
            random_state=42,
        )
        self._model = final
        self._dictionary = dictionary

        topics = []
        doc_topic_dist = [final.get_document_topics(bow) for bow in corpus]

        for topic_id in range(best_k):
            words = [w for w, _ in final.show_topic(topic_id, topn=10)]
            label = " / ".join(words[:3])
            doc_count = sum(
                1 for dist in doc_topic_dist
                if any(t == topic_id and p > 0.3 for t, p in dist)
            )
            topics.append(Topic(
                id=topic_id,
                label=label,
                keywords=words,
                doc_count=doc_count,
                coherence=round(best_score, 4),
            ))
        return topics

    def _kmeans_fallback(self, token_lists: list[list[str]]) -> list[Topic]:
        from sklearn.cluster import KMeans
        from sklearn.feature_extraction.text import TfidfVectorizer

        docs = [" ".join(t) for t in token_lists]
        if len(set(docs)) < 2:
            return []

        n_clusters = min(3, len(docs))
        tfidf = TfidfVectorizer(max_features=100)
        try:
            X = tfidf.fit_transform(docs)
        except ValueError:
            return []

        km = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        labels = km.fit_predict(X)
        feature_names = tfidf.get_feature_names_out()

        topics = []
        for i in range(n_clusters):
            center = km.cluster_centers_[i]
            top_idx = center.argsort()[-10:][::-1]
            words = [feature_names[j] for j in top_idx]
            count = int((labels == i).sum())
            topics.append(Topic(
                id=i,
                label=" / ".join(words[:3]),
                keywords=list(words),
                doc_count=count,
            ))
        return topics
