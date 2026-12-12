import cv2
import numpy as np
import asyncio
import os
import winsdk.windows.media.ocr as win_ocr
import winsdk.windows.globalization as win_glob
import winsdk.windows.graphics.imaging as win_imaging
import winsdk.windows.storage as win_storage

img = cv2.imread('_test_pdf_extract/page_1.png')
header = img[0:250, 0:800]
cv2.imwrite('_test_header.png', header)

async def check_header():
    lang = win_glob.Language('en-US')
    engine = win_ocr.OcrEngine.try_create_from_language(lang)
    abs_p = os.path.abspath('_test_header.png')
    storage_file = await win_storage.StorageFile.get_file_from_path_async(abs_p)
    stream = await storage_file.open_async(win_storage.FileAccessMode.READ)
    decoder = await win_imaging.BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    res = await engine.recognize_async(bitmap)
    print('Header line count:', len(res.lines))
    for l in res.lines:
        print('Line:', l.text)
        for w in l.words:
            print(f'  Word: "{w.text}", x={w.bounding_rect.x}, y={w.bounding_rect.y}, w={w.bounding_rect.width}, h={w.bounding_rect.height}')

asyncio.run(check_header())
