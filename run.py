"""Start PHOCUS.  Local:  python run.py   (then open http://localhost:5000)
On the office network, other computers open http://<this-computer's-IP>:5000"""
import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    try:
        from waitress import serve
        print(f"PHOCUS running on http://0.0.0.0:{port}  (Ctrl+C to stop)")
        serve(app, host="0.0.0.0", port=port, threads=8)
    except ImportError:
        app.run(host="0.0.0.0", port=port, debug=False)
