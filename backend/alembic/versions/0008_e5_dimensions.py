"""Switch new semantic indexes to 384-dimensional E5 vectors.

Existing index rows are intentionally removed: the model/chunker change requires
running index-public again, while legal source versions and chat citations remain.

Revision ID: 0008_e5_dimensions
Revises: 0007_retrieval_chat
"""

from alembic import op

revision = "0008_e5_dimensions"
down_revision = "0007_retrieval_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        TRUNCATE TABLE public_chunk,private_vector,retrieval_index;
        DROP INDEX public_chunk_vector;
        DROP INDEX private_vector_hnsw;
        ALTER TABLE public_chunk ALTER COLUMN embedding TYPE vector(384)
          USING embedding::vector(384);
        ALTER TABLE private_vector ALTER COLUMN embedding TYPE vector(384)
          USING embedding::vector(384);
        ALTER TABLE retrieval_index DROP CONSTRAINT retrieval_index_dimension_check;
        ALTER TABLE retrieval_index ADD CONSTRAINT retrieval_index_dimension_check CHECK(dimension=384);
        CREATE INDEX public_chunk_vector ON public_chunk USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX private_vector_hnsw ON private_vector USING hnsw (embedding vector_cosine_ops);
    """)


def downgrade() -> None:
    op.execute("""
        TRUNCATE TABLE public_chunk,private_vector,retrieval_index;
        DROP INDEX public_chunk_vector;
        DROP INDEX private_vector_hnsw;
        ALTER TABLE public_chunk ALTER COLUMN embedding TYPE vector(1024)
          USING embedding::vector(1024);
        ALTER TABLE private_vector ALTER COLUMN embedding TYPE vector(1024)
          USING embedding::vector(1024);
        ALTER TABLE retrieval_index DROP CONSTRAINT retrieval_index_dimension_check;
        ALTER TABLE retrieval_index ADD CONSTRAINT retrieval_index_dimension_check CHECK(dimension=1024);
        CREATE INDEX public_chunk_vector ON public_chunk USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX private_vector_hnsw ON private_vector USING hnsw (embedding vector_cosine_ops);
    """)
