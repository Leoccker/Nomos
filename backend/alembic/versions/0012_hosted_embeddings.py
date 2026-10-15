"""Switch semantic indexes to 768-dimensional gemini-embedding-2 vectors (ADR-002, 2026-10-15).

E5 rows cannot be converted and are removed: run index-public again. Chat citations keep their
frozen quoted text and source version, so old answers stay readable without the E5 chunks.

Revision ID: 0012_hosted_embeddings
Revises: 0011_case_law_note
"""

from alembic import op

revision = "0012_hosted_embeddings"
down_revision = "0011_case_law_note"
branch_labels = None
depends_on = None


def _dimension(size: int) -> str:
    return f"""
        TRUNCATE TABLE public_chunk,private_vector,retrieval_index;
        DROP INDEX public_chunk_vector;
        DROP INDEX private_vector_hnsw;
        ALTER TABLE public_chunk ALTER COLUMN embedding TYPE vector({size})
          USING embedding::vector({size});
        ALTER TABLE private_vector ALTER COLUMN embedding TYPE vector({size})
          USING embedding::vector({size});
        ALTER TABLE retrieval_index DROP CONSTRAINT retrieval_index_dimension_check;
        ALTER TABLE retrieval_index ADD CONSTRAINT retrieval_index_dimension_check CHECK(dimension={size});
        CREATE INDEX public_chunk_vector ON public_chunk USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX private_vector_hnsw ON private_vector USING hnsw (embedding vector_cosine_ops);
    """


def upgrade() -> None:
    op.execute(_dimension(768))


def downgrade() -> None:
    op.execute(_dimension(384))
