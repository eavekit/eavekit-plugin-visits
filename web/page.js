// 现成的访问统计页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive } from 'vue'
import { change, createVisits, roof, shown, visitsPlugin } from './index.js'
import { page } from './parts.js'

const part = d => d.day.split('-').map(Number), date = d => { const [, m, n] = part(d); return `${m} 月 ${n} 日` }, short = d => part(d).slice(1).join('/')
const week = d => { const [y, m, n] = part(d); return '日一二三四五六'[new Date(Date.UTC(y, m - 1, n)).getUTCDay()] }
const OFF = '未启用统计，请先在设置中填写网站日志文件'
const LAMP = ['...#####....', '..#######...', '..#+++++#...', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '...#####....']
const empty = text => h('div', { class: 'empty' }, [
  h('svg', { viewBox: '0 0 12 10', 'aria-hidden': 'true' }, [h('path', { class: 'glow', d: 'M3 3h5v1h1v2h1v2h1v2H0V8h1V6h1V4h1z' }), ...LAMP.flatMap((row, y) => [...row].map((c, x) => c !== '.' && h('path', { class: c === '+' ? 'bulb' : '', d: `M${x} ${y}h1v1h-1z` })))]),
  h('p', text)])

/** 看着的那一天：多少人、比前一天多还是少。没点就是今天 */
const today = (k, { days, from }, small = false) => {
  const last = days.length - 1, at = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over, d = days[at], was = at > from ? days[at - 1] : null
  const now = at === last, more = was ? d.people - was.people : 0, to = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }
  const told = !was ? '' : !more ? `与${now ? '昨日全天' : '前一日'}持平` : `较${now ? '昨日全天' : '前一日'}${more > 0 ? '增加' : '减少'} ${Math.abs(more)} 人`
  const day = now ? '今天' : `${date(d)} 周${week(d)}`
  return h('div', { class: 'today' }, [
    !small && h('div', { class: 'which' }, [
      h('button', { type: 'button', 'aria-label': '前一天', disabled: at <= from, onClick: () => to(at - 1) }, '‹'),
      h('strong', day),
      h('button', { type: 'button', 'aria-label': '后一天', disabled: now, onClick: () => to(at + 1) }, '›')]),
    h('div', { 'aria-live': 'polite' }, [
      h('p', { class: 'count' }, at < from ? h('span', '当日无统计数据') : [h('b', d.people), h('span', { class: 'people' }, '位访客'), h('span', { class: 'views' }, `浏览 ${d.views} 次`)]),
      h('p', { class: 'told' }, [small && h('strong', day), h('span', { class: { more: more > 0, less: more < 0 } }, told)])])
  ])
}

const chart = (k, { days, from }) => {
  const last = days.length - 1, top = roof(Math.max(...days.map(d => d.views))), now = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over
  const where = e => { const r = e.currentTarget.getBoundingClientRect(); return Math.min(last, Math.max(0, Math.floor((e.clientX - r.left) / r.width * days.length))) }
  const pin = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }, keys = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: last }
  const marks = days.length > 10 ? [0, 1, 2, 3].map(i => days[Math.round(last * i / 3)]) : null
  return h('div', { class: 'chart' }, [
    h('div', { class: { days: true, thin: days.length > 40, dense: days.length > 120 }, role: 'slider', tabindex: 0, 'aria-label': '选择日期', 'aria-valuemin': 0, 'aria-valuemax': last, 'aria-valuenow': now, 'aria-valuetext': `${date(days[now])}，${days[now].people} 人，${days[now].views} 次`,
      onPointerdown: e => pin(where(e)), onPointermove: e => { if (e.pointerType === 'mouse') k.s.over = where(e); else pin(where(e)) }, onPointerleave: () => { k.s.over = -1 },
      onKeydown: e => { if (e.key in keys) { e.preventDefault(); pin(keys[e.key]) } } }, [
      h('span', { class: 'line', style: { bottom: '100%' } }, top), h('span', { class: 'line', style: { bottom: '50%' } }, top / 2),
      ...days.map((d, i) => h('i', { key: d.day, class: { on: i === now, yet: i < from }, style: { '--views': d.views / top, '--share': d.views && d.people / d.views } }))]),
    h('p', { class: { ends: true, each: !marks }, 'aria-hidden': 'true' }, marks ? marks.map(d => h('span', short(d))) : days.map((d, i) => h('span', { class: { on: i === now } }, i === last ? '今' : week(d))))
  ])
}

// 库里存的名字，换成给人看的
const NAMES = { desktop: '电脑', mobile: '手机', tablet: '平板', other: '其他', WeChat: '微信', QQ: 'QQ 浏览器', UC: 'UC 浏览器', Baidu: '百度', Xiaomi: '小米浏览器', Huawei: '华为浏览器', vivo: 'vivo 浏览器', OPPO: 'OPPO 浏览器', Samsung: '三星浏览器' }
const known = name => NAMES[name] || name
/** 只看个大概的小图，准确的数写在旁边。each 是 {key, tall, share, tip} */
const bars = (each, thin, label, ends) => h('div', { class: 'mini' }, [
  h('div', { class: { days: true, thin, dense: each.length > 120 }, role: 'img', 'aria-label': label }, each.map(d => h('i', { key: d.key, title: d.tip, style: { '--views': d.tall, '--share': d.share } }))),
  h('p', { class: 'ends', 'aria-hidden': 'true' }, ends.map(t => h('span', t)))])

/** 近 7 天的一小块，放在首页、侧边栏这些地方 */
export const createWeek = host => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  return page('visits', '访问统计', {
    small: true, state: { at: -1, over: -1 }, load: () => visits.pick(7), fresh: true,
    view: k => {
      if (!sum('views')) return empty(s.box.on ? '所选时间内暂无访问' : OFF)
      const box = shown(s.box)
      return [today(k, box, true), chart(k, box), host.go && h('div', { class: 'acts' }, k.button('查看全部', () => { k.shut(); host.go('/visits') }))]
    }
  })
}

/** title(地址) 把网页的地址换成标题，不给就显示地址 */
export const createPage = (host, { title = () => '' } = {}) => {
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  // 长短条按最多的那一条算，先给 5 条，别的收着
  const tops = (name, items, show, note) => {
    if (!items.length) return null
    const row = p => h('li', { key: p.name, style: { '--w': p.number / items[0].number } }, [h('span', [show(p.name), note && h('small', note(p))]), h('b', p.number)])
    return h('section', [h('h3', name), h('ol', items.slice(0, 5).map(row)), items.length > 5 && h('details', { key: name }, [h('summary', `展开其余 ${items.length - 5} 项`), h('ol', items.slice(5).map(row))])])
  }
  const called = path => title(path) || (path === '/' ? '首页' : path), out = (path, text) => h('a', { href: s.box.site + encodeURI(path), target: '_blank', rel: 'noopener' }, text)
  // 点开的那一页：每天的浏览量和访客数。people 是空的，是旧版那几天没数
  const one = days => {
    if (!days) return h('div', { class: 'one' }, h('p', { class: 'none' }, '正在加载'))
    const real = days.filter(d => d.views), top = Math.max(...days.map(d => d.views), 1), last = days.length - 1
    return h('div', { class: 'one' }, [
      bars(days.map(d => ({ key: d.day, tall: d.views / top, share: d.views && (d.people || 0) / d.views, tip: `${date(d)}：浏览 ${d.views} 次${d.people == null ? '' : `，${d.people} 位访客`}` })), days.length > 40, '每天的浏览量，具体数字见下表', [short(days[0]), short(days[last])]),
      h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': '每日数据' }, h('table', [h('thead', h('tr', ['日期', '访客数', '浏览量'].map(t => h('th', { scope: 'col' }, t)))),
        h('tbody', real.reverse().map(d => h('tr', { key: d.day }, [d.day, d.people ?? '未统计', d.views].map(t => h('td', t)))))])),
      s.box.site && h('p', { class: 'visit' }, out(s.one.path, '打开网页'))])
  }
  const pages = k => {
    const all = visits.pages(), on = path => s.one?.path === path
    if (!all.length) return null
    const row = p => h('li', { key: p.name, class: { page: true, open: on(p.name) }, style: { '--w': p.number / all[0].number } }, [
      h('button', { type: 'button', 'aria-expanded': on(p.name), onClick: () => k.soon(() => visits.open(p.name)) }, called(p.name)), h('b', p.number), on(p.name) && one(s.one.days)])
    return h('section', [h('h3', '热门页面'), h('ol', all.slice(0, 5).map(row)), all.length > 5 && h('details', { key: 'pages' }, [h('summary', `展开其余${s.more && all.length >= 30 ? '页面' : ` ${all.length - 5} 项`}`), h('ol', all.slice(5).map(row)),
      s.more && all.length >= 30 && h('div', { class: 'acts' }, k.button('加载更多', () => k.soon(visits.next)))])])
  }
  const lost = () => tops('404 地址', s.box.lost, name => name, p => [[p.inside, '本站'], [p.outside, '外站'], [p.number - p.inside - p.outside, '来源不明']].filter(([n]) => n).map(([n, from]) => `${from} ${n} 次`).join('，'))
  const hours = () => {
    const each = s.box.hours; if (!each.length) return null
    const top = Math.max(...each), at = each.indexOf(top)
    return h('section', [h('h3', '时段分布'), h('p', { class: 'none' }, `${at} 点至 ${at + 1} 点浏览最多，共 ${top} 次`),
      bars(each.map((n, i) => ({ key: i, tall: n / top, share: 1, tip: `${i} 点至 ${i + 1} 点：浏览 ${n} 次` })), false, `每个小时的浏览量：${each.map((n, i) => `${i} 点 ${n} 次`).join('，')}`, ['0 点', '6 点', '12 点', '18 点', '24 点'])])
  }
  const table = days => h('details', { key: 'table' }, [h('summary', '每日数据'), h('table', [h('thead', h('tr', ['日期', '访客数', '浏览量', '爬虫'].map(t => h('th', { scope: 'col' }, t)))),
    h('tbody', [...days].reverse().map(d => h('tr', { key: d.day }, [d.day, d.people, d.views, d.bots].map(t => h('td', t)))))])])
  const about = ({ days, from }) => {
    const real = days.slice(from), best = real.reduce((a, d) => d.people > a.people ? d : a), was = s.box.was
    return h('dl', { class: 'about' }, [['日均访客', `${Math.round(sum('people') / real.length)} 人`, change(sum('people'), was?.people)], ['总浏览量', `${sum('views')} 次`, change(sum('views'), was?.views)], ['单日最高', `${best.people} 人`, date(best)]].map(([name, value, more]) => h('div', [h('dt', name), h('dd', [value, more && h('small', more)])])))
  }
  return page('visits', '访问统计', {
    state: { at: -1, over: -1 }, load: () => visits.load(), fresh: true,
    view: k => {
      if (!s.box.on && !sum('views')) return empty(OFF)
      const box = shown(s.box), tabs = k.tabs(s.range, [[7, '7 天'], [30, '30 天'], [90, '90 天'], [365, '1 年']], n => { k.s.at = k.s.over = -1; k.soon(() => visits.pick(n)) })
      const odd = s.box.odd.length > 0 && k.none(`“自定义统计地址”中有无法识别的规则，已忽略：${s.box.odd.join('，')}`), extras = tops('自定义统计地址', s.box.extras, name => name)
      if (!sum('views')) return [tabs, odd, empty(s.box.since ? '所选时间内暂无访问' : '暂无访问数据'), h('div', { class: 'tops' }, [extras, lost()])]
      return [!s.box.on && k.none(OFF), h('div', { class: 'board' }, [today(k, box), tabs, chart(k, box), about(box)]),
        odd,
        h('div', { class: 'tops' }, [pages(k), tops('访问来源', s.box.sources, name => name), extras, lost()]),
        s.box.finer && h('p', { class: 'none since' }, `以下各项自 ${s.box.finer} 起统计`), hours(),
        h('div', { class: 'tops' }, [tops('设备类型', s.box.devices, known), tops('浏览器', s.box.browsers, known), tops('操作系统', s.box.systems, known)]), table(box.days.slice(box.from))]
    }
  })
}

export default (host, options) => visitsPlugin({
  blocks: [
    { id: 'all', path: '/visits', title: '访问统计', component: createPage(host, options), perm: 'visits:read', fits: ['page'] },
    { id: 'week', title: '访问统计', component: createWeek(host), fits: ['home', 'side', 'dialog'], at: ['home'], perm: 'visits:read', order: 60 }
  ]
})
