#!/usr/bin/env python
"""Windows 下 GitHub 连通性三路探测：直连 / 系统代理 / 显式代理，并给出对应的 git 配置建议。

用法：
  python -X utf8 github_net_probe.py                                  # 直连 + 系统代理
  python -X utf8 github_net_probe.py --proxy http://127.0.0.1:7890    # 额外探测显式代理

踩坑：
  - mingw curl 8.8.0 的 -w '%{http_code}' 必挂 exit 43，判断状态要看响应体
  - OpenSSL 系（git / curl）握手失败多半是没走系统代理或节点挂了，显式 -c http.proxy=http://127.0.0.1:7890
  - urllib 默认读注册表里的系统代理，想直连必须 ProxyHandler({})
  - api.github.com 元数据通常直连可用；raw.githubusercontent.com 一般必须走代理；
    大文件别走代理，直连 codeload.github.com 下压缩包更快
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

TARGETS = {
    "api.github.com": "https://api.github.com/zen",
    "github.com": "https://github.com/",
    "raw.githubusercontent.com": "https://raw.githubusercontent.com/github/gitignore/main/Python.gitignore",
    "codeload.github.com": "https://codeload.github.com/github/gitignore/tar.gz/refs/heads/main",
}
MODE_LABEL = {"direct": "直连", "system": "系统代理", "explicit": "显式代理"}


def build_opener(mode: str, proxy: str | None) -> urllib.request.OpenerDirector:
    if mode == "direct":
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if mode == "explicit":
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()  # 系统代理：urllib 自动读注册表 / 环境变量


def probe(url: str, opener: urllib.request.OpenerDirector, timeout: float) -> tuple[str, int | None, int, str]:
    """返回 (状态, HTTP 码, 毫秒, 详情)。只读 1 字节即关闭，避免下载整个 tar.gz。"""
    req = urllib.request.Request(url, headers={"User-Agent": "github-net-probe/1.0"})
    started = time.perf_counter()
    try:
        with opener.open(req, timeout=timeout) as resp:
            resp.read(1)
            return "OK", resp.status, int((time.perf_counter() - started) * 1000), ""
    except urllib.error.HTTPError as e:
        return "HTTP", e.code, int((time.perf_counter() - started) * 1000), "HTTP 错误（连通性正常）"
    except Exception as e:  # noqa: BLE001  网络层异常类型繁杂，统一归类
        return "FAIL", None, -1, type(e).__name__ + (f": {e}" if str(e) else "")


def recommend(results: dict, proxy: str | None) -> list[str]:
    def ok(target: str, mode: str) -> bool:
        return results[(target, mode)][0] in ("OK", "HTTP")

    proxy_mode = "explicit" if proxy else "system"
    proxy_url = proxy or "<系统代理地址>"
    direct_any = any(ok(t, "direct") for t in TARGETS)
    proxy_any = any(ok(t, proxy_mode) for t in TARGETS)
    if not direct_any and not proxy_any:
        return ["所有路径不通：先检查 VPN 节点，再确认代理端口在监听（netstat -ano | findstr <端口>）"]

    lines: list[str] = []
    if all(ok(t, "direct") for t in TARGETS):
        lines.append("直连全通，git 无需代理配置")
    elif direct_any:
        failing_direct = [t for t in TARGETS if not ok(t, "direct")]
        if all(ok(t, proxy_mode) for t in failing_direct):
            lines.append(f"部分域名需走代理：git 整体走代理最省事 → git config --global http.proxy {proxy_url}")
        else:
            still = ", ".join(t for t in failing_direct if not ok(t, proxy_mode))
            lines.append(f"{still} 走代理也不通：多为代理节点故障，先换节点；期间 git over HTTPS 会失败")
    else:
        lines.append(f"直连不通、代理可用 → git config --global http.proxy {proxy_url}（单次用 git -c http.proxy={proxy_url}）")

    if proxy and ok("codeload.github.com", "direct") and ok("codeload.github.com", "explicit"):
        direct_ms, proxy_ms = results[("codeload.github.com", "direct")][2], results[("codeload.github.com", "explicit")][2]
        if direct_ms < proxy_ms:
            lines.append(f"大文件直连更快（codeload 直连 {direct_ms} ms < 代理 {proxy_ms} ms）：clone / archive 走直连")
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--proxy", help="显式代理地址，如 http://127.0.0.1:7890")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)

    modes = ["direct", "system"] + (["explicit"] if args.proxy else [])
    system_proxies = urllib.request.getproxies()
    print(f"系统代理（注册表 / 环境变量）: {system_proxies.get('https') or system_proxies.get('http') or '未配置'}\n")
    print(f"{'目标':26s}{'模式':10s}{'结果':6s}{'HTTP':6s}{'耗时':>8s}  详情")

    results: dict = {}
    for name, url in TARGETS.items():
        for mode in modes:
            status, code, ms, detail = probe(url, build_opener(mode, args.proxy), args.timeout)
            results[(name, mode)] = (status, code, ms)
            ms_text = f"{ms} ms" if ms >= 0 else "-"
            print(f"{name:26s}{MODE_LABEL[mode]:10s}{status:6s}{str(code or ''):6s}{ms_text:>8s}  {detail}")
    print()
    for line in recommend(results, args.proxy):
        print("建议:", line)


if __name__ == "__main__":
    main()
