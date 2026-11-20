// 设置合并逻辑的单测：设置页写文件，文件优先于行配置；未写的键不覆盖。
import assert from 'node:assert/strict'
import { test } from 'node:test'

import { mergeSettings, settingsPath, sameOriginOk } from '../lib/index.js'

test('没有文件设置时，全部来自行配置（含默认值）', () => {
  const merged = mergeSettings({ autoInstall: false }, {})
  assert.equal(merged.autoInstall, false)
  assert.equal(merged.pipIndexUrl, 'https://pypi.tuna.tsinghua.edu.cn/simple')
  assert.equal(merged.paddleocrToken, '')
})

test('文件里的键覆盖行配置', () => {
  const merged = mergeSettings(
    { autoInstall: true, pipIndexUrl: 'https://row/' },
    { autoInstall: false, pipIndexUrl: 'https://file/', paddleocrToken: 'T' })
  assert.equal(merged.autoInstall, false)
  assert.equal(merged.pipIndexUrl, 'https://file/')
  assert.equal(merged.paddleocrToken, 'T')
})

test('文件里没写的键保留行配置，不被默认值冲掉', () => {
  const merged = mergeSettings({ paddleocrToken: 'FROM-ROW' }, { autoInstall: false })
  assert.equal(merged.paddleocrToken, 'FROM-ROW')
  assert.equal(merged.autoInstall, false)
})

test('null / undefined 不覆盖（避免把配置写成空）', () => {
  const merged = mergeSettings({ paddleocrToken: 'X' }, { paddleocrToken: null })
  assert.equal(merged.paddleocrToken, 'X')
})

test('未知键被忽略', () => {
  const merged = mergeSettings({}, { nope: 1 })
  assert.equal(Object.prototype.hasOwnProperty.call(merged, 'nope'), false)
})

test('settingsPath 落在 cache/pdfscan 下', () => {
  const p = settingsPath('C:\\Users\\x\\.dsh')
  assert.ok(p.endsWith('cache\\pdfscan\\settings.json') || p.endsWith('cache/pdfscan/settings.json'), p)
})

test('sameOriginOk：本机同源放行，外部 Host 拒绝', () => {
  assert.equal(sameOriginOk({ headers: {} }), true)
  assert.equal(sameOriginOk({ headers: { host: '127.0.0.1:62571' } }), true)
  assert.equal(sameOriginOk({
    headers: { host: '127.0.0.1:62571', origin: 'http://127.0.0.1:62571' },
  }), true)
  assert.equal(sameOriginOk({ headers: { host: 'evil.example.com' } }), false)
  assert.equal(sameOriginOk({
    headers: { host: '127.0.0.1:62571', origin: 'http://127.0.0.1:1234' },
  }), false)
})
