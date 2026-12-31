import assert from 'node:assert/strict'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x')
register('data:text/javascript,' + encodeURIComponent(`export const resolve = (name, at, next) => name === 'eavekit-web' ? { url: ${JSON.stringify(stub)}, shortCircuit: true } : next(name, at)`))
const { change, createVisits, roof, shown, visitsPlugin } = await import('./index.js')

test('报名字、版本和菜单', () => {
  assert.deepEqual(visitsPlugin(), { name: 'visits', protocol: '0.1', blocks: [] })
})
test('换天数时，后到的旧结果不盖掉新的', async () => {
  const wait = {}, api = { get: (path, { days }) => new Promise(ok => { wait[days] = () => ok({ days: [{ views: days, people: 1 }, { views: 1, people: 1 }] }) }) }
  const v = createVisits({ api }), a = v.load(), b = v.pick(7)
  wait[7](); await b
  wait[30](); await a
  assert.equal(v.sum('views'), 8)
})
test('点开一页看每天的，再点收起；换了天数，先前的结果不要了', async () => {
  const wait = {}, api = { get: (path, q) => path === '/visits/page' ? new Promise(ok => { wait[q.path] = () => ok({ days: [{ views: q.days, people: 1 }] }) }) : Promise.resolve({ days: [], pages: [] }) }
  const v = createVisits({ api }), a = v.open('/a/'), b = v.open('/b/')
  wait['/b/'](); await b
  wait['/a/'](); await a
  assert.deepEqual(v.s.one, { path: '/b/', days: [{ views: 30, people: 1 }] })
  await v.open('/b/')
  assert.equal(v.s.one, null)
  const c = v.open('/c/')
  await v.pick(7)
  wait['/c/'](); await c
  assert.equal(v.s.one, null)
})
test('取不到时收起来，错误交给页面说', async () => {
  const v = createVisits({ api: { get: async () => { throw new Error('断网') } } })
  await assert.rejects(v.open('/a/'), /断网/)
  assert.equal(v.s.one, null)
})
test('总榜接着往后列，重复的不列两遍', async () => {
  const asked = [], api = { get: async (path, q) => path === '/visits' ? { pages: [{ name: '/a/', number: 9 }, { name: '/b/', number: 8 }] } : (asked.push(q), { pages: [{ name: '/b/', number: 8 }, { name: '/c/', number: 1 }], more: false }) }
  const v = createVisits({ api })
  await v.load(); await v.next()
  assert.deepEqual([v.pages().map(p => p.name), v.s.more, asked], [['/a/', '/b/', '/c/'], false, [{ days: 30, skip: 2 }]])
  await v.pick(7)
  assert.deepEqual([v.pages().length, v.s.more], [2, true])
})
test('和上一段比，没有完整的数就不比', () => {
  assert.deepEqual([change(150, 100), change(50, 100), change(100, 100), change(5, 0), change(5, undefined)], ['较上一时段增加 50%', '较上一时段减少 50%', '与上一时段持平', '', ''])
})
test('坐标顶上凑成好念的数，一两个人不会顶到天上', () => {
  assert.deepEqual([0, 1, 4, 5, 11, 58, 60, 61, 301, 13398].map(n => roof(n)), [4, 4, 4, 6, 20, 60, 60, 100, 400, 20000])
})
test('刚开始数的，从有数的那天画起，至少画 7 天', () => {
  const days = Array.from({ length: 30 }, (_, i) => ({ day: `2026-12-${String(i + 1).padStart(2, '0')}` })), look = since => { const { days: d, from } = shown({ days, since }); return [d.length, from] }
  assert.deepEqual(look('2026-12-29'), [7, 5])
  assert.deepEqual(look('2026-12-11'), [20, 0])
  assert.deepEqual([look('2026-01-01'), look(''), look(undefined)], [[30, 0], [30, 0], [30, 0]])
})
