# 多商家后端（provider registry）

每个子目录 = 一家识别服务。`pdfscan_ocr.py` 读这些 `provider.json` 决定跑什么命令。

```
providers/
  paddleocr/  provider.json   → tools/paddleocr_parse.py + adapt_paddleocr.py
  textin/     provider.json   → tools/textin_parse.py   + adapt_textin.py
  mineru/     provider.json   → mode: dsh-tool（不由脚本发起）
  <your-id>/  provider.json   → 你自己的 parse.py / adapt.py
```

## 新增一家的步骤

1. `mkdir providers/<id>`，写 `provider.json`
2. 写 `parse.py`（把 PDF 变成厂商原始结果 `result.json`）
3. 写 `adapt.py`（把 `result.json` 变成**同构** `content_list.json`）
4. 用靶子验收：
   ```bash
   python tools/validate_content_list.py --raw work/<id>_raw/content_list.json --first-page 82
   ```
5. `python tools/pdfscan_ocr.py list` 里会多一行；`run --provider <id>` 直接可用

**不用改**：`pdfscan_ocr.py`、`group_pages.py`、`repair_mineru.py`、`make_batches.py`、
`apply_fixes.py`、`check_batches.py`、`loss_check.py`、`build.py`。

## provider.json 字段

| 字段 | 说明 |
|---|---|
| `id` / `name` / `vendor` | 标识与显示名 |
| `priority` | `--provider auto` 的尝试顺序，小的先试 |
| `mode` | `script`（脚本发起）或 `dsh-tool`（由 DSH 工具发起，只想登记产物） |
| `capabilities` | `formula` / `table` / `chart` / `page_images` / `bbox` / `formula_number` … |
| `cost_unit` | 计费口径：`page` / `file` / `char` |
| `max_file_mb` | 单文件上限（超过要切片） |
| `default_model` | 传给 parse 的默认模型（`{model}`） |
| `credentials` | 数组：`env`（环境变量名）、`secrets_file`（skill 根目录下的凭据文件名）、`label`、`where`（去哪拿） |
| `parse` / `adapt` | `{ "script": "tools/xxx.py", "args": [...] }` |

## 命令模板占位符

`{pdf}` `{result}` `{out}` `{first_page}` `{images_dir}` `{pages_dir}` `{model}` `{page_ranges}`

带问号的（`{model?}`、`{page_ranges?}`）是可选：值为空时，**连同它前面的 flag 一起丢掉**。

## 铁律

- 厂商差异只能死在 `adapt.py` 里（坐标系、页码噪声、页眉阈值……），不许泄漏到下游
- 凭据只从环境变量 / `.secrets.<id>` 读，**永不**写进日志、报告、SKILL.md
- 新适配器先过 `validate_content_list.py`，再进流程
