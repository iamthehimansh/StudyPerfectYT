import yt_dlp
import json
import glob
import re
import tempfile
import os
from ai_handler import AIHandler

# Try to import impersonate feature (requires curl-cffi)
try:
    from yt_dlp.networking.impersonate import ImpersonateTarget
    IMPERSONATE_AVAILABLE = True
except ImportError:
    IMPERSONATE_AVAILABLE = False


def get_video_chapters(url):
    try:
        ydl_opts = {
            'quiet': True,  # Suppress download logs
            'skip_download': True,  # Don't download the video
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            # Check if chapters exist
            if 'chapters' in info and info['chapters']:
                print(f"Chapters for: {info.get('title', 'Unknown Title')}")
                for idx, chapter in enumerate(info['chapters'], start=1):
                    start_time = chapter.get('start_time', 0)
                    end_time = chapter.get('end_time', 0)
                    title = chapter.get('title', 'Untitled')
                    print(f"{idx}. {title} ({start_time:.0f}s - {end_time:.0f}s)")
                return info['chapters']
            else:
                print("No chapters found in this video.")
                # using entire video as single chapter
                return [{
                    'start_time': 0,
                    'end_time': info.get('duration', 0),
                    'title': info.get('title', 'Entire Video')
                }]

    except Exception as e:
        print(f"Error: {e}")
        return []


def get_video_title(url):
    try:
        ydl_opts = {
            'quiet': True,  # Suppress download logs
            'skip_download': True,  # Don't download the video
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return info.get('title', 'Unknown Title')

    except Exception as e:
        print(f"Error: {e}")
        return "Unknown Title"


def get_video_thumbnail(url):
    try:
        ydl_opts = {
            'quiet': True,  # Suppress download logs
            'skip_download': True,  # Don't download the video
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return info.get('thumbnail', '')

    except Exception as e:
        print(f"Error: {e}")
        return ""


def get_video_subtitles(url):
    try:
        ydl_opts = {
            'quiet': True,   # Suppress download logs
            'skip_download': True,  # Don't download the video
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            # Manual subtitles (uploaded by creator) and automatic captions (auto-generated)
            manual = info.get('subtitles', {}) or {}
            automatic = info.get('automatic_captions', {}) or {}

            # Merge, preferring manual tracks when both exist for a language.
            merged = {}
            for src in (manual, automatic):
                for lang, tracks in src.items():
                    real_tracks = [t for t in tracks if t.get("url")]
                    if real_tracks:
                        merged.setdefault(lang, [])
                        merged[lang].extend(real_tracks)

            # As a last resort, some providers expose a 'requested_subtitles' or 'requested_formats'
            # but typically manual/automatic cover available caption data.

            print(f"Merged subtitles available for languages: {list(merged.keys())}")
            return merged

    except Exception as e:
        print(f"Error: {e}")
        return {}


def parse_vtt_file(path):
    """
    Very small WebVTT/SRT parser: returns list of dicts with start_time, end_time, text.
    Supports VTT timestamps (HH:MM:SS.mmm or MM:SS.mmm) and SRT-style (HH:MM:SS,mmm).
    """
    cues = []
    time_re = re.compile(
        r'(?P<start>\d{1,2}:\d{2}:\d{2}\.\d{3}|\d{1,2}:\d{2}\.\d{3}|\d{1,2}:\d{2}:\d{2},\d{3})\s*-->\s*(?P<end>\d{1,2}:\d{2}:\d{2}\.\d{3}|\d{1,2}:\d{2}\.\d{3}|\d{1,2}:\d{2}:\d{2},\d{3})'
    )

    def to_seconds(t):
        t = t.replace(',', '.')
        parts = t.split(':')
        parts = [float(p) for p in parts]
        if len(parts) == 3:
            h, m, s = parts
        elif len(parts) == 2:
            h = 0.0
            m, s = parts
        else:
            return 0.0
        return h*3600 + m*60 + s

    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = [ln.rstrip('\n') for ln in f]

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        m = time_re.search(line)
        if m:
            start = to_seconds(m.group('start'))
            end = to_seconds(m.group('end'))
            i += 1
            text_lines = []
            while i < len(lines) and lines[i].strip() != '':
                text_lines.append(lines[i])
                i += 1
            text = '\n'.join(text_lines).strip()
            if text:
                cues.append({'start_time': start, 'end_time': end, 'text': text})
        else:
            i += 1

    return cues


def download_and_parse_subtitles(video_url, lang='en'):
    """
    Download subtitles using yt_dlp; robustly handle json3/vtt/srt outputs.
    Returns a list of subtitle entries with start_time, end_time, and text.
    """
    try:
        temp_dir = tempfile.gettempdir()
        # base file path without extension; yt-dlp will append ".{lang}.{ext}"
        temp_file_base = os.path.join(temp_dir, 'temp_subtitle')

        # Use several option key variants to be robust across versions
        ydl_opts = {
            # both variants (snake/camel) used in some examples/repos
            'writeautomaticsub': True,
            'write_auto_sub': True,
            'writesubtitles': True,
            'write_sub': True,
            # language list: yt-dlp expects e.g. ['hi'] for subtitleslangs
            'subtitleslangs': [lang],
            'sub_lang': lang,
            # prefer json3 for better timestamps, but user may ask for vtt in CLI;
            # keep this flexible; we will parse whatever we get.
            'subtitlesformat': 'json3',
            'subtitlesformat_alternatives': ['vtt', 'srt'],
            'skip_download': True,
            # ensure output template includes extension placeholder
            'outtmpl': temp_file_base + '.%(ext)s',
            'quiet': True,
            'no_warnings': True,
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        # optional impersonation if available (keeps your existing behavior)
        if IMPERSONATE_AVAILABLE:
            try:
                ydl_opts['impersonate'] = ImpersonateTarget('chrome')
            except Exception:
                pass

        print(f"Downloading subtitles for lang='{lang}' ...")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # pass list to download for consistency with earlier code
            ydl.download([video_url])

        # find the produced subtitle file: temp_subtitle.{lang}.{ext}
        pattern = temp_file_base + f".{lang}.*"
        matches = glob.glob(pattern)
        if not matches:
            # sometimes yt-dlp writes the language code with a dot or underscore,
            # try any file starting with the template base
            alt_matches = [p for p in glob.glob(temp_file_base + ".*") if f".{lang}." in p or p.endswith(f".{lang}.vtt") or p.endswith(f".{lang}.json3")]
            matches = alt_matches

        if not matches:
            print(f"No subtitle file found with pattern {pattern}; tried alternatives.")
            return []

        # pick the first match (usually single)
        subtitle_file = matches[0]
        _, ext = os.path.splitext(subtitle_file)
        ext = ext.lower().lstrip('.')

        print(f"Found subtitle file: {subtitle_file} (ext={ext})")

        parsed = []
        if ext == 'json3':
            # parse json3 using your existing parser
            with open(subtitle_file, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
            parsed = parse_json3_content(json_data)
        elif ext in ('vtt', 'srt', 'sbv'):
            parsed = parse_vtt_file(subtitle_file)
        else:
            # unknown ext: try json load, else fallback to vtt parser
            try:
                with open(subtitle_file, 'r', encoding='utf-8') as f:
                    maybe = json.load(f)
                parsed = parse_json3_content(maybe)
            except Exception:
                parsed = parse_vtt_file(subtitle_file)

        # clean up downloaded subtitle file
        try:
            os.remove(subtitle_file)
        except Exception:
            pass

        print(f"Successfully parsed {len(parsed)} subtitle entries")
        return parsed

    except Exception as e:
        print(f"Error downloading subtitles: {e}")
        return []


def parse_subtitle_text(text):
    """Simple parser for subtitle text formats."""
    entries = []
    # This is a fallback - the json3 format is preferred
    return entries


def parse_json3_content(json_data):
    """Parse JSON3 subtitle format from YouTube."""
    entries = []

    try:
        if 'events' in json_data:
            for event in json_data['events']:
                if 'segs' in event:
                    start_time = event.get('tStartMs', 0) / 1000.0
                    duration = event.get('dDurationMs', 0) / 1000.0
                    end_time = start_time + duration

                    # Combine all text segments
                    text = ''.join([seg.get('utf8', '') for seg in event['segs']]).strip()

                    if text:
                        entries.append({
                            'start_time': start_time,
                            'end_time': end_time,
                            'text': text
                        })
    except Exception as e:
        print(f"Error parsing JSON3: {e}")

    return entries


def get_prioritized_languages(available_langs, video_title="", ai_handler=None):
    """
    Use AI (Ollama) to intelligently prioritize subtitle languages based on video context.
    Returns up to 5 prioritized language codes.
    """
    if not available_langs:
        return []

    # Language code to full name mapping
    lang_map = {
        'en': 'English', 'es': 'Spanish', 'hi': 'Hindi', 'zh': 'Chinese',
        'pt': 'Portuguese', 'fr': 'French', 'de': 'German', 'ja': 'Japanese',
        'ru': 'Russian', 'ar': 'Arabic', 'ko': 'Korean', 'it': 'Italian',
        'nl': 'Dutch', 'pl': 'Polish', 'tr': 'Turkish', 'vi': 'Vietnamese',
        'th': 'Thai', 'id': 'Indonesian', 'sv': 'Swedish', 'da': 'Danish',
        'fi': 'Finnish', 'no': 'Norwegian', 'cs': 'Czech', 'ro': 'Romanian',
        'hu': 'Hungarian', 'el': 'Greek', 'he': 'Hebrew', 'bn': 'Bengali',
        'ta': 'Tamil', 'te': 'Telugu', 'ur': 'Urdu', 'fa': 'Persian'
    }

    # Get full names for available languages
    available_lang_names = []
    for lang in available_langs:
        base_lang = lang.split('-')[0]  # Handle variants like 'en-US'
        full_name = lang_map.get(base_lang, lang)
        available_lang_names.append(f"{lang} ({full_name})")

    # Use AI to predict best languages
    if ai_handler:
        try:
            prompt = f"""Given this YouTube video title: "{video_title}"

Available subtitle languages: {', '.join(available_lang_names)}

Based on the video title, predict the top 5 most likely subtitle language codes that would be useful, in order of priority. Consider:
1. English (en) should usually be first priority for educational content
2. The video title language hints
3. Global language usage

Output ONLY the 5 language codes separated by commas (e.g., en,es,hi,pt,fr). No explanation."""

            response = ai_handler.ollama_client.generate(
                model=ai_handler.ollama_model,
                prompt=prompt
            )

            # Parse AI response
            ai_result = response['response'].strip()
            predicted_langs = [lang.strip() for lang in ai_result.split(',')]

            # Validate and filter predicted languages
            prioritized = []
            for lang in predicted_langs:
                # Check if language exists in available languages (handle variants)
                for avail_lang in available_langs:
                    if avail_lang == lang or avail_lang.startswith(lang + '-'):
                        if avail_lang not in prioritized:
                            prioritized.append(avail_lang)
                            break

            # Add remaining available languages
            for lang in available_langs:
                if lang not in prioritized:
                    prioritized.append(lang)

            print(f"AI predicted language priority: {prioritized[:5]}")
            return prioritized[:5]

        except Exception as e:
            print(f"AI prediction failed: {e}. Using fallback logic.")

    # Fallback: Simple heuristic-based prioritization
    prioritized = []

    # Always prioritize English first
    for lang in available_langs:
        if lang.startswith('en'):
            prioritized.append(lang)

    # Common priority order
    default_priority = ['es', 'hi', 'zh', 'pt', 'fr', 'de', 'ja', 'ru', 'ar']
    for lang in default_priority:
        for avail_lang in available_langs:
            if (avail_lang == lang or avail_lang.startswith(lang + '-')) and avail_lang not in prioritized:
                prioritized.append(avail_lang)

    # Add remaining languages
    for lang in available_langs:
        if lang not in prioritized:
            prioritized.append(lang)

    return prioritized[:5]


def seprate_subtitles_by_chapters(video_url, chapters, ai_handler=None):
    """
    First download and parse subtitles in memory,
    then divide them into chunks by chapter times.
    Uses AI to predict best subtitle languages, prioritizing English.

    Args:
        video_url: YouTube video URL
        chapters: List of video chapters
        ai_handler: Optional AIHandler instance for AI-powered language prediction
    """
    if not video_url or not chapters:
        return {}

    # Initialize AI handler if not provided
    if ai_handler is None:
        try:
            print("Initializing AI handler for language prediction...")
            ai_handler = AIHandler()
        except Exception as e:
            print(f"Warning: Could not initialize AI handler: {e}")
            ai_handler = None

    # Try to get English subtitles first
    selected_lang = 'en'
    parsed_subs = None

    # Get video title for AI-assisted language detection
    video_title = get_video_title(video_url)
    print(f"Video title: {video_title}")

    try:
        print("Attempting to download English subtitles...")
        parsed_subs = download_and_parse_subtitles(video_url, lang='en')

        if parsed_subs:
            print(f"Successfully downloaded English subtitles")
            selected_lang = 'en'
        else:
            raise Exception("English subtitles not available")

    except Exception as e:
        print(f"English subtitles not available: {e}")

        # Fallback: use AI-assisted prioritization for best 5 languages
        try:
            print("Attempting to download subtitles using AI-prioritized languages...")
            available_subs = get_video_subtitles(video_url)

            if available_subs:
                # Get AI-prioritized list of top 5 languages
                prioritized_langs = get_prioritized_languages(
                    list(available_subs.keys()),
                    video_title,
                    ai_handler
                )
                print(f"AI-prioritized languages (top 5): {prioritized_langs}")

                # Try each prioritized language
                for selected_lang in prioritized_langs:
                    try:
                        print(f"Trying language: {selected_lang}")
                        parsed_subs = download_and_parse_subtitles(video_url, lang=selected_lang)
                        if parsed_subs:
                            print(f"Successfully downloaded subtitles in: {selected_lang}")
                            break
                    except Exception as lang_error:
                        print(f"Failed for {selected_lang}: {lang_error}")
                        continue

                # If prioritized languages fail, try remaining languages
                if not parsed_subs:
                    print("Trying remaining available languages...")
                    for selected_lang in available_subs.keys():
                        if selected_lang not in prioritized_langs:
                            try:
                                print(f"Trying language: {selected_lang}")
                                parsed_subs = download_and_parse_subtitles(video_url, lang=selected_lang)
                                if parsed_subs:
                                    print(f"Successfully downloaded subtitles in: {selected_lang}")
                                    break
                            except Exception as lang_error:
                                print(f"Failed for {selected_lang}: {lang_error}")
                                continue
            else:
                print("No subtitles available for this video")
                return {}

        except Exception as fallback_error:
            print(f"Error downloading subtitles: {fallback_error}")
            return {}

    if not parsed_subs:
        print("No subtitles could be parsed")
        return {}

    print(f"Parsed {len(parsed_subs)} subtitle entries in language: {selected_lang}")

    separated_subtitles = {selected_lang: []}

    # Now divide parsed subtitles by chapter times
    for chapter in chapters:
        chapter_subs = []
        chapter_start = chapter.get('start_time', 0)
        chapter_end = chapter.get('end_time', 0)

        for sub in parsed_subs:
            # Include subtitle if it starts within the chapter timeframe
            if chapter_start <= sub['start_time'] < chapter_end:
                chapter_subs.append(sub)

        separated_subtitles[selected_lang].append({
            'chapter_title': chapter.get('title', 'Untitled'),
            'subtitles': chapter_subs,
            'start_time': chapter_start,
            'end_time': chapter_end,
            'duration': chapter_end - chapter_start
        })

    print("Subtitles successfully divided by chapters")

    return separated_subtitles



# Example usage
if __name__ == "__main__":
    video_url = "https://www.youtube.com/watch?v=q3Z3Qa1UNBA"
    chapters = get_video_chapters(video_url)
    separated_subtitles = seprate_subtitles_by_chapters(video_url, chapters)

    output_file = "output_subtitles_by_chapters.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(separated_subtitles, f, ensure_ascii=False, indent=4)

    print(f"\nOutput saved to {output_file}")