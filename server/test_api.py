#!/usr/bin/env python3
"""
Test script for StudyPerfect API
Tests video loading, subtopics retrieval, search, and subtitles endpoints
"""

import requests
import json
from pprint import pprint

BASE_URL = "http://localhost:8000"
TEST_VIDEO_ID = None  # Will be set after loading video

def test_health():
    """Test health check endpoint"""
    print("\n=== Testing Health Check ===")
    response = requests.get(f"{BASE_URL}/health")
    pprint(response.json())
    assert response.status_code == 200

def test_load_video():
    """Test video loading and subtitle storage"""
    global TEST_VIDEO_ID
    print("\n=== Testing Video Load ===")
    payload = {
        "video_url": "https://www.youtube.com/watch?v=ZgwHaI2C-9s",
        "video_id": "ZgwHaI2C-9s",
        "title": "Test Video"
    }
    response = requests.post(f"{BASE_URL}/api/video/load", json=payload)
    print(f"Response status: {response.status_code}")
    if response.status_code != 200:
        print(f"Error: {response.text}")
    else:
        data = response.json()
        pprint(data)
        assert data["success"] == True
        TEST_VIDEO_ID = data.get("video_id")
    return TEST_VIDEO_ID

def test_get_subtopics():
    """Test getting subtopics for a video"""
    print("\n=== Testing Get Subtopics ===")
    payload = {"video_id": TEST_VIDEO_ID}
    response = requests.post(f"{BASE_URL}/api/subtopics", json=payload)
    pprint(response.json())
    assert response.status_code == 200
    assert response.json()["success"] == True

def test_get_subtitles():
    """Test getting subtitles from database"""
    print("\n=== Testing Get Subtitles ===")
    payload = {"video_id": TEST_VIDEO_ID}
    response = requests.post(f"{BASE_URL}/api/subtitles", json=payload)
    pprint(response.json())
    assert response.status_code == 200
    assert response.json()["success"] == True

def test_search():
    """Test searching subtitles"""
    print("\n=== Testing Search ===")
    payload = {
        "video_id": TEST_VIDEO_ID,
        "query": "computer"
    }
    response = requests.post(f"{BASE_URL}/api/search", json=payload)
    pprint(response.json())
    assert response.status_code == 200
    assert response.json()["success"] == True

def test_search_by_chapter():
    """Test searching subtitles in specific chapter"""
    print("\n=== Testing Search by Chapter ===")
    payload = {
        "video_id": TEST_VIDEO_ID,
        "query": "network",
        "chapter_index": 0
    }
    response = requests.post(f"{BASE_URL}/api/search", json=payload)
    pprint(response.json())
    assert response.status_code == 200
    assert response.json()["success"] == True

def test_chat():
    """Test chat endpoint"""
    print("\n=== Testing Chat ===")
    payload = {
        "video_id": TEST_VIDEO_ID,
        "messages": [
            {"role": "user", "content": "Explain this topic"},
            {"role": "assistant", "content": "Here's the explanation..."},
            {"role": "user", "content": "Tell me more"}
        ]
    }
    response = requests.post(f"{BASE_URL}/api/chat", json=payload)
    pprint(response.json())
    assert response.status_code == 200
    assert response.json()["success"] == True

if __name__ == "__main__":
    try:
        test_health()
        test_load_video()
        test_get_subtopics()
        test_get_subtitles()
        test_search()
        test_search_by_chapter()
        test_chat()
        
        print("\n✅ All tests passed!")
    except requests.exceptions.ConnectionError:
        print("❌ Could not connect to server. Make sure it's running on http://localhost:8000")
    except AssertionError as e:
        print(f"❌ Test failed: {e}")
    except Exception as e:
        print(f"❌ Error: {e}")
