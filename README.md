# down-youtube (`dyt`)

**只做一件事：把一个播放列表列出来，让你用 fzf 挑要下哪几集，然后把 `-I 2,5,7` 交给 yt-dlp。**

下载目录、画质、容器、代理、Cookie、存档、限速……全部由 **yt-dlp 自己的配置**决定（`~/.config/yt-dlp/config`）。dyt 不包装、不探测、不读取任何浏览器数据。

```
$ dyt "https://www.youtube.com/watch?v=xxx&list=PLxxx"
▸ 读取播放列表 ...

┌ 某剧 | Caravan中文剧场  (共 20 集) · 当前第 3 集
│ Tab 多选（打 ✓）· Shift-Tab 反选 · Enter 确认 · ctrl-a 全选 · ctrl-c 取消
│  01   33:32  【ENG SUB】Ep1 QIN Discovered the Truth ...
│  02   34:08  【ENG SUB】Ep2 The Murderer Fried the Body
│ >03   33:30  【ENG SUB】Ep3 | Caravan   ← 当前
│  04   35:59  【ENG SUB】Ep4
└ 集数>
```

URL 里的 `index=3` 就是第 3 集，dyt 会把 fzf 光标直接定位到那一集（`v=<视频ID>` 优先，匹配不到再用 `index`）。

选择操作：

| 按键 | 作用 |
| --- | --- |
| `Tab` | 选中当前项并下移（选中项前有 ✓） |
| `Shift-Tab` | 上移并切换选中 |
| `Enter` | 确认，开始下载选中的集数 |
| `ctrl-a` | 全选（等于整季） |
| `ctrl-d` | 全不选 |
| `ctrl-c` / `Esc` | 取消 |
| 直接输入 | 按标题模糊过滤，如 `Ep3` |

> 空格键在 fzf 里是搜索字符（标题里常带空格），所以没有绑定成选择键。

## 依赖

```bash
brew install yt-dlp fzf jq
```

## 安装

```bash
cd ~/src/down-youtube
./install.sh          # 链接到 ~/.local/bin/dyt
dyt init              # 生成 ~/.config/yt-dlp/config（已存在则不动）
dyt doctor            # 检查依赖和配置
```

## 配置：全部在 yt-dlp 里

`~/.config/yt-dlp/config`（由 `dyt init` 从 `yt-dlp.example.conf` 生成）：

```conf
-P /Volumes/Media/YouTube
-o "%(playlist_title,uploader|YouTube)s/%(playlist_index&{:0>2} - |)s%(title)s [%(id)s].%(ext)s"
-f "bv*[height<=1080]+ba/b[height<=1080]"
--merge-output-format mp4
--write-thumbnail
--convert-thumbnails jpg
--download-archive ~/.local/share/down-youtube/archive.txt
--concurrent-fragments 4
--proxy http://127.0.0.1:7897          # 需要时取消注释
```

改完立即生效，不用动 dyt。想临时覆盖就用 `--`：

```bash
dyt <URL> -- -P /Volumes/SSD/Anime -f "bv*[height<=720]+ba/b"
```

> 代理注意：yt-dlp 不会读大写的 `HTTPS_PROXY`，请写在配置文件里（`--proxy`），或用 `--` 临时传。

## 用法

```bash
dyt <URL>                     # fzf 多选
dyt <URL> --list              # 只列集数（▶ 标记当前集）
dyt <URL> --all               # 整季
dyt <URL> --range 1-5,8       # 指定集数
dyt <URL> --single            # 忽略 list=，只下当前视频
dyt <URL> -n                  # 只打印命令
dyt serve [目录]              # 局域网只读服务，给 TV 端浏览/播放
dyt thumbs [目录]             # 给已下载、但没有封面的视频补封面
```

| 选项 | 说明 |
| --- | --- |
| `-l, --list` | 列出集数，不下载 |
| `-a, --all` | 下载整个列表 |
| `-r, --range <集数>` | 如 `1-5,8,10` |
| `--single` | 只下当前视频 |
| `--cookies-file <文件>` | 手动指定 cookies.txt |
| `-j, --jobs <N>` | 并行下载 N 集（默认 3，1 为串行） |
| `--refresh` | 忽略缓存，重新拉取播放列表 |
| `--no-cache` | 不读也不写播放列表缓存 |
| `-n, --dry-run` | 打印命令 |
| `--` | 后面原样传给 yt-dlp |
| `dyt init` | 生成 yt-dlp 配置 |
| `dyt doctor` | 检查依赖 / 配置 |

## 它不做什么

- ❌ 不读浏览器 Cookie（`--cookies-from-browser` 会把整库 Cookie 解密进进程，权限过大）
- ❌ 不探测代理端口（需要就写进 yt-dlp 配置）
- ❌ 不管理自己的下载路径 / 画质 / 存档（这些是 yt-dlp 的职责）

## 手动提供 Cookie（已实现）

只支持「你自己导出并放到本地」的 cookies.txt，**不读取浏览器数据库**。

**1. 导出**（需已登录 youtube.com）

- Chrome / Edge 安装扩展 [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)
- 在 `https://www.youtube.com` 页面点扩展 → Export → 得到 `cookies.txt`（Netscape 格式）

**2. 放到约定位置**（自动生效，不需要改配置）

```bash
mkdir -p ~/.config/down-youtube
chmod 600 ~/Downloads/cookies.txt
mv ~/Downloads/cookies.txt ~/.config/down-youtube/cookies.txt
```

**3. 或本次指定**

```bash
dyt <URL> --cookies-file ~/Downloads/cookies.txt
DYT_COOKIES_FILE=~/cookies.txt dyt <URL>
```

dyt 只做校验，然后把路径透传给 yt-dlp（`--cookies`）：

- 不是 Netscape 格式 / 没有 `youtube.com` 域 → 直接报错
- 缺少 `SID` / `__Secure-1PSID` / `__Secure-3PSID` → 提示这是「游客态」cookie，仍会触发机器人校验
- 文件权限不是 `600` → 提示 `chmod 600`

> 只下载公开视频时不需要 cookie。cookie 等同于登录凭证，别提交到 git；不用了就删掉。

## 与 v1 的区别

v1（见 git 历史 `bb38513`）自带代理探测、Cookie 读取和独立的配置文件；v2 把这些全部还给 yt-dlp，脚本只剩约 250 行的「列表 + fzf + `-I`」。

旧的 `~/.config/down-youtube/config` 已不再使用，可删除。

## 缓存与「已下载」标记

**播放列表缓存**：`dyt` 会把 `--flat-playlist` 的结果按播放列表 ID 存到
`~/.cache/dyt/list-<ID>.json`，默认 10 分钟内直接复用，不再走代理拉列表。

```bash
dyt <URL> --refresh        # 忽略缓存，重新拉
dyt <URL> --no-cache       # 本次不读也不写缓存
DYT_CACHE_TTL=60 dyt <URL> # 改缓存时长（秒）
```

拉取失败时会自动回退到旧缓存（并提示），不会因为一次超时就完全用不了。

**已下载标记**：以**磁盘上的文件为准**，archive 只作补充。

- 下载目录取自 yt-dlp 配置的 `-P`（没有就取 `-o` 的目录），最多向下扫 4 层
- 按文件名里的 `[视频ID]` 匹配，例如 `03 - 第3集 [nVgeFfiNJtc].mp4`
- 标记含义：
  - `✓` 文件确实在磁盘上 → **不会生成任何下载任务**（即使你选中了、或用 `--all`，也会被从 `--playlist-items` 里剔除）
  - `!` 只在 `download-archive` 里、文件找不到（可能被删/移动）→ 这次会自动加 `--no-download-archive` 真正重下
- 列表顶部显示 `(19 episodes · 2 on disk)`，有异常时多一行 `1 in archive but file missing`
- 全部选中项都已下载时直接退出：`nothing to download`

```
😱 某剧  (19 episodes · 2 on disk)
     1    33:32  Ep1 ...
  ✓  2    34:08  Ep2 ...
  !  3    35:59  Ep3 ...
```

行为示例：

```bash
dyt <URL> --range 1-2     # 第 2 集在磁盘 → 实际只执行 --playlist-items 1
dyt <URL> --all           # 自动变成 --playlist-items 1,3,4,...（跳过已有）
dyt <URL> --range 2       # 若只有第 2 集且已下载 → 不执行 yt-dlp，直接退出
```

相关环境变量：

| 变量 | 作用 |
| --- | --- |
| `DYT_DOWNLOAD_DIR` | 覆盖「已下载」扫描目录（默认读 yt-dlp 的 `-P`） |
| `DYT_ARCHIVE` | 覆盖 archive 文件路径 |
| `DYT_CACHE_TTL` | 列表缓存秒数（默认 600） |
| `DYT_JOBS` | 默认并行集数（默认 3） |

> `dyt -l/--list` 和正常下载走同一套元数据逻辑：既读缓存，也会写入缓存。

## 下载加速

慢通常是两个不同层面的问题，分开调：

**① 单集内部分片并发**（yt-dlp 配置，默认 8）：

```conf
--concurrent-fragments 8      # 4→8；网络好可以试 16
```

**② 多集之间并行**（dyt 负责，默认 3）：

```bash
dyt <URL> --all -j 4          # 同时下 4 集
dyt <URL> --range 1-10 -j 4
DYT_JOBS=2 dyt <URL>          # 环境变量改默认值
```

并行时每个 yt-dlp 的日志带 `[集数]` 前缀，失败会汇总成 `失败集数: 3 7`。

注意：

- 并发不是越高越好。YouTube 会限速，过高反而更容易触发机器人校验；建议 3–5 集并发、8–16 分片。
- 多个进程会同时写 `--download-archive`，极端情况下可能重复记录，但不会损坏文件；已下完的会被跳过。
- 代理带宽本身是瓶颈时，并行只能摊薄等待，不会突破总带宽。

## 局域网播放（给 TV 端）

Mac 端提供一个只读 HTTP 服务，电视上的 bbll-tv「局域网」页自动发现并浏览/播放：

```bash
dyt serve                          # 默认 ~/Movies/YouTube，端口 8765
dyt serve /Volumes/Media/YouTube -p 9000
```

管理后台实例（PID 文件在 `~/.local/share/dyt/serve.pid`）：

```bash
dyt serve start                    # 后台运行，日志 ~/.local/share/dyt/serve.log
dyt serve status                   # pid / 端口 / /api/library 是否可访问
dyt serve stop                     # 停止
dyt serve restart                  # 重启
```

前台模式仍然是 `dyt serve`，`Ctrl-C` 停止；前台和后台都会写同一个 PID 文件，
所以 `dyt serve stop` 两种模式都能停。

`status` / `stop` 以**实际进程**为准，不只信 PID 文件：

- PID 文件丢了（或被别的进程占用）时，会按 `serve/lan_media.py` 找到正在跑的实例并自动接管
- 存在多个实例时逐一列出，`stop` 会把它们全部停掉
- `status` 在未运行时返回退出码 1

- `GET /`：浏览器里可直接点开播放（用来验证链路）
- `GET /api/library`：给 TV 的合集/视频 JSON，**最多两层**
  - `<合集>/<视频>`
  - `<分组>/<合集>/<视频>`（例如频道 → 播放列表）
- `GET /media/<相对路径>`：支持 Range，能拖动进度条
- `/api/library` 里每条视频带 `thumb`（封面图相对路径），取法和视频一样走 `/media/...`；
  封面由 yt-dlp 的 `--write-thumbnail --convert-thumbnails jpg` 生成，和视频同名 `.jpg`
- `GET /api/progress`、`POST /api/progress`：播放进度（秒），默认存
  `~/.local/share/dyt/progress.json`，可用 `--state <文件>` 改位置
- 每 2 秒向 `41234/UDP` 广播一次，电视端据此自动发现，不用手输 IP
- 只读文件、可写进度；无鉴权，**仅限可信的家庭局域网**，不要暴露到公网

## 封面

新下载的视频会顺带保存同名封面（配置里的 `--write-thumbnail --convert-thumbnails jpg`），
文件名与视频一致：

```
03 - 第3集 [nVgeFfiNJtc].mp4
03 - 第3集 [nVgeFfiNJtc].jpg
```

已经下好的旧文件可以补封面（只补缺失的，已有的跳过）：

```bash
dyt thumbs                          # 默认扫 yt-dlp 配置的 -P 目录
dyt thumbs /Volumes/Media/YouTube
```

如果 yt-dlp 因为机器人校验失败，会自动回退到 `i.ytimg.com` 的公开封面（不需要登录）。

局域网接口里每条视频会多一个 `thumb` 字段：

```json
{"name":"03 - 第3集 …","url":"/media/….mp4","thumb":"/media/….jpg"}
```

## 开发自检

改完脚本先跑：

```bash
./scripts/check.sh
```

它会检查语法、`dyt -h` 可执行，以及 **`$VAR` 后紧贴中文**这类 bash 3.2 专属坑（macOS 自带 bash 会把中文字节的第一个字节吞进变量名，报 `unbound variable`；统一写 `${VAR}`）。

## 常见问题

- **`Sign in to confirm you're not a bot`**：该内容需要登录态，按上文「手动提供 Cookie」放一份 cookies.txt。
- **连不上 YouTube**：在 `~/.config/yt-dlp/config` 里加 `--proxy`，`dyt doctor` 会显示当前配置项。
- **文件下到当前目录了**：没配 `-P`，跑 `dyt init` 或手动加。
- **解析失败**：YouTube 常改接口，`yt-dlp -U` 升级。
