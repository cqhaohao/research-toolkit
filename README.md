# research-toolkit

Windows 环境下做技术调研 / 文档产出时反复用到的命令行小工具：一个脚本一个职责，依赖极少，全部来自实际踩坑后的修正版本。

## 工具清单

| 脚本 | 用途 | 依赖 |
|---|---|---|
| `pdf_render.py` | PDF 整页渲染成 PNG；按"种子 + 闭包合并"提取插图 | PyMuPDF |
| `excel_recalc.py` | 用 Excel COM 重算 openpyxl 公式并回写缓存值；导出区域 PNG 预览；核查公式缓存 | openpyxl、pywin32 |
| `lark_md_precheck.py` | 飞书 Markdown 导入预检：转义代码区之外的敏感字符；导入前后结构数量对账 | 无（标准库） |
| `github_net_probe.py` | GitHub 连通性三路探测（直连 / 系统代理 / 显式代理），给出 git 代理配置建议 | 无（标准库） |

## 安装

要求 Python 3.10+（Windows）。

```bash
pip install -r requirements.txt
```

Windows 中文控制台务必带 `-X utf8` 运行（`python -I` 会忽略 `PYTHONUTF8`，必须显式 `-X utf8`），否则输出含中文的路径会触发 GBK 编码错误。

## pdf_render.py

```bash
# 整页渲染（默认 110 dpi，输出到 <pdf名>-render/）
python -X utf8 pdf_render.py render spec.pdf -p 1-5,12

# 提取插图（默认 200 dpi，输出到 <pdf名>-figures/，按页码 + 阅读顺序编号）
python -X utf8 pdf_render.py figures paper.pdf --gap 30 --min-size 40
```

适用场景：

- 工具链缺 `pdftoppm`、Read 工具读不了 PDF 页面时，用 `render` 出 PNG 再看图
- 从标准 / 论文里批量抓插图：以嵌入图片和矢量绘图为种子，彼此距离 ≤ `gap` 的种子闭包合并成一张，过滤细线（表格线、下划线），再按阅读顺序输出

## excel_recalc.py

```bash
# openpyxl 写完公式后，让 Excel 真正算一遍并保存缓存值
python -X utf8 excel_recalc.py recalc estimate.xlsx

# 核查：列出缓存值仍为空的公式单元格（pandas / openpyxl data_only 读到 None 的元凶）
python -X utf8 excel_recalc.py verify estimate.xlsx

# 把区域导出为 PNG 预览（Range.CopyPicture → Chart.Export）
python -X utf8 excel_recalc.py preview estimate.xlsx --sheet 汇总 --range A1:F12 -o summary.png
```

Excel 2007（COM 12.0）即可运行，无需新版 Office。

## lark_md_precheck.py

```bash
# 转义代码区之外的 $ < _ ~ [ ]（含中文区间写法 "1~2 周" 的 ~），另存为 <文件名>.escaped.md
python -X utf8 lark_md_precheck.py escape report.md

# 导入后对账：标题 / 表格行 / 围栏 / 链接数，"差异"列非空就是导入丢了内容
python -X utf8 lark_md_precheck.py stats report.md lark-export.md
```

规则：行内代码与代码围栏原样保留；链接只转义 text、不动 URL；加粗 `**...**` 递归处理内部文本，不会把 `**` 对切开。

## github_net_probe.py

```bash
python -X utf8 github_net_probe.py                                  # 直连 + 系统代理
python -X utf8 github_net_probe.py --proxy http://127.0.0.1:7890    # 额外探测显式代理
```

对 `api.github.com` / `github.com` / `raw.githubusercontent.com` / `codeload.github.com` 分别探测，输出耗时表和建议：是否需要 `git config --global http.proxy`、某域名走代理也不通（节点故障，换节点）、大文件是否该直连 `codeload`。

## 踩坑速查

| 现象 | 原因 / 处理 |
|---|---|
| PDF 页数与 `pdfinfo` 不一致 | 以 `fitz.open().page_count` 为准 |
| 插图提取把整页合成一张 | 表格线也是 drawing，过滤宽高 < 5pt 的细线，`--min-size` 过滤碎片 |
| pandas 读 openpyxl 生成的 xlsx 全是 None | openpyxl 不写缓存值，先 `excel_recalc.py recalc` |
| `EXCEL.EXE` 后台残留 | COM 用完要 `Quit` + `del` + `gc.collect()`；用 `DispatchEx` 起独立实例 |
| 预览导出报错 | 目标工作表处于隐藏状态时 `ChartObjects.Add` 失败，脚本会临时取消隐藏 |
| 飞书导入后丢字 / 格式错乱 | 代码区外的 `$ < _ ~ [ ]` 要转义：导入前 `escape`，导入后 `stats` 对账 |
| git 连 GitHub 报 SSL / 连接重置 | 先跑 `github_net_probe.py --proxy ...` 看哪条路通，再决定是否配 `http.proxy` |
| 某域名走代理也超时 | 代理节点对该域名故障，换节点；不要误判为"没配代理" |
| 控制台输出中文报 `UnicodeEncodeError` | 用 `python -X utf8` 运行 |

## License

MIT
