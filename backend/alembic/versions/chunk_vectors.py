"""Derive vectors from JSON without changing the original embedding."""

import sqlalchemy as sa

from alembic import op

revision = "chunk_vectors"
down_revision = "run_trace"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        op.add_column("document_chunks", sa.Column("embedding_vector", sa.JSON))
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""
        CREATE FUNCTION agentlab_minilm(value json) RETURNS vector
        LANGUAGE plpgsql IMMUTABLE STRICT AS $$
        DECLARE result vector;
        BEGIN
            IF json_typeof(value) <> 'array' OR json_array_length(value) <> 384 THEN
                RETURN NULL;
            END IF;
            result := value::text::vector(384);
            IF vector_norm(result) = 0 THEN RETURN NULL; END IF;
            RETURN result;
        EXCEPTION WHEN data_exception THEN RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        ALTER TABLE document_chunks ADD COLUMN embedding_vector vector(384)
        GENERATED ALWAYS AS (CASE WHEN embedding_model = 'all-MiniLM-L6-v2'
          THEN agentlab_minilm(embedding::json) END) STORED
    """)


def downgrade():
    op.drop_column("document_chunks", "embedding_vector")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION agentlab_minilm(json)")
