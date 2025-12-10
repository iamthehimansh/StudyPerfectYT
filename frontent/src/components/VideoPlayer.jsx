import { useState, useRef, useEffect } from 'react';
import YouTube from 'react-youtube';
import './VideoPlayer.css';

const VideoPlayer = ({ videoId, chapters, selectedChapter, selectedSubtopic, onTimeUpdate, onSubtopicEnd }) => {
  const [player, setPlayer] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const intervalRef = useRef(null);
  const hasTriggeredEndRef = useRef(false);
  const selectedSubtopicRef = useRef(selectedSubtopic);

  useEffect(() => {
    if (player && selectedSubtopic && typeof player.seekTo === 'function') {
      console.log('VideoPlayer: New subtopic selected:', selectedSubtopic.subtopic_title, 'start:', selectedSubtopic.start_time, 'end:', selectedSubtopic.end_time);
      selectedSubtopicRef.current = selectedSubtopic;
      try {
        player.seekTo(selectedSubtopic.start_time);
        player.playVideo();
      } catch (error) {
        console.error('Error seeking to subtopic:', error);
      }
      hasTriggeredEndRef.current = false;
    }
  }, [selectedSubtopic, player]);

  useEffect(() => {
    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    };
  }, []);

  const onReady = (event) => {
    setPlayer(event.target);
    setDuration(event.target.getDuration());
  };

  const onPlay = () => {
    intervalRef.current = setInterval(() => {
      if (player) {
        const time = player.getCurrentTime();
        setCurrentTime(time);
        if (onTimeUpdate) {
          onTimeUpdate(time);
        }

        // Check if subtopic has ended
        if (selectedSubtopicRef.current && !hasTriggeredEndRef.current) {
          if (time >= selectedSubtopicRef.current.end_time) {
            console.log('Subtopic end detected at time:', time, 'end_time:', selectedSubtopicRef.current.end_time);
            hasTriggeredEndRef.current = true;
            if (onSubtopicEnd) {
              console.log('Calling onSubtopicEnd callback');
              onSubtopicEnd();
            } else {
              console.log('No onSubtopicEnd callback provided');
            }
          }
        }
      }
    }, 100);
  };

  const onPause = () => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
    }
  };

  const opts = {
    playerVars: {
      autoplay: 0,
      controls: 1,
      modestbranding: 1,
      rel: 0,
    },
  };

  return (
    <div className="video-player-container">
      <div className="video-wrapper">
        <YouTube
          videoId={videoId}
          opts={opts}
          onReady={onReady}
          onPlay={onPlay}
          onPause={onPause}
        />
      </div>
    </div>
  );
};

export default VideoPlayer;
