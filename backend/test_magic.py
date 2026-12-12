import cv2

path = r"backend/uploads/pages/job_167625fa6668/original_upload.pdf"
img = cv2.imread(path)
if img is not None:
    print(f"SUCCESS: cv2 loaded it directly as an image! Shape: {img.shape}")
else:
    print("cv2 could not load it as image directly.")
