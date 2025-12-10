# StudyPerfect YouTube UI

A comprehensive learning interface for YouTube videos with chapter/subtopic navigation and chat functionality.

## Features

### 1. Video Player
- Integrated YouTube player with full controls
- Auto-pause when a specific subtopic ends (when selected)
- Real-time playback tracking

### 2. Chapter Timeline
- Visual timeline with chapter and subtopic markers
- Color-coded markers:
  - **Red dots**: Chapter start points
  - **Green dots**: Subtopic start points
- Interactive timeline - click to seek to any point
- Hover tooltips showing chapter/subtopic titles and time ranges
- Progress bar showing current playback position
- Automatically filters to show only selected chapter/subtopic when active

### 3. Chapter Selector (Left Panel)
- Expandable/collapsible chapter list
- Click chapter title to select/filter that chapter only
- Click arrow to expand and see subtopics
- Click subtopic to select and jump to that specific topic
- Shows duration for each chapter and subtopic
- "Clear Selection" button to reset filters

### 4. Chat Interface (Right Panel)
- Context-aware chat that displays current chapter/subtopic
- Dummy bot responses for demonstration
- Auto-scrolling message list
- Real-time message timestamps

## Setup

1. Install dependencies:
```bash
pnpm install
```

2. Update the video ID in `src/App.jsx`:
```javascript
const [videoId] = useState('YOUR_YOUTUBE_VIDEO_ID'); // Line 14
```

3. Run the development server:
```bash
pnpm dev
```

## Data Structure

The app currently uses `output_subtopics.json` with the following structure:

```json
[
  {
    "chapter_title": "Chapter Title",
    "chapter_start_time": 0.0,
    "chapter_end_time": 149.0,
    "chapter_duration": 149.0,
    "subtopics": [
      {
        "subtopic_title": "Subtopic Title",
        "start_time": 0.04,
        "end_time": 14.36,
        "duration": 14.32
      }
    ]
  }
]
```

## Future API Integration

To connect to an API instead of the JSON file:

1. Replace the import in `src/App.jsx`:
```javascript
// Remove this:
import chaptersData from '../output_subtopics.json';

// Add this:
import { useState, useEffect } from 'react';

function App() {
  const [chapters, setChapters] = useState([]);

  useEffect(() => {
    fetch('YOUR_API_ENDPOINT')
      .then(res => res.json())
      .then(data => setChapters(data));
  }, []);

  // rest of the code...
}
```

## Responsive Design

The UI is fully responsive:
- **Desktop**: 3-column layout (selector | video+timeline | chat)
- **Tablet**: 2-column with selector on top
- **Mobile**: Stacked single column

## Color Scheme

- Background: `#141414` (dark)
- Panels: `#1e1e1e` and `#2a2a2a`
- Primary accent: `#4a90e2` (blue)
- Chapter markers: `#ff6b6b` (red)
- Subtopic markers: `#51cf66` (green)

## Key Interactions

1. **Select a chapter**: Click on chapter title in left panel - timeline shows only that chapter
2. **Select a subtopic**: Expand chapter and click subtopic - video jumps to that time and timeline shows only that subtopic
3. **Clear selection**: Click "Clear Selection" button to show all chapters/subtopics
4. **Timeline navigation**: Click anywhere on timeline to seek to that time
5. **Hover timeline**: Hover over markers to see detailed information
