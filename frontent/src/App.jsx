import { useState } from 'react';
import VideoLoadPage from './pages/VideoLoadPage';
import MainPage from './pages/MainPage';
import './App.css';

function App() {
  const [currentPage, setCurrentPage] = useState('load'); // 'load' or 'main'
  const [videoData, setVideoData] = useState(null);
  const [videoId, setVideoId] = useState(null);

  const handleVideoLoaded = (data, vidId) => {
    setVideoData(data);
    setVideoId(vidId);
    setCurrentPage('main');
  };

  const handleBackToLoad = () => {
    window.history.pushState({}, '', '/');
    setCurrentPage('load');
    setVideoData(null);
    setVideoId(null);
  };
  return (
    <div className="app-container">
      {currentPage === 'load' ? (
        <VideoLoadPage onVideoLoaded={handleVideoLoaded} />
      ) : (
        <MainPage 
          videoData={videoData} 
          videoId={videoId}
          onBackToLoad={handleBackToLoad}
        />
      )}
    </div>
  );
}

export default App;
