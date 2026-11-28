# 图片型 PDF → Obsidian 笔记：工具箱使用说明

这套脚本把「扫描版 PDF」变成「Obsidian 三册笔记（知识点 / 例题 / 课后题）+ 图表占位 + 提取报告」。
**核心原则：MinerU 做识别，脚本做格式，模型只在被点名的地方看图。**

## 环境（一次配好，之后统一用 `python`）

```bash
cd /home/nurkogd/NurKoGD/book
bash tools/setup.sh          # 装 uv + 建 .venv + 装 PyMuPDF（不需要 sudo）
source .venv/bin/activate    # 之后所有命令统一写 python
```

- **MinerU 云**：DSH 插件 `dsh-pdf-mineru`（工具 `read_pdf` / `async_parse_pdf`），凭据 `MINERU_API_KEY`
- **PDF 处理**：`book/.venv` 里的 PyMuPDF（Linux 侧，已建好；版本 1.28.2）
- **备选**：Windows 侧 Anaconda 的 `python.exe` 也能跑同一批脚本（跨 WSL 桥稍慢；脚本已补 UTF-8 输出兼容，中文/emoji 不再报错）
- 不想激活 venv 时，可直接写 `.venv/bin/python tools/xxx.py`

## 标准流程（每步都标了花不花额度）

> **先选类型。** 「类型」= 一处输出设计（提什么 / 存成什么字段 / 排成什么），
> 存在 `<skill>/types/<id>/`，教程见 `types/README.md`。不用类型也能跑（= 旧的默认五件套）。
>
> ```bash
> pdfscan types list                      # 有哪几种、哪个就绪
> pdfscan types check --all               # 校验定义
> pdfscan types new my-type --name "…"    # 新建（复制 _template，或 --from math-textbook）
> ```
>
> 选好之后，下面第 3 步的转写规格用 `types/<id>/prompt.md`，第 8 步组装用 `build.py --type <id>`。

> **识别后端可切换。** 默认 MinerU 云（第 2 步）。MinerU 官方 API 排队/故障时换后端，
> 产出的 `content_list.json` 与 MinerU 同构，**第 3 步往下完全不变**。
>
> | 后端 | 命令 | 凭据 | 实测（45 页） |
> |---|---|---|---|
> | **PaddleOCR-VL**（首选） | `pdfscan paddle` → `pdfscan adapt-paddle` | `book/.secrets.paddleocr` | 47 s，**170 个独立公式** |
> | TextIn xParse（次选） | `pdfscan textin` → `pdfscan adapt-textin` | `book/.secrets.textin` | 21 s，**0 个独立公式**（全内联） |
>
> ```bash
> pdfscan paddle --pdf p125-169.pdf --out work/xxx/paddle_raw/result.json
> pdfscan adapt-paddle --result work/xxx/paddle_raw/result.json \
>                --out work/xxx/paddle_raw/content_list.json \
>                --first-page 125 --images-dir work/xxx/paddle_raw/images
> # 之后 group / repair / loss / build 全部照旧
> ```
>
> 已知坑（都已在脚本里修掉，改适配器时别踩回去）：
> - **坐标系**：`get_pixmap(clip=...)` 用 **pt**，而 bbox 是**像素**（1434×2095 vs 516×754）。
>   像素→pt 要**除以** zoom，不是乘；并配 `matrix` 才能让裁片不糊。
> - **页码**：PaddleOCR 页码噪声多（15 个里仅 8 个正确），必须强制纯数字 + 众数 offset 校验，
>   阈值别设太严（60% 会让校验整段不触发）。
> - **页眉**：PaddleOCR 偶尔把页眉漏标成 `text`。用位置区分 —— 真页眉 `y/H ≤ 0.007`，
>   讲首页大标题 `y/H ≈ 0.12`，别把讲标题一起删了。

```bash
cd /home/nurkogd/NurKoGD/book

# 1) 拆页 + 渲染页图（0 额度）
python tools/pdf_prep.py --pdf "27张宇基础30讲-高数.pdf" --start 82 --end 140 --dpi 200
#    → p82-140.pdf + pages/p082.png …

# 2) MinerU 云解析（0 DeepSeek 额度）
#    用 async_parse_pdf 提交 p82-140.pdf；产物在 ~/.dsh/cache/pdf-mineru/results/<hash>/files/*/
#    把 full.md / content_list.json / images 拷到 work/mineru_raw/

# 3) 按页归组、去页眉页脚水印（0 额度）
python tools/group_pages.py --first-page 82        # page_idx 0 = PDF 第 82 页
#    → work/pages_raw.json + pages_raw.md

# 3b) 确定性修复 MinerU 的系统性缺陷（0 额度，可审计，幂等）
python tools/repair_mineru.py --pages-raw work/pages_raw.json --offset 6 \
    --out-json work/pages_raw.fixed.json --report work/reports/repair_report.md
#    目前修：\to 箭头被吃掉（MinerU 的双空格签名）90 处量级；有歧义的一律只记 skip 不自动改
#    后面切批次请用 pages_raw.fixed.json

# 4) 切批次（0 额度）
python tools/make_batches.py --batch-size 7        # → work/batches/batch_NN.json

# 5) 逐页转写（子代理，花钱）—— 只在“必须看图”时做
#    用 workflow 跑；每个代理一条消息里并行读完本批全部页图，禁止反复放大裁图
#    产出 work/out/batch_NN.json

# 6) 回填复核修正（0 额度）
python tools/apply_fixes.py --offset 6             # work/out + work/verify → work/fixed

# 7) 确定性检查（0 额度）
python tools/check_batches.py --sub fixed
#    检查：水印 / 禁用定界符 / $$ 配对 / \left\right 配对 / 图表占位成对 / 编号连续性 / 页码缺漏

# 7b) 内容丢失对照（0 额度，逐级差分，必做）
python tools/loss_check.py \
  --content-list work/mineru_raw/content_list.json \
  --pages-raw work/pages_raw.json \
  --images-dir work/mineru_raw/images --page-images pages --offset 6 \
  --batches-dir work/fixed \
  --out-md work/reports/loss_check.md
#    输出：未映射类型 / 公式与数字串差分 / 丢弃的页眉页脚 / 图片悬空引用 /
#          页码缺失与错位 / 丢 \to 与乱码计数 / 版面墨水 vs 文本量（漏页筛查）/
#          pages_raw → 成品 的第二级差分

# 8) 组装成品（0 额度）
python tools/build.py \
  --title "第2讲 一元函数微分学的概念与计算" \
  --pdf-range "PDF 82-140" --printed-range "76-134" \
  --tags "考研数学,高等数学,张宇30讲,第2讲" \
  --out-dir "output/第2讲-一元函数微分学" --work-dir work
```

## 成本铁律（由实测数据得出）

| 事实 | 含义 |
|---|---|
| 单图视觉 token ≈ **357**，与 DPI 无关（640k 像素上限 + 网格计费）；小图下限 117 | **降 DPI 省不了钱**；要看清就**裁小块**送 |
| 一张图在它之后的**每一步**都会被重新计入前缀 | **晚读**：放在流程末端；第 10 步读要付 98 次重发，第 95 步读只付 8 次 |
| 固定前缀（系统提示 + 工具 schema）≈ **11k token/步** | 账单 ≈ **代理数 × 步数**；跑 100 步光这一项就 1.1M |
| 实测反面教材 | 25 个代理、120 张重复裁图 → 49 页花 ¥24；按本流程同量工作 ≈ **¥0.05–0.2** |

## 验收清单（交付前必须过）

- [ ] `check_batches.py --sub fixed` 全部通过
- [ ] **内容丢失对照**：列出「MinerU 有、成品没有」的公式与数字串，人工扫一眼
- [ ] 抽查 3 页：把成品与 `pages/pNNN.png` 并排比对
- [ ] 可信度标注：哪些页是"独立对图复核过"的，哪些只是"本地检查过"（报告里逐页标注）

## 脚本一览

| 脚本 | 作用 |
|---|---|
| `pdfscan_types.py` | **教材类型注册表**：`list` / `show` / `check` / `new` / `path`（类型定义在 `<skill>/types/`，教程见 `types/README.md`） |
| `pdf_prep.py` | 从大 PDF 拆页段 + 渲染页图 |
| `paddleocr_parse.py` | **识别后端（首选备用）**：PaddleOCR 官方 API / PaddleOCR-VL |
| `pdfscan_ocr.py` | **多后端统一入口**：`list` 看凭据状态，`run --provider <id\|auto>` 跑 parse+adapt（registry 见 `providers/README.md`） |
| `validate_content_list.py` | 校验识别产物符合同构契约（新适配器的验收靶子） |
| `adapt_paddleocr.py` | PaddleOCR result.json → **MinerU 兼容** `content_list.json` |
| `textin_parse.py` | **识别后端（次选）**：调 TextIn xParse 云接口解析切片 |
| `adapt_textin.py` | TextIn result.json → **MinerU 兼容** `content_list.json` |
| `group_pages.py` | MinerU `content_list.json` → 逐页条目（去水印；含 `chart` 类插图） |
| `repair_mineru.py` | MinerU 系统性缺陷的确定性修复（`\to` 丢失、页码回填；逐条 before/after、幂等） |
| `make_batches.py` | 切子代理批次任务 |
| `apply_fixes.py` | 复核 before/after 精确回填 + 偏移补页码 |
| `check_batches.py` | 确定性检查（`--type <id>` 时按类型 contract 一并验收字段） |
| `loss_check.py` | 内容丢失对照（MinerU → 归组 → 成品，逐级差分；含"墨水 vs 文本量"漏识别筛查） |
| `build.py` | 组装成品（`--type <id>` 选类型；`--layout-file` 临时换布局；`--strict` 契约不过就不写文件） |

