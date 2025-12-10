"""
Subtopic Extractor: Extracts subtopics from video chapters using AI.
Uses embeddings for semantic similarity and Ollama for title generation.
Multi-threaded for faster processing with progress bars.
"""

import json
import sys
from typing import List, Dict, Any
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from tqdm import tqdm

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent / 'server'))

# Import from yt.py
from yt import get_video_chapters, seprate_subtitles_by_chapters

# Import AI handler
from ai_handler import AIHandler

# Thread-safe print and progress bars
print_lock = threading.Lock()
progress_bars = {}  # Store progress bars by chapter index
progress_lock = threading.Lock()


class SubtopicExtractor:
    """Extracts subtopics from chapters using AI-powered semantic analysis."""

    def __init__(self, ai_handler: AIHandler):
        """
        Initialize subtopic extractor.

        Args:
            ai_handler: AIHandler instance for AI operations
        """
        self.ai = ai_handler

    def chunk_subtitles_by_semantics(
        self,
        subtitles: List[Dict[str, Any]],
        similarity_threshold: float = 0.7,
        window_size: int = 5
    ) -> List[List[Dict[str, Any]]]:
        """
        Chunk subtitles into semantic groups using embeddings.

        Args:
            subtitles: List of subtitle dictionaries
            similarity_threshold: Threshold for semantic breaks
            window_size: Window size for comparison

        Returns:
            List of subtitle chunks
        """
        if not subtitles:
            return []

        # Extract texts
        texts = [sub.get('text', '').strip() for sub in subtitles]

        # Generate embeddings
        embeddings = self.ai.generate_embeddings(texts)

        # Detect semantic breaks
        break_indices = self.ai.detect_semantic_breaks(
            embeddings,
            similarity_threshold=similarity_threshold,
            window_size=window_size
        )

        # Create chunks
        chunks = []
        for i in range(len(break_indices)):
            start_idx = break_indices[i]
            end_idx = break_indices[i + 1] if i + 1 < len(break_indices) else len(subtitles)
            chunks.append(subtitles[start_idx:end_idx])

        return chunks

    def split_chapter_with_ai(self, chapter: Dict[str, Any], target_count: int = 3) -> List[Dict[str, Any]]:
        """
        Use AI to intelligently split a chapter into subtopics when semantic search fails.

        Args:
            chapter: Chapter dictionary with subtitles
            target_count: Target number of subtopics to create

        Returns:
            List of subtopics with AI-generated split points
        """
        subtitles = chapter.get('subtitles', [])
        if not subtitles:
            return []

        chapter_title = chapter.get('chapter_title', 'Unknown Chapter')
        chapter_start = chapter.get('start_time', 0)
        chapter_end = chapter.get('end_time', 0)

        # Get chapter content summary
        sample_texts = []
        step = max(1, len(subtitles) // 20)  # Sample ~20 points
        for i in range(0, len(subtitles), step):
            sample_texts.append(subtitles[i].get('text', ''))

        combined_sample = ' '.join(sample_texts[:30])  # Use first 30 samples

        # Ask AI to suggest split points
        prompt = f"""Chapter: {chapter_title}

Content sample:
{combined_sample[:1000]}

Based on this chapter, suggest {target_count} natural topic breakpoints as timestamps.
Chapter runs from {chapter_start}s to {chapter_end}s.

Output ONLY {target_count} numbers (timestamps in seconds), separated by commas. Example: 150.5, 300.2, 450.8"""

        try:
            response = self.ai.ollama_client.generate(
                model=self.ai.ollama_model,
                prompt=prompt
            )

            # Parse timestamps from response
            import re
            timestamps_text = response['response'].strip()
            timestamps = []
            for match in re.findall(r'\d+(?:\.\d+)?', timestamps_text):
                ts = float(match)
                if chapter_start < ts < chapter_end:
                    timestamps.append(ts)

            # Ensure we have splits
            if not timestamps:
                # Fallback: evenly split
                duration = chapter_end - chapter_start
                split_size = duration / (target_count + 1)
                timestamps = [chapter_start + split_size * (i + 1) for i in range(target_count)]

        except Exception as e:
            tqdm.write(f"    AI split failed, using even split: {e}")
            # Fallback: evenly split
            duration = chapter_end - chapter_start
            split_size = duration / (target_count + 1)
            timestamps = [chapter_start + split_size * (i + 1) for i in range(target_count)]

        # Create subtopics from timestamps
        timestamps = sorted([chapter_start] + timestamps + [chapter_end])
        subtopics = []

        for i in range(len(timestamps) - 1):
            start_ts = timestamps[i]
            end_ts = timestamps[i + 1]

            # Find subtitles in this range
            chunk_subs = [s for s in subtitles if start_ts <= s.get('start_time', 0) < end_ts]

            if chunk_subs:
                combined_text = ' '.join([s.get('text', '') for s in chunk_subs[:10]])
                title = self.ai.generate_title(combined_text)

                subtopics.append({
                    'subtopic_title': title,
                    'start_time': start_ts,
                    'end_time': end_ts,
                    'duration': end_ts - start_ts
                })

        return subtopics

    def make_subtopics_continuous(self, subtopics: List[Dict[str, Any]], chapter_start: float, chapter_end: float) -> List[Dict[str, Any]]:
        """
        Ensure subtopics are continuous with no gaps.

        Args:
            subtopics: List of subtopics
            chapter_start: Chapter start time
            chapter_end: Chapter end time

        Returns:
            Adjusted subtopics with no gaps
        """
        if not subtopics:
            return []

        # Sort by start time
        subtopics = sorted(subtopics, key=lambda x: x['start_time'])

        # Adjust to make continuous
        adjusted = []
        for i, subtopic in enumerate(subtopics):
            if i == 0:
                # First subtopic starts at chapter start
                subtopic['start_time'] = chapter_start
            else:
                # Start where previous ended
                subtopic['start_time'] = adjusted[-1]['end_time']

            if i == len(subtopics) - 1:
                # Last subtopic ends at chapter end
                subtopic['end_time'] = chapter_end

            # Recalculate duration
            subtopic['duration'] = subtopic['end_time'] - subtopic['start_time']
            adjusted.append(subtopic)

        return adjusted

    def extract_subtopics_from_chapter(
        self,
        chapter: Dict[str, Any],
        min_duration: float = 20.0,
        similarity_threshold: float = 0.7,
        window_size: int = 5,
        max_workers: int = 4,
        chapter_idx: int = 0,
        total_chapters: int = 1
    ) -> List[Dict[str, Any]]:
        """
        Extract subtopics from a chapter using multi-threading for title generation.

        Args:
            chapter: Chapter dictionary with subtitles
            min_duration: Minimum duration for a subtopic
            similarity_threshold: Threshold for semantic similarity
            window_size: Window size for comparison
            max_workers: Number of threads for parallel title generation

        Returns:
            Tuple of (subtopics list, number of breaks)
        """
        subtitles = chapter.get('subtitles', [])
        chapter_start = chapter.get('start_time', 0)
        chapter_end = chapter.get('end_time', 0)

        if not subtitles:
            # Create a single subtopic using the chapter title for chapters with no subtitles
            title = chapter.get('chapter_title', 'Full Chapter')
            subtopics = [{
                'subtopic_title': title,
                'start_time': chapter_start,
                'end_time': chapter_end,
                'duration': chapter_end - chapter_start
            }]
            return subtopics, 0

        chapter_name = chapter.get('chapter_title', 'Unknown')[:50]

        # Chunk by semantic similarity
        chunks = self.chunk_subtitles_by_semantics(
            subtitles,
            similarity_threshold=similarity_threshold,
            window_size=window_size
        )

        num_breaks = len(chunks)

        # Filter chunks by minimum duration and prepare for processing
        valid_chunks = []
        for chunk in chunks:
            if not chunk:
                continue

            start_time = chunk[0].get('start_time', 0)
            end_time = chunk[-1].get('end_time', 0)
            duration = end_time - start_time

            if duration >= min_duration:
                combined_text = ' '.join([sub.get('text', '') for sub in chunk[:10]])
                valid_chunks.append({
                    'chunk': chunk,
                    'text': combined_text,
                    'start_time': start_time,
                    'end_time': end_time,
                    'duration': duration
                })

        # Generate titles in parallel using ThreadPoolExecutor with persistent progress bar
        subtopics = []
        if valid_chunks:
            desc = f"Ch{chapter_idx} Generating"

            # Create persistent progress bar for this chapter
            with progress_lock:
                pbar = tqdm(total=len(valid_chunks), desc=desc,
                           position=chapter_idx, leave=True, ncols=100,
                           bar_format='{desc}: {percentage:3.0f}%|{bar}| {n_fmt}/{total_fmt}')
                progress_bars[chapter_idx] = pbar

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_chunk = {
                    executor.submit(self.ai.generate_title, chunk_data['text']): chunk_data
                    for chunk_data in valid_chunks
                }

                for future in as_completed(future_to_chunk):
                    chunk_data = future_to_chunk[future]
                    try:
                        title = future.result()
                        subtopics.append({
                            'subtopic_title': title,
                            'start_time': chunk_data['start_time'],
                            'end_time': chunk_data['end_time'],
                            'duration': chunk_data['duration']
                        })
                    except Exception:
                        pass

                    with progress_lock:
                        pbar.update(1)

            # Mark as complete
            with progress_lock:
                pbar.set_description(f"Ch{chapter_idx} Complete")
                pbar.close()

        # If no subtopics found by semantic search, use AI to split chapter
        if not subtopics:
            subtopics = self.split_chapter_with_ai(chapter, target_count=3)
            num_breaks = 3  # AI split into 3

        # Ensure we have at least one subtopic
        if not subtopics:
            chapter_start = chapter.get('start_time', 0)
            chapter_end = chapter.get('end_time', 0)
            combined_text = ' '.join([s.get('text', '') for s in subtitles[:10]])
            title = self.ai.generate_title(combined_text) if combined_text else chapter.get('chapter_title', 'Full Chapter')

            subtopics = [{
                'subtopic_title': title,
                'start_time': chapter_start,
                'end_time': chapter_end,
                'duration': chapter_end - chapter_start
            }]

        # Make subtopics continuous (no gaps)
        chapter_start = chapter.get('start_time', 0)
        chapter_end = chapter.get('end_time', 0)
        subtopics = self.make_subtopics_continuous(subtopics, chapter_start, chapter_end)

        return subtopics, num_breaks


def process_single_chapter(
    chapter: Dict[str, Any],
    idx: int,
    total: int,
    extractor: SubtopicExtractor,
    min_duration: float,
    similarity_threshold: float
) -> Dict[str, Any]:
    """Process a single chapter (designed for parallel execution)."""
    chapter_title = chapter.get('chapter_title', 'Unknown Chapter')[:60]
    chapter_start = chapter.get('start_time', 0)
    chapter_end = chapter.get('end_time', 0)
    chapter_duration = chapter.get('duration', 0)
    num_subtitles = len(chapter.get('subtitles', []))

    # Initialize progress bar position for this chapter
    with progress_lock:
        if idx not in progress_bars:
            pbar = tqdm(total=0, desc=f"Ch{idx} Starting", position=idx, leave=True, ncols=100,
                       bar_format='{desc}')
            progress_bars[idx] = pbar

    subtopics, num_breaks = extractor.extract_subtopics_from_chapter(
        chapter,
        min_duration=min_duration,
        similarity_threshold=similarity_threshold,
        chapter_idx=idx,
        total_chapters=total
    )

    # Update final status
    with progress_lock:
        if idx in progress_bars:
            progress_bars[idx].set_description(f"Ch{idx} Done: {num_subtitles} subs → {num_breaks} breaks → {len(subtopics)} subtopics")
            progress_bars[idx].close()

    return {
        'chapter_title': chapter.get('chapter_title', 'Unknown Chapter'),
        'chapter_start_time': chapter_start,
        'chapter_end_time': chapter_end,
        'chapter_duration': chapter_duration,
        'subtopics': subtopics
    }


def extract_all_subtopics(
    chapters: List[Dict[str, Any]],
    extractor: SubtopicExtractor,
    min_duration: float = 20.0,
    similarity_threshold: float = 0.7,
    max_workers: int = 3
) -> List[Dict[str, Any]]:
    """
    Extract subtopics from all chapters in parallel.

    Args:
        chapters: List of chapters with subtitles
        extractor: SubtopicExtractor instance
        min_duration: Minimum duration for subtopics
        similarity_threshold: Similarity threshold
        max_workers: Number of parallel chapter processes

    Returns:
        List of chapters with extracted subtopics (in original order)
    """
    results = [None] * len(chapters)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all chapter processing tasks
        future_to_index = {
            executor.submit(
                process_single_chapter,
                chapter,
                idx + 1,
                len(chapters),
                extractor,
                min_duration,
                similarity_threshold
            ): idx
            for idx, chapter in enumerate(chapters)
        }

        # Collect results as they complete
        print("\n" + "="*100)
        print(f"Processing {len(chapters)} chapters in parallel (max {max_workers} workers)...")
        print("="*100 + "\n")

        for future in as_completed(future_to_index):
            idx = future_to_index[future]
            try:
                results[idx] = future.result()
            except Exception as e:
                with progress_lock:
                    if idx + 1 in progress_bars:
                        progress_bars[idx + 1].set_description(f"Ch{idx + 1} Error: {str(e)[:50]}")
                        progress_bars[idx + 1].close()

    # Filter out None results (failed chapters)
    return [r for r in results if r is not None]


def format_time(seconds: float) -> str:
    """Convert seconds to HH:MM:SS format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes:02d}:{secs:02d}"


def print_subtopics_summary(chapters_with_subtopics: List[Dict[str, Any]]):
    """Print summary of extracted subtopics."""
    print("\n" + "="*80)
    print("SUBTOPICS EXTRACTION SUMMARY")
    print("="*80)

    total_subtopics = 0
    for chapter in chapters_with_subtopics:
        print(f"\n{chapter['chapter_title']}")
        print(f"   [{format_time(chapter['chapter_start_time'])} - {format_time(chapter['chapter_end_time'])}]")
        print(f"   Duration: {chapter['chapter_duration']:.0f}s")

        subtopics = chapter.get('subtopics', [])
        total_subtopics += len(subtopics)

        if subtopics:
            for i, subtopic in enumerate(subtopics, 1):
                print(f"\n   {i}. {subtopic['subtopic_title']}")
                print(f"      {format_time(subtopic['start_time'])} - {format_time(subtopic['end_time'])} ({subtopic['duration']:.0f}s)")
        else:
            print("   No subtopics found")

    print(f"\n{'='*80}")
    print(f"Total: {len(chapters_with_subtopics)} chapters, {total_subtopics} subtopics")
    print(f"{'='*80}")


def main():
    """Main execution function."""
    # Configuration
    INPUT_FILE = "output_subtitles_by_chapters.json"
    OUTPUT_FILE = "output_subtopics.json"
    OLLAMA_MODEL = "gemma3:12b"
    EMBEDDING_MODEL = "all-MiniLM-L6-v2"
    MIN_DURATION = 0.0  # seconds - no minimum duration, extract all detected subtopics
    SIMILARITY_THRESHOLD = 0.4  # 0-1, lower = more splits (0.4 is very sensitive)
    MAX_CHAPTER_WORKERS = 3  # Number of chapters to process in parallel
    MAX_TITLE_WORKERS = 15  # Number of titles to generate in parallel per chapter
    video_url = "https://www.youtube.com/watch?v=ZgwHaI2C-9s"  # Example video URL

    print("="*80)
    print("VIDEO SUBTOPIC EXTRACTOR (Multi-threaded)")
    print("="*80)

    # Load chapters from existing JSON file
    print(f"\nLoading chapters from: {INPUT_FILE}")
    # with open(INPUT_FILE, 'r', encoding='utf-8') as f:
    #     separated_subtitles = json.load(f)

    # Try 'en' first, then 'hi' as fallback
    # chapters = separated_subtitles.get('en', separated_subtitles.get('hi', []))
    # print(f"Loaded {len(chapters)} chapters")
    # print(f"Using {MAX_CHAPTER_WORKERS} parallel chapter workers")
    # print(f"Using {MAX_TITLE_WORKERS} parallel title generation workers per chapter")
    _chapters = get_video_chapters(video_url)
    separated_subtitles = seprate_subtitles_by_chapters(video_url, _chapters)
    lang_code = 'en' if 'en' in separated_subtitles else list(separated_subtitles.keys())[0]
    chapters = separated_subtitles.get(lang_code, [])
    print(f"Loaded {len(chapters)} chapters for language code: {lang_code}")
    print(f"Using {MAX_CHAPTER_WORKERS} parallel chapter workers")
    print(f"Using {MAX_TITLE_WORKERS} parallel title generation workers per chapter")

    # print all chapters loaded
    for i, ch in enumerate(chapters):
        print(f"  Chapter {i+1}: {ch.get('chapter_title', 'Unknown')} ({ch.get('duration', 0):.0f}s, {len(ch.get('subtitles', []))} subtitles)")

    # Initialize AI handler
    print("\nInitializing AI models...")
    ai_handler = AIHandler(ollama_model=OLLAMA_MODEL, embedding_model=EMBEDDING_MODEL)

    # Initialize extractor
    extractor = SubtopicExtractor(ai_handler)

    # Extract subtopics
    print("\nExtracting subtopics using semantic analysis (parallel processing)...")
    chapters_with_subtopics = extract_all_subtopics(
        chapters,
        extractor,
        min_duration=MIN_DURATION,
        similarity_threshold=SIMILARITY_THRESHOLD,
        max_workers=MAX_CHAPTER_WORKERS
    )

    # Clear progress bars and show final summary
    print("\n" + "="*100)
    print("EXTRACTION COMPLETE")
    print("="*100)

    total_subtopics = sum(len(ch.get('subtopics', [])) for ch in chapters_with_subtopics)
    print(f"\nTotal Chapters: {len(chapters_with_subtopics)}")
    print(f"Total Subtopics: {total_subtopics}")
    print(f"Average Subtopics per Chapter: {total_subtopics / len(chapters_with_subtopics):.1f}")

    # Save results
    print(f"\nSaving results to: {OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(chapters_with_subtopics, f, ensure_ascii=False, indent=4)
    print(f"✓ Results saved successfully to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
