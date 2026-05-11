"""
FAISS Vector Index Service
Implements vector similarity search for evidence and knowledge retrieval
"""

import json
import pickle
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
import numpy as np

import faiss
from app.core.logger import logger

from app.core.config import settings


class FAISSVectorStore:
    """
    FAISS vector store for efficient similarity search
    
    Features:
    - IVFFlat index for fast approximate search
    - ID mapping between vector IDs and database IDs
    - Incremental index updates
    - Index persistence (save/load)
    """
    
    def __init__(
        self,
        dimension: int = 384,
        nlist: int = 100,
        index_path: str = None,
    ):
        """
        Initialize FAISS vector store
        
        Args:
            dimension: Vector dimension (default 384 for sentence-transformers)
            nlist: Number of clusters for IVF index
            index_path: Path to save/load index files
        """
        self.dimension = dimension
        self.nlist = nlist
        self.index_path = Path(index_path or settings.FAISS_INDEX_PATH)
        self.index_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize index
        self.index = None
        self.id_map: Dict[int, str] = {}  # faiss_id -> db_id
        self.reverse_id_map: Dict[str, int] = {}  # db_id -> faiss_id
        self.next_id = 0
        
        # Load existing index if available
        self._load_index()
    
    def _load_index(self):
        """Load existing index from disk"""
        index_file = self.index_path / "index.faiss"
        id_map_file = self.index_path / "id_map.pkl"
        
        if index_file.exists() and id_map_file.exists():
            try:
                # Load FAISS index
                self.index = faiss.read_index(str(index_file))
                
                # Load ID mapping
                with open(id_map_file, "rb") as f:
                    data = pickle.load(f)
                    self.id_map = data["id_map"]
                    self.reverse_id_map = data["reverse_id_map"]
                    self.next_id = data["next_id"]
                
                logger.success(
                    f"FAISS index loaded: {self.index.ntotal} vectors, "
                    f"dimension: {self.dimension}"
                )
            except Exception as e:
                logger.warning(f"Failed to load FAISS index: {e}, creating new index")
                self._create_index()
        else:
            self._create_index()
    
    def _create_index(self):
        """Create new FAISS index"""
        # Create quantizer
        quantizer = faiss.IndexFlatL2(self.dimension)
        
        # Create IVF index
        self.index = faiss.IndexIVFFlat(
            quantizer,
            self.dimension,
            self.nlist,
            faiss.METRIC_L2,
        )
        
        # Reset ID mapping
        self.id_map = {}
        self.reverse_id_map = {}
        self.next_id = 0
        
        logger.info(f"New FAISS index created: dimension={self.dimension}, nlist={self.nlist}")
    
    def _save_index(self):
        """Save index to disk"""
        try:
            # Save FAISS index
            index_file = self.index_path / "index.faiss"
            faiss.write_index(self.index, str(index_file))
            
            # Save ID mapping
            id_map_file = self.index_path / "id_map.pkl"
            with open(id_map_file, "wb") as f:
                pickle.dump(
                    {
                        "id_map": self.id_map,
                        "reverse_id_map": self.reverse_id_map,
                        "next_id": self.next_id,
                    },
                    f,
                )
            
            logger.debug(f"FAISS index saved: {self.index.ntotal} vectors")
        except Exception as e:
            logger.error(f"Failed to save FAISS index: {e}")
    
    def _train_if_needed(self, vectors: np.ndarray):
        """Train index if not trained yet"""
        if not self.index.is_trained:
            logger.info("Training FAISS index...")
            self.index.train(vectors)
            logger.success("FAISS index trained")
    
    def add_vectors(
        self,
        db_ids: List[str],
        vectors: np.ndarray,
    ) -> List[int]:
        """
        Add vectors to index
        
        Args:
            db_ids: List of database IDs
            vectors: Numpy array of vectors (n, dimension)
        
        Returns:
            List of FAISS IDs
        """
        if len(db_ids) != len(vectors):
            raise ValueError("Number of IDs must match number of vectors")
        
        # Convert to float32
        vectors = vectors.astype(np.float32)
        
        # Train if needed
        self._train_if_needed(vectors)
        
        # Generate FAISS IDs
        faiss_ids = []
        for db_id in db_ids:
            if db_id in self.reverse_id_map:
                # Already exists, skip
                faiss_ids.append(self.reverse_id_map[db_id])
                continue
            
            faiss_id = self.next_id
            self.next_id += 1
            
            self.id_map[faiss_id] = db_id
            self.reverse_id_map[db_id] = faiss_id
            faiss_ids.append(faiss_id)
        
        # Add to index
        self.index.add_with_ids(vectors, np.array(faiss_ids, dtype=np.int64))
        
        # Save index
        self._save_index()
        
        logger.info(f"Added {len(faiss_ids)} vectors to FAISS index")
        
        return faiss_ids
    
    def update_vector(
        self,
        db_id: str,
        vector: np.ndarray,
    ) -> Optional[int]:
        """
        Update a single vector
        
        Args:
            db_id: Database ID
            vector: New vector
        
        Returns:
            FAISS ID if successful, None otherwise
        """
        # Remove old vector if exists
        if db_id in self.reverse_id_map:
            old_faiss_id = self.reverse_id_map[db_id]
            # FAISS doesn't support direct deletion, so we'll mark it
            # In production, consider using IndexIDMap with remove_ids
        
        # Add new vector
        return self.add_vectors([db_id], vector.reshape(1, -1))[0]
    
    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 10,
        threshold: float = 0.0,
    ) -> List[Tuple[str, float]]:
        """
        Search for similar vectors
        
        Args:
            query_vector: Query vector
            top_k: Number of results to return
            threshold: Minimum similarity threshold (0-1)
        
        Returns:
            List of (db_id, similarity_score) tuples
        """
        if self.index.ntotal == 0:
            return []
        
        # Convert to float32
        query_vector = query_vector.astype(np.float32).reshape(1, -1)
        
        # Search
        distances, faiss_ids = self.index.search(query_vector, top_k)
        
        # Convert to results
        results = []
        for faiss_id, distance in zip(faiss_ids[0], distances[0]):
            if faiss_id < 0:  # Invalid ID
                continue
            
            # Convert L2 distance to similarity score (0-1)
            similarity = 1.0 / (1.0 + distance)
            
            if similarity < threshold:
                continue
            
            db_id = self.id_map.get(int(faiss_id))
            if db_id:
                results.append((db_id, similarity))
        
        return results
    
    def batch_search(
        self,
        query_vectors: np.ndarray,
        top_k: int = 10,
        threshold: float = 0.0,
    ) -> List[List[Tuple[str, float]]]:
        """
        Batch search for multiple query vectors
        
        Args:
            query_vectors: Query vectors (n, dimension)
            top_k: Number of results per query
            threshold: Minimum similarity threshold
        
        Returns:
            List of result lists
        """
        if self.index.ntotal == 0:
            return [[] for _ in range(len(query_vectors))]
        
        # Convert to float32
        query_vectors = query_vectors.astype(np.float32)
        
        # Search
        distances, faiss_ids = self.index.search(query_vectors, top_k)
        
        # Convert to results
        all_results = []
        for i in range(len(query_vectors)):
            results = []
            for faiss_id, distance in zip(faiss_ids[i], distances[i]):
                if faiss_id < 0:
                    continue
                
                similarity = 1.0 / (1.0 + distance)
                
                if similarity < threshold:
                    continue
                
                db_id = self.id_map.get(int(faiss_id))
                if db_id:
                    results.append((db_id, similarity))
            
            all_results.append(results)
        
        return all_results
    
    def get_vector_count(self) -> int:
        """Get total number of vectors in index"""
        return self.index.ntotal
    
    def get_stats(self) -> Dict[str, Any]:
        """Get index statistics"""
        return {
            "total_vectors": self.index.ntotal,
            "dimension": self.dimension,
            "nlist": self.nlist,
            "is_trained": self.index.is_trained,
            "id_map_size": len(self.id_map),
        }
    
    def clear(self):
        """Clear all vectors from index"""
        self._create_index()
        self._save_index()
        logger.info("FAISS index cleared")


# Global FAISS store instance
faiss_store = None


def get_faiss_store() -> FAISSVectorStore:
    """Get FAISS store instance"""
    global faiss_store
    if faiss_store is None:
        faiss_store = FAISSVectorStore()
    return faiss_store
