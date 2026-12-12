import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

try:
    from sentence_transformers import SentenceTransformer
    print("sentence_transformers imported successfully!")
    print("Attempting to load all-MiniLM-L6-v2...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    print("Model loaded successfully:", model)
except Exception as e:
    print("Error loading SentenceTransformer:", type(e), e)
