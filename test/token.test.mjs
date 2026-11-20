// 「Token 是否已配置」的判定：设置页/行配置/.secrets 三处任一有值即为已配置。
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

import { tokenConfigured } from '../lib/index.js'

function tempHome() {
  return mkdtempSync(join(tmpdir(), 'pdfscan-token-'))
}

function writeSecrets(home, content) {
  const dir = join(home, 'skills', 'pdf-scan-to-obsidian')
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, '.secrets.paddleocr'), content, 'utf8')
}

test('都没有时为 false', () => {
  const home = tempHome()
  assert.equal(tokenConfigured(home, {}), false)
  rmSync(home, { recursive: true, force: true })
})

test('设置页/行配置里有 token 即为 true', () => {
  const home = tempHome()
  assert.equal(tokenConfigured(home, { paddleocrToken: 'T' }), true)
  rmSync(home, { recursive: true, force: true })
})

test('只有 skill 的 .secrets.paddleocr 有 token 也算已配置', () => {
  const home = tempHome()
  writeSecrets(home, 'PADDLEOCR_ACCESS_TOKEN=abc\n')
  assert.equal(tokenConfigured(home, {}), true)
  rmSync(home, { recursive: true, force: true })
})

test('空值 / 注释行不算已配置', () => {
  const home = tempHome()
  writeSecrets(home, '# 还没填\nPADDLEOCR_ACCESS_TOKEN=\n')
  assert.equal(tokenConfigured(home, {}), false)
  rmSync(home, { recursive: true, force: true })
})
