// 现成的访问统计页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive } from 'vue'
import { change, createVisits, roof, shown, visitsPlugin } from './index.js'
import { inZone, page, t } from './parts.js'
import { words } from './text.js'

const part = d => d.day.split('-').map(Number), date = d => { const [, m, n] = part(d); return t('date', { m, n }) }, short = d => part(d).slice(1).join('/')
const week = d => { const [y, m, n] = part(d); return new Date(Date.UTC(y, m - 1, n)).getUTCDay() }
const LAMP = ['...#####....', '..#######...', '..#+++++#...', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '.....#......', '...#####....']
const empty = text => h('div', { class: 'empty' }, [
  h('svg', { viewBox: '0 0 12 10', 'aria-hidden': 'true' }, [h('path', { class: 'glow', d: 'M3 3h5v1h1v2h1v2h1v2H0V8h1V6h1V4h1z' }), ...LAMP.flatMap((row, y) => [...row].map((c, x) => c !== '.' && h('path', { class: c === '+' ? 'bulb' : '', d: `M${x} ${y}h1v1h-1z` })))]),
  h('p', text)])

/** 看着的那一天：多少人、比前一天多还是少。没点就是今天 */
const today = (k, { days, from }, small = false) => {
  const last = days.length - 1, at = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over, d = days[at], was = at > from ? days[at - 1] : null
  const now = at === last, more = was ? d.people - was.people : 0, to = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }
  const which = now ? 'yes' : 'no', told = !was ? '' : !more ? t('vs.same', { now: which }) : more > 0 ? t('vs.more', { now: which, n: more }) : t('vs.less', { now: which, n: -more })
  const day = now ? t('today') : t('day.full', { date: date(d), week: t('week', { d: week(d) }) })
  return h('div', { class: 'today' }, [
    !small && h('div', { class: 'which' }, [
      h('button', { type: 'button', 'aria-label': t('day.back'), disabled: at <= from, onClick: () => to(at - 1) }, '‹'),
      h('strong', day),
      h('button', { type: 'button', 'aria-label': t('day.next'), disabled: now, onClick: () => to(at + 1) }, '›')]),
    h('div', { 'aria-live': 'polite' }, [
      h('p', { class: 'count' }, at < from ? h('span', t('day.none')) : [h('b', d.people), h('span', { class: 'people' }, t('visitors', { n: d.people })), h('span', { class: 'views' }, t('views', { n: d.views }))]),
      h('p', { class: 'told' }, [small && h('strong', day), h('span', { class: { more: more > 0, less: more < 0 } }, told)])])
  ])
}

const chart = (k, { days, from }) => {
  const last = days.length - 1, top = roof(Math.max(...days.map(d => d.views))), now = k.s.over < 0 ? k.s.at < 0 ? last : k.s.at : k.s.over
  const where = e => { const r = e.currentTarget.getBoundingClientRect(); return Math.min(last, Math.max(0, Math.floor((e.clientX - r.left) / r.width * days.length))) }
  const pin = n => { k.s.over = -1; k.s.at = n >= last ? -1 : Math.max(0, n) }, keys = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: last }
  const marks = days.length > 10 ? [0, 1, 2, 3].map(i => days[Math.round(last * i / 3)]) : null
  return h('div', { class: 'chart' }, [
    h('div', { class: { days: true, thin: days.length > 40, dense: days.length > 120 }, role: 'slider', tabindex: 0, 'aria-label': t('pick'), 'aria-valuemin': 0, 'aria-valuemax': last, 'aria-valuenow': now, 'aria-valuetext': t('pick.now', { date: date(days[now]), people: days[now].people, views: days[now].views }),
      onPointerdown: e => pin(where(e)), onPointermove: e => { if (e.pointerType === 'mouse') k.s.over = where(e); else pin(where(e)) }, onPointerleave: () => { k.s.over = -1 },
      onKeydown: e => { if (e.key in keys) { e.preventDefault(); pin(keys[e.key]) } } }, [
      h('span', { class: 'line', style: { bottom: '100%' } }, top), h('span', { class: 'line', style: { bottom: '50%' } }, top / 2),
      ...days.map((d, i) => h('i', { key: d.day, class: { on: i === now, yet: i < from }, style: { '--views': d.views / top, '--share': d.views && d.people / d.views } }))]),
    h('p', { class: { ends: true, each: !marks }, 'aria-hidden': 'true' }, marks ? marks.map(d => h('span', short(d))) : days.map((d, i) => h('span', { class: { on: i === now } }, i === last ? t('today.short') : t('week.short', { d: week(d) }))))
  ])
}

// 库里存的名字，换成给人看的。没列在这里的本来就是英文名
const NAMES = ['desktop', 'mobile', 'tablet', 'other', 'WeChat', 'QQ', 'UC', 'Baidu', 'Xiaomi', 'Huawei', 'vivo', 'OPPO', 'Samsung']
const known = name => NAMES.includes(name) ? t(`name.${name}`) : name
/** 只看个大概的小图，准确的数写在旁边。each 是 {key, tall, share, tip} */
const bars = (each, thin, label, ends) => h('div', { class: 'mini' }, [
  h('div', { class: { days: true, thin, dense: each.length > 120 }, role: 'img', 'aria-label': label }, each.map(d => h('i', { key: d.key, title: d.tip, style: { '--views': d.tall, '--share': d.share } }))),
  h('p', { class: 'ends', 'aria-hidden': 'true' }, ends.map(x => h('span', x)))])

/** 近 7 天的一小块，放在首页、侧边栏这些地方 */
export const createWeek = host => {
  inZone(host)
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  return page('visits', () => t('page.title'), {
    small: true, state: { at: -1, over: -1 }, load: () => visits.pick(7), fresh: true,
    view: k => {
      if (!sum('views')) return empty(s.box.on ? t('none.range') : t('off'))
      const box = shown(s.box)
      return [today(k, box, true), chart(k, box), host.go && h('div', { class: 'acts' }, k.button(t('all'), () => { k.shut(); host.go('/visits') }))]
    }
  })
}

/** title(地址) 把网页的地址换成标题，不给就显示地址 */
export const createPage = (host, { title = () => '' } = {}) => {
  inZone(host)
  const visits = createVisits(host, { reactive }), { s, sum } = visits
  // 长短条按最多的那一条算，先给 5 条，别的收着
  const tops = (name, items, show, note) => {
    if (!items.length) return null
    const row = p => h('li', { key: p.name, style: { '--w': p.number / items[0].number } }, [h('span', [show(p.name), note && h('small', note(p))]), h('b', p.number)])
    return h('section', [h('h3', name), h('ol', items.slice(0, 5).map(row)), items.length > 5 && h('details', { key: name }, [h('summary', t('rest', { n: items.length - 5 })), h('ol', items.slice(5).map(row))])])
  }
  const called = path => title(path) || (path === '/' ? t('home') : path), out = (path, text) => h('a', { href: s.box.site + encodeURI(path), target: '_blank', rel: 'noopener' }, text)
  // 点开的那一页：每天的浏览量和访客数。people 是空的，是旧版那几天没数
  const one = days => {
    if (!days) return h('div', { class: 'one' }, h('p', { class: 'none' }, t('loading')))
    const real = days.filter(d => d.views), top = Math.max(...days.map(d => d.views), 1), last = days.length - 1
    return h('div', { class: 'one' }, [
      bars(days.map(d => ({ key: d.day, tall: d.views / top, share: d.views && (d.people || 0) / d.views, tip: d.people == null ? t('one.tip', { date: date(d), n: d.views }) : t('pick.now', { date: date(d), people: d.people, views: d.views }) })), days.length > 40, t('one.label'), [short(days[0]), short(days[last])]),
      h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': t('daily') }, h('table', [h('thead', h('tr', [t('col.day'), t('col.people'), t('col.views')].map(x => h('th', { scope: 'col' }, x)))),
        h('tbody', real.reverse().map(d => h('tr', { key: d.day }, [d.day, d.people ?? t('uncounted'), d.views].map(x => h('td', x)))))])),
      s.box.site && h('p', { class: 'visit' }, out(s.one.path, t('visit')))])
  }
  const pages = k => {
    const all = visits.pages(), on = path => s.one?.path === path
    if (!all.length) return null
    const row = p => h('li', { key: p.name, class: { page: true, open: on(p.name) }, style: { '--w': p.number / all[0].number } }, [
      h('button', { type: 'button', 'aria-expanded': on(p.name), onClick: () => k.soon(() => visits.open(p.name)) }, called(p.name)), h('b', p.number), on(p.name) && one(s.one.days)])
    return h('section', [h('h3', t('pages')), h('ol', all.slice(0, 5).map(row)), all.length > 5 && h('details', { key: 'pages' }, [h('summary', s.more && all.length >= 30 ? t('rest.pages') : t('rest', { n: all.length - 5 })), h('ol', all.slice(5).map(row)),
      s.more && all.length >= 30 && h('div', { class: 'acts' }, k.button(t('more'), () => k.soon(visits.next)))])])
  }
  const lost = () => tops(t('lost'), s.box.lost, name => name, p => {
    const odd = p.number - p.inside - p.outside
    return [p.inside && t('lost.in', { n: p.inside }), p.outside && t('lost.out', { n: p.outside }), odd && t('lost.odd', { n: odd })].filter(Boolean).join(t('sep'))
  })
  const hours = () => {
    const each = s.box.hours; if (!each.length) return null
    const top = Math.max(...each), at = each.indexOf(top)
    return h('section', [h('h3', t('hours')), h('p', { class: 'none' }, t('hours.top', { a: at, b: at + 1, n: top })),
      bars(each.map((n, i) => ({ key: i, tall: n / top, share: 1, tip: t('hours.tip', { a: i, b: i + 1, n }) })), false, t('hours.label', { all: each.map((n, i) => t('hours.each', { a: i, n })).join(t('sep')) }), [0, 6, 12, 18, 24].map(a => t('hour', { a })))])
  }
  const table = days => h('details', { key: 'table' }, [h('summary', t('daily')), h('table', [h('thead', h('tr', [t('col.day'), t('col.people'), t('col.views'), t('col.bots')].map(x => h('th', { scope: 'col' }, x)))),
    h('tbody', [...days].reverse().map(d => h('tr', { key: d.day }, [d.day, d.people, d.views, d.bots].map(x => h('td', x)))))])])
  const about = ({ days, from }) => {
    const real = days.slice(from), best = real.reduce((a, d) => d.people > a.people ? d : a), was = s.box.was
    return h('dl', { class: 'about' }, [[t('avg'), t('n.people', { n: Math.round(sum('people') / real.length) }), change(sum('people'), was?.people, host)], [t('sum'), t('n.views', { n: sum('views') }), change(sum('views'), was?.views, host)], [t('best'), t('n.people', { n: best.people }), date(best)]].map(([name, value, more]) => h('div', [h('dt', name), h('dd', [value, more && h('small', more)])])))
  }
  return page('visits', () => t('page.title'), {
    state: { at: -1, over: -1 }, load: () => visits.load(), fresh: true,
    view: k => {
      if (!s.box.on && !sum('views')) return empty(t('off'))
      const box = shown(s.box), tabs = k.tabs(s.range, [7, 30, 90, 365].map(n => [n, t(`range.${n}`)]), n => { k.s.at = k.s.over = -1; k.soon(() => visits.pick(n)) })
      const odd = s.box.odd.length > 0 && k.none(t('odd', { all: s.box.odd.join(t('sep')) })), extras = tops(t('extras'), s.box.extras, name => name)
      if (!sum('views')) return [tabs, odd, empty(s.box.since ? t('none.range') : t('none')), h('div', { class: 'tops' }, [extras, lost()])]
      return [!s.box.on && k.none(t('off')), h('div', { class: 'board' }, [today(k, box), tabs, chart(k, box), about(box)]),
        odd,
        h('div', { class: 'tops' }, [pages(k), tops(t('sources'), s.box.sources, name => name), extras, lost()]),
        s.box.finer && h('p', { class: 'none since' }, t('finer', { day: s.box.finer })), hours(),
        h('div', { class: 'tops' }, [tops(t('devices'), s.box.devices, known), tops(t('browsers'), s.box.browsers, known), tops(t('systems'), s.box.systems, known)]), table(box.days.slice(box.from))]
    }
  })
}

export default (host, options) => visitsPlugin({
  // title 给旧版框架看，新版用 label，跟着语言变
  blocks: [
    { id: 'all', path: '/visits', title: '访问统计', label: () => words(host)('page.title'), // i18n: 旧版框架只认 title
      component: createPage(host, options), perm: 'visits:read', fits: ['page'] },
    { id: 'week', title: '访问统计', label: () => words(host)('page.title'), // i18n: 同上
      component: createWeek(host), fits: ['home', 'side', 'dialog'], at: ['home'], perm: 'visits:read', order: 60 }
  ]
})
