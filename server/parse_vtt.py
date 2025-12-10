import json
import re
from yt import get_video_chapters

def parse_vtt_file(vtt_file_path):
    """Parse VTT subtitle file and return list of subtitle entries."""
    subtitles = []

    with open(vtt_file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split by double newlines to get individual subtitle blocks
    blocks = re.split(r'\n\n+', content)

    for block in blocks:
        # Skip WEBVTT header and empty blocks
        if 'WEBVTT' in block or not block.strip():
            continue

        lines = block.strip().split('\n')

        # Look for timestamp line (format: 00:00:00.000 --> 00:00:05.000)
        timestamp_pattern = r'(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})\.(\d{3})'

        for line in lines:
            match = re.search(timestamp_pattern, line)
            if match:
                # Parse start time
                start_h, start_m, start_s, start_ms = map(int, match.groups()[:4])
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000

                # Parse end time
                end_h, end_m, end_s, end_ms = map(int, match.groups()[4:])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000

                # Get text (all lines after timestamp, excluding alignment tags)
                text_lines = []
                for text_line in lines[lines.index(line) + 1:]:
                    # Remove alignment tags like <00:00:01.000><c>
                    clean_text = re.sub(r'<[^>]+>', '', text_line).strip()
                    if clean_text:
                        text_lines.append(clean_text)

                text = ' '.join(text_lines)

                if text:
                    subtitles.append({
                        'start_time': start_time,
                        'end_time': end_time,
                        'text': text
                    })
                break

    return subtitles

def separate_subtitles_by_chapters(video_url, vtt_file_path):
    """Read VTT file and separate subtitles by chapters."""

    # Get chapters
    print("Getting video chapters...")
    chapters = get_video_chapters(video_url)

    if not chapters:
        print("No chapters found!")
        return {}

    # Parse VTT file
    print("Parsing VTT file...")
    parsed_subs = parse_vtt_file(vtt_file_path)
    print(f"Parsed {len(parsed_subs)} subtitle entries")

    # Separate by chapters
    separated_subtitles = {'hi': []}  # Using 'hi' since we have Hindi subtitles

    for chapter in chapters:
        chapter_subs = []
        chapter_start = chapter.get('start_time', 0)
        chapter_end = chapter.get('end_time', 0)

        for sub in parsed_subs:
            # Include subtitle if it starts within the chapter timeframe
            if chapter_start <= sub['start_time'] < chapter_end:
                chapter_subs.append(sub)

        separated_subtitles['hi'].append({
            'chapter_title': chapter.get('title', 'Untitled'),
            'subtitles': chapter_subs,
            'start_time': chapter_start,
            'end_time': chapter_end,
            'duration': chapter_end - chapter_start
        })

    print("Subtitles successfully divided by chapters")
    return separated_subtitles

if __name__ == "__main__":
    video_url = "https://www.youtube.com/watch?v=q3Z3Qa1UNBA"
    vtt_file = "Complete CN Computer Networks in one shot ｜ Semester Exam ｜ Hindi [q3Z3Qa1UNBA].hi.vtt"

    separated = separate_subtitles_by_chapters(video_url, vtt_file)

    output_file = "output_subtitles_by_chapters.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(separated, f, ensure_ascii=False, indent=4)

    print(f"\nOutput saved to {output_file}")
