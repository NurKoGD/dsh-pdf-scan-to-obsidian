// 解释器发现逻辑的单测：覆盖 win32 / darwin / linux 三条分支。
// 真机只验证过 Windows；这里用注入的 exists/probe 把另外两条分支的逻辑也钉住。
import assert from 'node:assert/strict'
import { test } from 'node:test'

import { resolveBasePython } from '../lib/index.js'

const HOME_WIN = 'C:\\Users\\someone\\.dsh'
const HOME_POSIX = '/home/someone/.dsh'

function fakeFs(existing, runnable) {
  const exists = (p) => existing.includes(p)
  const probe = (name) => runnable.includes(name)
  return { exists, probe }
}

test('win32：优先用 DSH 自带的 python.exe', () => {
  const runtime = 'C:\\Users\\someone\\.dsh\\dsh-runtimes\\dsh-primary-runtime\\dependencies\\python\\python.exe'
  const { exists, probe } = fakeFs([runtime], ['python.exe', 'python'])
  assert.equal(
    resolveBasePython({ config: {}, home: HOME_WIN, platform: 'win32', exists, probe }),
    runtime)
})

test('darwin / linux：优先用 runtime/bin/python3', () => {
  for (const platform of ['darwin', 'linux']) {
    const runtime = '/home/someone/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3'
    const { exists, probe } = fakeFs([runtime], [])
    assert.equal(
      resolveBasePython({ config: {}, home: HOME_POSIX, platform, exists, probe }),
      runtime, platform)
  }
})

test('显式 pythonPath 优先于自带 Python', () => {
  const custom = '/opt/py/bin/python3'
  const runtime = '/home/someone/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3'
  const { exists, probe } = fakeFs([custom, runtime], [])
  assert.equal(
    resolveBasePython({
      config: { pythonPath: custom }, home: HOME_POSIX, platform: 'linux', exists, probe,
    }),
    custom)
})

test('pythonPath 指向不存在的路径时被跳过，继续找下一个', () => {
  const runtime = '/home/someone/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3'
  const { exists, probe } = fakeFs([runtime], [])
  assert.equal(
    resolveBasePython({
      config: { pythonPath: '/nope/python3' }, home: HOME_POSIX, platform: 'linux', exists, probe,
    }),
    runtime)
})

test('自带 Python 不存在时回落到 PATH 上的 python3（靠 probe）', () => {
  const { exists, probe } = fakeFs([], ['python3'])
  assert.equal(
    resolveBasePython({ config: {}, home: HOME_POSIX, platform: 'linux', exists, probe }),
    'python3')
})

test('python3 不可用但 python 可用时用 python', () => {
  const { exists, probe } = fakeFs([], ['python'])
  assert.equal(
    resolveBasePython({ config: {}, home: HOME_WIN, platform: 'win32', exists, probe }),
    'python')
})

test('一个都没有时返回 null（不抛异常）', () => {
  const { exists, probe } = fakeFs([], [])
  for (const platform of ['win32', 'darwin', 'linux']) {
    assert.equal(
      resolveBasePython({ config: {}, home: platform === 'win32' ? HOME_WIN : HOME_POSIX, platform, exists, probe }),
      null, platform)
  }
})

test('候选路径的分隔符跟随目标平台，而不是当前主机', () => {
  const seen = []
  const exists = (p) => { seen.push(p); return false }
  const probe = (name) => { seen.push(name); return false }
  resolveBasePython({ config: {}, home: HOME_POSIX, platform: 'linux', exists, probe })
  assert.ok(seen.some((p) => p === '/home/someone/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3'))
  assert.ok(!seen.some((p) => p.includes('\\')), 'POSIX 分支不应出现反斜杠')
})
