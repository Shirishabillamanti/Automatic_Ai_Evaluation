try:
    import winsdk.windows.data.pdf as win_pdf
    print("winsdk.windows.data.pdf: AVAILABLE")
except Exception as e:
    print("winsdk.windows.data.pdf: NOT AVAILABLE:", e)
