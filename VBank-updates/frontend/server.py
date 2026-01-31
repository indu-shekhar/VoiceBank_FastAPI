#!/usr/bin/env python3
"""
Simple HTTP server for VoiceBank Frontend
"""
import http.server
import socketserver
import os
import sys

PORT = 5500
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

class CORSRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)
    
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', '*')
        super().end_headers()
    
    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

def run_server():
    with socketserver.TCPServer(("", PORT), CORSRequestHandler) as httpd:
        print(f"""
╔══════════════════════════════════════════════════════════════╗
║                    VoiceBank Frontend                        ║
╠══════════════════════════════════════════════════════════════╣
║  Server running at: http://localhost:{PORT}                   ║
║                                                              ║
║  Make sure the backend services are running:                 ║
║    - Banking Service (port 8003)                             ║
║    - Voice Auth Service (port 8001)                          ║
║    - Face Auth Service (port 8002)                           ║
║                                                              ║
║  Press Ctrl+C to stop the server                             ║
╚══════════════════════════════════════════════════════════════╝
        """)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
            sys.exit(0)

if __name__ == "__main__":
    run_server()
