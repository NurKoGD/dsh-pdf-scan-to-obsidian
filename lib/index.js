// dsh-pdf-scan-to-obsidian —— 扫描版 PDF → Obsidian 笔记
//
// 这个插件只做四件事（识别本身由 skill 里的脚本发起，插件不参与）：
//   1. 把 assets/skills/pdf-scan-to-obsidian 投放到 <DSH_HOME>/skills/
//   2. 在 <DSH_HOME>/cache/pdfscan/ 建一个独立 venv 并装依赖（后台跑，带状态）
//   3. 把设置页里的 PaddleOCR Token 写进 skill 的 .secrets.paddleocr
//   4. 把解释器路径写到 skill 的 .runtime/python.txt，供 SKILL.md 引用
//
// 失败一律可见：状态写 <DSH_HOME>/cache/pdfscan/status.json，日志写 install.log。

import { spawn, spawnSync } from 'node:child_process'
import {
  chmodSync, cpSync, existsSync, mkdirSync, openSync, readFileSync, writeFileSync,
} from 'node:fs'
import os from 'node:os'
import { dirname, join, posix, win32 } from 'node:path'
import { fileURLToPath } from 'node:url'
import z from '@deepseek-ai/schemastery'

const PKG_ROOT = dirname(dirname(fileURLToPath(import.meta.url)))
const ASSET_SKILL = join(PKG_ROOT, 'assets', 'skills', 'pdf-scan-to-obsidian')
const SKILL_NAME = 'pdf-scan-to-obsidian'
const IS_WIN = process.platform === 'win32'
const INSTALL_STALE_MS = 45 * 60 * 1000
const PKG_VERSION = JSON.parse(readFileSync(join(PKG_ROOT, 'package.json'), 'utf8')).version || '0.0.0'

const DEFAULTS = {
  paddleocrToken: '',
  autoInstall: true,
  pipIndexUrl: 'https://pypi.tuna.tsinghua.edu.cn/simple',
  pythonPath: '',
  refreshSkillFiles: false,
}

export const name = 'pdf-scan-to-obsidian'

export const Config = z.object({
  paddleocrToken: z.string().default('')
    .description('PaddleOCR-VL 的 Access Token（AI Studio 账号页获取）。只写进 skill 的 .secrets.paddleocr。'),
  autoInstall: z.boolean().default(true)
    .description('首次加载时自动在后台建 Python 环境并安装 PyMuPDF + paddleocr（约 600MB，需联网）。'),
  pipIndexUrl: z.string()
    .default('https://pypi.tuna.tsinghua.edu.cn/simple')
    .description('pip 镜像源。直连 PyPI 在国内常超时，默认用清华镜像。'),
  pythonPath: z.string().default('')
    .description('建 venv 用的基础解释器。留空 = 自动（优先 DSH 自带的 Python，其次 PATH 上的 python3/python）。'),
  refreshSkillFiles: z.boolean().default(false)
    .description('把插件里的 skill 模板重新覆盖到 <DSH_HOME>/skills/。会丢弃你对 skill 文件的本地修改，只在需要升级模板时开。'),
})

// ---------------------------------------------------------------- 工具
function dshHome() {
  return process.env.DSH_HOME || join(os.homedir(), '.dsh')
}

function venvPython(venvDir) {
  return IS_WIN ? join(venvDir, 'Scripts', 'python.exe') : join(venvDir, 'bin', 'python3')
}

function readJson(path, fallback) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'))
  } catch {
    return fallback
  }
}

function writeJson(path, value) {
  try {
    mkdirSync(dirname(path), { recursive: true })
    writeFileSync(path, JSON.stringify(value, null, 2) + '\n', 'utf8')
  } catch {
    /* 状态写不进去不影响主流程 */
  }
}

function log(ctx, level, message) {
  const fn = ctx?.logger?.[level]
  if (typeof fn === 'function') fn.call(ctx.logger, message)
}

function probePython(command) {
  try {
    const r = spawnSync(command, ['-c', 'import sys;print(sys.version_info[0])'], {
      timeout: 15000, windowsHide: true, encoding: 'utf8',
    })
    return r.status === 0 && String(r.stdout || '').trim() === '3'
  } catch {
    return false
  }
}

function basePythonCandidates(config, home, platform, path) {
  const runtime = path.join(home, 'dsh-runtimes', 'dsh-primary-runtime', 'dependencies', 'python')
  const isWin = platform === 'win32'
  const candidates = []
  if (config.pythonPath) candidates.push(config.pythonPath)
  candidates.push(isWin ? path.join(runtime, 'python.exe') : path.join(runtime, 'bin', 'python3'))
  candidates.push(isWin ? 'python.exe' : 'python3', 'python')
  return candidates
}

// 纯逻辑：给定平台 + exists/probe，返回该用的解释器（或 null）。
// 单独导出是为了能对 win32 / darwin / linux 三条分支做单测（见 test/）。
export function resolveBasePython(options) {
  const {
    config = {}, home, platform = process.platform,
    exists = existsSync, probe = probePython,
  } = options
  const path = platform === 'win32' ? win32 : posix
  for (const candidate of basePythonCandidates(config, home, platform, path)) {
    if (candidate.includes(path.sep) || candidate.includes('/')) {
      if (exists(candidate)) return candidate
      continue
    }
    if (probe(candidate)) return candidate
  }
  return null
}

function findBasePython(config, home) {
  return resolveBasePython({ config, home })
}

// ---------------------------------------------------------------- skill 文件
// 本地版本记录：<skill>/.plugin-version.json
//   source: 'copy'    从插件模板复制（版本可信）
//   source: 'adopted' 目录本来就有、但没有版本记录 → 按当前插件版本登记（内容可能仍是旧版）
function skillVersionFile(skillDir) {
  return join(skillDir, '.plugin-version.json')
}

export function skillVersionInfo(home) {
  const rec = readJson(skillVersionFile(join(home, 'skills', SKILL_NAME)), null)
  return {
    local: (rec && rec.version) || '',
    source: (rec && rec.source) || '',
    adopted: Boolean(rec && rec.adopted),
    installedAt: (rec && rec.installedAt) || '',
  }
}

export function installSkillFiles(skillDir, ctx, config) {
  const versionFile = skillVersionFile(skillDir)
  const exists = existsSync(skillDir)

  if (!exists || config.refreshSkillFiles) {
    mkdirSync(skillDir, { recursive: true })
    cpSync(ASSET_SKILL, skillDir, { recursive: true, force: true })
    writeJson(versionFile, {
      version: PKG_VERSION, source: 'copy', installedAt: new Date().toISOString(),
    })
    log(ctx, 'info', exists
      ? `[pdfscan] 已按 refreshSkillFiles 覆盖 skill 文件 → ${skillDir}`
      : `[pdfscan] 已安装 skill v${PKG_VERSION} → ${skillDir}`)
    return
  }

  const rec = readJson(versionFile, null)
  if (!rec || !rec.version) {
    // 目录是手动装的/老版本插件装的：没有版本记录，补一份，让以后的版本比较有依据。
    // 内容不一定等于当前模板，所以标成 adopted，设置页会提示刷新。
    writeJson(versionFile, {
      version: PKG_VERSION,
      source: 'adopted',
      adopted: true,
      installedAt: new Date().toISOString(),
    })
    log(ctx, 'info', `[pdfscan] 本地 skill 没有版本记录，已按 v${PKG_VERSION} 登记（内容可能是旧版；`
      + '设置页里点「刷新」即可对齐）')
    return
  }

  if (rec.version !== PKG_VERSION) {
    log(ctx, 'info', `[pdfscan] skill 本地副本是 v${rec.version}，插件模板是 v${PKG_VERSION}；`
      + '设置页里点「刷新」即可更新（会丢弃本地修改）')
  }
}

function writeSecrets(skillDir, ctx, config) {
  const token = (config.paddleocrToken || '').trim()
  if (!token) return
  const file = join(skillDir, '.secrets.paddleocr')
  const content = `PADDLEOCR_ACCESS_TOKEN=${token}\n`
  try {
    if (existsSync(file) && readFileSync(file, 'utf8') === content) return
    mkdirSync(skillDir, { recursive: true })
    writeFileSync(file, content, 'utf8')
    if (!IS_WIN) {
      try { chmodSync(file, 0o600) } catch { /* 尽力而为 */ }
    }
    log(ctx, 'info', '[pdfscan] 已把 PaddleOCR Token 写入 skill 的 .secrets.paddleocr')
  } catch (error) {
    log(ctx, 'warn', `[pdfscan] 写凭据失败：${error?.message || error}`)
  }
}

// ---------------------------------------------------------------- 运行环境
function writeRuntimePointers(home, python) {
  const runtimeDir = join(home, 'skills', SKILL_NAME, '.runtime')
  try {
    mkdirSync(runtimeDir, { recursive: true })
    writeFileSync(join(runtimeDir, 'python.txt'), python + '\n', 'utf8')
    writeJson(join(runtimeDir, 'status.json'), {
      state: 'ready', python, updatedAt: new Date().toISOString(),
    })
  } catch {
    /* 下次加载再写 */
  }
}

function runCommand(command, args, logFd) {
  return new Promise((resolve) => {
    let child
    try {
      child = spawn(command, args, { stdio: ['ignore', logFd, logFd], windowsHide: true })
    } catch (error) {
      resolve({ ok: false, message: `启动失败：${error?.message || error}` })
      return
    }
    child.on('error', (error) => resolve({ ok: false, message: `执行失败：${error?.message || error}` }))
    child.on('exit', (code) => resolve(
      code === 0 ? { ok: true } : { ok: false, message: `pip/venv 退出码 ${code}` }))
  })
}

async function installEnvironment(home, ctx, config, basePython) {
  const runtimeDir = join(home, 'cache', 'pdfscan')
  const venvDir = join(runtimeDir, 'venv')
  const statusPath = join(runtimeDir, 'status.json')
  const logPath = join(runtimeDir, 'install.log')
  const py = venvPython(venvDir)
  mkdirSync(runtimeDir, { recursive: true })

  const steps = [
    { label: '创建 Python 虚拟环境', command: basePython, args: ['-m', 'venv', venvDir] },
    {
      label: '安装 PyMuPDF',
      command: py,
      args: ['-m', 'pip', 'install', '--disable-pip-version-check',
        '-i', config.pipIndexUrl, 'pymupdf<2'],
    },
    {
      label: '安装 PaddleOCR SDK（约 600MB，慢）',
      command: py,
      args: ['-m', 'pip', 'install', '--disable-pip-version-check',
        '-i', config.pipIndexUrl, 'paddleocr==3.7.0'],
    },
    { label: '自检', command: py, args: ['-c', 'import pymupdf, paddleocr; print("ok")'] },
  ]

  let logFd = 'ignore'
  try {
    logFd = openSync(logPath, 'a')
    writeFileSync(logFd, `\n===== ${new Date().toISOString()} =====\n`)
  } catch {
    logFd = 'ignore'
  }

  log(ctx, 'info', `[pdfscan] 开始安装 Python 环境（日志：${logPath}）`)

  for (let i = 0; i < steps.length; i += 1) {
    const step = steps[i]
    writeJson(statusPath, {
      state: 'installing', step: i + 1, total: steps.length,
      message: step.label, startedAt: new Date().toISOString(), logPath,
    })
    // eslint-disable-next-line no-await-in-loop
    const result = await runCommand(step.command, step.args, logFd)
    if (!result.ok) {
      writeJson(statusPath, {
        state: 'failed', step: i + 1, total: steps.length,
        message: `${step.label}失败：${result.message}`,
        failedAt: new Date().toISOString(), logPath,
      })
      log(ctx, 'warn', `[pdfscan] 环境安装失败：${step.label}（${result.message}），详见 ${logPath}`)
      return
    }
  }

  writeJson(statusPath, {
    state: 'ready', message: '环境就绪', readyAt: new Date().toISOString(), logPath, python: py,
  })
  writeRuntimePointers(home, py)
  log(ctx, 'info', '[pdfscan] Python 环境安装完成')
}

function ensureRuntime(home, ctx, config) {
  const runtimeDir = join(home, 'cache', 'pdfscan')
  const venvDir = join(runtimeDir, 'venv')
  const statusPath = join(runtimeDir, 'status.json')
  const py = venvPython(venvDir)
  const status = readJson(statusPath, { state: 'idle' })

  if (existsSync(py)) {
    writeRuntimePointers(home, py)
    if (status.state !== 'ready') {
      writeJson(statusPath, { ...status, state: 'ready', message: '环境就绪', python: py })
    }
    return
  }

  if (status.state === 'installing') {
    const started = Date.parse(status.startedAt || '') || 0
    if (Date.now() - started < INSTALL_STALE_MS) {
      log(ctx, 'info', '[pdfscan] 环境正在安装中，跳过重复安装')
      return
    }
  }

  if (!config.autoInstall) {
    log(ctx, 'info', '[pdfscan] autoInstall 关闭，跳过环境安装；'
      + `可手动把 venv 放到 ${venvDir}`)
    return
  }

  const basePython = findBasePython(config, home)
  if (!basePython) {
    writeJson(statusPath, {
      state: 'failed',
      message: '找不到可用的 Python 3：请在设置里填 pythonPath，或安装 Python 3.10+ 后重启 DSH。',
      failedAt: new Date().toISOString(),
    })
    log(ctx, 'warn', '[pdfscan] 找不到可用的 Python 3，无法安装环境')
    return
  }

  // 不 await：让安装跑在后台，apply 立刻返回
  installEnvironment(home, ctx, config, basePython).catch((error) => {
    writeJson(statusPath, {
      state: 'failed', message: String(error?.message || error),
      failedAt: new Date().toISOString(),
    })
  })
}

// ---------------------------------------------------------------- 设置持久化
// 设置页保存的值写到 <DSH_HOME>/cache/pdfscan/settings.json（文件优先于行配置），
// 这样不需要碰 profile 的 cordis.patch.yml，也不用等重启。
const SETTABLE = ['paddleocrToken', 'pipIndexUrl', 'autoInstall', 'pythonPath']

export function settingsPath(home) {
  return join(home, 'cache', 'pdfscan', 'settings.json')
}

export function mergeSettings(rowConfig, fileSettings) {
  const merged = { ...DEFAULTS, ...(rowConfig || {}) }
  for (const key of SETTABLE) {
    const value = fileSettings?.[key]
    if (value !== undefined && value !== null) merged[key] = value
  }
  return merged
}

function loadSettings(home, rowConfig) {
  return mergeSettings(rowConfig, readJson(settingsPath(home), {}))
}

function saveSettings(home, patch) {
  const current = readJson(settingsPath(home), {})
  const next = { ...current }
  for (const key of SETTABLE) {
    if (Object.prototype.hasOwnProperty.call(patch || {}, key)) next[key] = patch[key]
  }
  writeJson(settingsPath(home), next)
  return next
}

// ---------------------------------------------------------------- HTTP（设置页用）
function sendJson(res, code, obj) {
  res.writeHead(code, { 'content-type': 'application/json; charset=utf-8' })
  res.end(JSON.stringify(obj))
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = ''
    let done = false
    const finish = (v) => { if (!done) { done = true; resolve(v) } }
    req.on('data', (chunk) => {
      data += chunk
      if (data.length > 200_000) { data = ''; finish({}); req.destroy() }
    })
    req.on('end', () => { try { finish(JSON.parse(data || '{}')) } catch { finish({}) } })
    req.on('error', () => finish({}))
  })
}

// 只接受本机同源请求（设置页是浏览器发的，带 Host/Origin）
export function sameOriginOk(req) {
  try {
    const host = String(req.headers.host || '')
    if (!host) return true
    if (!/^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$/i.test(host)) return false
    const pick = String(req.headers.origin || req.headers.referer || '')
    if (!pick) return true
    try {
      const u = new URL(pick)
      const originAuthority = String(u.host || '').toLowerCase()
      const hostAuthority = String(host).toLowerCase()
      if (originAuthority && originAuthority === hostAuthority) return true
      const defaultPort = u.protocol === 'https:' ? '443' : '80'
      return (u.hostname + ':' + (u.port || defaultPort)).toLowerCase() === hostAuthority
    } catch {
      return false
    }
  } catch {
    return false
  }
}

function fenceReject(ctx, req, res) {
  let conn = null
  try { conn = typeof ctx.get === 'function' ? ctx.get('connection') : null } catch { conn = null }
  if (!conn || typeof conn.requestRejection !== 'function') return false
  try {
    const rejection = conn.requestRejection({ headers: req.headers })
    if (rejection === undefined) return false
    res.statusCode = typeof rejection === 'number' ? rejection : 403
    try { res.end() } catch { /* 忽略 */ }
    return true
  } catch {
    res.statusCode = 403
    try { res.end() } catch { /* 忽略 */ }
    return true
  }
}

// token 可能在三个地方：设置页写的 settings.json、行配置、或 skill 里的 .secrets.paddleocr
// （后者是手动安装/历史遗留的常见情况）。界面上的「已配置」必须把三种都算上。
export function effectiveToken(home, settings) {
  const fromSettings = String(settings?.paddleocrToken || '').trim()
  if (fromSettings) return fromSettings
  const file = join(home, 'skills', SKILL_NAME, '.secrets.paddleocr')
  if (!existsSync(file)) return ''
  try {
    const m = /^\s*PADDLEOCR_ACCESS_TOKEN\s*=\s*(\S+)/m.exec(readFileSync(file, 'utf8'))
    return m ? m[1].trim() : ''
  } catch {
    return ''
  }
}

export function tokenConfigured(home, settings) {
  return Boolean(effectiveToken(home, settings))
}

function publicState(home, settings) {
  const runtimeDir = join(home, 'cache', 'pdfscan')
  const status = readJson(join(runtimeDir, 'status.json'), { state: 'idle' })
  const py = venvPython(join(runtimeDir, 'venv'))
  const token = effectiveToken(home, settings)
  const sv = skillVersionInfo(home)
  return {
    ok: true,
    skillDir: join(home, 'skills', SKILL_NAME),
    python: existsSync(py) ? py : '',
    runtime: status,
    // 设置页据此显示「skill 模板 vX · 本地 vY · 需刷新」，并提供一键刷新
    skill: {
      plugin: PKG_VERSION,
      local: sv.local,
      adopted: sv.adopted,
      needsRefresh: !sv.local || sv.adopted || sv.local !== PKG_VERSION,
    },
    config: {
      hasToken: Boolean(token),
      // 只回末 4 位：够用户确认「粘的是不是那一串」，又不至于把整串暴露给页面
      tokenTail: token ? token.slice(-4) : '',
      tokenLength: token ? token.length : 0,
      pipIndexUrl: settings.pipIndexUrl,
      autoInstall: Boolean(settings.autoInstall),
      pythonPath: settings.pythonPath || '',
    },
  }
}

// 导出仅为可测试：设置页的 /api/pdfscan 路由（见 test/http.test.mjs）
export function registerRoutes(ctx, home, skillDir) {
  const register = ctx?.webServer?.register
  if (typeof register !== 'function') {
    log(ctx, 'info', '[pdfscan] 没有 webServer 服务，设置页接口未挂载（只影响界面，不影响识别）')
    return
  }

  ctx.effect(() => register.call(ctx.webServer, {
    kind: 'prefix',
    path: '/api/pdfscan',
    handler: async (req, res) => {
      if (fenceReject(ctx, req, res)) return
      if (!sameOriginOk(req)) {
        try { sendJson(res, 403, { ok: false, error: '只接受本机同源请求' }) } catch { /* 忽略 */ }
        return
      }
      const url = new URL(req.url || '/', 'http://127.0.0.1')
      const path = url.pathname
      try {
        if (req.method === 'GET' && path === '/api/pdfscan/state') {
          const settings = loadSettings(home, ctx.fiber?.entry?.config)
          return sendJson(res, 200, publicState(home, settings))
        }

        if (req.method === 'POST' && path === '/api/pdfscan/config') {
          const body = await readBody(req)
          const patch = {}
          if (Object.prototype.hasOwnProperty.call(body, 'paddleocrToken')) {
            patch.paddleocrToken = String(body.paddleocrToken || '').trim()
          }
          if (Object.prototype.hasOwnProperty.call(body, 'pipIndexUrl')) {
            patch.pipIndexUrl = String(body.pipIndexUrl || '').trim() || DEFAULTS.pipIndexUrl
          }
          if (Object.prototype.hasOwnProperty.call(body, 'autoInstall')) {
            patch.autoInstall = Boolean(body.autoInstall)
          }
          saveSettings(home, patch)
          const settings = loadSettings(home, ctx.fiber?.entry?.config)
          writeSecrets(skillDir, ctx, settings)
          try { ensureRuntime(home, ctx, settings) } catch { /* 状态写在 status.json 里 */ }
          log(ctx, 'info', '[pdfscan] 设置已从设置页更新')
          return sendJson(res, 200, publicState(home, settings))
        }

        if (req.method === 'POST' && path === '/api/pdfscan/refresh-skill') {
          const settings = loadSettings(home, ctx.fiber?.entry?.config)
          try {
            installSkillFiles(skillDir, ctx, { ...settings, refreshSkillFiles: true })
          } catch (error) {
            log(ctx, 'warn', `[pdfscan] 刷新 skill 失败：${error?.message || error}`)
          }
          return sendJson(res, 200, publicState(home, settings))
        }

        if (req.method === 'POST' && path === '/api/pdfscan/retry') {
          const settings = loadSettings(home, ctx.fiber?.entry?.config)
          const runtimeDir = join(home, 'cache', 'pdfscan')
          const statusPath = join(runtimeDir, 'status.json')
          if (!existsSync(venvPython(join(runtimeDir, 'venv')))) {
            writeJson(statusPath, { state: 'idle', message: '等待重试' })
            try { ensureRuntime(home, ctx, settings) } catch { /* 下面回状态 */ }
          }
          return sendJson(res, 200, publicState(home, settings))
        }

        return sendJson(res, 404, { ok: false, error: 'not found' })
      } catch (error) {
        return sendJson(res, 500, { ok: false, error: String(error?.message || error) })
      }
    },
  }), 'pdfscan: /api/pdfscan 路由')
}

// ---------------------------------------------------------------- entry
// webServer 必需（设置页的 /api/pdfscan 路由挂在它上面）。Cordis 的 inject 只认数组，
// 写 { required, optional } 会被当成"要等 required 和 optional 两个服务"，插件永远 pending。
export const inject = ['webServer']

export function apply(ctx, config) {
  const home = dshHome()
  const skillDir = join(home, 'skills', SKILL_NAME)
  const settings = loadSettings(home, config)

  try {
    installSkillFiles(skillDir, ctx, settings)
  } catch (error) {
    log(ctx, 'warn', `[pdfscan] 投放 skill 失败：${error?.message || error}`)
  }
  writeSecrets(skillDir, ctx, settings)
  try {
    ensureRuntime(home, ctx, settings)
  } catch (error) {
    log(ctx, 'warn', `[pdfscan] 环境检查失败：${error?.message || error}`)
  }
  try {
    registerRoutes(ctx, home, skillDir)
  } catch (error) {
    log(ctx, 'warn', `[pdfscan] 设置页接口挂载失败：${error?.message || error}`)
  }
}
