/**
 * dsh-pdf-scan-to-obsidian —— 浏览器半端（设置页）
 * ============================================================================
 * 自注册脚本（约定同 DSH 官方模板，也是 dsh-bili-scroll 的做法）：
 *   window.__ModuleLoader__.load({ id: <包名>, factory: (require) => {...} })
 * factory 返回 { inject: ['slots'], apply(ctx) }，apply 里往 `settings.section` 注册一项，
 * label 就是设置左侧导航里那一行。
 *
 * 界面原则：一屏能看完；状态用徽标/圆点，不写解释句；路径与镜像收进「高级」。
 * 数据走宿主 /api/pdfscan/*（见 lib/index.js），Token 明文从不回传页面。
 * ============================================================================
 */
window.__ModuleLoader__.load({
  id: 'dsh-pdf-scan-to-obsidian',
  factory: (require) => {
    const React = require('react')
    const h = React.createElement

    const API = '/api/pdfscan'
    const TOKEN_MASK = 'x'.repeat(24)

    const asJson = async (res) => {
      if (res.ok) return res.json()
      const why = res.status === 401 ? '未登录' : res.status === 403 ? '被宿主拒绝' : ''
      throw new Error('HTTP ' + res.status + (why ? '（' + why + '）' : ''))
    }
    const jget = async (p) => asJson(await fetch(API + p, { credentials: 'same-origin' }))
    const jpost = async (p, body) => asJson(await fetch(API + p, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body || {}),
    }))

    const S = {
      page: { padding: '2px 2px 28px', maxWidth: 640, color: 'inherit' },
      title: { fontSize: 15, fontWeight: 600, margin: '0 0 2px' },
      sub: { fontSize: 12, opacity: 0.6, margin: '0 0 20px' },
      field: { marginBottom: 16 },
      label: { fontSize: 12, opacity: 0.7, marginBottom: 6, display: 'block' },
      row: { display: 'flex', alignItems: 'center', gap: 8 },
      grow: { flex: 1 },
      input: {
        flex: 1,
        minWidth: 0,
        padding: '6px 10px',
        borderRadius: 7,
        border: '1px solid rgba(128,128,128,0.32)',
        background: 'transparent',
        color: 'inherit',
        fontSize: 13,
        outline: 'none',
      },
      muted: {
        flex: 1,
        minWidth: 0,
        padding: '6px 10px',
        borderRadius: 7,
        border: '1px solid rgba(128,128,128,0.2)',
        color: 'inherit',
        fontSize: 13,
        opacity: 0.55,
        letterSpacing: 1,
        overflow: 'hidden',
        whiteSpace: 'nowrap',
      },
      btn: {
        padding: '5px 12px',
        borderRadius: 7,
        border: '1px solid rgba(128,128,128,0.32)',
        background: 'transparent',
        color: 'inherit',
        fontSize: 12,
        cursor: 'pointer',
        whiteSpace: 'nowrap',
      },
      btnPrimary: {
        padding: '6px 16px',
        borderRadius: 7,
        border: '1px solid transparent',
        background: '#4c8dff',
        color: '#fff',
        fontSize: 13,
        cursor: 'pointer',
      },
      link: { fontSize: 12, color: '#4c8dff', textDecoration: 'none' },
      note: { fontSize: 12, opacity: 0.55, marginTop: 6 },
      mono: { fontSize: 11, opacity: 0.5, fontFamily: 'ui-monospace, Menlo, monospace', wordBreak: 'break-all' },
      dot: (state) => ({
        width: 7,
        height: 7,
        borderRadius: 7,
        display: 'inline-block',
        background: state === 'ready' ? '#1a9f5a'
          : state === 'installing' ? '#c58a00'
            : state === 'failed' ? '#d0433b' : 'rgba(128,128,128,0.6)',
      }),
    }

    const ENV_TEXT = {
      ready: '环境就绪',
      installing: '安装中',
      failed: '安装失败',
      idle: '未安装',
    }

    function Panel() {
      const [state, setState] = React.useState(null)
      const [error, setError] = React.useState('')
      const [editing, setEditing] = React.useState(false)
      const [token, setToken] = React.useState('')
      const [pip, setPip] = React.useState('')
      const [autoInstall, setAutoInstall] = React.useState(true)
      const [advanced, setAdvanced] = React.useState(false)
      const [busy, setBusy] = React.useState(false)
      const [msg, setMsg] = React.useState('')
      const [loaded, setLoaded] = React.useState(false)

      const applyState = (next) => {
        setState(next)
        if (!loaded && next && next.config) {
          setPip(next.config.pipIndexUrl || '')
          setAutoInstall(Boolean(next.config.autoInstall))
          setLoaded(true)
        }
      }

      const load = async () => {
        try {
          applyState(await jget('/state'))
          setError('')
        } catch (e) {
          setError(String(e && e.message ? e.message : e))
        }
      }

      React.useEffect(() => { load() }, [])

      const envState = state && state.runtime ? state.runtime.state : ''
      React.useEffect(() => {
        if (envState !== 'installing') return undefined
        const timer = setInterval(load, 3000)
        return () => clearInterval(timer)
      }, [envState])

      if (error) {
        return h('div', { style: S.page },
          h('div', { style: S.title }, 'PDF 转 Obsidian'),
          h('div', { style: S.note }, error),
          h('button', { style: S.btn, onClick: load }, '重试'))
      }
      if (!state) return h('div', { style: S.page, opacity: 0.6, fontSize: 12 }, '读取中…')

      const cfg = state.config || {}
      const runtime = state.runtime || {}
      const skill = state.skill || {}
      const skillNeedsRefresh = Boolean(skill.needsRefresh)
      const dirty = (editing && token.trim()) || pip !== (cfg.pipIndexUrl || '')
        || autoInstall !== Boolean(cfg.autoInstall)

      const save = async () => {
        setBusy(true)
        setMsg('')
        try {
          const body = { pipIndexUrl: pip, autoInstall }
          if (editing && token.trim()) body.paddleocrToken = token.trim()
          applyState(await jpost('/config', body))
          setEditing(false)
          setToken('')
          setMsg('已保存')
        } catch (e) {
          setMsg('失败：' + String(e && e.message ? e.message : e))
        } finally {
          setBusy(false)
        }
      }

      const retry = async () => {
        setBusy(true)
        try {
          applyState(await jpost('/retry', {}))
          setMsg('')
        } catch (e) {
          setMsg('失败：' + String(e && e.message ? e.message : e))
        } finally {
          setBusy(false)
        }
      }

      const refreshSkill = async () => {
        setBusy(true)
        setMsg('')
        try {
          applyState(await jpost('/refresh-skill', {}))
          setMsg('已刷新')
        } catch (e) {
          setMsg('刷新失败：' + String(e && e.message ? e.message : e))
        } finally {
          setBusy(false)
        }
      }

      const cancelEdit = () => { setEditing(false); setToken(''); setMsg('') }

      return h('div', { style: S.page },
        h('div', { style: S.title }, 'PDF 转 Obsidian'),
        h('div', { style: S.sub }, '扫描版 PDF → Obsidian 笔记'),

        // ── Token ──
        h('div', { style: S.field },
          h('span', { style: S.label },
            'Access Token',
            cfg.hasToken ? ' ····' + (cfg.tokenTail || '????') : ' 未配置',
            '  ',
            h('a', {
              style: S.link,
              href: 'https://aistudio.baidu.com/account/accessToken',
              target: '_blank',
              rel: 'noreferrer',
            }, '获取')),
          h('div', { style: S.row },
            editing
              ? h('input', {
                style: S.input,
                type: 'password',
                autoFocus: true,
                autoComplete: 'off',
                spellCheck: false,
                placeholder: '粘贴 Token',
                value: token,
                onChange: (e) => setToken(e.target.value),
              })
              : h('div', { style: S.muted }, cfg.hasToken ? TOKEN_MASK : '未配置'),
            editing
              ? h('button', { style: S.btn, onClick: cancelEdit }, '取消')
              : h('button', {
                style: S.btn,
                onClick: () => { setEditing(true); setToken(''); setMsg('') },
              }, cfg.hasToken ? '更换' : '填写'))),

        // ── 环境 ──
        h('div', { style: S.field },
          h('span', { style: S.label }, '运行环境'),
          h('div', { style: S.row },
            h('span', { style: S.dot(runtime.state) }),
            h('span', { style: { fontSize: 13 } }, ENV_TEXT[runtime.state] || '未知'),
            runtime.state === 'failed' && runtime.message
              ? h('span', { style: { fontSize: 12, opacity: 0.6 } }, '· ' + runtime.message)
              : null,
            h('span', { style: S.grow }),
            runtime.state === 'installing'
              ? null
              : h('button', { style: S.btn, disabled: busy, onClick: retry }, '重新检查'))),

        // ── Skill 模板 ──
        h('div', { style: S.field },
          h('span', { style: S.label }, 'Skill 模板'),
          h('div', { style: S.row },
            h('span', { style: { fontSize: 13 } }, 'v' + (skill.plugin || '?')),
            h('span', { style: { fontSize: 12, opacity: 0.6 } },
              skillNeedsRefresh
                ? '· 本地 ' + (skill.local ? 'v' + skill.local : '未知')
                  + (skill.adopted ? '（登记）' : '') + ' · 需刷新'
                : '· 已同步'),
            h('span', { style: S.grow }),
            skillNeedsRefresh
              ? h('button', { style: S.btn, disabled: busy, onClick: refreshSkill }, '刷新')
              : null)),

        // ── 高级（默认收起）──
        h('div', { style: S.field },
          h('button', {
            style: { ...S.btn, border: 'none', background: 'transparent', padding: '2px 0' },
            onClick: () => setAdvanced(!advanced),
          }, (advanced ? '▾ ' : '▸ ') + '高级'),
          advanced
            ? h('div', { style: { marginTop: 10 } },
              h('span', { style: S.label }, 'pip 镜像'),
              h('input', {
                style: S.input,
                value: pip,
                spellCheck: false,
                onChange: (e) => setPip(e.target.value),
              }),
              h('label', { style: { ...S.row, marginTop: 12, fontSize: 13 } },
                h('input', {
                  type: 'checkbox',
                  checked: autoInstall,
                  onChange: (e) => setAutoInstall(e.target.checked),
                }),
                h('span', {}, '首次自动安装环境')),
              h('div', { style: { ...S.mono, marginTop: 12 } }, state.python || '未创建虚拟环境'),
              h('div', { style: S.mono }, runtime.logPath || ''))
            : null),

        // ── 保存 ──
        h('div', { style: { ...S.row, marginTop: 4 } },
          h('button', { style: S.btnPrimary, disabled: busy || !dirty, onClick: save },
            busy ? '保存中…' : '保存'),
          msg ? h('span', { style: S.note }, msg) : null))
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
