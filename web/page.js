// 现成的访问统计页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive } from 'vue'
import { definePlugin } from 'eavekit-web'
import { createVisits, visitsPlugin } from './index.js'
import { page } from './parts.js'

const said = d => { const [, m, n] = d.day.split('-').map(Number); return `${m} 月 ${n} 日` }

const chart = (k, days, sum) => {
  const most = Math.max(1, ...days.map(d => d.views)), at = k.s.at, now = days[at], last = days.length - 1
  const to = n => { k.s.at = Math.min(last, Math.max(0, n)) }, step = n => to(at < 0 ? last : at + n)
  const point = e => { const r = e.currentTarget.getBoundingClientRect(); to(Math.floor((e.clientX - r.left) / r.width * days.length)) }
  const keys = { ArrowLeft: -1, ArrowRight: 1 }, off = () => { k.s.at = -1 }
  return [
    h('p', { class: 'count', 'aria-live': 'polite' }, [h('b', now ? now.views : sum('views')), ' 次', h('span', now ? `${said(now)}，${now.people} 人` : `近 ${days.length} 天，平均每天 ${Math.round(sum('people') / days.length)} 人`)]),
    h('div', { class: 'days', role: 'img', tabindex: 0, 'aria-label': `每天的次数，最多的一天 ${most} 次。左右键一天天看`, onPointermove: point, onPointerdown: point, onPointerleave: off, onBlur: off,
      onKeydown: e => { if (keys[e.key]) { e.preventDefault(); step(keys[e.key]) } } }, days.map((d, i) => h('i', { key: d.day, class: { on: i === at }, style: { '--h': d.views / most } }))),
    h('p', { class: 'ends' }, [h('span', said(days[0])), h('span', said(days[last]))])
  ]
}
const OFF = '还没开始数，先在设置里填上网站的日志文件'

/** 近 7 天的一小块，放在首页、侧边栏这些地方 */
export const createWeek = host => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  return page('visits', '近 7 天访问', {
    small: true, state: { at: -1 }, load: () => visits.pick(7), fresh: true,
    view: k => [
      sum('views') ? chart(k, s.box.days, sum) : k.none(s.box.on ? '这几天还没有人来' : OFF),
      host.go && sum('views') > 0 && h('div', { class: 'acts' }, k.button('看详细', () => { k.shut(); host.go('/visits') }))
    ]
  })
}

/** title(地址) 把网页的地址换成标题，不给就显示地址 */
export const createPage = (host, { title = () => '' } = {}) => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  const tops = (name, items, show) => items.length > 0 && [h('h3', name), h('ol', items.map(p => h('li', { key: p.name }, [h('span', show(p.name)), h('b', p.number)])))]
  const link = path => { const name = title(path) || (path === '/' ? '首页' : path); return s.box.site ? h('a', { href: s.box.site + encodeURI(path), target: '_blank', rel: 'noopener' }, name) : name }
  const table = days => h('details', [h('summary', '每天的数'), h('table', [h('thead', h('tr', ['日期', '次', '人', '爬虫'].map(t => h('th', { scope: 'col' }, t)))),
    h('tbody', [...days].reverse().map(d => h('tr', { key: d.day }, [d.day, d.views, d.people, d.bots].map(t => h('td', t)))))])])
  return page('visits', '访问', {
    state: { at: -1 }, load: () => visits.load(), fresh: true,
    view: k => [
      !s.box.on && k.none(OFF),
      (s.box.on || sum('views') > 0) && [
        k.tabs(s.range, [[7, '7 天'], [30, '30 天'], [90, '90 天']], n => { k.s.at = -1; k.soon(() => visits.pick(n)) }),
        sum('views') ? [chart(k, s.box.days, sum), tops('看得最多的', s.box.pages, link), tops('从哪来', s.box.sources, name => name), table(s.box.days)] : k.none('还没有人来过')
      ]
    ]
  })
}

export default (host, options) => definePlugin({
  ...visitsPlugin({ menus: [{ path: '/visits', title: '访问', component: createPage(host, options) }] }),
  blocks: [{ id: 'week', title: '近 7 天访问', component: createWeek(host), fits: ['home', 'side', 'dialog'], at: ['home'], perm: 'visits:read', order: 60 }]
})
