import json
import logging
import sqlite3
from datetime import datetime
from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uvicorn
import os

# Import functions from yt.py and subtopics.py
from yt import get_video_chapters, seprate_subtitles_by_chapters, get_video_title
from subtopics import SubtopicExtractor, extract_all_subtopics
from ai_handler import AIHandler
from vectordb import add_documents_batch, search_documents, delete_video_documents

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database configuration
DB_PATH = "studyperfect.db"

# Initialize FastAPI app
app = FastAPI(
    title="StudyPerfect API",
    description="API for serving video subtopics and related content",
    version="1.0.0"
)

# Add CORS middleware to allow requests from frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database initialization
def init_db():
    """Initialize SQLite database with required tables."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create videos table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT UNIQUE NOT NULL,
            title TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Create chapters table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chapters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            chapter_index INTEGER NOT NULL,
            chapter_title TEXT NOT NULL,
            chapter_start_time REAL,
            chapter_end_time REAL,
            chapter_duration REAL,
            FOREIGN KEY (video_id) REFERENCES videos(video_id),
            UNIQUE(video_id, chapter_index)
        )
    """)
    
    # Create subtopics table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subtopics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            chapter_id INTEGER NOT NULL,
            subtopic_index INTEGER NOT NULL,
            subtopic_title TEXT NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL NOT NULL,
            duration REAL,
            FOREIGN KEY (video_id) REFERENCES videos(video_id),
            FOREIGN KEY (chapter_id) REFERENCES chapters(id),
            UNIQUE(video_id, chapter_id, subtopic_index)
        )
    """)
    
    # Create subtitles table with full-text search support
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subtitles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            chapter_id INTEGER NOT NULL,
            subtitle_text TEXT NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL NOT NULL,
            FOREIGN KEY (video_id) REFERENCES videos(video_id),
            FOREIGN KEY (chapter_id) REFERENCES chapters(id)
        )
    """)
    
    # Create full-text search index for subtitles
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subtitles_fts (
            id INTEGER PRIMARY KEY,
            content TEXT
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("Database initialized successfully")

# Initialize database on startup
init_db()

# Initialize AI handler for subtitle extraction and subtopic generation
try:
    ai_handler = AIHandler(ollama_model="gemma3:12b", embedding_model="all-MiniLM-L6-v2")
    logger.info("AI handler initialized successfully")
except Exception as e:
    logger.warning(f"Could not initialize AI handler: {e}. AI features may be limited.")
    ai_handler = None

# Load subtopics data at startup
def load_subtopics():
    try:
        with open("output_subtopics.json", "r") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.error("output_subtopics.json not found")
        return []
    except json.JSONDecodeError:
        logger.error("Error decoding output_subtopics.json")
        return []



# Database utility functions
def video_exists(video_id: str) -> bool:
    """Check if video exists in database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM videos WHERE video_id = ?", (video_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def store_video_data(video_url: str, video_id: str, title: str = None):
    """Store video, chapters, subtopics, and subtitles in database from YouTube URL."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Insert or get video
        cursor.execute(
            "INSERT OR IGNORE INTO videos (video_id, title) VALUES (?, ?)",
            (video_id, title)
        )
        
        # Fetch chapters from YouTube using yt.py
        logger.info(f"Fetching chapters from YouTube for: {video_url}")
        chapters = get_video_chapters(video_url)
        
        if not chapters:
            logger.warning(f"No chapters found for video: {video_id}")
            conn.close()
            return
        
        # Get subtitles separated by chapters using yt.py
        logger.info(f"Downloading and parsing subtitles for: {video_id}")
        subtitles_by_chapters = seprate_subtitles_by_chapters(video_url, chapters, ai_handler)
        
        # Get language code (prefer English)
        lang_code = None
        for lang in subtitles_by_chapters.keys():
            if lang.startswith('en'):
                lang_code = lang
                break
        if not lang_code:
            lang_code = list(subtitles_by_chapters.keys())[0] if subtitles_by_chapters else 'en'
        
        chapters_data = subtitles_by_chapters.get(lang_code, [])
        
        # Extract subtopics using AI
        if ai_handler:
            logger.info(f"Extracting subtopics for {len(chapters_data)} chapters")
            extractor = SubtopicExtractor(ai_handler)
            chapters_with_subtopics = extract_all_subtopics(
                chapters_data,
                extractor,
                min_duration=0.0,
                similarity_threshold=0.4,
                max_workers=3
            )
        else:
            logger.warning("AI handler not available, using basic chapter structure")
            chapters_with_subtopics = chapters_data
        
        # Store subtitles FIRST before creating vector documents
        # This ensures subtitles are in the database when we query for them
        for chapter_idx, chapter_data in enumerate(chapters_data):
            cursor.execute("SELECT id FROM chapters WHERE video_id = ? AND chapter_index = ?",
                         (video_id, chapter_idx))
            chapter_result = cursor.fetchone()
            if not chapter_result:
                logger.error(f"Could not find chapter {chapter_idx} in database")
                continue
            chapter_id = chapter_result[0]
            
            subtitles = chapter_data.get("subtitles", [])
            
            for subtitle in subtitles:
                subtitle_text = subtitle.get("text", "")
                start_time = subtitle.get("start_time")
                end_time = subtitle.get("end_time")
                
                cursor.execute(
                    """INSERT INTO subtitles
                    (video_id, chapter_id, subtitle_text, start_time, end_time)
                    VALUES (?, ?, ?, ?, ?)""",
                    (video_id, chapter_id, subtitle_text, start_time, end_time)
                )
        
        # Create vector documents from subtitles in chapters_data (original subtitle data)
        vector_documents = []  # Collect documents for batch vector DB insert
        
        for chapter_idx, chapter in enumerate(chapters_with_subtopics):
            cursor.execute(
                """INSERT OR IGNORE INTO chapters 
                (video_id, chapter_index, chapter_title, chapter_start_time, chapter_end_time, chapter_duration)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (video_id, chapter_idx, chapter.get("chapter_title"), 
                 chapter.get("chapter_start_time"), chapter.get("chapter_end_time"),
                 chapter.get("chapter_duration"))
            )
            
            # Get chapter ID
            cursor.execute("SELECT id FROM chapters WHERE video_id = ? AND chapter_index = ?", 
                         (video_id, chapter_idx))
            chapter_result = cursor.fetchone()
            if not chapter_result:
                logger.error(f"Could not retrieve chapter_id for chapter {chapter_idx}")
                continue
            chapter_id = chapter_result[0]
            
            # Get the corresponding chapter_data for this chapter's subtitles
            chapter_subtitle_data = chapters_data[chapter_idx] if chapter_idx < len(chapters_data) else {}
            all_subtitles_for_chapter = chapter_subtitle_data.get("subtitles", [])
            
            # Store subtopics and prepare vector documents
            for subtopic_idx, subtopic in enumerate(chapter.get("subtopics", [])):
                cursor.execute(
                    """INSERT OR IGNORE INTO subtopics
                    (video_id, chapter_id, subtopic_index, subtopic_title, start_time, end_time, duration)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (video_id, chapter_id, subtopic_idx, subtopic.get("subtopic_title"),
                     subtopic.get("start_time"), subtopic.get("end_time"),
                     subtopic.get("duration"))
                )
                
                # Collect subtitles for this subtopic from chapters_data
                # Filter subtitles that fall within this subtopic's time range
                start_time = subtopic.get("start_time", 0)
                end_time = subtopic.get("end_time", float('inf'))
                
                # Filter subtitles from the original chapters_data
                matching_subtitles = [
                    sub for sub in all_subtitles_for_chapter
                    if sub.get("start_time", 0) >= start_time and sub.get("end_time", float('inf')) <= end_time
                ]
                
                if matching_subtitles:
                    # Group all subtitle texts for this subtopic
                    grouped_text = " ".join([sub.get("text", "") for sub in matching_subtitles if sub.get("text")])
                    
                    if grouped_text.strip():
                        vector_doc = {
                            "video_id": video_id,
                            "chapter_index": chapter_idx,
                            "subtopic_index": subtopic_idx,
                            "subtopic_title": subtopic.get("subtopic_title"),
                            "text": grouped_text,
                            "timestamps": {
                                "start_time": subtopic.get("start_time"),
                                "end_time": subtopic.get("end_time"),
                                "duration": subtopic.get("duration")
                            }
                        }
                        vector_documents.append(vector_doc)
        
        # Add all documents to vector database in batch
        if vector_documents:
            try:
                logger.info(f"Adding {len(vector_documents)} documents to vector database")
                add_documents_batch(vector_documents)
            except Exception as ve:
                logger.error(f"Error adding documents to vector DB: {str(ve)}")
                # Don't fail the entire video load, vector DB is optional
        
        conn.commit()
        logger.info(f"Stored video {video_id} and its data in database")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"Error storing video data: {str(e)}")
        raise
    finally:
        conn.close()

def get_subtitles_by_chapter(video_id: str, chapter_index: int = None) -> list:
    """Get subtitles from database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    if chapter_index is not None:
        cursor.execute("""
            SELECT s.id, s.subtitle_text, s.start_time, s.end_time, c.chapter_title
            FROM subtitles s
            JOIN chapters c ON s.chapter_id = c.id
            WHERE s.video_id = ? AND c.chapter_index = ?
            ORDER BY s.start_time
        """, (video_id, chapter_index))
    else:
        cursor.execute("""
            SELECT s.id, s.subtitle_text, s.start_time, s.end_time, c.chapter_title
            FROM subtitles s
            JOIN chapters c ON s.chapter_id = c.id
            WHERE s.video_id = ?
            ORDER BY c.chapter_index, s.start_time
        """, (video_id,))
    
    results = cursor.fetchall()
    conn.close()
    
    return [
        {
            "id": row[0],
            "text": row[1],
            "start_time": row[2],
            "end_time": row[3],
            "chapter_title": row[4]
        }
        for row in results
    ]

def search_subtitles(video_id: str, query: str, chapter_index: int = None) -> list:
    """Search subtitles using vector database semantic search."""
    # Use vector database for semantic search
    results = search_documents(query, video_id=video_id, n_results=10)
    
    formatted_results = []
    for result in results:
        metadata = result.get("metadata", {})
        # fetch chapter title from database if needed
        chapter_title = "N/A"
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT chapter_title FROM chapters
            WHERE video_id = ? AND chapter_index = ?
        """, (video_id, metadata.get("chapter_index")))
        row = cursor.fetchone()
        if row:
            chapter_title = row[0]
        conn.close()
        formatted_results.append({
            "id": result.get("id"),
            "text": result.get("text"),
            "start_time": metadata.get("start_time"),
            "end_time": metadata.get("end_time"),
            "chapter_index": metadata.get("chapter_index"),
            "chapter_title": chapter_title,  # Would need to fetch from DB if needed
            "subtopic_title": metadata.get("subtopic_title"),
            "subtopic_index": metadata.get("subtopic_index"),
            "similarity_score": 1 - result.get("distance", 0)  # Convert distance to similarity
        })
    
    return formatted_results

# Pydantic models for request/response validation
class VideoLoadRequest(BaseModel):
    video_url: str   # YouTube video URL
    video_id: str = None  # Optional, will be extracted from URL if not provided
    title: str = None

class ChatMessageItem(BaseModel):
    role: str  # "user" or "assistant"
    content: str

class ChatRequest(BaseModel):
    video_id: str
    messages: list[ChatMessageItem]
    chapter_index: int = None
    subtopic_index: int = None

class SearchQuery(BaseModel):
    query: str
    video_id: str = None
    chapter_index: int = None

class SubtopicsRequest(BaseModel):
    video_id: str

class SubtopicsResponse(BaseModel):
    success: bool
    data: list = None
    message: str = None

class VideoResponse(BaseModel):
    success: bool
    video_id: str = None
    video_url: str = None
    status: str = None
    subtopics: list = None
    message: str = None

class ChatResponse(BaseModel):
    success: bool
    response: str = None
    message: str = None
    response_complete: bool = False

class SearchResponse(BaseModel):
    success: bool
    results: list = None
    message: str = None

class SubtitlesResponse(BaseModel):
    success: bool
    subtitles: list = None
    message: str = None
    message: str = None

# Load subtopics data on startup
SUBTOPICS_DATA = load_subtopics()

# Endpoints

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint to check if server is running."""
    return {
        "status": "ok",
        "message": "StudyPerfect API is running",
        "version": "1.0.0"
    }

@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "subtopics_loaded": len(SUBTOPICS_DATA) > 0
    }

@app.post("/api/subtopics", response_model=SubtopicsResponse, tags=["Subtopics"])
async def get_subtopics(request: SubtopicsRequest):
    """
    Fetch all subtopics from the loaded JSON file for a specific video.
    Returns structured data with chapters and their subtopics.
    """
    if not SUBTOPICS_DATA:
        raise HTTPException(
            status_code=404,
            detail="No subtopics data available"
        )
    
    logger.info(f"Fetching subtopics for video: {request.video_id}")
    
    return SubtopicsResponse(
        success=True,
        data=SUBTOPICS_DATA,
        message=f"Subtopics retrieved successfully for video '{request.video_id}'"
    )

@app.post("/api/subtopics/{chapter_index}", response_model=SubtopicsResponse, tags=["Subtopics"])
async def get_chapter_subtopics(chapter_index: int, video_id: str = Body(..., embed=True)):
    """
    Fetch subtopics for a specific chapter by index.
    Requires video_id in request body.
    
    Example:
    POST /api/subtopics/0
    {
      "video_id": "ZgwHaI2C-9s"
    }
    """
    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required in request body"
        )
    
    logger.info(f"Fetching chapter {chapter_index} subtopics for video: {video_id}")
    
    # Query database for specific chapter
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.chapter_index, c.chapter_title, c.chapter_start_time, c.chapter_end_time, c.chapter_duration,
               s.subtopic_index, s.subtopic_title, s.start_time, s.end_time, s.duration
        FROM chapters c
        LEFT JOIN subtopics s ON c.id = s.chapter_id
        WHERE c.video_id = ? AND c.chapter_index = ?
        ORDER BY s.subtopic_index
    """, (video_id, chapter_index))
    
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"Chapter {chapter_index} not found for video {video_id}"
        )
    
    # Format response
    first_row = rows[0]
    chapter_data = {
        "chapter_index": first_row[0],
        "chapter_title": first_row[1],
        "chapter_start_time": first_row[2],
        "chapter_end_time": first_row[3],
        "chapter_duration": first_row[4],
        "subtopics": []
    }
    
    for row in rows:
        subtopic_idx = row[5]
        if subtopic_idx is not None:
            chapter_data["subtopics"].append({
                "subtopic_index": subtopic_idx,
                "subtopic_title": row[6],
                "start_time": row[7],
                "end_time": row[8],
                "duration": row[9]
            })
    
    return SubtopicsResponse(
        success=True,
        data=[chapter_data],
        message=f"Chapter {chapter_index} subtopics retrieved successfully for video '{video_id}'"
    )

@app.post("/api/video/load", response_model=VideoResponse, tags=["Video"])
async def load_video(request: VideoLoadRequest):
    """
    Load a video from YouTube URL and store chapters, subtopics, and subtitles in database.
    Automatically extracts subtitles, generates subtopics using AI, and stores everything.
    """
    logger.info(f"Loading video from URL: {request.video_url}")
    
    # Extract video_id from URL if not provided
    import re
    if not request.video_id:
        # Try to extract from standard YouTube URL formats
        patterns = [
            r'(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, request.video_url)
            if match:
                request.video_id = match.group(1)
                break
    
    if not request.video_id:
        raise HTTPException(
            status_code=400,
            detail="Could not extract video_id from URL. Please provide a valid YouTube URL."
        )
    
    try:
        # Get video title if not provided
        if not request.title:
            try:
                request.title = get_video_title(request.video_url)
            except Exception as e:
                logger.warning(f"Could not fetch title: {e}")
                request.title = f"Video {request.video_id}"
        
        # Check if video already exists
        if not video_exists(request.video_id):
            # Store video data in database (fetches chapters, subtitles, extracts subtopics)
            store_video_data(request.video_url, request.video_id, request.title)
        else:
            logger.info(f"Video {request.video_id} already exists in database")
        
        # Get subtopics from database
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.chapter_index, c.chapter_title, c.chapter_start_time, c.chapter_end_time, c.chapter_duration,
                   s.subtopic_index, s.subtopic_title, s.start_time, s.end_time, s.duration
            FROM chapters c
            LEFT JOIN subtopics s ON c.id = s.chapter_id
            WHERE c.video_id = ?
            ORDER BY c.chapter_index, s.subtopic_index
        """, (request.video_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        # Format subtopics response
        subtopics = []
        current_chapter = None
        
        for row in rows:
            chapter_idx, chapter_title, chapter_start, chapter_end, chapter_duration, \
            subtopic_idx, subtopic_title, start_time, end_time, duration = row
            
            if current_chapter is None or current_chapter["chapter_index"] != chapter_idx:
                current_chapter = {
                    "chapter_index": chapter_idx,
                    "chapter_title": chapter_title,
                    "chapter_start_time": chapter_start,
                    "chapter_end_time": chapter_end,
                    "chapter_duration": chapter_duration,
                    "subtopics": []
                }
                subtopics.append(current_chapter)
            
            if subtopic_idx is not None:
                current_chapter["subtopics"].append({
                    "subtopic_index": subtopic_idx,
                    "subtopic_title": subtopic_title,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": duration
                })
        
        return VideoResponse(
            success=True,
            video_id=request.video_id,
            video_url="https://www.youtube.com/watch?v=" + request.video_id,
            status="loaded",
            subtopics=subtopics,
            message=f"Video loaded from YouTube, subtitles extracted, subtopics generated with AI, and all data stored in database"
        )
    
    except Exception as e:
        logger.error(f"Error loading video: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error loading video: {str(e)}"
        )

@app.post("/api/chat", tags=["Chat"])
async def chat(request: ChatRequest):
    """
    Chat endpoint with message history and AI integration.
    Uses ai_handler to generate intelligent responses based on video content.
    Searches vector DB for relevant context from last message and appends to prompt.
    Returns streaming response with Server-Sent Events.
    """
    logger.info(f"Chat request received for video: {request.video_id}")
    logger.info(f"Message history length: {len(request.messages)}")

    if not ai_handler:
        raise HTTPException(
            status_code=500,
            detail="AI handler not available"
        )

    if not request.messages:
        raise HTTPException(
            status_code=400,
            detail="Messages array cannot be empty"
        )

    async def generate_response():
        try:
            # Get the last user message for vector DB search
            last_message = None
            for msg in reversed(request.messages):
                if msg.role == "user":
                    last_message = msg.content
                    break

            # Search vector DB for relevant context using last message
            context_from_db = ""
            if last_message and request.video_id:
                logger.info(f"Searching vector DB for context: '{last_message}'")
                search_results = search_subtitles(request.video_id, last_message, None)

                if search_results:
                    logger.info(f"Found {len(search_results)} relevant results from vector DB")
                    # Use top 5 results for context
                    top_results = search_results[:5]
                    context_parts = []
                    for idx, result in enumerate(top_results, 1):
                        context_parts.append(f"- Topic {idx}: {result.get('subtopic_title', 'N/A')}\n  Content: {result.get('text', '')[:300]}")

                    context_from_db = f"\n\nRelevant video content:\n" + "\n".join(context_parts)

            # Build context from chapter/subtopic if provided
            context_from_video = ""
            if request.chapter_index is not None:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT chapter_title FROM chapters
                    WHERE video_id = ? AND chapter_index = ?
                """, (request.video_id, request.chapter_index))
                row = cursor.fetchone()
                if row:
                    context_from_video = f"\nCurrently viewing chapter: {row[0]}"

                if request.subtopic_index is not None:
                    cursor.execute("""
                        SELECT s.subtopic_title FROM subtopics s
                        JOIN chapters c ON s.chapter_id = c.id
                        WHERE c.video_id = ? AND c.chapter_index = ? AND s.subtopic_index = ?
                    """, (request.video_id, request.chapter_index, request.subtopic_index))
                    row = cursor.fetchone()
                    if row:
                        context_from_video += f"\nCurrently viewing subtopic: {row[0]}"

                # also add subtitle text for the subtopic as context
                if request.subtopic_index is not None:
                    cursor.execute("""
                        SELECT s.subtitle_text FROM subtitles s
                        JOIN chapters c ON s.chapter_id = c.id
                        JOIN subtopics st ON st.chapter_id = c.id
                        WHERE c.video_id = ? AND c.chapter_index = ? AND st.subtopic_index = ?
                        AND s.start_time >= st.start_time AND s.end_time <= st.end_time
                    """, (request.video_id, request.chapter_index, request.subtopic_index))
                    subtitle_rows = cursor.fetchall()
                    if subtitle_rows:
                        subtitle_texts = [row[0] for row in subtitle_rows]
                        combined_subtitle_text = " ".join(subtitle_texts)
                        context_from_video += f"\nSubtopic content: {combined_subtitle_text[:500]}"  # limit length

                conn.close()

            # Prepare messages for AI
            messages_for_ai = []
            for msg in request.messages:
                messages_for_ai.append({
                    "role": msg.role,
                    "content": msg.content
                })

            # Add system context to the last user message if we have it
            if context_from_db or context_from_video:
                # Append context to the last user message
                last_user_idx = None
                for i in range(len(messages_for_ai) - 1, -1, -1):
                    if messages_for_ai[i]["role"] == "user":
                        last_user_idx = i
                        break

                if last_user_idx is not None:
                    combined_context = f"{messages_for_ai[last_user_idx]['content']}"
                    if context_from_video:
                        combined_context += context_from_video
                    if context_from_db:
                        combined_context += context_from_db
                    messages_for_ai[last_user_idx]["content"] = combined_context

            logger.info(f"Calling AI handler with {len(messages_for_ai)} messages")

            # Call AI handler chat function and stream chunks
            response_text = ai_handler.chat(messages_for_ai)
            full_response = ""
            for chunk in response_text:
                full_response += chunk
                # Stream each chunk to frontend for real-time display
                chunk_data = ChatResponse(
                    success=True,
                    response=chunk,
                    message="Chat response generated using AI",
                    response_complete=False
                )
                yield f"data: {chunk_data.model_dump_json()}\n\n"

            # Send final complete message with the full accumulated response
            # The full_response will have proper spacing since Ollama includes spaces in chunks
            final_data = ChatResponse(
                success=True,
                response=full_response,
                message="Chat response generated using AI",
                response_complete=True
            )
            yield f"data: {final_data.model_dump_json()}\n\n"

        except Exception as e:
            logger.error(f"Error in chat endpoint: {str(e)}")
            error_data = ChatResponse(
                success=False,
                response="",
                message=f"Error generating chat response: {str(e)}",
                response_complete=True
            )
            yield f"data: {error_data.model_dump_json()}\n\n"

    return StreamingResponse(generate_response(), media_type="text/event-stream")

@app.post("/api/search", response_model=SearchResponse, tags=["Search"])
async def search(video_id: str = Body(..., embed=True), query: str = Body(..., embed=True)):
    """
    Search endpoint that searches subtitles by text content.
    Requires video_id and query in request body.
    Currently uses text matching (LIKE), will use embeddings in future.
    
    Example:
    POST /api/search
    {
      "video_id": "ZgwHaI2C-9s",
      "query": "machine learning"
    }
    
    TODO: Upgrade to embedding-based semantic search for better results
    """
    if not query or query.strip() == "":
        raise HTTPException(
            status_code=400,
            detail="Search query cannot be empty"
        )
    
    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required for search"
        )
    
    logger.info(f"Searching in video '{video_id}' for: '{query}' (text-based)")
    
    # Search subtitles in database (temporary text-based search)
    results = search_subtitles(video_id, query, None)
    
    if not results:
        logger.info(f"No text-based search results found for query: '{query}'")
    
    return SearchResponse(
        success=True,
        results=results,
        message=f"Found {len(results)} results for '{query}' in subtitles (text-based search)"
    )

@app.post("/api/subtitles", response_model=SubtitlesResponse, tags=["Subtitles"])
async def get_subtitles(video_id: str = Body(..., embed=True), chapter_index: int = Body(None, embed=True)):
    """
    Retrieve subtitles for a specific video from database.
    Can filter by chapter_index if provided.
    """
    # video_id = request.get("video_id")
    # chapter_index = request.get("chapter_index")
    
    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required"
        )
    
    logger.info(f"Fetching subtitles for video: {video_id}")
    if chapter_index is not None:
        logger.info(f"Filtering by chapter index: {chapter_index}")
    
    # Get subtitles from database
    subtitles = get_subtitles_by_chapter(video_id, chapter_index)
    
    if not subtitles:
        logger.warning(f"No subtitles found for video: {video_id}")
    
    return SubtitlesResponse(
        success=True,
        subtitles=subtitles,
        message=f"Retrieved {len(subtitles)} subtitles for video '{video_id}'"
    )

# Error handler for general exceptions
@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions."""
    logger.error(f"Unhandled exception: {str(exc)}")
    return {
        "success": False,
        "message": "An error occurred processing your request",
        "error": str(exc)
    }

# Run the server
if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )
