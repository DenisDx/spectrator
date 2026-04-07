#!/usr/bin/env python3
"""
Load Ollama model via HTTP API if not already loaded
"""

import os
import sys
import json
import requests
import time
from pathlib import Path

# Load environment
SCRIPT_DIR = Path(__file__).parent
if (SCRIPT_DIR / ".env").exists():
    from dotenv import load_dotenv
    load_dotenv(SCRIPT_DIR / ".env")

# Configuration
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "60"))

def is_model_loaded():
    """Check if model is already loaded"""
    try:
        response = requests.get(f"{OLLAMA_HOST}/api/ps", timeout=5)
        if response.status_code == 200:
            data = response.json()
            loaded_models = data.get("models", [])
            return any(OLLAMA_MODEL in m.get("name", "") for m in loaded_models)
    except:
        pass
    return False

def is_model_available():
    """Check if model is available (downloaded)"""
    try:
        response = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            available_models = data.get("models", [])
            return any(OLLAMA_MODEL in m.get("name", "") for m in available_models)
    except:
        pass
    return False

def load_model():
    """Load model via HTTP API"""
    print(f"Loading model '{OLLAMA_MODEL}'...")
    
    try:
        # First check if model exists
        if not is_model_available():
            print(f"Model '{OLLAMA_MODEL}' is not available. You may need to pull it first.")
            print(f"Run: ollama pull {OLLAMA_MODEL}")
            return False
        
        # Load the model
        request = {
            "name": OLLAMA_MODEL,
            "stream": False
        }
        
        print(f"Sending request to {OLLAMA_HOST}/api/generate to load model...")
        response = requests.post(
            f"{OLLAMA_HOST}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": "test",
                "stream": False,
                "options": {"num_predict": 1}
            },
            timeout=OLLAMA_TIMEOUT
        )
        
        if response.status_code == 200:
            print(f"✅ Model '{OLLAMA_MODEL}' loaded successfully")
            return True
        else:
            print(f"❌ Failed to load model: HTTP {response.status_code}")
            if response.text:
                print(f"   Response: {response.text[:200]}")
            return False
            
    except Exception as e:
        print(f"❌ Error loading model: {e}")
        return False

def main():
    """Main function"""
    print(f"=== Ollama Model Loader ===")
    print(f"Host: {OLLAMA_HOST}")
    print(f"Model: {OLLAMA_MODEL}")
    print()
    
    # Check if already loaded
    if is_model_loaded():
        print(f"✅ Model '{OLLAMA_MODEL}' is already loaded")
        return True
    
    print(f"Model '{OLLAMA_MODEL}' is not loaded")
    
    # Check if available
    if not is_model_available():
        print(f"❌ Model '{OLLAMA_MODEL}' is not available")
        print(f"Please run: ollama pull {OLLAMA_MODEL}")
        return False
    
    # Load the model
    success = load_model()
    
    if success:
        # Verify it's loaded
        time.sleep(2)  # Give it a moment
        if is_model_loaded():
            print(f"\n✅ Verification: Model '{OLLAMA_MODEL}' is now loaded")
        else:
            print(f"\n⚠️  Model may not be loaded (check /api/ps)")
    
    return success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)