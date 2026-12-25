// 现成的访问统计页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive } from 'vue'
import { definePlugin } from 'eavekit-web'
import { createVisits, roof, shown, visitsPlugin } from './index.js'
import { page } from './parts.js'

const part = d => d.day.split('-').map(Number), date = d => { const [, m, n] = part(d); return `${m} 月 ${n} 日` }, short = d => part(d).slice(1).join('/')
const week = d => { const [y, m, n] = part(d); return '日一二三四五六'[new Date(Date.UTC(y, m - 1, n)).getUTCDay()] }
const OFF = '还没开始数，先在设置里填上网站的日志文件'
const LAMP = ['...#####....', '..#######...', '..#+++++#...', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '...#####....']
const empty = text => h('div', { class: 'empty' }, [
  h('svg', { viewBox: '0 0 12 10', 'aria-hidden': 'true' }, [h('path', { class: 'glow', d: 'M3 3h5v1h1v2h1v2h1v2H0V8h1V6h1V4h1z' }), ...LAMP.flatMap((row, y) => [...row].map((c, x) => c !== '.' && h('path', { class: c === '+' ? 'bulb' : '', d: `M${x} ${y}h1v1h-1z` })))]),
  h('p', text)])

/** 看着的那一天：多少人、比前一天多还是少。没点就是今天 */
const today = (k, { days, from }, small = false) => {
  const last = days.length - 1, at = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over, d = days[at], was = at > from ? days[at - 1] : null
  const now = at === last, more = was ? d.people - was.people : 0, to = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }
  const told = !was ? '' : !more ? `和${now ? '昨天' : '前一天'}一样多` : now ? more > 0 ? `已经比昨天多 ${more} 人` : `比昨天一整天少 ${-more} 人` : `比前一天${more > 0 ? '多' : '少'} ${Math.abs(more)} 人`
  const day = now ? '今天' : `${date(d)} 周${week(d)}`
  return h('div', { class: 'today' }, [
    !small && h('div', { class: 'which' }, [
      h('button', { type: 'button', 'aria-label': '前一天', disabled: at <= from, onClick: () => to(at - 1) }, '‹'),
      h('strong', day),
      h('button', { type: 'button', 'aria-label': '后一天', disabled: now, onClick: () => to(at + 1) }, '›')]),
    h('div', { 'aria-live': 'polite' }, [
      h('p', { class: 'count' }, at < from ? h('span', '那天还没开始数') : [h('b', d.people), h('span', { class: 'people' }, '人'), h('span', { class: 'views' }, `看了 ${d.views} 次`)]),
      h('p', { class: 'told' }, [small && h('strong', day), h('span', { class: { more: more > 0, less: more < 0 } }, told)])])
  ])
}

const chart = (k, { days, from }) => {
  const last = days.length - 1, top = roof(Math.max(...days.map(d => d.views))), now = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over
  const where = e => { const r = e.currentTarget.getBoundingClientRect(); return Math.min(last, Math.max(0, Math.floor((e.clientX - r.left) / r.width * days.length))) }
  const pin = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }, keys = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: last }
  const marks = days.length > 10 ? [0, 1, 2, 3].map(i => days[Math.round(last * i / 3)]) : null
  return h('div', { class: 'chart' }, [
    h('div', { class: { days: true, thin: days.length > 40 }, role: 'slider', tabindex: 0, 'aria-label': '看哪一天', 'aria-valuemin': 0, 'aria-valuemax': last, 'aria-valuenow': now, 'aria-valuetext': `${date(days[now])}，${days[now].people} 人，${days[now].views} 次`,
      onPointerdown: e => pin(where(e)), onPointermove: e => { if (e.pointerType === 'mouse') k.s.over = where(e); else pin(where(e)) }, onPointerleave: () => { k.s.over = -1 },
      onKeydown: e => { if (e.key in keys) { e.preventDefault(); pin(keys[e.key]) } } }, [
      h('span', { class: 'line', style: { bottom: '100%' } }, top), h('span', { class: 'line', style: { bottom: '50%' } }, top / 2),
      ...days.map((d, i) => h('i', { key: d.day, class: { on: i === now, yet: i < from }, style: { '--views': d.views / top, '--share': d.views && d.people / d.views } }))]),
    h('p', { class: { ends: true, each: !marks }, 'aria-hidden': 'true' }, marks ? marks.map(d => h('span', short(d))) : days.map((d, i) => h('span', { class: { on: i === now } }, i === last ? '今' : week(d))))
  ])
}

/** 近 7 天的一小块，放在首页、侧边栏这些地方 */
export const createWeek = host => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  return page('visits', '访问', {
    small: true, state: { at: -1, over: -1 }, load: () => visits.pick(7), fresh: true,
    view: k => {
      if (!sum('views')) return empty(s.box.on ? '这几天还没有人来' : OFF)
      const box = shown(s.box)
      return [today(k, box, true), chart(k, box), host.go && h('div', { class: 'acts' }, k.button('看详细', () => { k.shut(); host.go('/visits') }))]
    }
  })
}

/** title(地址) 把网页的地址换成标题，不给就显示地址 */
export const createPage = (host, { title = () => '' } = {}) => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  // 长短条按最多的那一条算，先给 5 条，别的收着
  const tops = (name, items, show) => {
    if (!items.length) return null
    const row = p => h('li', { key: p.name, style: { '--w': p.number / items[0].number } }, [h('span', show(p.name)), h('b', p.number)])
    return h('section', [h('h3', name), h('ol', items.slice(0, 5).map(row)), items.length > 5 && h('details', { key: name }, [h('summary', `还有 ${items.length - 5} 个`), h('ol', items.slice(5).map(row))])])
  }
  const link = path => { const name = title(path) || (path === '/' ? '首页' : path); return s.box.site ? h('a', { href: s.box.site + encodeURI(path), target: '_blank', rel: 'noopener' }, name) : name }
  const table = days => h('details', { key: 'table' }, [h('summary', '每天的数'), h('table', [h('thead', h('tr', ['日期', '人', '次', '爬虫'].map(t => h('th', { scope: 'col' }, t)))),
    h('tbody', [...days].reverse().map(d => h('tr', { key: d.day }, [d.day, d.people, d.views, d.bots].map(t => h('td', t)))))])])
  const about = ({ days, from }) => {
    const real = days.slice(from), best = real.reduce((a, d) => d.people > a.people ? d : a)
    return h('dl', { class: 'about' }, [['平均每天', `${Math.round(sum('people') / real.length)} 人`], ['一共看了', `${sum('views')} 次`], ['人最多', `${best.people} 人`, date(best)]].map(([name, value, more]) => h('div', [h('dt', name), h('dd', [value, more && h('small', more)])])))
  }
  return page('visits', '访问', {
    state: { at: -1, over: -1 }, load: () => visits.load(), fresh: true,
    view: k => {
      if (!s.box.on && !sum('views')) return empty(OFF)
      const box = shown(s.box), tabs = k.tabs(s.range, [[7, '7 天'], [30, '30 天'], [90, '90 天']], n => { k.s.at = k.s.over = -1; k.soon(() => visits.pick(n)) })
      if (!sum('views')) return [tabs, empty(s.box.since ? '这几天还没有人来' : '还没有人来过')]
      return [!s.box.on && k.none(OFF), h('div', { class: 'board' }, [today(k, box), tabs, chart(k, box), about(box)]),
        h('div', { class: 'tops' }, [tops('看得最多的', s.box.pages, link), tops('从哪来', s.box.sources, name => name)]), table(box.days.slice(box.from))]
    }
  })
}

export default (host, options) => definePlugin({
  ...visitsPlugin({ menus: [{ path: '/visits', title: '访问', component: createPage(host, options) }] }),
  blocks: [{ id: 'week', title: '访问', component: createWeek(host), fits: ['home', 'side', 'dialog'], at: ['home'], perm: 'visits:read', order: 60 }]
})
