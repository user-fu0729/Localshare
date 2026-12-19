# LocalShare 📂

局域网文件共享命令行工具：几个命令把任意文件夹变成网页共享，手机/同学电脑浏览器打开即可下载、上传。纯 Python 标准库，零依赖，Windows / Linux / macOS 通用。

## 功能

- 🖥️ CMD 交互式命令行：`serve` / `status` / `stop` / `ip` / `open`
- 📥 浏览器下载、目录浏览；📤 网页上传（同名自动加 `(1)` 后缀，可 `--no-upload` 关闭）
- 🌐 默认绑定 `0.0.0.0`，局域网所有设备可访问
- 🧵 多线程并发；📱 自适应网页，手机可用
- 🚫 上传文件名路径清洗，防目录穿越

## 快速开始

要求 Python 3.8+（Windows 安装时勾选 "Add python.exe to PATH"）。

```bash
python localshare.py          # 进入交互命令行
```

```
localshare> serve -d D:\Share -p 9000
✔ 服务已启动
  本机访问  : http://127.0.0.1:9000
  局域网访问: http://192.168.1.10:9000
localshare> status
localshare> open
localshare> stop
localshare> quit
```

也可以不进入交互，直接启动（前台运行，Ctrl+C 停止）：

```bash
python localshare.py serve -d D:\Share -p 9000
```

Windows 下也可以直接双击 `localshare.cmd` 进入命令行。

> 别人访问不了时：确认防火墙放行了对应端口（专用网络允许）。

## 命令一览

| 命令 | 说明 |
|---|---|
| `serve [-d 目录] [-p 端口] [--no-upload]` | 启动共享（后台运行，可继续输命令） |
| `status` | 查看运行状态、地址、目录、上传开关 |
| `stop` | 停止服务 |
| `ip` | 查看局域网 IP |
| `open` | 浏览器打开共享页面 |
| `help [命令]` | 查看帮助 |
| `quit` / `exit` | 退出 |

## 打包成 exe（可选）

```bash
pip install pyinstaller
pyinstaller -F -w --name LocalShare localshare.py
# 产物在 dist/LocalShare.exe，可放进 Release
```

## 注意事项

- 仅适合**可信局域网**，请勿直接暴露公网。
- 无用户鉴权、HTTP 明文传输，敏感文件请勿共享。
- 上传为一次性读入内存，日常使用足够，超大文件慎用。

## License

[MIT](LICENSE)
