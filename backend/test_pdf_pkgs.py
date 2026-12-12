for pkg in ["pypdfium2", "fitz", "pdf2image", "pypdf", "winsdk"]:
    try:
        __import__(pkg)
        print(f"Package '{pkg}': AVAILABLE")
    except ImportError as e:
        print(f"Package '{pkg}': NOT AVAILABLE ({e})")
