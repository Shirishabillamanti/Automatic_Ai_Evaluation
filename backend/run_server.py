"""
backend/run_server.py
Direct entry point for SmartEval OCR and Evaluation Server.
"""
import os
import sys
import subprocess

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)


def ensure_dependencies():
    """Ensure required packages (uvicorn, fastapi) are available; auto-switch to venv if needed."""
    try:
        import uvicorn  # noqa: F401
        import fastapi  # noqa: F401
    except ModuleNotFoundError:
        venv_candidates = [
            os.path.join(backend_dir, ".venv", "Scripts", "python.exe"),
            r"C:\Users\user\OneDrive\Desktop\SmartEval\backend\.venv\Scripts\python.exe",
        ]
        venv_python = None
        for candidate in venv_candidates:
            if os.path.isfile(candidate):
                venv_python = candidate
                break

        if venv_python and os.path.abspath(sys.executable).lower() != os.path.abspath(venv_python).lower():
            print(f"[SmartEval] Re-launching with project virtual environment: {venv_python}")
            cmd = [venv_python, os.path.abspath(__file__)] + sys.argv[1:]
            result = subprocess.run(cmd)
            sys.exit(result.returncode)
        else:
            raise


if __name__ == "__main__":
    ensure_dependencies()
    import uvicorn
    try:
        from smarteval.main import app
    except ImportError:
        from backend.smarteval.main import app

    print("[SmartEval] Starting SmartEval OCR & Evaluation Server on port 8000...")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
else:
    try:
        import uvicorn
        from smarteval.main import app
    except (ImportError, ModuleNotFoundError):
        try:
            from backend.smarteval.main import app
        except ImportError:
            pass
