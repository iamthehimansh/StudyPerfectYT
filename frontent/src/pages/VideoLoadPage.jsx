import { useState, useEffect } from 'react';
import './VideoLoadPage.css';

const API_BASE_URL = 'http://localhost:8000';

const VideoLoadPage = ({ onVideoLoaded }) => {
  const [videoUrl, setVideoUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Extract video ID from URL pathname and auto-load
  useEffect(() => {
    const pathname = window.location.pathname;
    const videoIdFromUrl = pathname.substring(1); // Remove leading '/'

    // Check if it looks like a YouTube video ID (11 characters, alphanumeric with _ and -)
    const isValidVideoId = /^[A-Za-z0-9_-]{11}$/.test(videoIdFromUrl);

    if (isValidVideoId && videoIdFromUrl) {
      setVideoUrl(`https://www.youtube.com/watch?v=${videoIdFromUrl.trim()}`);
      loadVideo(`https://www.youtube.com/watch?v=${videoIdFromUrl.trim()}`);

    }
  }, []);

  const loadVideo = async (videoIdOrUrl) => {
    setError('');
    setLoading(true);

    try {
      const response = await fetch(`${API_BASE_URL}/api/video/load`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_url: videoIdOrUrl,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to load video');
      }

      const data = await response.json();

      if (data.success) {
        // Update URL to show video ID
        window.history.pushState({}, '', `/${data.video_id}`);
        onVideoLoaded(data, data.video_id);
      } else {
        throw new Error(data.message || 'Failed to load video');
      }
    } catch (err) {
      setError(err.message || 'An error occurred while loading the video');
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!videoUrl.trim()) {
      setError('Please enter a YouTube video URL');
      return;
    }

    loadVideo(videoUrl.trim());
  };

  return (
    <div className="video-load-page">
      <div className="load-container">
        <div className="load-content">
          <h1>StudyPerfect</h1>
          <p className="subtitle">Load a YouTube video to get started</p>

          <form onSubmit={handleSubmit} className="load-form">
            <div className="input-group">
              <input
                type="text"
                placeholder="Enter YouTube video URL..."
                value={videoUrl}
                onChange={(e) => setVideoUrl(e.target.value)}
                disabled={loading}
                className="video-input"
              />
              <button 
                type="submit" 
                disabled={loading}
                className="load-button"
              >
                {loading ? 'Loading...' : 'Load Video'}
              </button>
            </div>

            {error && <div className="error-message">{error}</div>}
          </form>

          {loading && (
            <div className="loading-container">
              <div className="spinner"></div>
              <p>Processing your video...</p>
              <p className="loading-details">Extracting subtitles and generating subtopics with AI</p>
            </div>
          )}

          <div className="info-section">
            <h3>Supported Formats</h3>
            <ul>
              <li>YouTube URLs (youtube.com/watch?v=...)</li>
              <li>Shortened URLs (youtu.be/...)</li>
              <li>Direct video IDs</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};

export default VideoLoadPage;
