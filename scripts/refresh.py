#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IPTV 直播源全自动更新（供 WorkBuddy 定时任务调用）

流程：
  1. 触发 nocodeempire/iptv-api 的 workflow
  2. 等待运行完成
  3. 拉取 Pages 上的 result.m3u（不改动它）
  4. 合并同名频道为 DIYP/TVBox 多源格式（url1$线路1#url2$线路2）
  5. 提交到仓库 diyp/result-diyp.txt
  6. 校验 jsDelivr 上可访问

前置：token 存于 ~/.iptv_token，需 Contents:write + Actions:write
用法：python3 refresh.py
退出码：0 成功 / 1 失败
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import OrderedDict

REPO = "nocodeempire/iptv-api"
WORKFLOW = "main.yml"
BRANCH = "master"
M3U_URL = "https://nocodeempire.github.io/iptv-api/result.m3u"
DIYP_PATH = "diyp/result-diyp.txt"
DIYP_CDN = f"https://cdn.jsdelivr.net/gh/{REPO}@{BRANCH}/{DIYP_PATH}"
TOKEN_FILE = os.path.expanduser(os.environ.get("IPTV_TOKEN_FILE", "~/.iptv_token"))
MIN_CHANNELS = 30


def load_token():
    if not os.path.exists(TOKEN_FILE):
        sys.exit(f"缺少 token 文件：{TOKEN_FILE}")
    tok = open(TOKEN_FILE, encoding="utf-8").read().strip()
    if not tok:
        sys.exit("token 文件为空")
    return tok


def api(token, method, path, data=None):
    cmd = ["curl", "-s", "-X", method,
           "-H", f"Authorization: Bearer {token}",
           "-H", "Accept: application/vnd.github+json",
           "-H", "Content-Type: application/json",
           "-H", "X-GitHub-Api-Version: 2022-11-28",
           f"https://api.github.com{path}"]
    if data is not None:
        cmd += ["-d", json.dumps(data)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except Exception:
        return {}


def fetch(url):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "curl/8"})
    return urllib.request.urlopen(req, timeout=90).read().decode("utf-8", "replace")


def parse_m3u(text):
    groups = OrderedDict()
    cur_group = "未分类"
    pending = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF"):
            nm = re.search(r'tvg-name="([^"]*)"', line)
            gm = re.search(r'group-title="([^"]*)"', line)
            name = nm.group(1).strip() if nm else line.rsplit(",", 1)[-1].strip()
            grp = gm.group(1).strip() if gm else cur_group
            if "更新时间" in grp or "更新时间" in name:
                pending = None
                continue
            pending = (name, grp)
        elif line.startswith(("http://", "https://", "rtp://", "rtsp://", "udp://")):
            if pending:
                name, grp = pending
                groups.setdefault(grp, OrderedDict()).setdefault(name, [])
                if line not in groups[grp][name]:
                    groups[grp][name].append(line)
                pending = None
    return groups


def to_diyp(groups):
    out, nch, nurl = [], 0, 0
    for grp, chans in groups.items():
        if not chans:
            continue
        out.append(f"{grp},#genre#")
        for name, urls in chans.items():
            if not urls:
                continue
            nch += 1
            nurl += len(urls)
            if len(urls) == 1:
                out.append(f"{name},{urls[0]}")
            else:
                joined = "#".join(f"{u}$线路{i+1}" for i, u in enumerate(urls))
                out.append(f"{name},{joined}")
        out.append("")
    return "\n".join(out).rstrip() + "\n", nch, nurl


def main():
    token = load_token()

    # 1. 触发
    code = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-X", "POST",
         "-H", f"Authorization: Bearer {token}",
         "-H", "Accept: application/vnd.github+json",
         "-H", "Content-Type: application/json",
         "-d", json.dumps({"ref": BRANCH}),
         f"https://api.github.com/repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches"],
        capture_output=True, text=True).stdout.strip()
    if code not in ("204", "201", "200"):
        sys.exit(f"触发失败 HTTP {code}（检查 token 的 Actions 权限）")
    print("已触发更新，等待运行…")

    # 2. 定位并等待完成
    run_id = None
    for _ in range(20):
        time.sleep(6)
        runs = api(token, "GET", f"/repos/{REPO}/actions/runs?per_page=1").get("workflow_runs", [])
        if runs:
            run_id = runs[0]["id"]
            if runs[0]["status"] != "completed":
                break
    if not run_id:
        sys.exit("未能定位运行记录")

    concl = None
    for _ in range(120):
        d = api(token, "GET", f"/repos/{REPO}/actions/runs/{run_id}")
        if d.get("status") == "completed":
            concl = d.get("conclusion")
            break
        time.sleep(30)
    if concl != "success":
        sys.exit(f"运行未成功：{concl}（run {run_id}）")
    print("运行完成，开始转换…")

    # 3. 拉取 m3u 并合并
    time.sleep(10)
    try:
        m3u = fetch(M3U_URL)
    except Exception as e:
        sys.exit(f"拉取 result.m3u 失败：{e}")

    groups = parse_m3u(m3u)
    body, nch, nurl = to_diyp(groups)
    if nch < MIN_CHANNELS:
        sys.exit(f"频道数异常偏少（{nch}），放弃上传，请检查订阅源")
    print(f"转换完成：{nch} 个频道 / {nurl} 条线路（平均 {nurl/nch:.1f} 条）")

    # 4. 提交
    old = api(token, "GET", f"/repos/{REPO}/contents/{DIYP_PATH}?ref={BRANCH}")
    payload = {
        "message": f"chore(diyp): 自动更新 {time.strftime('%Y-%m-%d %H:%M')}",
        "content": base64.b64encode(body.encode("utf-8")).decode(),
        "branch": BRANCH,
    }
    if old.get("sha"):
        payload["sha"] = old["sha"]

    res = api(token, "PUT", f"/repos/{REPO}/contents/{DIYP_PATH}", payload)
    if "content" not in res:
        sys.exit(f"上传失败：{json.dumps(res, ensure_ascii=False)[:200]}")
    print(f"已提交 {DIYP_PATH}（commit {res['commit']['sha'][:10]}）")

    # 5. 刷新并校验 CDN
    subprocess.run(["curl", "-s", "--max-time", "20",
                    f"https://purge.jsdelivr.net/gh/{REPO}@{BRANCH}/{DIYP_PATH}"],
                   capture_output=True)
    time.sleep(3)
    try:
        got = fetch(DIYP_CDN)
    except Exception as e:
        print(f"警告：CDN 校验失败（{e}），源文件已提交，稍后自动生效")
    else:
        print("CDN 校验通过" if "#genre#" in got and len(got) > 1000
              else "警告：CDN 内容异常，可能缓存延迟")

    print(f"\n订阅地址：{DIYP_CDN}")


if __name__ == "__main__":
    main()
