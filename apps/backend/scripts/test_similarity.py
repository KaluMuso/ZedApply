import sys
import os

# Add the backend directory to sys.path so we can import app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.core.deps import get_supabase
import numpy as np

def main():
    supabase = get_supabase()
    # Fetch random jobs
    res = supabase.table('jobs').select('id, title, embedding').neq('embedding', 'null').limit(20).execute()
    jobs = res.data

    if len(jobs) >= 2:
        for i in range(min(5, len(jobs) - 1)):
            emb1 = np.array(jobs[i]['embedding'])
            emb2 = np.array(jobs[i+1]['embedding'])
            
            sim = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
            print(f"Similarity between '{jobs[i]['title']}' and '{jobs[i+1]['title']}': {sim}")

if __name__ == "__main__":
    main()
