import { useState, useEffect, useRef } from 'react';
import './ChapterSelector.css';

const ChapterSelector = ({ chapters, onSelectChapter, onSelectSubtopic, selectedChapter, selectedSubtopic }) => {
  const [selectedChapterId, setSelectedChapterId] = useState(null);
  const [selectedSubtopicId, setSelectedSubtopicId] = useState(null);
  const [expandedChapter, setExpandedChapter] = useState(null);
  const subtopicRefs = useRef({});

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  // Sync internal state when props change (from auto-advance)
  useEffect(() => {
    if (selectedSubtopic) {
      // Find the chapter and subtopic indices
      const chapterIdx = chapters.findIndex((ch) =>
        ch.subtopics.some((st) => st.start_time === selectedSubtopic.start_time)
      );

      if (chapterIdx !== -1) {
        const subIdx = chapters[chapterIdx].subtopics.findIndex(
          (st) => st.start_time === selectedSubtopic.start_time
        );

        if (subIdx !== -1) {
          const subtopicId = `${chapterIdx}-${subIdx}`;
          setSelectedChapterId(chapterIdx);
          setSelectedSubtopicId(subtopicId);
          setExpandedChapter(chapterIdx);

          // Scroll to the selected subtopic
          setTimeout(() => {
            const ref = subtopicRefs.current[subtopicId];
            if (ref) {
              ref.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }
          }, 100);
        }
      }
    }
  }, [selectedSubtopic, chapters]);

  const handleChapterClick = (chapter, idx) => {
    if (expandedChapter === idx) {
      setExpandedChapter(null);
    } else {
      setExpandedChapter(idx);
    }
  };

  const handleChapterSelect = (chapter, idx) => {
    if (selectedChapterId === idx) {
      setSelectedChapterId(null);
      setSelectedSubtopicId(null);
      onSelectChapter(null);
      onSelectSubtopic(null);
    } else {
      setSelectedChapterId(idx);
      setSelectedSubtopicId(null);
      onSelectChapter(chapter);
      onSelectSubtopic(null);
    }
  };

  const handleSubtopicSelect = (chapter, chapterIdx, subtopic, subIdx) => {
    const subtopicId = `${chapterIdx}-${subIdx}`;
    if (selectedSubtopicId === subtopicId) {
      setSelectedSubtopicId(null);
      onSelectSubtopic(null);
    } else {
      setSelectedChapterId(chapterIdx);
      setSelectedSubtopicId(subtopicId);
      onSelectChapter(chapter);
      onSelectSubtopic(subtopic);
    }
  };

  const handleClearSelection = () => {
    setSelectedChapterId(null);
    setSelectedSubtopicId(null);
    onSelectChapter(null);
    onSelectSubtopic(null);
  };

  return (
    <div className="chapter-selector">
      <div className="selector-header">
        <h2>Chapters & Topics</h2>
        {(selectedChapterId !== null || selectedSubtopicId !== null) && (
          <button className="clear-btn" onClick={handleClearSelection}>
            Clear Selection
          </button>
        )}
      </div>

      <div className="chapters-list">
        {chapters.map((chapter, chapterIdx) => {
          const isChapterSelected = selectedChapterId === chapterIdx;
          const isExpanded = expandedChapter === chapterIdx;

          return (
            <div
              key={chapterIdx}
              className={`chapter-item ${isChapterSelected ? 'selected' : ''}`}
            >
              <div className="chapter-header">
                <button
                  className="expand-btn"
                  onClick={() => handleChapterClick(chapter, chapterIdx)}
                >
                  <span className={`arrow ${isExpanded ? 'expanded' : ''}`}>▶</span>
                </button>

                <div
                  className="chapter-info"
                  onClick={() => handleChapterSelect(chapter, chapterIdx)}
                >
                  <div className="chapter-title">{chapter.chapter_title}</div>
                  <div className="chapter-time">
                    {formatTime(chapter.chapter_start_time)} - {formatTime(chapter.chapter_end_time)}
                    <span className="duration">({formatTime(chapter.chapter_duration)})</span>
                  </div>
                  <div className="subtopic-count">
                    {chapter.subtopics.length} subtopics
                  </div>
                </div>
              </div>

              {isExpanded && (
                <div className="subtopics-list">
                  {chapter.subtopics.map((subtopic, subIdx) => {
                    const subtopicId = `${chapterIdx}-${subIdx}`;
                    const isSubtopicSelected = selectedSubtopicId === subtopicId;

                    return (
                      <div
                        key={subIdx}
                        ref={(el) => (subtopicRefs.current[subtopicId] = el)}
                        className={`subtopic-item ${isSubtopicSelected ? 'selected' : ''}`}
                        onClick={() => handleSubtopicSelect(chapter, chapterIdx, subtopic, subIdx)}
                      >
                        <div className="subtopic-title">{subtopic.subtopic_title}</div>
                        <div className="subtopic-time">
                          {formatTime(subtopic.start_time)} - {formatTime(subtopic.end_time)}
                          <span className="duration">({formatTime(subtopic.duration)})</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default ChapterSelector;
