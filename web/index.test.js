import assert from 'node:assert/strict'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x')
register('data:text/javascript,' + encodeURIComponent(`export const resolve = (name, at, next) => name === 'eavekit-web' ? { url: ${JSON.stringify(stub)}, shortCircuit: true } : next(name, at)`))
const { createVisits, roof, shown, visitsPlugin } = await import('./index.js')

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
test('坐标顶上凑成好念的数，一两个人不会顶到天上', () => {
  assert.deepEqual([0, 1, 4, 5, 11, 58, 60, 61, 301, 13398].map(n => roof(n)), [4, 4, 4, 6, 20, 60, 60, 100, 400, 20000])
})
test('刚开始数的，从有数的那天画起，至少画 7 天', () => {
  const days = Array.from({ length: 30 }, (_, i) => ({ day: `2026-12-${String(i + 1).padStart(2, '0')}` })), look = since => { const { days: d, from } = shown({ days, since }); return [d.length, from] }
  assert.deepEqual(look('2026-12-29'), [7, 5])
  assert.deepEqual(look('2026-12-11'), [20, 0])
  assert.deepEqual([look('2026-01-01'), look(''), look(undefined)], [[30, 0], [30, 0], [30, 0]])
})
