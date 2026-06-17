"""R6: 端口冲突检测脚本 - 启动前探测端口可用性。

用法:
  python scripts/port_check.py 8000
  # 输出: PORT_AVAILABLE 或 PORT_IN_USE:pid=xxx
"""
import socket
import sys


def is_port_in_use(host: str, port: int) -> tuple[bool, str]:
    """检查端口是否被占用,返回 (in_use, info)。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        result = sock.connect_ex((host, port))
        if result == 0:
            # 端口已被占用
            return True, f"port {port} on {host} is occupied (connect_ex=0)"
        else:
            return False, f"port {port} on {host} is free (connect_ex={result})"
    except socket.gaierror as e:
        return True, f"DNS error: {e}"
    except Exception as e:
        return True, f"unknown error: {e}"
    finally:
        try:
            sock.close()
        except Exception:
            pass


def find_available_port(host: str, start: int, max_tries: int = 10) -> int | None:
    """从 start 开始探测,找到第一个可用端口。"""
    for port in range(start, start + max_tries):
        in_use, _ = is_port_in_use(host, port)
        if not in_use:
            return port
    return None


if __name__ == "__main__":
    host = "127.0.0.1"
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000

    in_use, info = is_port_in_use(host, port)
    if in_use:
        print(f"PORT_IN_USE: {info}")
        # 自动寻找下一个可用
        available = find_available_port(host, port + 1, 10)
        if available is not None:
            print(f"PORT_AVAILABLE: {host}:{available} (suggested)")
        sys.exit(1)
    else:
        print(f"PORT_AVAILABLE: {info}")
        sys.exit(0)
