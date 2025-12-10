import { useState } from 'react';
import './ChapterTimeline.css';

const ChapterTimeline = ({ chapters, currentTime, onSeek, selectedChapter, selectedSubtopic }) => {
  const [hoveredItem, setHoveredItem] = useState(null);

  // Calculate total duration
  const totalDuration = chapters.length > 0
    ? chapters[chapters.length - 1].chapter_end_time
    : 0;

  // Filter chapters if a specific chapter is selected
  const displayChapters = selectedChapter
    ? [selectedChapter]
    : chapters;

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const getPosition = (time) => {
    return (time / totalDuration) * 100;
  };

  const handleTimelineClick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percentage = x / rect.width;
    const time = percentage * totalDuration;
    onSeek(time);
  };

  return (
    <div className="chapter-timeline">
      <div className="timeline-container" onClick={handleTimelineClick}>
        {/* Progress bar */}
        <div className="timeline-progress" style={{ width: `${getPosition(currentTime)}%` }} />

        {/* Current time indicator */}
        <div
          className="timeline-indicator"
          style={{ left: `${getPosition(currentTime)}%` }}
        />

        {/* Chapter markers */}
        {displayChapters.map((chapter, idx) => (
          <div key={idx}>
            {/* Chapter start marker */}
            <div
              className="chapter-marker"
              style={{ left: `${getPosition(chapter.chapter_start_time)}%` }}
              onMouseEnter={() => setHoveredItem({ type: 'chapter', data: chapter })}
              onMouseLeave={() => setHoveredItem(null)}
            >
              <div className="marker-dot chapter-dot" />
              {hoveredItem?.type === 'chapter' && hoveredItem.data === chapter && (
                <div className="marker-tooltip">
                  <div className="tooltip-title">{chapter.chapter_title}</div>
                  <div className="tooltip-time">
                    {formatTime(chapter.chapter_start_time)} - {formatTime(chapter.chapter_end_time)}
                  </div>
                </div>
              )}
            </div>

            {/* Subtopic markers */}
            {chapter.subtopics
              .filter(subtopic => !selectedSubtopic || subtopic === selectedSubtopic)
              .map((subtopic, subIdx) => (
                <div
                  key={subIdx}
                  className="subtopic-marker"
                  style={{ left: `${getPosition(subtopic.start_time)}%` }}
                  onMouseEnter={() => setHoveredItem({ type: 'subtopic', data: subtopic })}
                  onMouseLeave={() => setHoveredItem(null)}
                >
                  <div className="marker-dot subtopic-dot" />
                  {hoveredItem?.type === 'subtopic' && hoveredItem.data === subtopic && (
                    <div className="marker-tooltip subtopic-tooltip">
                      <div className="tooltip-title">{subtopic.subtopic_title}</div>
                      <div className="tooltip-time">
                        {formatTime(subtopic.start_time)} - {formatTime(subtopic.end_time)}
                      </div>
                    </div>
                  )}
                </div>
              ))}
          </div>
        ))}
      </div>

      {/* Time labels */}
      <div className="timeline-labels">
        <span>0:00</span>
        <span>{formatTime(totalDuration)}</span>
      </div>
    </div>
  );
};

export default ChapterTimeline;
