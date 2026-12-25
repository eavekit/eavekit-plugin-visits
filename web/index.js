// 访问统计的前端：只有逻辑，页面由站点写。菜单由站点传进来
export const visitsPlugin = ({ menus = [] } = {}) => ({ name: 'visits', protocol: '0.1', requires: [], menus })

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
