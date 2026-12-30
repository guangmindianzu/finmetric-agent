# -*- coding: utf-8 -*-
"""把本机 FinMetric Agent 共享给同一局域网的其他电脑（纯 TCP 转发，不改数据、不改服务）。

用法：pythonw share_lan.py [--port 8766] [--target 127.0.0.1:8765]
其他电脑（同一 Wi-Fi / 热点）浏览器打开：http://<本机局域网IP>:8766/roadshow.html
说明：本机 Agent 仍需在运行（默认 127.0.0.1:8765）；本脚本只监听局域网转发端口。
"""
import os
import socket
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT, "server")


def _lan_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
        finally:
            s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return ips


def _pump(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except Exception:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except Exception:
            pass


def _handle(client, host, port):
    upstream = None
    try:
        try:
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        upstream = socket.create_connection((host, port), timeout=5)
        try:
            upstream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        upstream.settimeout(None)
        client.settimeout(None)
        t1 = threading.Thread(target=_pump, args=(client, upstream), daemon=True)
        t2 = threading.Thread(target=_pump, args=(upstream, client), daemon=True)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
    except Exception:
        try:
            msg = (
                "HTTP/1.1 503 Service Unavailable\r\n"
                "Content-Type: text/plain; charset=utf-8\r\n"
                "Connection: close\r\n\r\n"
                "FinMetric Agent is not running on the host computer (127.0.0.1:8765).\r\n"
                "Start FinMetric Agent on the host first, then refresh this page.\r\n"
            )
            client.sendall(msg.encode("utf-8"))
        except Exception:
            pass
    finally:
        for s in (client, upstream):
            try:
                if s is not None:
                    s.close()
            except Exception:
                pass


def _write_info(port, host, tport, ips):
    lines = []
    lines.append("FinMetric Agent 局域网共享已开启（本机端口 %d -> 127.0.0.1:%d）" % (port, tport))
    lines.append("")
    lines.append("让别的电脑连同一个 Wi-Fi / 手机热点，用浏览器打开：")
    for ip in ips:
        lines.append("    http://%s:%d/roadshow.html" % (ip, port))
    if not ips:
        lines.append("    （未获取到局域网 IP，请先连接 Wi-Fi 后重新运行）")
    lines.append("")
    lines.append("说明：主讲电脑需保持开机并运行着 Agent；数据只留在主讲电脑。")
    lines.append("首次运行若弹出 Windows 防火墙提示，请勾选「专用网络」并点「允许访问」。")
    text = "\n".join(lines) + "\n"
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "lan_url.txt"), "w", encoding="utf-16") as f:
            f.write(text)
        with open(os.path.join(LOG_DIR, "lan_share.log"), "a", encoding="utf-8") as f:
            f.write("[%s] share on port %d -> %s:%d, ips=%s\n" % (time.strftime("%H:%M:%S"), port, host, tport, ",".join(ips)))
    except Exception:
        pass
    return text


def main():
    port = 8766
    if "--port" in sys.argv:
        try:
            port = int(sys.argv[sys.argv.index("--port") + 1])
        except Exception:
            pass
    host, tport = "127.0.0.1", 8765
    if "--target" in sys.argv:
        try:
            t = sys.argv[sys.argv.index("--target") + 1]
            host, p = t.rsplit(":", 1)
            tport = int(p)
        except Exception:
            pass
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", port))
    except OSError:
        # 端口已被占用：若也是本共享服务，直接安静退出
        return 0
    srv.listen(128)
    ips = _lan_ips()
    _write_info(port, host, tport, ips)
    while True:
        try:
            client, _addr = srv.accept()
        except Exception:
            time.sleep(0.2)
            continue
        threading.Thread(target=_handle, args=(client, host, tport), daemon=True).start()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
