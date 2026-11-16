> **装的是 DSH 插件？** 那你不用看这个文件——插件会自动建环境、写凭据、投放 skill。
> 本文件只适用于「把 skill 目录手动拷过去」的场景。
# 安装与移植说明（INSTALL）

这个包是 **`pdf-scan-to-obsidian` skill 的完整可移植版本**：
`SKILL.md`（说明书）+ `tools/`（19 个脚本）+ `setup.sh`（建环境）。

> **重要**：skill 目录里的 `SKILL.md` 只是说明书；真正干活的是 `tools/` 下的脚本。
> 所以「在别的设备上用」= 拷这个包 + 跑一次 `setup.sh` + 配凭据。

---

## 一、前置条件

| 项 | 要求 |
|---|---|
| 操作系统 | Linux / WSL2 / macOS（Windows 原生请走 WSL 或 Git Bash） |
| Python | 3.12（`setup.sh` 会用 uv 自动装） |
| 网络 | 能访问 MinerU / PaddleOCR / TextIn 之一 |
| 磁盘 | 约 600 MB（含 paddleocr 依赖） |
| sudo | **不需要** |

---

## 二、安装（3 步）

```bash
# 1) 解压
tar xzf pdf-scan-to-obsidian-skill.tar.gz
cd pdf-scan-to-obsidian

# 2) 建环境（推荐带 --with-paddle，因为 PaddleOCR-VL 是实测最好的备用后端）
bash setup.sh --with-paddle

# 3) 验证
./.venv/bin/python tools/pdf_prep.py --help
```

`setup.sh` 会：装 uv → 建 `.venv` → 装 PyMuPDF（必需）→ 可选装 paddleocr → 自检。

---

## 三、接到 DSH 的 skill 系统

```bash
# 把整个目录链到 DSH 的 skills 目录（这样 DSH 能发现它）
mkdir -p ~/.dsh/skills
ln -sfn "$(pwd)" ~/.dsh/skills/pdf-scan-to-obsidian
```

或者直接复制：
```bash
cp -r pdf-scan-to-obsidian ~/.dsh/skills/
```

之后在 DSH 里用 `/pdf-scan-to-obsidian` 或直接说「用 pdf-scan-to-obsidian 处理…」即可。

---

## 四、凭据配置（按需，三选一或都配）

### A. MinerU（默认后端）
不需要额外文件 —— DSH 的 `dsh-pdf-mineru` 插件读 `MINERU_API_KEY`（在 `~/.dsh/.credentials.yaml`）。

### B. PaddleOCR-VL（**推荐备用**，实测公式结构最好）
```bash
echo 'PADDLEOCR_ACCESS_TOKEN=你的token' > .secrets.paddleocr
chmod 600 .secrets.paddleocr
```
Token 从 [AI Studio](https://aistudio.baidu.com/account/accessToken) 拿，免费额度 3000 页/天。

### C. TextIn（次选）
```bash
cat > .secrets.textin <<'EOF'
TI_APP_ID=你的app_id
TI_SECRET_CODE=你的secret
EOF
chmod 600 .secrets.textin
```

> 凭据文件在 skill 目录下；脚本会依次找 `环境变量` → `skill 目录/.secrets.*` → `当前目录/.secrets.*`。

---

## 五、快速开始

```bash
cd ~/某个工作区
SKILL=$(dirname "$(readlink -f ~/.dsh/skills/pdf-scan-to-obsidian)")
PY="$SKILL/.venv/bin/python"

# 1) 拆页 + 渲染（0 额度）
$PY "$SKILL/tools/pdf_prep.py" --pdf 你的书.pdf --start 1 --end 20

# 2) 识别（选一个后端）
#    A. MinerU：在 DSH 里用 async_parse_pdf 提交 p1-20.pdf
#    B. PaddleOCR-VL：
$PY "$SKILL/tools/paddleocr_parse.py" --pdf p1-20.pdf --out work/paddle_raw/result.json
$PY "$SKILL/tools/adapt_paddleocr.py" --result work/paddle_raw/result.json \
    --out work/paddle_raw/content_list.json --first-page 1 \
    --images-dir work/paddle_raw/images --pages-dir pages

# 3) 归组 + 页码回填
$PY "$SKILL/tools/group_pages.py" --raw work/paddle_raw/content_list.json \
    --first-page 1 --out-json work/pages_raw.json
$PY "$SKILL/tools/repair_mineru.py" --pages-raw work/pages_raw.json --offset 0

# 4) 切批次 → 子代理转写 → 归一化 → 回填 → 检查 → 组装
$PY "$SKILL/tools/make_batches.py" --pages work/pages_raw.fixed.json --batch-size 7 --balance
$PY "$SKILL/tools/normalize_transcripts.py" --work-dir work
$PY "$SKILL/tools/apply_fixes.py" --work-dir work --offset 0
$PY "$SKILL/tools/check_batches.py" --work-dir work --sub fixed
$PY "$SKILL/tools/build.py" --work-dir work --out-dir output/第1讲-xxx --title "第1讲 xxx" \
    --use fixed --raw-img-dir paddle_raw/images --backend "PaddleOCR-VL"
```

> 想少打字：`export PATH="$SKILL/tools:$PATH"`，之后可直接用 `pdfscan prep` / `pdfscan paddle` 等子命令。

---

## 六、端口/命令速查

| 命令 | 作用 |
|---|---|
| `pdfscan prep` | 拆页 + 渲染页图 |
| `pdfscan paddle` / `pdfscan textin` | 调识别后端 |
| `pdfscan adapt-paddle` / `adapt-textin` | 转成 MinerU 同构 |
| `pdfscan group` | 按页归组 |
| `pdfscan repair` | 修 `\to` 丢失 + 回填页码 |
| `pdfscan batches` | 切子代理批次 |
| `pdfscan fix` | 回填复核 |
| `pdfscan check` | 确定性检查 |
| `pdfscan loss` | 内容丢失对照 |
| `pdfscan build` | 组装三册 + 图表清单 + 报告 |

---

## 七、常见问题

**Q: Windows 原生能用吗？**
脚本是纯 Python，逻辑跨平台。但 `setup.sh` 是 bash —— 建议用 **WSL2**（最省事），或在 Git Bash 里跑。
用 Windows 的 Anaconda Python 也可以，只要装好 PyMuPDF：
```
pip install pymupdf
python tools\pdf_prep.py --pdf 书.pdf --start 1 --end 20
```

**Q: 不想装 paddleocr（省 ~500MB）？**
`bash setup.sh`（不带 `--with-paddle`）即可。此时只能用 MinerU / TextIn 后端。

**Q: `.venv` 能直接拷到别的机器吗？**
**不能**。venv 里写死了绝对路径。每台机器都要跑一次 `setup.sh`（约 1 分钟）。

**Q: 凭据会被打进包里吗？**
不会。打包时已排除 `.secrets.*` 和 `~/.dsh/.credentials.yaml`。请在新设备上重新配置。

**Q: PaddleOCR 首次调用很慢？**
正常，首次约 90 秒冷启动，之后约 6 秒/页（批量更快，45 页实测 47 秒）。

---

## 八、包里有什么

```
pdf-scan-to-obsidian/
├── SKILL.md              # 说明书（DSH 读取）
├── setup.sh              # 一键建环境
├── INSTALL.md            # 本文件
├── tools/                # 19 个脚本
│   ├── pdf_prep.py
│   ├── paddleocr_parse.py / adapt_paddleocr.py
│   ├── textin_parse.py / adapt_textin.py
│   ├── group_pages.py / repair_mineru.py
│   ├── make_batches.py / apply_fixes.py / check_batches.py
│   ├── normalize_transcripts.py
│   ├── loss_check.py / build.py
│   ├── pdfscan            # 统一入口
│   └── README.md
└── .venv/                # setup.sh 生成（不随包分发）
```
