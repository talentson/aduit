import http.server
import socketserver
import os

PORT = 8000

def start_server():
    # 确保在正确的目录中
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    
    # 创建HTTP服务器
    Handler = http.server.SimpleHTTPRequestHandler
    
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"服务器启动在 http://localhost:{PORT}")
        print("请在浏览器中打开: http://localhost:8000/demo.html")
        print("按 Ctrl+C 停止服务器")
        httpd.serve_forever()

if __name__ == "__main__":
    start_server()