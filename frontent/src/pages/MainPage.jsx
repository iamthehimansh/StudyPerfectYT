import { useState, useEffect, useRef, useCallback } from 'react';
import VideoPlayer from '../components/VideoPlayer';
import ChapterSelector from '../components/ChapterSelector';
import SearchBar from '../components/SearchBar';
import SearchResults from '../components/SearchResults';
import Chat from '../components/Chat';
import './MainPage.css';

const API_BASE_URL = 'http://localhost:8000';

const MainPage = ({ videoData, videoId, onBackToLoad }) => {
  const [chapters, setChapters] = useState([]);
  const [selectedChapter, setSelectedChapter] = useState(null);
  const [selectedSubtopic, setSelectedSubtopic] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [searchResults, setSearchResults] = useState([]);
  const [showSearchResults, setShowSearchResults] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [isLoading, setIsLoading] = useState(!videoData);
  const selectedSubtopicRef = useRef(selectedSubtopic);

  useEffect(() => {
    selectedSubtopicRef.current = selectedSubtopic;
  }, [selectedSubtopic]);

  // Format chapters data from API response and select first chapter/subtopic by default
  useEffect(() => {
    if (videoData && videoData.subtopics) {
      setChapters(videoData.subtopics);
      setIsLoading(false);

      // Auto-select first chapter and first subtopic after a small delay
      // to ensure the video player is ready
      if (videoData.subtopics.length > 0) {
        const firstChapter = videoData.subtopics[0];
        setSelectedChapter(firstChapter);

        if (firstChapter.subtopics && firstChapter.subtopics.length > 0) {
          setTimeout(() => {
            setSelectedSubtopic(firstChapter.subtopics[0]);
          }, 500);
        }
      }
    }
  }, [videoData]);

  const handleSelectChapter = (chapter) => {
    setSelectedChapter(chapter);
  };

  const handleSelectSubtopic = (subtopic) => {
    setSelectedSubtopic(subtopic);
    setShowSearchResults(false);
  };

  const handleSearch = async (query) => {
    if (!query.trim()) {
      setSearchResults([]);
      setShowSearchResults(false);
      return;
    }

    setSearchQuery(query);
    setShowSearchResults(true);

    try {
      const response = await fetch(`${API_BASE_URL}/api/search`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_id: videoId,
          query: query.trim(),
        }),
      });

      if (!response.ok) {
        throw new Error('Search failed');
      }

      const data = await response.json();
      if (data.success) {
        setSearchResults(data.results || []);
      }
    } catch (err) {
      console.error('Search error:', err);
      setSearchResults([]);
    }
  };

  const handleSearchResultSelect = (result) => {
    // Find and select the subtopic corresponding to search result
    if (chapters.length > 0) {
      const chapter = chapters[result.chapter_index];
      if (chapter) {
        setSelectedChapter(chapter);
        const subtopic = chapter.subtopics.find(
          (st) => st.subtopic_index === result.subtopic_index
        );
        if (subtopic) {
          setSelectedSubtopic(subtopic);
        }
      }
    }
  };

  const handleTimeUpdate = (time) => {
    setCurrentTime(time);
  };

  const handleSubtopicEnd = useCallback(() => {
    const currentSubtopic = selectedSubtopicRef.current;

    if (!currentSubtopic || chapters.length === 0) {
      return;
    }

    const currentChapterIndex = chapters.findIndex((ch) =>
      ch.subtopics.some((st) => st.subtopic_index === currentSubtopic.subtopic_index)
    );

    if (currentChapterIndex === -1) {
      return;
    }

    const currentChapter = chapters[currentChapterIndex];
    const currentSubtopicIndex = currentChapter.subtopics.findIndex(
      (st) => st.subtopic_index === currentSubtopic.subtopic_index
    );

    if (currentSubtopicIndex === -1) {
      return;
    }

    // Try to get next subtopic in current chapter
    if (currentSubtopicIndex < currentChapter.subtopics.length - 1) {
      const nextSubtopic = currentChapter.subtopics[currentSubtopicIndex + 1];
      setSelectedSubtopic(nextSubtopic);
    } else {
      // Current chapter is done, try next chapter
      if (currentChapterIndex < chapters.length - 1) {
        const nextChapter = chapters[currentChapterIndex + 1];
        if (nextChapter.subtopics.length > 0) {
          setSelectedChapter(nextChapter);
          setSelectedSubtopic(nextChapter.subtopics[0]);
        }
      }
    }
  }, [chapters]);

  return (
    <div className="main-page">
      <div className="main-header">
        <div className="header-left">
          <h2>StudyPerfect</h2>
          <button onClick={onBackToLoad} className="back-button">
            ← Load Another Video
          </button>
        </div>
        <div className="header-search">
          <SearchBar 
            onSearch={handleSearch}
            placeholder="Search in subtitles..."
          />
        </div>
      </div>

      <div className="main-content">
        <div className="left-panel">
          {isLoading ? (
            <div className="skeleton-sidebar">
              <div className="skeleton-item"></div>
              <div className="skeleton-item"></div>
              <div className="skeleton-item"></div>
              <div className="skeleton-item"></div>
              <div className="skeleton-item"></div>
            </div>
          ) : (
            <ChapterSelector
              chapters={chapters}
              onSelectChapter={handleSelectChapter}
              onSelectSubtopic={handleSelectSubtopic}
              selectedChapter={selectedChapter}
              selectedSubtopic={selectedSubtopic}
            />
          )}
        </div>

        <div className="center-panel">
          <div className="video-section">
            {isLoading ? (
              <div className="video-skeleton"></div>
            ) : (
              <VideoPlayer
                videoId={videoId}
                chapters={chapters}
                selectedChapter={selectedChapter}
                selectedSubtopic={selectedSubtopic}
                onTimeUpdate={handleTimeUpdate}
                onSubtopicEnd={handleSubtopicEnd}
              />
            )}
          </div>

          {showSearchResults && (
            <SearchResults
              results={searchResults}
              query={searchQuery}
              onSelectResult={handleSearchResultSelect}
            />
          )}
        </div>

        <div className="right-panel">
          <Chat
            selectedChapter={selectedChapter}
            selectedSubtopic={selectedSubtopic}
            videoId={videoId}
          />
        </div>
      </div>
    </div>
  );
};

export default MainPage;
