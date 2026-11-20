// 「当前生效的 token」判定：设置页 / 行配置优先，其次 skill 的 .secrets.paddleocr。
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

import { effectiveToken, tokenConfigured } from '../lib/index.js'

function tempHome() {
  return mkdtempSync(join(tmpdir(), 'pdfscan-token-'))
}

function writeSecrets(home, content) {
  const dir = join(home, 'skills', 'pdf-scan-to-obsidian')
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, '.secrets.paddleocr'), content, 'utf8')
}

test('都没有时，token 为空、未配置', () => {
  const home = tempHome()
  assert.equal(effectiveToken(home, {}), '')
  assert.equal(tokenConfigured(home, {}), false)
  rmSync(home, { recursive: true, force: true })
})

test('设置页/行配置里有 token 时优先', () => {
  const home = tempHome()
  writeSecrets(home, 'PADDLEOCR_ACCESS_TOKEN=FROM-FILE\n')
  assert.equal(effectiveToken(home, { paddleocrToken: 'FROM-SETTINGS' }), 'FROM-SETTINGS')
  rmSync(home, { recursive: true, force: true })
})

test('只有 .secrets.paddleocr 时读文件（历史遗留场景）', () => {
  const home = tempHome()
  writeSecrets(home, 'PADDLEOCR_ACCESS_TOKEN=abc123\n')
  assert.equal(effectiveToken(home, {}), 'abc123')
  assert.equal(tokenConfigured(home, {}), true)
  rmSync(home, { recursive: true, force: true })
})

test('空值 / 注释行不算已配置', () => {
  const home = tempHome()
  writeSecrets(home, '# 还没填\nPADDLEOCR_ACCESS_TOKEN=\n')
  assert.equal(tokenConfigured(home, {}), false)
  rmSync(home, { recursive: true, force: true })
})

test('末 4 位可用于界面提示', () => {
  const home = tempHome()
  writeSecrets(home, 'PADDLEOCR_ACCESS_TOKEN=c4c599800a6b47af2e2dd916c6da32990bc3aacc\n')
  const token = effectiveToken(home, {})
  assert.equal(token.slice(-4), 'aacc')
  assert.equal(token.length, 40)
  rmSync(home, { recursive: true, force: true })
})
