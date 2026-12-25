// Run the production dashboard against only the temporary Pages files.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const site = process.argv[2]
const read = name => fs.readFileSync(path.join(site, name), 'utf8')
const event = JSON.parse(read('data/events.json'))[0]
class Clock extends Date {
  constructor(...args) { super(...(args.length ? args : [event.first_seen_at])) }
}
async function render(label) {
  const nodes = {}
  const document = {
    documentElement: {},
    querySelector: key => nodes[key] ??= {value:'', setAttribute() {}},
    querySelectorAll: () => []
  }
  const fetch = async url => {
    assert.match(url, /^\.\/data\/(status|events|items|github_hot|run_log)\.json$/)
    const data = JSON.parse(read(url))
    if (url.endsWith('/status.json')) data.label = label
    return {ok:true, json:async () => data}
  }
  vm.runInNewContext(read('dashboard.js'), {
    document, Date:Clock, URL, location:{pathname:'/'}, fetch, setInterval() {}
  })
  await new Promise(resolve => setImmediate(resolve))
  assert.ok(nodes['#cards'].innerHTML.includes(event.title_zh))
  assert.ok(nodes['#cards'].innerHTML.includes('2 个来源'))
  assert.ok(nodes['#repos'].innerHTML.includes('example/demo'))
  const text = {success:'正常',partial:'部分失败',failed:'失败'}[label]
  assert.ok(nodes['#steps'].innerHTML.includes('标注与归并<span class="state '+label+'">'+text))
  assert.ok(nodes['#sources'].innerHTML.includes('标注与归并</span><span class="state '+label+'">'+text))
}
Promise.all(['success','partial','failed'].map(render)).then(() =>
  console.log('daily dashboard: 1 event, 2 sources, GitHub, label success/partial/failed PASS'))
