// 访问统计的前端：只有逻辑，页面由站点写。界面上的几块由站点传进来
import { definePlugin } from 'eavekit-web'

export const visitsPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'visits', protocol: '0.1', blocks })

// 用 Vue 的站点把 reactive 传进来，s 变了页面就跟着变。host.api 见协议第 10 节
export const createVisits = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ range: 30, box: null })
  const load = async () => {
    const days = s.range, got = await api.get('/visits', { days })
    if (days === s.range) s.box = got
  }
  const sum = key => (s.box?.days || []).reduce((n, d) => n + d[key], 0)
  return { s, load, sum, pick(days) { s.range = days; return load() } }
}

/** 坐标顶上那一格，凑成好念的数。人少时也留出空，来一个人不会顶到天上 */
export const roof = (most, by = 1) => [4, 6, 10, 20, 30].map(n => n * by).find(n => n >= most) ?? roof(most, by * 10)

/** 从开始数的那天画起，至少画 7 天。from 是第几条才开始有数 */
export const shown = ({ days, since }) => {
  const from = since ? Math.max(0, days.findIndex(d => d.day >= since)) : 0, cut = Math.max(0, Math.min(from, days.length - 7))
  return { days: days.slice(cut), from: from - cut }
}
