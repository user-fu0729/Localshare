#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
LocalShare - 局域网文件共享命令行工具 (Windows / Linux / macOS)

用法:
    python localshare.py            # 进入交互命令行
    localshare.cmd                  # Windows 双击 / CMD 直接运行

交互命令行示例:
    localshare> serve -d D:\Share -p 9000
    localshare> status
    localshare> ip
    localshare> open
    localshare> stop
    localshare> quit

直接启动(不进入交互):
    python localshare.py serve -d D:\Share -p 9000
"""
import argparse, cmd, html, io, os, re, shlex, socket, sys, threading, urllib.parse, webbrowser
from http import HTTPStatus
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

if os.name == "nt":                      # 启用 Windows 控制台 ANSI 颜色
    os.system("")

GRN, YEL, RED, CYN, RST = "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[0m"

STYLE = """
body{font-family:system-ui,'Microsoft YaHei',sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#222}
h1{font-size:22px} table{width:100%;border-collapse:collapse}
td,th{padding:6px 8px;border-bottom:1px solid #eee;text-align:left;font-size:14px}
a{color:#0b5fff;text-decoration:none} a:hover{text-decoration:underline}
form{margin:12px 0;padding:12px;background:#f6f8fa;border-radius:8px}
.muted{color:#888;font-size:13px}
"""

def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024

def get_lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


# ---------------- HTTP 服务 ----------------

class ShareHandler(SimpleHTTPRequestHandler):
    allow_upload = True

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def unique_path(self, directory, name):
        base, ext = os.path.splitext(name)
        candidate = os.path.join(directory, name)
        i = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{base}({i}){ext}")
            i += 1
        return candidate

    def list_directory(self, path):
        try:
            entries = os.listdir(path)
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "无法访问该目录")
            return None
        entries.sort(key=lambda a: (not os.path.isdir(os.path.join(path, a)), a.lower()))

        rows = []
        if self.path != "/":
            rows.append('<tr><td><a href="../">⬆ 上一级</a></td><td>-</td><td>-</td></tr>')
        for name in entries:
            full = os.path.join(path, name)
            display = name + ("/" if os.path.isdir(full) else "")
            href = urllib.parse.quote(self.path.rstrip("/") + "/" + name)
            if os.path.isdir(full):
                size, mtime = "-", "-"
            else:
                size = human_size(os.path.getsize(full))
                mtime = __import__("datetime").datetime.fromtimestamp(
                    os.path.getmtime(full)).strftime("%Y-%m-%d %H:%M")
            rows.append(f'<tr><td><a href="{href}">{html.escape(display)}</a></td>'
                        f'<td>{size}</td><td class="muted">{mtime}</td></tr>')

        upload = (f'<form action="{html.escape(self.path)}" method="post" enctype="multipart/form-data">'
                  f'<input type="file" name="file" required> '
                  f'<button type="submit">上传到当前目录</button></form>'
                  if self.allow_upload else
                  '<p class="muted">上传已关闭（--no-upload）</p>')

        page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LocalShare</title><style>{STYLE}</style></head><body>
<h1>📂 LocalShare 文件共享</h1>
<p class="muted">路径：{html.escape(os.path.abspath(path))}</p>
{upload}
<table><tr><th>名称</th><th>大小</th><th>修改时间</th></tr>
{''.join(rows)}
</table></body></html>"""
        data = page.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        return io.BytesIO(data)

    def do_POST(self):
        if not self.allow_upload:
            self.send_error(HTTPStatus.FORBIDDEN, "上传已关闭")
            return
        ctype = self.headers.get("Content-Type", "")
        m = re.search(r"boundary=(.+)$", ctype)
        if "multipart/form-data" not in ctype or not m:
            self.send_error(HTTPStatus.BAD_REQUEST, "需要 multipart/form-data")
            return
        try:
            length = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            self.send_error(HTTPStatus.BAD_REQUEST, "缺少 Content-Length")
            return
        body = self.rfile.read(length)
        filename, content = self._first_file(body, m.group(1).strip('"').encode())
        if not filename:
            self.send_error(HTTPStatus.BAD_REQUEST, "未找到文件")
            return
        directory = self.translate_path(self.path)
        target = self.unique_path(directory, os.path.basename(filename))
        with open(target, "wb") as f:
            f.write(content)
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", self.path)
        self.end_headers()

    @staticmethod
    def _first_file(body, boundary):
        for part in body.split(b"--" + boundary):
            part = part.strip(b"\r\n")
            if not part or part == b"--":
                continue
            head, _, content = part.partition(b"\r\n\r\n")
            fm = re.search(r'filename="([^"]*)"', head.decode("utf-8", "replace"))
            if fm and fm.group(1):
                return fm.group(1), content.rstrip(b"\r\n")
        return None, None


def build_serve_parser(prog="serve"):
    ap = argparse.ArgumentParser(prog=prog, description="启动共享服务")
    ap.add_argument("-d", "--dir", default=".", help="要共享的文件夹（默认当前目录）")
    ap.add_argument("-p", "--port", type=int, default=8000, help="端口（默认 8000）")
    ap.add_argument("--no-upload", action="store_true", help="只允许下载，禁止上传")
    ap.add_argument("--bind", default="0.0.0.0", help="绑定地址（默认 0.0.0.0 允许局域网访问）")
    return ap


# ---------------- 交互命令行 ----------------

class ShareCLI(cmd.Cmd):
    intro = f"""{CYN}LocalShare 局域网文件共享 {RST}
输入 help 查看命令，quit 退出
"""
    prompt = f"{GRN}localshare> {RST}"

    def __init__(self):
        super().__init__()
        self.server = None
        self.port = None
        self.directory = None
        self.upload = True

    # ---- 工具 ----
    @staticmethod
    def _split(arg):
        # Windows 路径友好分词：保留反斜杠，去掉引号
        return [t.strip('"') for t in shlex.split(arg, posix=False)]

    def _parse(self, arg, parser):
        try:
            return parser.parse_args(self._split(arg))
        except SystemExit:
            return None
        except ValueError as e:
            print(f"{RED}参数错误: {e}{RST}")
            return None

    def _url(self):
        return f"http://{get_lan_ip()}:{self.port}" if self.port else None

    # ---- 命令 ----
    def do_serve(self, arg):
        """serve [-d 目录] [-p 端口] [--no-upload]  启动共享服务（后台运行）"""
        if self.server is not None:
            print(f"{YEL}服务已在运行: {self._url()} （先 stop 再启动新的）{RST}")
            return
        args = self._parse(arg, build_serve_parser())
        if args is None:
            return
        handler = partial(ShareHandler, directory=os.path.abspath(args.dir))
        ShareHandler.allow_upload = not args.no_upload
        try:
            srv = ThreadingHTTPServer((args.bind, args.port), handler)
        except OSError as e:
            print(f"{RED}启动失败: {e}{RST}")
            return
        self.server, self.port, self.directory, self.upload = srv, args.port, os.path.abspath(args.dir), not args.no_upload
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"{GRN}✔ 服务已启动{RST}")
        print(f"  本机访问  : {CYN}http://127.0.0.1:{self.port}{RST}")
        print(f"  局域网访问: {CYN}{self._url()}{RST}")
        print(f"  共享目录  : {self.directory}")
        print(f"  上传      : {'开启' if self.upload else '关闭'}    停止: stop")

    def do_stop(self, arg):
        """stop  停止共享服务"""
        if self.server is None:
            print(f"{YEL}服务未在运行{RST}")
            return
        self.server.shutdown()
        self.server.server_close()
        self.server, self.port, self.directory = None, None, None
        print(f"{GRN}✔ 服务已停止{RST}")

    def do_status(self, arg):
        """status  查看服务状态"""
        if self.server is None:
            print(f"{YEL}● 未运行{RST} —— 用 serve 命令启动")
            return
        print(f"{GRN}● 运行中{RST}")
        print(f"  地址: {CYN}{self._url()}{RST}  (本机 http://127.0.0.1:{self.port})")
        print(f"  目录: {self.directory}")
        print(f"  上传: {'开启' if self.upload else '关闭'}")

    def do_ip(self, arg):
        """ip  查看本机局域网 IP"""
        print(f"局域网 IP: {CYN}{get_lan_ip()}{RST}   本机回环: 127.0.0.1")

    def do_open(self, arg):
        """open  用浏览器打开共享页面（服务需先启动）"""
        if self.server is None:
            print(f"{YEL}服务未运行，先 serve 启动{RST}")
            return
        webbrowser.open(self._url())
        print(f"已打开 {self._url()}")

    def do_quit(self, arg):
        """quit / exit  退出程序（会自动停止服务）"""
        return True

    do_exit = do_quit
    do_bye = do_quit

    def do_EOF(self, arg):
        print()
        return True

    def emptyline(self):
        pass                                # 空行不重复上一命令

    def default(self, line):
        print(f"{RED}未知命令: {line}{RST}，输入 help 查看全部命令")

    def postcmd(self, stop, line):
        return stop


# ---------------- 入口 ----------------

def print_block_banner(args):
    print("=" * 46)
    print("  LocalShare 已启动")
    print(f"  共享目录 : {os.path.abspath(args.dir)}")
    print(f"  本机访问 : http://127.0.0.1:{args.port}")
    print(f"  局域网访问: http://{get_lan_ip()}:{args.port}")
    if not args.no_upload:
        print("  上传     : 已开启")
    print("  按 Ctrl+C 停止")
    print("=" * 46)


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "serve":       # 直接启动模式: python localshare.py serve -d ... -p ...
        args = build_serve_parser("localshare.py serve").parse_args(argv[1:])
        handler = partial(ShareHandler, directory=os.path.abspath(args.dir))
        ShareHandler.allow_upload = not args.no_upload
        try:
            server = ThreadingHTTPServer((args.bind, args.port), handler)
        except OSError as e:
            print(f"启动失败: {e}")
            sys.exit(1)
        print_block_banner(args)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n已退出。")
        finally:
            server.server_close()
    else:
        try:
            ShareCLI().cmdloop()
        except KeyboardInterrupt:
            print("\n已退出。")


if __name__ == "__main__":
    main()
