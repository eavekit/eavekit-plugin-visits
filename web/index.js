// 访问统计的前端：只有逻辑，页面由站点写。界面上的几块由站点传进来
import { definePlugin } from 'eavekit-web'
import { words } from './text.js'

export const visitsPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'visits', protocol: '0.1', blocks })

// 用 Vue 的站点把 reactive 传进来，s 变了页面就跟着变。host.api 见协议第 10 节
export const createVisits = ({ api }, { reactive = x => x } = {}) => {
  // rest 是总榜后面接着列出来的，one 是点开的那一页，days 还没取到时是空的
  const s = reactive({ range: 30, box: null, rest: [], more: true, one: null })
  const load = async () => {
    const days = s.range, got = await api.get('/visits', { days })
    if (days === s.range) s.box = got
  }
  const pages = () => { const top = s.box?.pages || []; return [...top, ...s.rest.filter(p => !top.some(t => t.name === p.name))] }
  const next = async () => {
    const days = s.range, got = await api.get('/visits/pages', { days, skip: pages().length })
    if (days !== s.range) return
    const have = new Set(pages().map(p => p.name))
    s.rest = [...s.rest, ...got.pages.filter(p => !have.has(p.name))]; s.more = got.more
  }
  const open = async path => {
    if (s.one?.path === path) { s.one = null; return }
    const days = s.range, mine = () => s.one?.path === path && days === s.range
    s.one = { path, days: null }
    try { const got = await api.get('/visits/page', { path, days }); if (mine()) s.one = { path, days: got.days } } catch (e) { if (mine()) s.one = null; throw e }
  }
  const sum = key => (s.box?.days || []).reduce((n, d) => n + d[key], 0)
  return { s, load, sum, pages, next, open, pick(days) { Object.assign(s, { range: days, rest: [], more: true, one: null }); return load() } }
}

/** 比前面同样长的一段多还是少，是百分之几。前面没有完整的数，或者是 0，就不比。host 用来看现在是哪种语言，不给就是中文 */
export const change = (now, was, host = {}) => {
  if (!was) return ''
  const n = Math.round((now - was) / was * 100), t = words(host)
  return !n ? t('change.same') : n > 0 ? t('change.more', { n }) : t('change.less', { n: -n })
}

/** 坐标顶上那一格，凑成好念的数。人少时也留出空，来一个人不会顶到天上 */
export const roof = (most, by = 1) => [4, 6, 10, 20, 30].map(n => n * by).find(n => n >= most) ?? roof(most, by * 10)

/** 从开始数的那天画起，至少画 7 天。from 是第几条才开始有数 */
export const shown = ({ days, since }) => {
  const from = since ? Math.max(0, days.findIndex(d => d.day >= since)) : 0, cut = Math.max(0, Math.min(from, days.length - 7))
  return { days: days.slice(cut), from: from - cut }
}
