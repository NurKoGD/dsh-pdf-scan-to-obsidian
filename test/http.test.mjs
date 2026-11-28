// 设置页 HTTP 接口的单测：不启服务器、不用浏览器，直接喂 req/res 给 handler。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { Readable } from 'node:stream'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

import { installSkillFiles, registerRoutes, skillVersionInfo } from '../lib/index.js'

const PKG_VERSION = JSON.parse(
  readFileSync(new URL('../package.json', import.meta.url), 'utf8'),
).version

function makeCtx() {
  let captured = null
  const ctx = {
    webServer: {
      register(options) {
        captured = options
        return () => { captured = null }
      },
    },
    effect(fn) { return fn() },
    get() { return null },
    fiber: { entry: { config: {} } },
    logger: { info() {}, warn() {} },
  }
  return { ctx, handle: () => captured && captured.handler }
}

function fakeReq(method, url, body, headers = { host: '127.0.0.1:62571' }) {
  const stream = Readable.from(body ? [Buffer.from(JSON.stringify(body), 'utf8')] : [])
  stream.method = method
  stream.url = url
  stream.headers = headers
  return stream
}

function fakeRes() {
  const out = { code: 0, headers: null, body: '' }
  return {
    out,
    writeHead(code, headers) { out.code = code; out.headers = headers },
    end(chunk) { if (chunk) out.body += chunk },
    get json() { return out.body ? JSON.parse(out.body) : null },
  }
}

test('注册了 /api/pdfscan 前缀路由', () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, join(home, 'skills', 'pdf-scan-to-obsidian'))
  assert.ok(handle(), '没有注册 handler')
  rmSync(home, { recursive: true, force: true })
})

test('GET /state 返回配置与环境状态', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, join(home, 'skills', 'pdf-scan-to-obsidian'))
  const res = fakeRes()
  await handle()(fakeReq('GET', '/api/pdfscan/state'), res)
  assert.equal(res.out.code, 200)
  assert.equal(res.json.ok, true)
  assert.equal(typeof res.json.config.hasToken, 'boolean')
  assert.equal(res.json.runtime.state, 'idle')
  assert.ok(res.json.skillDir.endsWith('pdf-scan-to-obsidian'))
  rmSync(home, { recursive: true, force: true })
})

test('POST /config 落盘 settings.json 并回报 hasToken', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const skillDir = join(home, 'skills', 'pdf-scan-to-obsidian')
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, skillDir)
  const res = fakeRes()
  await handle()(fakeReq('POST', '/api/pdfscan/config', {
    paddleocrToken: 'abc123', autoInstall: false, pipIndexUrl: 'https://mirror/',
  }), res)
  assert.equal(res.out.code, 200)
  assert.equal(res.json.config.hasToken, true)
  assert.equal(res.json.config.autoInstall, false)

  const saved = JSON.parse(readFileSync(join(home, 'cache', 'pdfscan', 'settings.json'), 'utf8'))
  assert.equal(saved.paddleocrToken, 'abc123')
  assert.equal(saved.pipIndexUrl, 'https://mirror/')

  // token 也应该写进 skill 的 .secrets.paddleocr
  const secrets = readFileSync(join(skillDir, '.secrets.paddleocr'), 'utf8')
  assert.ok(secrets.includes('abc123'))

  // 响应体里绝不回显 token
  assert.equal(res.out.body.includes('abc123'), false)
  rmSync(home, { recursive: true, force: true })
})

test('未知路径返回 404', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, join(home, 'skills', 'pdf-scan-to-obsidian'))
  const res = fakeRes()
  await handle()(fakeReq('GET', '/api/pdfscan/nope'), res)
  assert.equal(res.out.code, 404)
  assert.equal(res.json.ok, false)
  rmSync(home, { recursive: true, force: true })
})

test('非本机 Host 被拒绝（403）', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, join(home, 'skills', 'pdf-scan-to-obsidian'))
  const res = fakeRes()
  await handle()(fakeReq('GET', '/api/pdfscan/state', null, { host: 'evil.example.com' }), res)
  assert.equal(res.out.code, 403)
  rmSync(home, { recursive: true, force: true })
})

test('GET /state 带 skill 版本信息（本地没有记录 → 需刷新）', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, join(home, 'skills', 'pdf-scan-to-obsidian'))
  const res = fakeRes()
  await handle()(fakeReq('GET', '/api/pdfscan/state'), res)
  assert.equal(res.json.skill.plugin, PKG_VERSION)
  assert.equal(res.json.skill.local, '')
  assert.equal(res.json.skill.needsRefresh, true, '本地没有版本记录时应提示刷新')
  rmSync(home, { recursive: true, force: true })
})

test('POST /refresh-skill 复制模板并写版本记录', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const skillDir = join(home, 'skills', 'pdf-scan-to-obsidian')
  const { ctx, handle } = makeCtx()
  registerRoutes(ctx, home, skillDir)
  const res = fakeRes()
  await handle()(fakeReq('POST', '/api/pdfscan/refresh-skill', {}), res)
  assert.equal(res.out.code, 200)
  assert.equal(res.json.skill.local, PKG_VERSION)
  assert.equal(res.json.skill.needsRefresh, false)
  assert.ok(existsSync(join(skillDir, 'SKILL.md')), '模板文件没复制过去')
  assert.ok(existsSync(join(skillDir, 'types', 'math-textbook', 'type.json')), 'types 没复制过去')
  const rec = JSON.parse(readFileSync(join(skillDir, '.plugin-version.json'), 'utf8'))
  assert.equal(rec.version, PKG_VERSION)
  assert.equal(rec.source, 'copy')
  rmSync(home, { recursive: true, force: true })
})

test('已有 skill 目录但没有版本记录：登记为 adopted（内容可能旧），仍提示刷新', async () => {
  const home = mkdtempSync(join(tmpdir(), 'pdfscan-http-'))
  const skillDir = join(home, 'skills', 'pdf-scan-to-obsidian')
  mkdirSync(skillDir, { recursive: true })
  writeFileSync(join(skillDir, 'SKILL.md'), '# 旧副本\n', 'utf8')
  const { ctx, handle } = makeCtx()
  installSkillFiles(skillDir, ctx, { refreshSkillFiles: false })

  const info = skillVersionInfo(home)
  assert.equal(info.local, PKG_VERSION)
  assert.equal(info.adopted, true)
  // 旧内容不能被覆盖
  assert.equal(readFileSync(join(skillDir, 'SKILL.md'), 'utf8'), '# 旧副本\n')

  registerRoutes(ctx, home, skillDir)
  const res = fakeRes()
  await handle()(fakeReq('GET', '/api/pdfscan/state'), res)
  assert.equal(res.json.skill.needsRefresh, true, '登记来的版本应当仍提示刷新')
  rmSync(home, { recursive: true, force: true })
})
