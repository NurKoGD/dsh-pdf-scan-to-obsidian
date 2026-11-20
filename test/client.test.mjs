// 浏览器半端的装载测试：用假的 __ModuleLoader__ / react / fetch 跑一遍，
// 确认它注册到 settings.section，且组件能渲染出一棵元素树而不抛错。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'
import { test } from 'node:test'

const root = dirname(dirname(fileURLToPath(import.meta.url)))
const source = readFileSync(join(root, 'client.js'), 'utf8')
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))

function loadClient() {
  let captured = null
  const sandbox = {
    window: { __ModuleLoader__: { load(def) { captured = def } } },
    fetch: async () => ({ ok: true, json: async () => ({ ok: true }) }),
    setInterval: () => 0,
    clearInterval: () => {},
    console,
  }
  sandbox.globalThis = sandbox
  vm.createContext(sandbox)
  vm.runInContext(source, sandbox, { filename: 'client.js' })
  return captured
}

// 极简 React shim：够跑 createElement / hooks，不做真实渲染
const React = {
  createElement: (type, props, ...children) => ({ type, props, children }),
  useState: (initial) => [initial, () => {}],
  useEffect: () => {},
  useCallback: (fn) => fn,
}

test('工厂 id 与包名一致', () => {
  const def = loadClient()
  assert.ok(def, '模块没有调用 __ModuleLoader__.load')
  assert.equal(def.id, pkg.name)
})

test('注册到 settings.section，label 正确', () => {
  const def = loadClient()
  const mod = def.factory((name) => {
    if (name === 'react') return React
    throw new Error('unexpected require: ' + name)
  })
  const registered = []
  const ctx = {
    get: () => ({ inject: (_slot, fn) => fn(), register: (opts, comp) => { registered.push({ opts, comp }); return () => {} } }),
  }
  mod.apply(ctx)
  assert.equal(registered.length, 1)
  assert.equal(registered[0].opts.name, 'settings.section')
  assert.equal(registered[0].opts.id, 'pdf-scan-to-obsidian')
  assert.equal(registered[0].opts.label, 'PDF 转 Obsidian')
  assert.equal(typeof registered[0].comp, 'function')
})

test('组件能渲染出一棵树（无运行时错误）', () => {
  const def = loadClient()
  const mod = def.factory((name) => (name === 'react' ? React : null))
  let comp = null
  mod.apply({
    get: () => ({ inject: (_slot, fn) => fn(), register: (_o, c) => { comp = c; return () => {} } }),
  })
  // 注册的是包装函数：() => h(Panel)，所以先展开一层
  const wrapper = comp()
  const tree = typeof wrapper.type === 'function' ? wrapper.type() : wrapper
  assert.equal(tree.type, 'div')
  assert.ok(Array.isArray(tree.children) && tree.children.length > 0)
})
