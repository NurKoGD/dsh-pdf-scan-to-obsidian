/**
 * dsh-pdf-scan-to-obsidian —— 浏览器半端
 * ============================================================================
 * 这里负责把「设置」左侧导航多出一项「PDF 转 Obsidian」，点开就是配置页。
 *
 * ⚠️ client bundle 不是 ESM，是自注册脚本（约定来自 DSH 官方：
 *    window.__ModuleLoader__.load({ id: <包名>, factory: (require) => ... })）：
 *    · id 必须等于 package.json 的 name
 *    · factory 返回 { inject: ['slots'], apply(ctx) {...} }
 *    · 只调 ctx.get('slots') 拿槽位，不要碰 DOM 根节点
 *
 * 设置项存在宿主侧的 <DSH_HOME>/cache/pdfscan/settings.json，
 * 通过 /api/pdfscan/* 读写（路由由 lib/index.js 挂载）。
 * ============================================================================
 */
window.__ModuleLoader__.load({
  id: 'dsh-pdf-scan-to-obsidian',
  factory: (require) => {
    const React = require('react')
    const h = React.createElement

    const API = '/api/pdfscan'

    const asJson = async (res) => {
      if (res.ok) return res.json()
      const why = res.status === 401 ? '（未登录 / 没权限）' : res.status === 403 ? '（被宿主拦了）' : ''
      throw new Error('HTTP ' + res.status + why)
    }
    const jget = async (p) => asJson(await fetch(API + p, { credentials: 'same-origin' }))
    const jpost = async (p, body) => asJson(await fetch(API + p, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body || {}),
    }))

    const S = {
      page: { padding: '4px 2px 24px', maxWidth: 720, color: 'inherit' },
      title: { fontSize: 16, fontWeight: 600, margin: '0 0 4px' },
      hint: { fontSize: 12, opacity: 0.65, margin: '0 0 18px', lineHeight: 1.6 },
      card: {
        border: '1px solid rgba(128,128,128,0.28)',
        borderRadius: 10,
        padding: '14px 16px',
        marginBottom: 14,
      },
      cardTitle: { fontSize: 13, fontWeight: 600, margin: '0 0 10px', opacity: 0.9 },
      label: { display: 'block', fontSize: 12, opacity: 0.75, marginBottom: 6 },
      input: {
        width: '100%',
        boxSizing: 'border-box',
        padding: '7px 10px',
        borderRadius: 7,
        border: '1px solid rgba(128,128,128,0.35)',
        background: 'transparent',
        color: 'inherit',
        fontSize: 13,
        outline: 'none',
      },
      row: { display: 'flex', alignItems: 'center', gap: 10 },
      btn: {
        padding: '7px 16px',
        borderRadius: 7,
        border: '1px solid rgba(128,128,128,0.35)',
        background: 'rgba(128,128,128,0.12)',
        color: 'inherit',
        fontSize: 13,
        cursor: 'pointer',
      },
      btnPrimary: {
        padding: '7px 16px',
        borderRadius: 7,
        border: '1px solid transparent',
        background: '#4c8dff',
        color: '#fff',
        fontSize: 13,
        cursor: 'pointer',
      },
      mono: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 11, opacity: 0.75 },
      badge: (state) => {
        const tone = state === 'ready' ? '#1a9f5a'
          : state === 'installing' ? '#c58a00'
            : state === 'failed' ? '#d0433b' : 'rgba(128,128,128,0.85)'
        return {
          display: 'inline-block',
          padding: '2px 9px',
          borderRadius: 20,
          fontSize: 11,
          fontWeight: 600,
          color: tone,
          border: '1px solid ' + tone,
        }
      },
    }

    const STATE_LABEL = {
      ready: '环境已就绪',
      installing: '正在安装环境',
      failed: '安装失败',
      idle: '尚未安装',
    }

    // 已配置但没在编辑时，框里放固定长度的假值：type=password 会把它显示成一排圆点，
    // 看起来"里面有东西"，但真 token 从不进页面。点一下输入框就清空，可以直接粘新的。
    const TOKEN_MASK = 'x'.repeat(24)

    function Panel() {
      const [state, setState] = React.useState(null)
      const [error, setError] = React.useState('')
      const [token, setToken] = React.useState('')
      const [editing, setEditing] = React.useState(false)
      const [pipIndexUrl, setPipIndexUrl] = React.useState('')
      const [autoInstall, setAutoInstall] = React.useState(true)
      const [msg, setMsg] = React.useState('')
      const [busy, setBusy] = React.useState(false)
      const [loaded, setLoaded] = React.useState(false)

      const applyState = (next) => {
        setState(next)
        if (!loaded && next && next.config) {
          setPipIndexUrl(next.config.pipIndexUrl || '')
          setAutoInstall(Boolean(next.config.autoInstall))
          setLoaded(true)
        }
      }

      const load = React.useCallback(async () => {
        try {
          const next = await jget('/state')
          applyState(next)
          setError('')
        } catch (e) {
          setError(String(e && e.message ? e.message : e))
        }
      }, [loaded])

      React.useEffect(() => { load() }, [])

      // 安装中每 3 秒刷一次状态，装完/失败就停
      React.useEffect(() => {
        const st = state && state.runtime ? state.runtime.state : ''
        if (st !== 'installing') return undefined
        const timer = setInterval(() => { load() }, 3000)
        return () => clearInterval(timer)
      }, [state && state.runtime && state.runtime.state])

      const save = async () => {
        setBusy(true)
        setMsg('')
        try {
          const body = { pipIndexUrl, autoInstall }
          if (token.trim()) body.paddleocrToken = token.trim()
          const next = await jpost('/config', body)
          applyState(next)
          setToken('')
          setEditing(false)
          const tail = next && next.config && next.config.tokenTail
          setMsg(tail ? '已保存（…' + tail + '）' : '已保存')
        } catch (e) {
          setMsg('保存失败：' + String(e && e.message ? e.message : e))
        } finally {
          setBusy(false)
        }
      }

      const retry = async () => {
        setBusy(true)
        setMsg('')
        try {
          const next = await jpost('/retry', {})
          applyState(next)
          setMsg('已请求重新检查环境')
        } catch (e) {
          setMsg('操作失败：' + String(e && e.message ? e.message : e))
        } finally {
          setBusy(false)
        }
      }

      if (error) {
        return h('div', { style: S.page },
          h('div', { style: S.title }, 'PDF 转 Obsidian'),
          h('div', { style: S.hint }, '读不到插件状态：' + error),
          h('button', { style: S.btn, onClick: load }, '重试'))
      }
      if (!state) return h('div', { style: S.page }, h('div', { style: S.hint }, '读取中…'))

      const runtime = state.runtime || {}
      const ready = runtime.state === 'ready'
      const cfg = state.config || {}

      return h('div', { style: S.page },
        h('div', { style: S.title }, 'PDF 转 Obsidian'),
        h('div', { style: S.hint },
          '把扫描版 PDF 交给 PaddleOCR-VL 识别，整理成 Obsidian 笔记。',
          '这里只配凭据和环境；识别本身在会话里说一句「用 pdf-scan-to-obsidian 处理 …」就开始。'),

        // 凭据
        h('div', { style: S.card },
          h('div', { style: S.cardTitle }, 'PaddleOCR 凭据'),
          h('div', { style: S.label }, 'Access Token',
            cfg.hasToken
              ? '（已配置：…' + (cfg.tokenTail || '????') + (cfg.tokenLength ? '，' + cfg.tokenLength + ' 位' : '') + '，点框可覆盖）'
              : '（还没配置）'),
          h('input', {
            style: S.input,
            type: 'password',
            autoComplete: 'off',
            spellCheck: false,
            placeholder: cfg.hasToken ? '已保存（点这里可粘贴新的 Token）' : '粘贴 Access Token',
            value: editing ? token : (cfg.hasToken ? TOKEN_MASK : ''),
            onFocus: () => { if (!editing) { setEditing(true); setToken('') } },
            onBlur: () => { if (!token.trim() && cfg.hasToken) setEditing(false) },
            onChange: (e) => { setEditing(true); setToken(e.target.value) },
          }),
          h('div', { style: { ...S.hint, marginTop: 6 } },
            '保存后这个框会清空（页面不回显 Token），是否已配置看上面的「已配置：…末4位」。'),
          h('div', { style: S.hint },
            '从 ',
            h('a', {
              href: 'https://aistudio.baidu.com/account/accessToken',
              target: '_blank',
              rel: 'noreferrer',
              style: { color: '#4c8dff' },
            }, 'AI Studio 账号页'),
            ' 获取，免费额度 3000 页/天。Token 只写进 skill 的 .secrets.paddleocr。')),

        // 环境
        h('div', { style: S.card },
          h('div', { style: S.cardTitle }, '运行环境'),
          h('div', { style: S.row },
            h('span', { style: S.badge(runtime.state || 'idle') },
              STATE_LABEL[runtime.state] || runtime.state || '未知'),
            h('span', { style: S.hint }, runtime.message || ''),
            h('span', { style: { flex: 1 } }),
            h('button', {
              style: S.btn,
              disabled: busy || runtime.state === 'installing',
              onClick: retry,
            }, runtime.state === 'installing' ? '安装中…' : '重新检查')),
          runtime.python
            ? h('div', { style: { ...S.mono, marginTop: 8 } }, runtime.python)
            : null,
          runtime.logPath
            ? h('div', { style: { ...S.mono, marginTop: 4 } }, '日志：' + runtime.logPath)
            : null,
          !ready && runtime.state !== 'installing'
            ? h('div', { style: { ...S.hint, marginTop: 8 } },
              '环境没就绪时识别那一步会失败；插件会在下次启动时自动重试。')
            : null),

        // 高级
        h('div', { style: S.card },
          h('div', { style: S.cardTitle }, '高级'),
          h('div', { style: S.label }, 'pip 镜像源'),
          h('input', {
            style: S.input,
            value: pipIndexUrl,
            spellCheck: false,
            onChange: (e) => setPipIndexUrl(e.target.value),
          }),
          h('div', { style: { ...S.hint, marginTop: 6 } },
            '直连 PyPI 在国内常超时，默认走清华镜像。只在重装环境时生效。'),
          h('label', { style: { ...S.row, marginTop: 12, fontSize: 13 } },
            h('input', {
              type: 'checkbox',
              checked: autoInstall,
              onChange: (e) => setAutoInstall(e.target.checked),
            }),
            h('span', {}, '首次加载时自动安装环境（约 600MB，需联网）'))),

        h('div', { style: S.row },
          h('button', { style: S.btnPrimary, disabled: busy, onClick: save },
            busy ? '保存中…' : '保存'),
          msg ? h('span', { style: S.hint }, msg) : null),

        h('div', { style: { ...S.hint, marginTop: 18 } },
          'skill 目录：', state.skillDir || '?'))
    }

    return {
      inject: ['slots'],
      apply(ctx) {
        const slots = (typeof ctx.get === 'function' ? ctx.get('slots') : undefined) || ctx.slots
        if (!slots) return
        slots.inject('settings.section', () => slots.register(
          { name: 'settings.section', id: 'pdf-scan-to-obsidian', order: 40, label: 'PDF 转 Obsidian' },
          () => h(Panel),
        ))
      },
    }
  },
})
