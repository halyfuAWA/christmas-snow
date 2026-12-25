# 圣诞雪夜 · ChristmasSnow

一款 Windows 桌面圣诞氛围小软件：**启动即自动播放圣诞歌曲，并在桌面持续飘落雪花**。雪花层点击穿透、不抢焦点，不挡鼠标、不抢键盘，不影响桌面和其他程序的任何正常操作；软件轻量、可长时间驻留后台。

![运行效果](docs/screenshot.png)

## 直接运行

双击 **`dist/ChristmasSnow.exe`** 即可（Windows 10 / 11 64 位，单文件约 70 MB，已内置 Python 运行时、Qt 多媒体与全部歌曲，无需安装任何依赖）。

> 也可以直接从 GitHub Releases 下载最新打包版：<https://github.com/halyfuAWA/christmas-snow/releases/latest>

- 首次启动为单文件自解压，约 1–4 秒后控制面板与桌面雪花一起出现，同时开始播放。
- 单实例运行：再次双击 exe 不会多开，只会把已有实例的控制面板唤到前台（约 2 秒后自动退出）。
- 可执行文件未做代码签名。若 Windows SmartScreen 提示"已阻止应用启动"，点击 **更多信息 → 仍要运行** 即可。

![控制面板](docs/panel.png)

## 功能与操作

| 位置 / 操作 | 作用 |
| --- | --- |
| 中央金色圆钮 | 播放 / 暂停 |
| 左右小按钮、双击雪花球 | 上一首 / 下一首 |
| 进度条 | 显示与拖动定位播放进度 |
| 喇叭按钮、音量滑杆 | 静音 / 取消静音（静音后图标带红色斜杠并显示"静音"）、音量 0–100% |
| 左侧"桌面雪花"开关 | 立即开启 / 关闭桌面雪花层 |
| 浓度按钮 | 在 `轻雪 → 落雪 → 风雪` 三档间循环切换 |
| 「选择歌曲」按钮 | 打开文件对话框，可多选本地音频（`.mp3 .wav .flac .ogg .m4a .aac .wma .opus`），作为新歌单立即播放并记住，下次启动自动恢复 |
| 右上角第一个按钮（托盘箭头） | 隐藏控制面板到系统托盘，雪花与音乐继续 |
| 右上角 × 按钮 | 真正退出程序（停止播放、移除雪花、保存配置） |
| 拖动面板空白处 | 移动位置，松手自动保存坐标 |
| 托盘图标单击 / 双击 | 重新显示控制面板 |
| 托盘右键菜单 | 隐藏/显示控制面板、播放/暂停、上一首、下一首、选择本地歌曲…、桌面雪花开关、雪花浓度、退出圣诞雪夜 |

**快捷键**（控制面板为前台窗口时有效）：`空格` 播放/暂停，`M` 静音，`S` 开关雪花，`Ctrl+O` 选择本地歌曲。用 `Alt+F4` 或任务栏关闭窗口时，程序隐藏到托盘而不是退出。

### 曲目与歌单行为

- 内置 4 首圣诞颂歌（Jingle Bells、Silent Night、Deck the Halls、We Wish You a Merry Christmas），循环播放；一首播完自动切到下一首，最后一首播完回到第一首。
- 自定义歌单中若混入损坏或无法解码的文件，会自动跳过；文件被移动/删除导致歌单全部失效时，自动回退到内置歌单并给出提示。
- 面板坐标、音量、静音、雪花开关与浓度、自定义歌单均会自动保存；点击 × 或从托盘菜单退出时也会再保存一次。

### 提示信息

出现以下情况时，面板顶部会展开一条暖色提示横幅（同时托盘气泡提醒一次），恢复后自动收起：

| 情况 | 提示文字 |
| --- | --- |
| 内置歌曲目录为空且未选择自定义歌单 | 未找到圣诞歌曲，请点击「选择歌曲」添加本地音频 |
| 没有可用的音频输出设备（扬声器/耳机均不可用） | 未检测到可用的音频输出设备，请检查扬声器或耳机连接 |
| 歌单中的文件全部无法播放 | 歌单中的歌曲均无法播放，请检查文件或重新选择本地歌曲 |

无输出设备时插入或恢复音频设备，程序会自动检测并继续播放，无需重启。

## 设计与实现要点

- **技术栈**：Python 3.13 + PySide6 6.12（Qt Widgets 界面、QtMultimedia 音频、QtNetwork 单实例），PyInstaller 6.22 打包为单文件 exe。
- **桌面雪花层**：每块屏幕一个独立无边框透明置顶窗口，样式为 `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`（且不带 `WS_EX_APPWINDOW`，不占任务栏、不出现在 Alt+Tab）；同时在 `WM_NCHITTEST` 返回 `HTTRANSPARENT`、`WM_MOUSEACTIVATE` 返回 `MA_NOACTIVATE`。因此雪花层对鼠标、键盘、焦点完全透明，鼠标命中测试永远落到桌面或下方程序。关闭雪花时销毁该层，不占用任何资源。
- **粒子模拟**（`snow_sim.py`）：纯 Python 数据类粒子，按"景深"随机化尺寸、下落速度、透明度与摆动幅度，叠加正弦风场让轨迹自然漂移；近景大而清晰、远景小而淡（径向渐变光斑），晶体雪花带冷蓝描边阴影，在浅色与深色壁纸上都清晰可见。按屏幕分辨率和 DPR 自适应粒子数（1080p 标准约 112 个，2K 约 199 个；轻雪 0.52×，风雪 1.62×，上限 520）。33 ms 定时器驱动，休眠或卡顿后自动钳制时间步长，避免"瞬移"。
- **音频引擎**（`audio_engine.py`）：`QMediaPlayer` + `QAudioOutput`，FFmpeg 后端解码 MP3。监听 `QMediaDevices.audioOutputsChanged` 处理设备插拔；播放失败带重试与自动跳曲；全部失败时上报明确错误。
- **界面**：全部自绘（圆角玻璃卡片、节日墨绿底色、金色点缀、投影与雪花暗纹），自绘矢量图标、雪花球动画、软滑杆、拨动开关等；不依赖任何外部图片资源（仅应用图标来自 `assets/icon/app.ico`）。
- **稳定性**：配置写入采用临时文件 + `os.replace` 原子替换，损坏的 JSON 自动回退默认值；日志 `RotatingFileHandler` 滚动（512 KB × 2）；启动期未捕获异常会弹窗并写入日志；单实例通过用户名哈希命名的 `QLocalServer` 管道实现。

## 内置歌曲说明

4 首曲目均为公版圣诞颂歌的**原创合成编曲**，由 `tools/generate_music.py`（numpy 加法合成多种乐器音色 + FFT 卷积混响）生成，并用 FFmpeg 编码为 160 kbps 立体声 MP3，随程序离线内置，不包含任何第三方录音或版权音频素材。重新生成：

```bash
.venv/Scripts/python.exe tools/generate_music.py
.venv/Scripts/python.exe tools/make_icon.py
```

## 数据与日志

| 内容 | 路径 |
| --- | --- |
| 配置（音量、静音、雪花开关/浓度、自定义歌单、面板坐标等） | `%APPDATA%\ChristmasSnow\config.json` |
| 运行日志 | `%APPDATA%\ChristmasSnow\logs\app.log` |

设置环境变量 `CHRISTMAS_SNOW_DATA_DIR` 可把数据目录改到任意位置（便携使用或测试）。

## 目录结构

```
ChristmasSnow.spec       PyInstaller 打包配置
requirements.txt         依赖清单
run.py                   开发环境启动入口（python run.py）
dist/ChristmasSnow.exe   打包产物（可直接运行）
assets/
  songs/                 4 首内置 MP3 + manifest.json
  icon/                  应用图标（ico / png）
src/christmas_snow/
  main.py                入口：日志、单实例、应用初始化
  application.py         控制器：托盘、信号连接、歌单选择、配置持久化、错误提示
  control_panel.py       控制面板（无边框自绘窗口 + 快捷键）
  widgets.py             自绘控件（按钮、雪花球、滑杆、开关、胶囊按钮）
  snow_overlay.py        桌面雪花覆盖层（多屏、点击穿透）
  snow_sim.py            雪花粒子模拟
  audio_engine.py        音频播放引擎（歌单、设备监测、失败恢复）
  playlist.py            歌单加载与回退逻辑
  settings.py            配置读写（原子写入 + 校验回退）
  icons.py / theme.py    矢量图标与配色、字体
  paths.py               资源与数据目录定位
tools/
  generate_music.py      合成内置圣诞音乐
  make_icon.py           生成应用图标
  version_info.txt       Windows 版本信息资源
  qa_frozen.py           打包产物实机验证脚本（可选）
tests/                   33 项自动化测试
docs/                    界面截图
```

## 开发、测试与打包

```bash
# 1. 准备环境
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 2. 源码运行
.venv/Scripts/python.exe run.py

# 3. 自动化测试（33 项；无音频设备时集成测试自动跳过）
QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m unittest discover -s tests

# 4. 重新打包单文件 exe
.venv/Scripts/python.exe -m PyInstaller --noconfirm --clean ChristmasSnow.spec
```

## 已完成的验证

- **自动化测试 33 项全部通过**：配置校验与损坏回退、歌单提取/去重/回退、粒子数量/重生/摆动/密度/确定性、音频引擎自动播放、暂停续播、切歌回绕、自动下一首、坏文件跳过、全部失败提示、设备缺失与恢复自动续播、面板信号与渲染等。
- **打包版 exe 实机端到端验证全部通过**（2560×1440，见 `tools/qa_frozen.py`）：
  - 首次启动约 1.4 秒出现面板与全屏雪花层，自动播放内置曲目（日志确认 `frozen=True`、`tracks=4`、`playing`）；
  - 雪花层扩展样式 `0x080800A8`（分层/穿透/工具窗/不激活），覆盖全屏；桌面多个采样点 `WindowFromPoint` 均命中下方程序而非雪花层，前台窗口为控制面板而非雪花层；
  - 拖动面板标题区可移动并自动写入 `config.json`；关闭面板后隐藏到托盘，雪花层继续显示；再次运行 exe 可唤回面板并位于前台；
  - 第二实例约 1.9 秒内自动退出，始终只有一个面板与一个雪花层；托盘图标窗口已创建；
  - 点击面板 × 按钮后约 1 秒内正常退出（rc=0，日志记录停止播放并保存配置），所有窗口消失；
  - 预设配置（音量/静音/关闭雪花/风雪浓度/面板坐标）重启后全部按预期恢复。

## 已知说明

- 单文件 exe 每次启动需解压到临时目录，冷启动约 1–4 秒属正常现象；常驻后台后无额外开销。
- 仅支持 Windows 10 / 11 64 位；多显示器与高 DPI 缩放已做适配（每屏一个雪花层，分辨率或缩放变化时自动重建）。
- 打包版未做数字签名，首次运行可能触发 SmartScreen 提示，属未签名程序的正常表现。
