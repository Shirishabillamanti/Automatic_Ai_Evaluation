import os
import glob

uploads_dir = "backend/uploads"
for root, dirs, files in os.walk(uploads_dir):
    for f in files:
        if f.lower().endswith(('.png', '.jpg', '.jpeg', '.pdf')):
            full_path = os.path.join(root, f)
            size = os.path.getsize(full_path)
            print(f"{full_path} ({size} bytes)")
