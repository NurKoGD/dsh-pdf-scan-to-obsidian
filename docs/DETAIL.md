# PDF 扫描件转 Obsidian

把**扫描版（图片型）PDF**整理成 Obsidian 笔记：识别交给云端 PaddleOCR-VL，格式由本地脚本负责，
模型只在可疑处看图核对。

本插件不改识别流程，它只负责让这件事**装好就能用**：

1. 把 `pdf-scan-to-obsidian` skill 投放到 `<DSH_HOME>/skills/`
2. 在 `<DSH_HOME>/cache/pdfscan/` 建独立 Python 环境，装 PyMuPDF + PaddleOCR SDK（后台跑，带状态）
3. 把设置页里的 Token 写进 skill 的 `.secrets.paddleocr`
4. 把解释器路径写进 skill 的 `.runtime/python.txt`

## 用法

装好后打开一个会话，直接说：

> 用 pdf-scan-to-obsidian 处理 `E:\book\高数.pdf` 第 82–140 页，输出到 `E:\vault\第2讲`，标题「第2讲 …」

Skill 会先拆页渲染（0 额度）把页图给你看，再走识别、归组、抽查、组装，最后出提取报告 / 知识点 /
例题 / 课后题 / 图表清单。

## 产物形态可选（教材类型）

产出不再写死成「知识点 / 例题 / 课后题」一套。skill 里的 `types/<id>/` 把「提什么（`prompt.md`）+
存成什么字段（`type.json`）+ 排成什么（`layout.py`）」打包成一个可复用类型：

```bash
pdfscan types list                 # 有哪些类型（内置 math-textbook）
pdfscan types new vocab-book --name "英语单词书"   # 新建，复制骨架
pdfscan build --type vocab-book …  # 按类型组装
```

内置 `math-textbook`（数学教材）。单词书 / 试卷 / 代码教材三种配方写在
`types/README.md` 里，复制骨架后改字段即可，不需要改 `build.py`。

## 设置项
| 字段 | 默认 | 说明 |
|---|---|---|
| PaddleOCR Token | 空 | AI Studio 账号页获取。只写进 skill 的 `.secrets.paddleocr` |
| 自动安装环境 | 开 | 首次加载时后台建 venv 并装依赖（约 600MB） |
| pip 镜像 | 清华 | 直连 PyPI 在国内常超时 |
| Python 路径 | 空 | 留空 = 优先 DSH 自带的 Python，其次 PATH |
| 刷新 skill 文件 | 关 | 打开后会用插件里的模板覆盖本地 skill 文件（丢弃你的修改） |

设置页里另有一行 **Skill 模板**，显示「模板 v0.4.1 · 本地 v0.3.0」这类版本对比：

- 一致 → 显示「已同步」，不用管
- 不一致 / 本地没有版本记录 → 显示「需刷新」，点旁边「刷新」即可对齐
  （会覆盖你对 skill 文件的本地修改）

升级插件后如果这一行提示「需刷新」，说明 skill 模板有更新，点一下才会真正用上新模板。

## 首次安装会发生什么

- 插件行出现后，环境开始在后台安装，状态写到 `<DSH_HOME>/cache/pdfscan/status.json`，
  日志在 `install.log`
- 与此同时 skill 已经能被调用；只有真正跑识别那一步需要环境就绪
- 安装大约 8–12 分钟（取决于网络），期间可以正常做别的事

## 限制

- **平台：目前只在 Windows 上实测过**，macOS / Linux 未验证
- 必须联网一次（依赖从镜像下载）
- 识别是第三方云服务：PDF 切片会整份上传到 PaddleOCR
- 插件不发起识别、不写笔记，也不常驻后台进程
- 只托管 `pdf-scan-to-obsidian` 这一个 skill，不接管其他 skill

## 卸载

在「插件」里移除本插件。`<DSH_HOME>/skills/pdf-scan-to-obsidian` 与
`<DSH_HOME>/cache/pdfscan/` 会留下（插件无法保证卸载时能跑到清理逻辑），需要手工删除。
