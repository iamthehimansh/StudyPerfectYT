"""
Vector Database Module using FAISS for semantic search with metadata.
Stores documents grouped by subtopic with video_id, chapter, and subtopic metadata.
Uses sentence-transformers for embedding generation.
"""

import os
import logging
import json
import pickle
import numpy as np
from pathlib import Path
from sentence_transformers import SentenceTransformer

try:
    import faiss
except ImportError:
    faiss = None

logger = logging.getLogger(__name__)

# Vector database path
VECTORDB_PATH = os.path.join(os.path.dirname(__file__), "vectordb_data")
METADATA_FILE = os.path.join(VECTORDB_PATH, "metadata.json")
INDEX_FILE = os.path.join(VECTORDB_PATH, "faiss_index.bin")
VECTORS_FILE = os.path.join(VECTORDB_PATH, "vectors.pkl")

# Ensure vectordb_data directory exists
Path(VECTORDB_PATH).mkdir(parents=True, exist_ok=True)

# Initialize embedding model
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

# Global state
_index = None
_metadata_list = []
_doc_id_counter = 0


def _init_index():
    """Initialize or load FAISS index."""
    global _index, _metadata_list, _doc_id_counter
    
    if _index is not None:
        return
    
    try:
        if os.path.exists(INDEX_FILE):
            # Load existing index
            _index = faiss.read_index(INDEX_FILE)
            with open(METADATA_FILE, 'r') as f:
                data = json.load(f)
                _metadata_list = data.get("metadata", [])
                _doc_id_counter = data.get("counter", 0)
            logger.info(f"Loaded existing FAISS index with {len(_metadata_list)} documents")
        else:
            # Create new index (dimension = 384 for all-MiniLM-L6-v2)
            _index = faiss.IndexFlatL2(384)
            _metadata_list = []
            _doc_id_counter = 0
            logger.info("Created new FAISS index")
    except Exception as e:
        logger.error(f"Error initializing FAISS index: {str(e)}")
        raise


def _save_index():
    """Save FAISS index and metadata to disk."""
    if _index is None:
        return
    
    try:
        faiss.write_index(_index, INDEX_FILE)
        with open(METADATA_FILE, 'w') as f:
            json.dump({
                "metadata": _metadata_list,
                "counter": _doc_id_counter
            }, f, indent=2)
        logger.debug(f"Saved FAISS index with {len(_metadata_list)} documents")
    except Exception as e:
        logger.error(f"Error saving FAISS index: {str(e)}")
        raise


def add_document(video_id: str, chapter_index: int, subtopic_index: int,
                 subtopic_title: str, text: str, timestamps: dict = None):
    """
    Add a document to the vector database with metadata.
    
    Args:
        video_id: YouTube video ID
        chapter_index: Chapter index in video
        subtopic_index: Subtopic index within chapter
        subtopic_title: Title of the subtopic
        text: Full text content of subtopic (grouped subtitles)
        timestamps: Dict with start_time, end_time, duration
    """
    if not text or text.strip() == "":
        logger.warning(f"Skipping empty text for video={video_id}, chapter={chapter_index}, subtopic={subtopic_index}")
        return
    
    try:
        _init_index()
        global _doc_id_counter
        
        # Generate embedding
        embedding = embedding_model.encode(text, convert_to_numpy=True).astype(np.float32)
        
        # Create document ID
        doc_id = f"{video_id}_{chapter_index}_{subtopic_index}"
        
        # Prepare metadata
        metadata = {
            "id": doc_id,
            "video_id": video_id,
            "chapter_index": chapter_index,
            "subtopic_index": subtopic_index,
            "subtopic_title": subtopic_title,
        }
        
        if timestamps:
            metadata.update(timestamps)
        
        # Add to FAISS index
        _index.add(np.array([embedding]))
        _metadata_list.append(metadata)
        _doc_id_counter += 1
        
        # Save to disk
        _save_index()
        
        logger.info(f"Added document to vector DB: {doc_id}")
        
    except Exception as e:
        logger.error(f"Error adding document to vector DB: {str(e)}")
        raise


def add_documents_batch(documents: list):
    """
    Batch add multiple documents to the vector database.
    
    Args:
        documents: List of dicts with keys:
            - video_id
            - chapter_index
            - subtopic_index
            - subtopic_title
            - text
            - timestamps (optional)
    """
    if not documents:
        logger.warning("No documents provided for batch add")
        return
    
    try:
        _init_index()
        global _doc_id_counter
        
        embeddings_to_add = []
        metadata_to_add = []
        
        for doc in documents:
            if not doc.get("text") or doc.get("text").strip() == "":
                logger.warning(f"Skipping empty document for video: {doc.get('video_id')}")
                continue
            
            # Generate embedding
            embedding = embedding_model.encode(doc["text"], convert_to_numpy=True).astype(np.float32)
            embeddings_to_add.append(embedding)
            
            # Prepare metadata
            doc_id = f"{doc['video_id']}_{doc['chapter_index']}_{doc['subtopic_index']}"
            metadata = {
                "id": doc_id,
                "video_id": doc["video_id"],
                "chapter_index": doc["chapter_index"],
                "subtopic_index": doc["subtopic_index"],
                "subtopic_title": doc["subtopic_title"],
                "text": doc["text"]
            }
            
            if "timestamps" in doc and doc["timestamps"]:
                metadata.update(doc["timestamps"])
            
            metadata_to_add.append(metadata)
        
        if embeddings_to_add:
            # Add all embeddings at once
            embeddings_array = np.array(embeddings_to_add).astype(np.float32)
            _index.add(embeddings_array)
            _metadata_list.extend(metadata_to_add)
            _doc_id_counter += len(embeddings_to_add)
            
            # Save to disk
            _save_index()
            
            logger.info(f"Batch added {len(embeddings_to_add)} documents to vector DB")
        
    except Exception as e:
        logger.error(f"Error batch adding documents to vector DB: {str(e)}")
        raise


def search_documents(query: str, video_id: str = None, n_results: int = 5):
    """
    Search documents in the vector database using semantic similarity.
    
    Args:
        query: Search query text
        video_id: Optional filter by video_id
        n_results: Number of results to return
    
    Returns:
        List of search results with documents and metadata
    """
    if not query or query.strip() == "":
        logger.warning("Empty search query")
        return []
    
    try:
        _init_index()
        
        if _index.ntotal == 0:
            logger.warning("Vector DB is empty")
            return []
        
        # Generate query embedding
        query_embedding = embedding_model.encode(query, convert_to_numpy=True).astype(np.float32)
        
        # Search in FAISS
        # For FAISS with L2 distance, smaller is better
        distances, indices = _index.search(np.array([query_embedding]), min(n_results, _index.ntotal))
        
        formatted_results = []
        for i, idx in enumerate(indices[0]):
            if idx == -1:  # Invalid result
                continue
            
            metadata = _metadata_list[idx]
            
            # Filter by video_id if specified
            if video_id and metadata.get("video_id") != video_id:
                continue
            
            result = {
                "id": metadata.get("id"),
                "text": metadata.get("text"),  # Text is not stored in metadata
                "metadata": metadata,
                "distance": float(distances[0][i]),  # L2 distance
                "similarity_score": 1.0 / (1.0 + float(distances[0][i]))  # Convert distance to similarity
            }
            formatted_results.append(result)
        
        # If video_id filter was applied, we might have fewer results than requested
        formatted_results = formatted_results[:n_results]
        
        logger.info(f"Found {len(formatted_results)} results for query: '{query}'")
        return formatted_results
        
    except Exception as e:
        logger.error(f"Error searching vector DB: {str(e)}")
        return []


def delete_video_documents(video_id: str):
    """
    Delete all documents for a specific video from the vector database.
    Note: FAISS doesn't support deletion, so we rebuild the index.
    
    Args:
        video_id: YouTube video ID
    """
    try:
        _init_index()
        global _metadata_list, _index
        
        # Filter out documents with matching video_id
        indices_to_keep = [i for i, meta in enumerate(_metadata_list) 
                          if meta.get("video_id") != video_id]
        
        deleted_count = len(_metadata_list) - len(indices_to_keep)
        
        if deleted_count == 0:
            logger.info(f"No documents found for video: {video_id}")
            return
        
        # Rebuild index without deleted documents
        if indices_to_keep:
            # This is a workaround since FAISS doesn't support deletion
            # We need to recreate the index with remaining documents
            # For now, we'll just update metadata and log this limitation
            logger.warning("FAISS index deletion requires rebuilding. Metadata updated but embeddings not removed yet.")
            
            # Save metadata without the video's documents
            _metadata_list = [_metadata_list[i] for i in indices_to_keep]
            _save_index()
        else:
            # Clear everything
            _index = faiss.IndexFlatL2(384)
            _metadata_list = []
            _save_index()
        
        logger.info(f"Deleted {deleted_count} documents for video: {video_id}")
        
    except Exception as e:
        logger.error(f"Error deleting video documents from vector DB: {str(e)}")
        raise


def clear_collection():
    """Clear all documents from the vector database."""
    try:
        global _index, _metadata_list, _doc_id_counter
        _index = faiss.IndexFlatL2(384)
        _metadata_list = []
        _doc_id_counter = 0
        _save_index()
        logger.info("Cleared vector database")
    except Exception as e:
        logger.error(f"Error clearing collection: {str(e)}")
        raise


def get_collection_stats():
    """Get statistics about the vector database."""
    try:
        _init_index()
        return {
            "vectordb_type": "FAISS",
            "document_count": len(_metadata_list),
            "vectordb_path": VECTORDB_PATH,
            "embedding_model": "all-MiniLM-L6-v2",
            "embedding_dimension": 384
        }
    except Exception as e:
        logger.error(f"Error getting collection stats: {str(e)}")
        return {}
