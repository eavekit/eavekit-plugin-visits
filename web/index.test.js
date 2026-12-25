import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createVisits, visitsPlugin } from './index.js'

test('报名字、版本和菜单', () => {
  assert.deepEqual(visitsPlugin(), { name: 'visits', protocol: '0.1', requires: [], menus: [] })
})
test('换天数时，后到的旧结果不盖掉新的', async () => {
  const wait = {}, api = { get: (path, { days }) => new Promise(ok => { wait[days] = () => ok({ days: [{ views: days, people: 1 }, { views: 1, people: 1 }] }) }) }
  const v = createVisits({ api }), a = v.load(), b = v.pick(7)
  wait[7](); await b
  wait[30](); await a
  assert.equal(v.sum('views'), 8)
})
