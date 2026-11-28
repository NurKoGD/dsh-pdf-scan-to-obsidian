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

## 2. 发版 7 步（Windows / PowerShell）

```powershell
cd E:\GAODUAN\DeepSeekChat\pdf-scan-to-obsidian-plugin

# ① 自检：语法 + 单测（必须全绿）
node --check lib/index.js
node --check client.js
node --test test/

# ② 升版本号（手工改 package.json 的 version；或让对方改）

# ③ 在 CHANGELOG.md 顶部加一节，写清「改了什么、用户要不要做什么」

# ④ 提交
git add -A
git commit -m "chore(release): 0.4.3"

# ⑤ 打 tag（轻量 tag 即可）
git tag v0.4.3

# ⑥ 推分支 + 推 tag —— GitHub Desktop 只推分支，tag 必须单独推
git push origin main
git push origin --tags

# ⑦ 发布到 npm（这样用户才能在插件列表里点「更新」）
npm publish --access public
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

## 5. 发布到 npm（推荐，用户才能「一键更新」）

只从 GitHub / 本地目录装的插件，插件页**没有更新按钮**（git 源只有在记录成完整 commit 时才可更新）。
从 npm 装的版本，插件页会读 `pnpm view` 的版本列表并显示「更新」。

首次配置（只做一次）：

```powershell
npm login                 # 浏览器/终端登录，邮箱必须已验证
npm publish --access public
```

之后每版：

```powershell
# 版本号已在 package.json 里升好
npm publish --access public
# 发布前会自动跑一次 node --test（package.json 的 prepublishOnly）
```

注意：

- **同一版本号不能重复发布**：改了代码没升版本，`npm publish` 会报 `EPUBLISHCONFLICT`。
- 包名 `dsh-pdf-scan-to-obsidian`（无 scope）。0.4.3 起已移除 `private: true`，否则 `npm publish` 会被拒。
- 没有写 `engines.dsh`：当前 DSH 是 `0.2.2-rc.5`，写成 `>=0.2.2` 会把它自己判为不兼容（semver 里 rc < 正式版）。
- 发布后到 `https://www.npmjs.com/package/dsh-pdf-scan-to-obsidian` 确认版本、README、`files` 清单。

## 6.（可选）建 Release

网页 → `https://github.com/NurKoGD/dsh-pdf-scan-to-obsidian/releases/new`

- **Tag**：选 `v0.4.3`（已存在）
- **Title**：`v0.4.3 — 一句话`
- **描述**：把 CHANGELOG 对应那节粘进去
- 如果这一版动了 `assets/skills/`，务必写一句：
  **「升级后请到 设置 → PDF 转 Obsidian → Skill 模板 点「刷新」」**

## 7.（可选）上传可一键安装的 tgz

```powershell
pnpm pack --pack-destination dist
# dist/dsh-pdf-scan-to-obsidian-0.5.0.tgz → 拖进 Release 的附件
```

别人即可在 profile 的 `dependencies` 里填这个下载地址安装（与 `dsh-bili-scroll` 的装法相同）。

---

## 8. 发版前检查清单

- [ ] `node --test test/` 全绿（当前 31 项）
- [ ] `package.json` version、`CHANGELOG.md`、tag 名**三者一致**
- [ ] 改了 skill 模板（`assets/skills/**`）→ 确认这是**源**，不是 `~/.dsh/skills/` 的投放副本
- [ ] 改了 `files` 数组 → 确认 `lib / client.js / assets / locale / cordis.patch.yml / icon.svg` 都在其中
- [ ] `locale/*.json` 合法 JSON、没有 `meta.detail`（本插件不发预览图，详情页回退 README）
- [ ] CHANGELOG 里写了「用户需要做什么」（刷新 skill / 重启 DSH / 无需操作）
- [ ] tag 已推上去：`git ls-remote --tags origin`
- [ ] `npm publish --access public` 成功，`npm view dsh-pdf-scan-to-obsidian version` 等于新版本

---

## 9. 常见坑

| 现象 | 原因 / 处理 |
|---|---|
| 网页上看不到版本 | tag 没推：`git push origin --tags` |
| 插件显示版本 0.4.2，Release 却是 0.4.3 | `package.json` 的 version 和 tag 不一致 |
| 用户升级后 skill 还是旧的 | 改了 `assets/skills/`，用户需要点一次「刷新」（设置页会提示） |
| 打包后插件图标变默认 | `files` 里漏了 `icon.svg` |
| 详情页显示 README 而不是自定义文档 | 正常：本插件不发 `docs/DETAIL.md`，规范允许回退 README |
| 插件页没有「更新」按钮 | 装的是 git / 本地目录源；从 npm 装的才有（`update: registry`） |
| `npm publish` 报 `EPUBLISHCONFLICT` | 版本号没升，同一版本不能发两次 |

---

## 10. 回滚

- 看旧代码：`git checkout v0.4.1`（看完 `git switch main` 回来）
- 用户装回旧版：在 profile 里把依赖改成旧 tag / 旧 tgz，再让插件刷新 skill
- 已经推上去的 tag **不要删除后重用**：删了再打同名 tag，别人本地会冲突；确实要删用
  `git push origin :refs/tags/v0.4.3` 并同步通知用户

## 11. 附：用 GitHub Actions 自动发布（Trusted Publishing）

npm 从 2027-01 起不允许 token 直接发布，官方推荐的方式是 **Trusted Publishing（OIDC）**：
由 GitHub Actions 用 OIDC 证明「这次发布来自本仓库的这个 workflow」，npm 据此放行，**全程不需要 token**。

### 前提（很重要）

**包必须已经存在于 npm 上**，才能在 npm 网页里给它配置 trusted publisher。
所以顺序是：**先用 token 发一次 0.4.3 → 再配置 OIDC → 之后都走 Actions**。

### 步骤 1：npm 网页配置 trusted publisher

1. 打开 `https://www.npmjs.com/package/dsh-pdf-scan-to-obsidian` → **Settings**
2. 找到 **Trusted publishing**（或 *Publishing access*）→ **Add trusted publisher** → 选 **GitHub Actions**
3. 填：

   | 字段 | 值 |
   |---|---|
   | Owner | `NurKoGD` |
   | Repository | `dsh-pdf-scan-to-obsidian` |
   | Workflow filename | `publish.yml`（**必须与 `.github/workflows/publish.yml` 同名**） |
   | Environment | 留空（除非你在 workflow 里用了 `environment:`） |

### 步骤 2：仓库里的 workflow（已就绪）

`.github/workflows/publish.yml`，触发条件是推送 `v*` tag：
校验 tag 与 `package.json` 版本一致 → 安装依赖 → 跑单测 → `npm publish --access public --provenance`。

关键点都在里面：

- `permissions: id-token: write`（OIDC 必需）
- **不要**设置 `NODE_AUTH_TOKEN`
- 先升级 npm（Trusted Publishing 需要 npm ≥ 11.5.1）
- `package.json` 的 `repository` 必须指向本仓库（已满足）

### 步骤 3：发布

```powershell
git tag v0.5.0
git push origin v0.5.0
```

然后看 GitHub → **Actions → Publish to npm** 是否成功；成功后 npm 包页会出现 **Provenance** 标记。

### 注意

- 只支持 **GitHub-hosted runner**（自托管不行）
- 同一版本号不能重复发布：每次必须先升 `package.json` 版本再打 tag
- workflow 在 tag 推送时运行，**不要**同时用 token 手动再发一次，否则第二个会因为版本冲突失败
- 仓库必须是公开的（`--provenance` 要求 public repo；私有仓库请去掉 `--provenance`）
