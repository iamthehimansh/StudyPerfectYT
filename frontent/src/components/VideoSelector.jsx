import { useState } from 'react';
import './VideoSelector.css';

const VideoSelector = ({ onVideoSelect, currentVideoId }) => {
  const [inputValue, setInputValue] = useState('');
  const [error, setError] = useState('');

  const extractVideoId = (url) => {
    // Handle different YouTube URL formats
    const patterns = [
      /(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)/,
      /^([a-zA-Z0-9_-]{11})$/ // Direct video ID
    ];

    for (const pattern of patterns) {
      const match = url.match(pattern);
      if (match && match[1]) {
        return match[1];
      }
    }
    return null;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');

    if (!inputValue.trim()) {
      setError('Please enter a YouTube URL or video ID');
      return;
    }

    const videoId = extractVideoId(inputValue.trim());

    if (!videoId) {
      setError('Invalid YouTube URL or video ID');
      return;
    }

    onVideoSelect(videoId);
    setInputValue('');
  };

  const handleClear = () => {
    setInputValue('');
    setError('');
  };

  return (
    <div className="video-selector">
      <div className="video-selector-header">
        <h3>Select YouTube Video</h3>
        {currentVideoId && (
          <div className="current-video">
            Current: <span className="video-id">{currentVideoId}</span>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="video-selector-form">
        <div className="input-group">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Enter YouTube URL or video ID..."
            className={`video-input ${error ? 'error' : ''}`}
          />
          <div className="button-group">
            <button type="submit" className="btn-load">
              Load
            </button>
            {inputValue && (
              <button type="button" onClick={handleClear} className="btn-clear">
                Clear
              </button>
            )}
          </div>
        </div>

        {error && <div className="error-message">{error}</div>}

        <div className="help-text">
          Supported formats:
          <ul>
            <li>https://www.youtube.com/watch?v=VIDEO_ID</li>
            <li>https://youtu.be/VIDEO_ID</li>
            <li>VIDEO_ID (11 characters)</li>
          </ul>
        </div>
      </form>
    </div>
  );
};

export default VideoSelector;
