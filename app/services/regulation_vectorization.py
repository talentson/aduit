"""
Regulation Vectorization Service
Implements vectorization and storage for audit regulations
"""

import asyncio
import numpy as np
from app.core.logger import logger
from sqlalchemy.orm import Session

from app.database.models import Regulation
from app.services.model_manager import model_manager
from app.services.vector_service import get_faiss_store


class RegulationVectorizationService:
    """
    Service for vectorizing and storing audit regulations
    """

    def __init__(self):
        self.faiss_store = get_faiss_store()

    async def vectorize_regulations(self, db: Session, batch_size: int = 100):
        """
        Vectorize all regulations and store in FAISS

        Args:
            db: Database session
            batch_size: Batch size for processing

        Returns:
            int: Number of regulations vectorized
        """
        try:
            # Get all regulations
            regulations = db.query(Regulation).all()
            logger.info(f"Found {len(regulations)} regulations to vectorize")

            if not regulations:
                logger.info("No regulations found to vectorize")
                return 0

            # Process in batches
            total_vectorized = 0
            for i in range(0, len(regulations), batch_size):
                batch = regulations[i:i + batch_size]
                logger.info(f"Processing batch {i//batch_size + 1}/{(len(regulations) + batch_size - 1)//batch_size}")

                # Generate texts for vectorization
                texts = []
                regulation_ids = []
                for regulation in batch:
                    # Combine title and content for better vector representation
                    text = f"{regulation.title} {regulation.content}"
                    texts.append(text)
                    regulation_ids.append(regulation.regulation_id)

                # Generate vectors
                vectors = await self._generate_vectors(texts)

                if vectors:
                    # Add vectors to FAISS
                    await self.faiss_store.add_vectors(regulation_ids, vectors)
                    total_vectorized += len(batch)
                    logger.info(f"Vectorized {len(batch)} regulations in this batch")
                else:
                    logger.warning(f"Failed to generate vectors for batch {i//batch_size + 1}")

            logger.success(f"Successfully vectorized {total_vectorized} regulations")
            return total_vectorized
        except Exception as e:
            logger.error(f"Error vectorizing regulations: {e}")
            return 0

    async def _generate_vectors(self, texts: list) -> np.ndarray:
        """
        Generate vectors for texts

        Args:
            texts: List of texts to vectorize

        Returns:
            np.ndarray: Array of vectors
        """
        try:
            # Use sentence-transformer model to generate vectors
            vectors = model_manager.predict("sentence-transformer", texts)

            if vectors is None:
                logger.warning("Model returned None, using mock vectors")
                # Generate mock vectors if model fails
                return np.array([self._generate_mock_vector(text) for text in texts])

            # Convert to numpy array
            if isinstance(vectors, list) and all(isinstance(v, list) for v in vectors):
                return np.array(vectors)
            else:
                logger.warning("Unexpected vector format, using mock vectors")
                return np.array([self._generate_mock_vector(text) for text in texts])
        except Exception as e:
            logger.error(f"Error generating vectors: {e}")
            # Fallback to mock vectors
            return np.array([self._generate_mock_vector(text) for text in texts])

    def _generate_mock_vector(self, text: str) -> list:
        """
        Generate mock vector for text

        Args:
            text: Text to generate vector for

        Returns:
            list: Mock vector
        """
        import hashlib

        hash_value = hashlib.md5(text.encode()).hexdigest()

        # Convert hash to vector
        vector = []
        for i in range(0, len(hash_value), 2):
            if i + 1 < len(hash_value):
                value = int(hash_value[i:i+2], 16) / 255.0 - 0.5
                vector.append(value)

        # Pad to 384 dimensions (default for sentence-transformers)
        while len(vector) < 384:
            vector.append(0.0)

        return vector[:384]

    async def search_regulations(self, query: str, top_k: int = 10, threshold: float = 0.0) -> list:
        """
        Search for similar regulations

        Args:
            query: Search query
            top_k: Number of results to return
            threshold: Minimum similarity threshold

        Returns:
            list: List of (regulation_id, similarity) tuples
        """
        try:
            # Generate vector for query
            query_vector = await self._generate_vectors([query])[0]

            # Search FAISS
            results = await self.faiss_store.search(query_vector, top_k, threshold)

            logger.info(f"Found {len(results)} similar regulations for query: {query}")
            return results
        except Exception as e:
            logger.error(f"Error searching regulations: {e}")
            return []

    async def update_regulation_vector(self, regulation_id: str, text: str) -> bool:
        """
        Update vector for a specific regulation

        Args:
            regulation_id: Regulation ID
            text: Updated text

        Returns:
            bool: True if successful
        """
        try:
            # Generate vector
            vector = await self._generate_vectors([text])[0]

            # Update in FAISS
            await self.faiss_store.update_vector(regulation_id, vector)

            logger.info(f"Updated vector for regulation: {regulation_id}")
            return True
        except Exception as e:
            logger.error(f"Error updating regulation vector: {e}")
            return False

    async def get_vector_stats(self) -> dict:
        """
        Get vector store statistics

        Returns:
            dict: Statistics
        """
        try:
            return self.faiss_store.get_stats()
        except Exception as e:
            logger.error(f"Error getting vector stats: {e}")
            return {}

    async def clear_vectors(self):
        """
        Clear all vectors from store
        """
        try:
            await self.faiss_store.clear()
            logger.info("Cleared all regulation vectors")
        except Exception as e:
            logger.error(f"Error clearing vectors: {e}")


# Global service instance
regulation_vectorization_service = RegulationVectorizationService()