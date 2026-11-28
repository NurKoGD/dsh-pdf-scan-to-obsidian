# 发版流程（RELEASING）

本仓库是一个 DSH 插件 bundle。发版 = **升版本号 → 提交 → 打 tag → 推 tag →（可选）建 Release**。
不发版也能用；tag/Release 只决定「用户能不能看出这是哪一版、能不能回滚」。

---

## 1. 版本号怎么定

版本号写在 `package.json` 的 `version`，tag 名 = `v` + 同一个数字（`0.4.2` ↔ `v0.4.2`）。**两边必须一致。**

| 这次改了什么 | 怎么动 | 例子 |
|---|---|---|
| 修 bug、改文案、改打包细节（`files`、locale、README） | 末位 +1 | 0.4.1 → 0.4.2 |
| 加新功能（新界面、新类型、skill 模板有实质变化） | 中间位 +1，末位归零 | 0.4.2 → 0.5.0 |
| 不兼容（字段契约变、删配置项、改 skill 目录结构） | 第一位 +1 | 0.5.0 → 1.0.0 |

判断不了就一律 **+0.0.1**。

> 版本号不是自动推断的：它表达「这次改动的性质」，必须由人（或替你改的 agent）判断一次。

---

## 2. 发版 6 步（Windows / PowerShell）

```powershell
cd E:\GAODUAN\DeepSeekChat\pdf-scan-to-obsidian-plugin

# ① 自检：语法 + 单测（必须全绿）
node --check lib/index.js
node --check client.js
node --test test/

# ② 升版本号（手工改 package.json 的 version；或让对方改）

# ③ 在 CHANGELOG.md 顶部加一节，写清「改了什么、用户要不要做什么」
#    例：## 0.4.3

# ④ 提交
git add -A
git commit -m "chore(release): 0.4.3"

# ⑤ 打 tag（轻量 tag 即可）
git tag v0.4.3

# ⑥ 推分支 + 推 tag —— GitHub Desktop 只推分支，tag 必须单独推
git push origin main
git push origin --tags
```

只想推一个 tag：`git push origin v0.4.3`。

---

## 3. 在 GitHub Desktop 里怎么做同一件事

| 步骤 | 位置 |
|---|---|
| 提交 | 左下角填 Summary → **Commit to main** → 顶部 **Push origin** |
| 开终端推 tag | 菜单 **Repository → Open in Command Prompt**（Windows；macOS 叫 Open in Terminal）<br>没有这一项时：**Repository → Show in Explorer** → 地址栏输入 `powershell` 回车 |
| 快捷键 | `Ctrl` + `` ` ``（反引号） |

然后在终端里 `git push origin --tags`。

> **GitHub Desktop 永远不推 tag**——这是它的设计，不是没找到按钮。

---

## 4.（可选）建 Release

网页 → `https://github.com/NurKoGD/dsh-pdf-scan-to-obsidian/releases/new`

- **Tag**：选 `v0.4.3`（已存在）
- **Title**：`v0.4.3 — 一句话`
- **描述**：把 CHANGELOG 对应那节粘进去
- 如果这一版动了 `assets/skills/`，务必写一句：
  **「升级后请到 设置 → PDF 转 Obsidian → Skill 模板 点「刷新」」**

## 5.（可选）上传可一键安装的 tgz

```powershell
pnpm pack --pack-destination dist
# dist/dsh-pdf-scan-to-obsidian-0.5.0.tgz → 拖进 Release 的附件
```

别人即可在 profile 的 `dependencies` 里填这个下载地址安装（与 `dsh-bili-scroll` 的装法相同）。

---

## 6. 发版前检查清单

- [ ] `node --test test/` 全绿（当前 31 项）
- [ ] `package.json` version、`CHANGELOG.md`、tag 名**三者一致**
- [ ] 改了 skill 模板（`assets/skills/**`）→ 确认这是**源**，不是 `~/.dsh/skills/` 的投放副本
- [ ] 改了 `files` 数组 → 确认 `lib / client.js / assets / locale / cordis.patch.yml / icon.svg` 都在其中
- [ ] `locale/*.json` 合法 JSON、没有 `meta.detail`（本插件不发预览图，详情页回退 README）
- [ ] CHANGELOG 里写了「用户需要做什么」（刷新 skill / 重启 DSH / 无需操作）
- [ ] tag 已推上去：`git ls-remote --tags origin`

---

## 7. 常见坑

| 现象 | 原因 / 处理 |
|---|---|
| 网页上看不到版本 | tag 没推：`git push origin --tags` |
| 插件显示版本 0.4.2，Release 却是 0.4.3 | `package.json` 的 version 和 tag 不一致 |
| 用户升级后 skill 还是旧的 | 改了 `assets/skills/`，用户需要点一次「刷新」（设置页会提示） |
| 打包后插件图标变默认 | `files` 里漏了 `icon.svg` |
| 详情页显示 README 而不是自定义文档 | 正常：本插件不发 `docs/DETAIL.md`，规范允许回退 README |

---

## 8. 回滚

- 看旧代码：`git checkout v0.4.1`（看完 `git switch main` 回来）
- 用户装回旧版：在 profile 里把依赖改成旧 tag / 旧 tgz，再让插件刷新 skill
- 已经推上去的 tag **不要删除后重用**：删了再打同名 tag，别人本地会冲突；确实要删用
  `git push origin :refs/tags/v0.4.3` 并同步通知用户
