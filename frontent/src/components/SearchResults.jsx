import './SearchResults.css';

const SearchResults = ({ results, query, onSelectResult }) => {
  if (results.length === 0) {
    return (
      <div className="search-results">
        <div className="no-results">
          <p>No results found for "{query}"</p>
          <span className="no-results-icon">🔍</span>
        </div>
      </div>
    );
  }

  return (
    <div className="search-results">
      <div className="results-header">
        <h3>Search Results</h3>
        <span className="result-count">{results.length} result{results.length !== 1 ? 's' : ''}</span>
      </div>

      <div className="results-list">
        {results.map((result, index) => (
          <div
            key={index}
            className="result-item"
            onClick={() => onSelectResult(result)}
            role="button"
            tabIndex={0}
            onKeyPress={(e) => {
              if (e.key === 'Enter') {
                onSelectResult(result);
              }
            }}
          >
            <div className="result-content">
              <div className="result-title">{result.subtopic_title}</div>
              <div className="result-text">{result.text.substring(0, 100)}...</div>
              <div className="result-meta">
                <span className="chapter-info">Chapter: {result.chapter_title}</span>
                <span className="similarity">
                  Match: {(result.similarity_score * 100).toFixed(0)}%
                </span>
              </div>
            </div>
            <div className="result-arrow">→</div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default SearchResults;
