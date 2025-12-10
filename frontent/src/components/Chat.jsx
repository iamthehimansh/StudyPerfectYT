import { useState, useRef, useEffect } from 'react';
import './Chat.css';

const API_BASE_URL = 'http://localhost:8000';

const Chat = ({ selectedChapter, selectedSubtopic, videoId }) => {
  const [messages, setMessages] = useState([
    {
      id: 1,
      sender: 'bot',
      text: 'Hello! I\'m your study assistant. Ask me anything about the video content!',
      timestamp: new Date(),
    },
  ]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);
  const lastSubtopicTimeRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    if (selectedSubtopic && selectedSubtopic.start_time !== lastSubtopicTimeRef.current) {
      lastSubtopicTimeRef.current = selectedSubtopic.start_time;
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: 'bot',
          text: `Now viewing: "${selectedSubtopic.subtopic_title}". Feel free to ask questions about this topic!`,
          timestamp: new Date(),
        },
      ]);
    }
  }, [selectedSubtopic]);

  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!inputValue.trim() || !videoId) return;

    const userMessage = {
      id: Date.now(),
      sender: 'user',
      text: inputValue,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputValue('');
    setIsLoading(true);

    try {
      // Build message array for API (convert to API format)
      const messagesForApi = messages
        .filter(msg => msg.sender !== undefined) // Filter out system messages
        .map(msg => ({
          role: msg.sender === 'user' ? 'user' : 'assistant',
          content: msg.text
        }))
        .concat([
          {
            role: 'user',
            content: userMessage.text
          }
        ]);

      // Get chapter and subtopic indices
      let chapterIndex = null;
      let subtopicIndex = null;
      
      if (selectedChapter) {
        chapterIndex = selectedChapter.chapter_index;
      }
      
      if (selectedSubtopic) {
        subtopicIndex = selectedSubtopic.subtopic_index;
      }

      // Call API with messages
      const response = await fetch(`${API_BASE_URL}/api/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_id: videoId,
          messages: messagesForApi,
          chapter_index: chapterIndex,
          subtopic_index: subtopicIndex,
        }),
      });

      if (!response.ok) {
        throw new Error('Failed to get chat response');
      }

      // Create initial empty bot message
      const botMessageId = Date.now() + 1;
      const botMessage = {
        id: botMessageId,
        sender: 'bot',
        text: '',
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, botMessage]);

      // Read the SSE stream
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        // Decode the chunk and add to buffer
        buffer += decoder.decode(value, { stream: true });

        // Process complete SSE messages (separated by \n\n)
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || ''; // Keep incomplete message in buffer

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const jsonStr = line.slice(6); // Remove 'data: ' prefix
            try {
              const data = JSON.parse(jsonStr);
              console.log('Parsed SSE data:', data); // Debug logging

              if (data.success && data.response) {
                // Update the bot message with accumulated text
                setMessages((prev) => {
                  const updatedMessages = prev.map(msg => {
                    if (msg.id === botMessageId) {
                      const newText = data.response_complete ? data.response : msg.text + data.response;
                      console.log(`Update message ${botMessageId}: complete=${data.response_complete}, newText length=${newText.length}`);
                      return {
                        ...msg,
                        text: newText
                      };
                    }
                    return msg;
                  });
                  return updatedMessages;
                });

                // If this is the final message, we're done
                if (data.response_complete) {
                  console.log('Received final complete message, breaking');
                  break;
                }
              } else if (!data.success) {
                throw new Error(data.message || 'Failed to generate response');
              }
            } catch (parseError) {
              console.error('Error parsing SSE data:', parseError, 'Raw data:', jsonStr);
            }
          }
        }
      }
      
    } catch (error) {
      console.error('Chat error:', error);
      const errorMessage = {
        id: Date.now(),
        sender: 'bot',
        text: `Sorry, I encountered an error: ${error.message}. Please try again.`,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const formatTime = (date) => {
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <div className="chat-container">
      <div className="chat-header">
        <h2>Study Chat</h2>
        {selectedChapter && (
          <div className="context-info">
            <span className="context-label">Context:</span>
            <span className="context-text">
              {selectedSubtopic
                ? selectedSubtopic.subtopic_title
                : selectedChapter.chapter_title}
            </span>
          </div>
        )}
      </div>

      <div className="messages-container">
        {messages.map((message) => (
          <div
            key={message.id}
            className={`message ${message.sender === 'user' ? 'user-message' : 'bot-message'}`}
          >
            <div className="message-content">
              <div className="message-text">{message.text}</div>
              <div className="message-time">{formatTime(message.timestamp)}</div>
            </div>
          </div>
        ))}
        {isLoading && (
          <div className="message bot-message">
            <div className="message-content">
              <div className="message-text">
                <div className="typing-indicator">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>
              </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <form className="chat-input-container" onSubmit={handleSendMessage}>
        <input
          type="text"
          className="chat-input"
          placeholder="Ask a question about the video..."
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          disabled={isLoading}
        />
        <button type="submit" className="send-btn" disabled={!inputValue.trim() || isLoading}>
          {isLoading ? 'Sending...' : 'Send'}
        </button>
      </form>
    </div>
  );
};

export default Chat;
