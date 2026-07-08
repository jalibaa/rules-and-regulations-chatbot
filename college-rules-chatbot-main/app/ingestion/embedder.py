from sentence_transformers import SentenceTransformer


class RuleEmbedder:
    def __init__(self, model_name: str = "BAAI/bge-base-en-v1.5"):
        self.model = SentenceTransformer(model_name)

    def embed(self, text: str) -> list:
        return self.model.encode(text, normalize_embeddings=True).tolist()