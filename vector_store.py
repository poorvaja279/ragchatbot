import sqlite3
import numpy as np
import pickle
import uuid
from typing import List, Dict, Optional


class VectorStore:
    def __init__(self, db_path: str = "vector_store.db"):
        self.db_path = db_path
        self.init_database()

    def init_database(self):
        """
        Initialize SQLite database
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    document_hash TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    user_id INTEGER,
                    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    chunk_count INTEGER NOT NULL,
                    UNIQUE(document_hash, user_id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    FOREIGN KEY (document_id)
                        REFERENCES documents (id)
                        ON DELETE CASCADE
                )
            """)

            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_document_hash ON documents(document_hash)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_document_id ON chunks(document_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_id ON documents(user_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_hash ON documents(user_id, document_hash)"
            )

            conn.commit()

    def document_exists(
        self,
        document_hash: str,
        user_id: Optional[int] = None
    ) -> bool:
        """
        Check if document exists
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            if user_id is not None:
                cursor.execute(
                    "SELECT 1 FROM documents WHERE document_hash = ? AND user_id = ?",
                    (document_hash, user_id)
                )
            else:
                cursor.execute(
                    "SELECT 1 FROM documents WHERE document_hash = ?",
                    (document_hash,)
                )

            return cursor.fetchone() is not None

    def store_document(
        self,
        document_hash: str,
        filename: str,
        chunks: List[str],
        embeddings: np.ndarray,
        user_id: Optional[int] = None
    ) -> str:
        """
        Store document + embeddings
        """
        document_id = str(uuid.uuid4())

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO documents (
                    id, document_hash, filename, user_id, chunk_count
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                document_id,
                document_hash,
                filename,
                user_id,
                len(chunks)
            ))

            for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                chunk_id = str(uuid.uuid4())
                embedding_blob = pickle.dumps(embedding)

                cursor.execute("""
                    INSERT INTO chunks (
                        id, document_id, chunk_index, content, embedding
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    chunk_id,
                    document_id,
                    i,
                    chunk,
                    embedding_blob
                ))

            conn.commit()

        return document_id

    def search_similar(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        user_id: Optional[int] = None
    ) -> List[Dict]:
        """
        Cosine similarity search
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            if user_id is not None:
                cursor.execute("""
                    SELECT c.id, c.content, c.embedding, c.document_id, d.filename
                    FROM chunks c
                    JOIN documents d ON c.document_id = d.id
                    WHERE d.user_id = ?
                """, (user_id,))
            else:
                cursor.execute("""
                    SELECT c.id, c.content, c.embedding, c.document_id, d.filename
                    FROM chunks c
                    JOIN documents d ON c.document_id = d.id
                """)

            results = []

            for row in cursor.fetchall():
                chunk_id, content, embedding_blob, doc_id, filename = row
                stored_embedding = pickle.loads(embedding_blob)

                similarity = self._cosine_similarity(
                    query_embedding,
                    stored_embedding
                )

                results.append({
                    "chunk_id": chunk_id,
                    "content": content,
                    "similarity": float(similarity),
                    "document_id": doc_id,
                    "filename": filename
                })

            results.sort(
                key=lambda x: x["similarity"],
                reverse=True
            )

            return results[:top_k]

    def _cosine_similarity(
        self,
        vec1: np.ndarray,
        vec2: np.ndarray
    ) -> float:
        dot = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot / (norm1 * norm2)

    def list_documents(
        self,
        user_id: Optional[int] = None
    ) -> List[Dict]:
        """
        List documents
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            if user_id is not None:
                cursor.execute("""
                    SELECT id, filename, upload_date, chunk_count, document_hash
                    FROM documents
                    WHERE user_id = ?
                    ORDER BY upload_date DESC
                """, (user_id,))
            else:
                cursor.execute("""
                    SELECT id, filename, upload_date, chunk_count, document_hash
                    FROM documents
                    ORDER BY upload_date DESC
                """)

            return [
                {
                    "id": row[0],
                    "filename": row[1],
                    "upload_date": row[2],
                    "chunk_count": row[3],
                    "document_hash": row[4]
                }
                for row in cursor.fetchall()
            ]

    def delete_document(
        self,
        document_id: str,
        user_id: Optional[int] = None
    ) -> bool:
        """
        Delete document
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            if user_id is not None:
                cursor.execute(
                    "SELECT 1 FROM documents WHERE id = ? AND user_id = ?",
                    (document_id, user_id)
                )
            else:
                cursor.execute(
                    "SELECT 1 FROM documents WHERE id = ?",
                    (document_id,)
                )

            if not cursor.fetchone():
                return False

            cursor.execute(
                "DELETE FROM documents WHERE id = ?",
                (document_id,)
            )
            conn.commit()

            return True
