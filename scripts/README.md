# IPTV 直播源自动更新

这个目录里的 `refresh.py` 是一套已经跑通的全自动直播源更新脚本。**它的逻辑是自包含的，不要修改脚本内容，直接部署执行即可。**

---

## 它做什么

每次执行会依次完成五步：

1. 触发 `nocodeempire/iptv-api` 仓库的 GitHub Actions 工作流
2. 等待运行完成（约 7 分钟，脚本自带轮询）
3. 拉取 Pages 上的 `result.m3u`
4. 把同一频道的多条线路合并成 DIYP / TVBox 格式（`url1$线路1#url2$线路2`）
5. 提交到本仓库的 `diyp/result-diyp.txt`，并校验 jsDelivr 可访问

正常结束时最后一行会打印订阅地址。退出码为 0 表示成功，非 0 表示某一步失败（脚本会打印中文原因）。

---

## 前置条件

| 项目 | 要求 |
|---|---|
| Python | 3.8+（macOS 自带，无需安装） |
| curl | macOS 自带 |
| GitHub token | 存放在 `~/.iptv_token`，单行纯 token，不要带 `Bearer` 前缀 |

token 必须是 **fine-grained** 类型，且满足：

- Repository access：只授权 `nocodeempire/iptv-api` 这一个仓库
- **Contents: Read and write**（用于提交 txt）
- **Actions: Read and write**（用于触发和查询工作流）

存 token：

```bash
echo 'github_pat_你的token' > ~/.iptv_token
chmod 600 ~/.iptv_token
```

---

## 部署步骤

```bash
mkdir -p ~/Documents/AI临时文件/dsj/github
cd ~/Documents/AI临时文件/dsj/github
curl -o refresh.py https://cdn.jsdelivr.net/gh/nocodeempire/iptv-api@master/scripts/refresh.py
chmod +x refresh.py
```

国内 raw 域名经常超时，上面用的是 jsDelivr 镜像。如果 jsDelivr 也不通，换这个原始地址：

```bash
curl -o refresh.py https://raw.githubusercontent.com/nocodeempire/iptv-api/master/scripts/refresh.py
```

下载后确认文件完整（应该约 6800 字节）：

```bash
wc -c refresh.py
```

先手动跑一次确认能通：

```bash
python3 ~/Documents/AI临时文件/dsj/github/refresh.py
```

看到末尾打印订阅地址、退出码 0，就说明环境没问题。

---

## 建定时任务

在本机 AI 助手里直接发下面这段（整段复制）：

```
帮我建一个每天 18:00 执行的定时任务，执行内容是：

python3 ~/Documents/AI临时文件/dsj/github/refresh.py

说明：
- 这是个现成的 IPTV 直播源自动更新脚本，逻辑已写在文件里，不要修改它
- 它会依次完成：触发 GitHub Actions → 等待完成 → 拉取 m3u →
  合并成 DIYP 多源格式 → 提交到仓库 → 校验 CDN
- 前置条件：~/.iptv_token 已存好 GitHub fine-grained token，不要动它
- 正常输出末尾会打印订阅地址；退出码非 0 时把错误信息告诉我
- 如果 refresh.py 不存在，先告诉我，不要自己重写
```

不要自己重写这个脚本，它的每一步都是有原因的（尤其是 `$线路N` 后缀和 `#` 分隔符，格式错了播放器就认不出来）。

---

## 电视端订阅地址

DIYP 影音 / TVBox 订阅这个（**多源切换，一个频道一条记录**）：

```
https://cdn.jsdelivr.net/gh/nocodeempire/iptv-api@master/diyp/result-diyp.txt
```

CDN 缓存未更新时的备用地址：

```
https://raw.githubusercontent.com/nocodeempire/iptv-api/master/diyp/result-diyp.txt
```

Kodi / TiviMate 用 Pages 上的 m3u（每频道多条独立记录，会显示重复频道，这是格式决定的）：

```
https://nocodeempire.github.io/iptv-api/result.m3u
```

---

## 排错

| 现象 | 原因 | 处理 |
|---|---|---|
| `触发失败 HTTP 401` | token 无 Actions 权限或已过期 | 检查 fine-grained 权限，确认 `~/.iptv_token` 里是纯 token 没有前缀 |
| `运行未成功：failure` | workflow 跑失败 | 去仓库 Actions 页面看具体步骤 |
| `频道数异常偏少` | 订阅源失效 | 检查仓库 `config/subscribe.txt` |
| CDN 还是旧内容 | jsDelivr 12 小时缓存 | 脚本已调 purge，等一会或临时用 raw 地址 |
| 电视端加载后频道没变化 | 播放器缓存 | DIYP 里手动重新加载源 |

---

## 相关文件

| 路径 | 说明 |
|---|---|
| `config/subscribe.txt` | 上游订阅源列表（决定抓哪些源） |
| `config/demo.txt` | 频道模板（决定输出哪些台、怎么分类） |
| `config/config.ini` | 主配置，`urls_limit` 控制每频道保留几条线路 |
| `diyp/result-diyp.txt` | 脚本自动生成的 DIYP 多源列表 |

要加台、改分类，只动 `config/demo.txt`；要加源，只动 `config/subscribe.txt`。改完等下一次定时任务自动生效。
