"""
AI Handler for semantic analysis and subtopic extraction.
Uses embeddings and Ollama LLM for intelligent content analysis.
"""

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from typing import List, Dict, Any
import ollama

MIN_GAP_BETWEEN_BREAKS = 3  # Minimum gap between semantic breaks

class AIHandler:
    """Handles AI operations for semantic analysis and text generation."""

    def __init__(self, ollama_model: str = "llama3.2:1b", embedding_model: str = "all-MiniLM-L6-v2"):
        """
        Initialize AI handler with embeddings and Ollama client.

        Args:
            ollama_model: Name of the Ollama model to use
            embedding_model: Name of the sentence transformer model
        """
        print(f"Loading embedding model: {embedding_model}")
        self.embedding_model = SentenceTransformer(embedding_model)
        self.ollama_model = ollama_model
        self.ollama_client = ollama.Client()
        print(f"AI Handler initialized with Ollama model: {ollama_model}")

    def generate_embeddings(self, texts: List[str]) -> np.ndarray:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of text strings

        Returns:
            Numpy array of embeddings
        """
        return self.embedding_model.encode(texts)

    def calculate_semantic_similarity(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Calculate cosine similarity between two embeddings.

        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector

        Returns:
            Similarity score between 0 and 1
        """
        return cosine_similarity(
            embedding1.reshape(1, -1),
            embedding2.reshape(1, -1)
        )[0][0]

    def detect_semantic_breaks(
        self,
        embeddings: np.ndarray,
        similarity_threshold: float = 0.7,
        window_size: int = 5
    ) -> List[int]:
        """
        Detect semantic breaks in a sequence of embeddings.

        Args:
            embeddings: Array of embedding vectors
            similarity_threshold: Threshold for detecting topic changes
            window_size: Size of sliding window for comparison

        Returns:
            List of indices where semantic breaks occur
        """
        breaks = [0]  # Start is always a break
        min_gap = MIN_GAP_BETWEEN_BREAKS  # Minimum gap between breaks (reduced to allow more subtopics)

        for i in range(window_size, len(embeddings)):
            # Get window embeddings
            prev_window_start = max(0, i - window_size)
            prev_window_end = i - 1

            # Calculate average embedding for previous window
            prev_embedding = np.mean(embeddings[prev_window_start:prev_window_end + 1], axis=0)
            curr_embedding = embeddings[i]

            # Calculate similarity
            similarity = self.calculate_semantic_similarity(prev_embedding, curr_embedding)

            # Detect break with minimum gap constraint
            if similarity < similarity_threshold:
                if len(breaks) == 0 or (i - breaks[-1]) >= min_gap:
                    breaks.append(i)

        return breaks

    def generate_title(self, text: str, max_words: int = 8) -> str:
        """
        Generate a concise title for a text using Ollama.

        Args:
            text: Input text to generate title for
            max_words: Maximum words in title

        Returns:
            Generated title string
        """
        prompt = f"""Based on the following transcript excerpt, generate a concise topic title (In English) (maximum {max_words} words) that captures the main subject being discussed. Only output the title, nothing else.

Transcript:
{text[:500]}

Topic Title:"""

        try:
            response = self.ollama_client.generate(
                model=self.ollama_model,
                prompt=prompt
            )
            title = response['response'].strip()

            # Clean up the title
            title = title.replace('"', '').replace("'", '').strip()

            # Fallback if title is too long or empty
            if not title or len(title.split()) > max_words * 2:
                title = text[:80] + '...' if len(text) > 80 else text

            return title

        except Exception as e:
            print(f"    Error generating title with Ollama: {e}")
            # Fallback: use first part of text
            return text[:80] + '...' if len(text) > 80 else text

    def summarize_subtopic(self, text: str, max_length: int = 100) -> str:
        """
        Generate a brief summary of a subtopic.

        Args:
            text: Input text to summarize
            max_length: Maximum length of summary

        Returns:
            Summary string
        """
        prompt = f"""Summarize the following transcript excerpt in one sentence (maximum {max_length} characters):

{text[:1000]}

Summary:"""

        try:
            response = self.ollama_client.generate(
                model=self.ollama_model,
                prompt=prompt
            )
            summary = response['response'].strip()

            # Clean and limit length
            if len(summary) > max_length:
                summary = summary[:max_length - 3] + '...'

            return summary

        except Exception as e:
            print(f"    Error generating summary: {e}")
            return text[:max_length - 3] + '...' if len(text) > max_length else text

    def chat(self,messages: List[Dict[str, Any]]) -> str:
        """
        Generate a chat response based on conversation history.

        Args:
            messages: List of message dicts with 'role' and 'content'

        Returns:
            Generated response string
        """
        try:
            prompt = ""
            for message in messages:
                role = message['role']
                content = message['content']
                prompt += f"{role.capitalize()}: {content}\n"
            prompt += "Assistant:"

            response = self.ollama_client.chat(
                model=self.ollama_model,
                messages=[{"role": "system", "content": "You are a helpful assistant which have context of yt video which is subtitel and ans the user query using that only. and if user ask for sometion to search then tell him search from navbar. Responce in plain text only no md format"}] + messages,
                stream=True
            )
            for chunk in response:
                if 'message' in chunk:
                    content = chunk['message']['content']
                    if content:  # Only yield non-empty chunks
                        yield content

        except Exception as e:
            print(f"    Error generating chat response: {e}")
            return "I'm sorry, I couldn't process that."