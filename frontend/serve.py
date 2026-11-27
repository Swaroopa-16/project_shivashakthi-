from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


FRONTEND_DIR = Path(__file__).resolve().parent


class FrontendHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/track/"):
            self.path = "/index.html"
        elif path.startswith("/static/"):
            self.path = path.removeprefix("/static/")
        super().do_GET()


if __name__ == "__main__":
    print("Frontend available at http://localhost:5173")
    ThreadingHTTPServer(("127.0.0.1", 5173), FrontendHandler).serve_forever()

