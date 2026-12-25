'use strict'
const $ = s => document.querySelector(s)
const sources = {
  'yt-openai':'OpenAI','yt-anthropic':'Anthropic','yt-deepmind':'Google DeepMind',
  'yt-huggingface':'Hugging Face','yt-karpathy':'Andrej Karpathy',
  'yt-two-minute-papers':'Two Minute Papers','yt-yannic-kilcher':'Yannic Kilcher',
  'yt-ai-explained':'AI Explained','blog-openai':'OpenAI News','blog-deepmind':'Google DeepMind',
  'blog-huggingface':'Hugging Face Blog','blog-google-research':'Google Research',
  'blog-nvidia':'NVIDIA Technical Blog'
}
const paths = {
  home:'M2 11 12 2l10 9-2 1v9h-6v-7h-4v7H4v-9Z',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  calendar:'M3 5h18v16H3zM7 2v6m10-6v6M3 10h18m-11 6 2-2 2 2-2 2z',
  folder:'M2 5h8l3 3h9v13H2Z',
  box:'M12 2 2 7v11l10 5 10-5V7ZM2 7l10 5 10-5m-10 5v11',
  pulse:'M1 13h5l3-10 5 18 3-12 2 4h4',
  settings:'M9 4l1-2h4l1 2 3 1 2 0 2 4-2 2v3l2 2-2 4-3-1-2 1-1 2h-4l-1-2-3-1-2 1-2-4 2-2v-4L2 8l2-4 2 1ZM16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  file:'M4 2h10l6 6v14H4zM14 2v7h6M8 13h8m-8 4h6',
  check:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M6 12l4 4 8-9',
  alert:'M12 2 1.5 21h21ZM12 9v5m0 3v.1',
  code:'M6 7l-5 5 5 5m12-10 5 5-5 5M14 4l-4 16'
}
const icon = key => '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[key]+'"/></svg>'
const esc = value => String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const colors = [['#008aff','#4722bc'],['#a689ff','#6415b6'],['#ff9ec9','#981594'],['#008398','#00d7dd'],
  ['#ff4373','#f4154b'],['#0565ec','#053bb4'],['#ca55ff','#8212d7'],['#ffb000','#f06500']]
function avatar(letter,i) {
  const [a,b]=colors[i%colors.length]
  return `<span class="avatar" aria-hidden="true" style="--a:${a};--b:${b}">${esc(letter.toUpperCase())}</span>`
}
let lang='both',view='hot',expanded=false
try {
  const saved=localStorage.getItem('intel-language')
  if(['zh','en','both'].includes(saved)) lang=saved
} catch {}
const t=(zh,en)=>lang==='en'?en:zh
const data={}, missing=[]
const beijing = value => {
  const d=new Date(Date.parse(value)+8*3600000)
  return Number.isFinite(+d)?d.toISOString().slice(0,19).replace('T',' '):''
}
const today = ()=>beijing(new Date().toISOString()).slice(0,10)
const isToday=value=>beijing(value).slice(0,10)===today()
const sourceName=id=>Object.hasOwn(sources,id)?sources[id]:String(id||t('未知','Unknown'))
const listRows=v=>Array.isArray(v)?v.filter(r=>r && typeof r==='object' && !Array.isArray(r)):[]
const empty=msg=>`<p class="empty">${esc(msg)}</p>`
function link(url,title,css='') {
  const text=esc(title)
  try {
    const u=new URL(url)
    if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password)
      return `<a class="${css}" title="${text}" href="${esc(u.href)}" target="_blank" rel="noopener noreferrer">${text}</a>`
  } catch {}
  return ''
}
const tag=(value,color)=>`<span class="tag clip" style="--tag:${color}" title="${esc(value)}">${esc(value)}</span>`
function titles(zh,en) {
  const first=t(zh,en)
  const second=lang==='both'&&zh&&en?en:''
  return [first||t('未命名','Untitled'),second]
}
const labels={
  '新模型与产品发布':'Product release','论文与技术观点':'Research','融资与人事变动':'Funding & people',
  '政策与行业争议':'Policy & debate','其他':'Other','官方发布':'Official','本人发布':'Firsthand',
  '媒体转述':'Media','传闻待核实':'Unverified'
}
function renderHeader() {
  document.documentElement.lang=t('zh-CN','en')
  $('#brand').textContent=t('AI 情报工作台','AI Intel Desk')
  document.title=t('今日总览','Overview')+' · '+$('#brand').textContent
  $('#me').textContent=t('我','Me')
  $('#add').textContent=t('收录链接','Add link')
  $('#submit p').textContent=t('收录链接入口暂未开放。','Link submission is not available yet.')
  $('#menu').setAttribute('aria-label',t('菜单','Menu'))
  $('#search').placeholder=t('搜索条目、事件、来源','Search items, events, sources')
  $('#search').setAttribute('aria-label',$('#search').placeholder)
  document.querySelectorAll('[data-lang]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.lang===lang)))
  const nav=[['home','今日总览','Overview'],['layers','信息流','Feed'],['calendar','事件','Events'],
    ['folder','来源档案','Sources'],['box','GitHub 热门','GitHub'],['pulse','运行状态','Status']]
  $('nav').innerHTML=nav.map(([key,zh,en],i)=>`<button ${i?'disabled':'aria-current="page"'}>${icon(key)}${t(zh,en)}</button>`).join('')
  $('#settings').innerHTML=icon('settings')+t('设置','Settings')
  $('h1').textContent=t('今日事件','Today’s events')
  $('#ghTitle').innerHTML=icon('code')+t('GitHub 热门','GitHub')
  $('#stateTitle').innerHTML=icon('layers')+t('来源运行状态','Source status')
  $('#notice').hidden=!missing.length
  $('#notice').textContent=t('部分数据暂不可用 · ','Unavailable data · ')+missing.join(', ')
  $('#updated').textContent=t('数据最后更新时间 · 北京时间 ','Last data update · Beijing time ')+(beijing(data.status.last_success_at)||'—')
}
function stats(rows,events,logs) {
  const cards=[
    ['file','#348dff',t('今日新条目','New items'),rows.filter(r=>isToday(r.fetched_at)).length],
    ['calendar','#ae61ff',t('今日新事件','New events'),events.length],
    ['check','#00e49c',t('来源正常','Healthy feeds'),Object.values(logs).filter(r=>r.status==='success').length+'/13'],
    ['alert','#ffa336',t('待核实','Unverified'),data.events.filter(e=>e.status==='待核实').length]]
  $('#stats').innerHTML=cards.map(([key,tone,label,value])=>`
    <section class="stat" style="--tone:${tone}">
      <span class="square">${icon(key)}</span><div><label>${label}</label><strong>${value}</strong></div>
      <svg class="wave" viewBox="0 0 300 48" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="${key}" x1="0" y1="0" x2="0" y2="1">
          <stop stop-color="${tone}" stop-opacity=".8"/><stop offset=".57" stop-color="${tone}" stop-opacity=".1"/>
          <stop offset="1" stop-color="${tone}" stop-opacity=".36"/></linearGradient></defs>
        <path fill="url(#${key})" d="M0 48Q175 50 210 31T265 12T310 24V48Z"/>
        <path fill="none" stroke="${tone}" stroke-opacity=".72" d="M0 48Q175 50 210 31T265 12T310 24"/>
      </svg>
    </section>`).join('')
}
let current=[],index=new Map()
function renderEvents() {
  const term=$('#search').value.toLowerCase().trim()
  const cards=[]
  for(const event of current) {
    const items=(Array.isArray(event.item_ids)?event.item_ids:[]).map(id=>index.get(id)).filter(Boolean)
    const first=items.find(x=>x.source_id===event.first_source_id)||items[0]||{}
    const name=sourceName(event.first_source_id)
    const haystack=[name,event.title_zh,event.title_en,...items.flatMap(r=>[r.title,r.headline_zh,r.headline_en,r.summary_zh,r.summary_en,sourceName(r.source_id),r.info_type,r.credibility])]
    if(term&&!haystack.join(' ').toLowerCase().includes(term)) continue
    const [primary,secondary]=titles(first.headline_zh||event.title_zh,first.headline_en||event.title_en)
    const sentence=t(first.summary_zh,first.summary_en)
    const count=new Set(items.map(r=>r.source_id)).size||'—'
    const clock=beijing(event.first_seen_at).slice(11,16)
    const tags=[first.info_type,first.credibility].filter(Boolean).map(v=>tag(t(v,labels[v]||v),
      ({'官方发布':'#00d688','本人发布':'#018cff','媒体转述':'#ff9b25','传闻待核实':'#fa618a'})[v]||'#9a4bff')).join('')
    cards.push(`<article class="card">${avatar(name[0],cards.length%4)}
      <div class="cardBody"><h3 class="clip" title="${esc(primary)}">${esc(primary)}</h3>
      ${secondary?`<p class="subtitle clip" lang="en" title="${esc(secondary)}">${esc(secondary)}</p>`:''}
      ${sentence?`<p class="sentence">${esc(sentence)}</p>`:''}
      <div class="tags">${tags}</div>
      <div class="cardEnd"><div class="meta">${count} ${t('个来源',count===1?'source':'sources')} · ${t('首发','First')} ${esc(name)} · ${t('北京时间','Beijing')} ${clock}</div>
      ${link(first.url,t('查看原文 ↗','Original ↗'))}</div></div></article>`)
  }
  $('#cards').innerHTML=cards.join('')||empty(term?t('没有匹配的今日事件','No matches today'):t('今天暂无新事件','No new events today'))
}
function renderRepos() {
  const rows=data.github_hot.filter(r=>typeof r.full_name==='string'&&r.full_name.includes('/')&&
    (view==='hot'||Date.parse(r.created_at)>Date.now()-90*86400000))
  document.querySelectorAll('[data-view]').forEach((b,i)=>{
    b.textContent=i?t('新兴','New'):t('热门','Hot')
    b.setAttribute('aria-pressed',String(b.dataset.view===view))
  })
  $('#more').hidden=rows.length<=5
  $('#more').textContent=expanded?t('收起 ↑','Less ↑'):t('查看全部 →','All →')
  $('#more').setAttribute('aria-expanded',String(expanded))
  $('#repos').innerHTML=rows.slice(0,expanded?rows.length:5).map((r,i)=>{
    const name=r.full_name.split('/').pop()
    const topic=String(Array.isArray(r.tags)&&r.tags[0]||'GitHub').replace(/^topic:/,'')
    const growth=r.growth_7d==null?t('暂无增长数据','No growth data'):t('7 天 ','7d ')+(r.growth_7d>0?'+':'')+r.growth_7d
    const date=beijing(r.updated_at)
    const tags=['#cb4bff','#7266ef','#00bfea','#9257f2']
    const summary=t(r.summary_zh,r.summary_en)
    const hint=lang==='both'&&r.summary_en?r.summary_en:summary
    return `<article class="repo"><span class="place">${i+1}</span><div class="repoBody"><div class="repoLine">
      ${avatar(name[0]||'G',[0,1,3,4][i%4])}
      <div class="repoTitle">${link('https://github.com/'+r.full_name,r.full_name,'clip')}<p class="small">${esc(growth)}</p></div>
      ${tag(topic,tags[i%4])}
      <div class="star" title="${esc(r.stars)} Stars"><i>★</i> ${Number(r.stars)>=1000?(r.stars/1000).toFixed(1)+'k':esc(r.stars)}
        <div class="small" title="${date} UTC+8">${t('更新','Updated')} ${date.slice(5,10)||'—'}</div></div></div>
      ${summary?`<p class="summary" title="${esc(hint)}">${esc(summary)}</p>`:''}</div></article>`
  }).join('')||empty(t('暂无符合条件的项目','No matching projects'))
}
function state(code) {
  const names={success:t('正常','OK'),partial:t('部分失败','Partial'),failed:t('失败','Failed'),skipped:t('跳过','Skipped')}
  return `<span class="state ${Object.hasOwn(names,code)?code:'unknown'}">${Object.hasOwn(names,code)?names[code]:t('暂无记录','No data')}</span>`
}
function renderStatus(logs) {
  const status=data.status
  $('#collect').innerHTML=state(status.collect)
  function origin(letter,i,title,code,reason='') {
    return `<div class="origin">${avatar(letter,i)}<span class="name">${title}</span>${state(code)}</div>`+
      (reason?`<p class="reason">${esc(reason)}</p>`:'')
  }
  function group(prefix,letter,i,title) {
    const ids=Object.keys(sources).filter(id=>id.startsWith(prefix))
    const bad=ids.filter(id=>logs[id]?.status==='failed')
    const ok=ids.filter(id=>logs[id]?.status==='success').length
    const code=ok===ids.length?'success':bad.length===ids.length?'failed':bad.length||ok?'partial':'unknown'
    return origin(letter,i,title,code,bad.map(id=>sources[id]+' · '+(logs[id].error||t('未知错误','Unknown error'))).join(' / '))
  }
  const githubError=data.run_log.findLast(x=>String(x.source_id).startsWith('github:')&&x.status==='failed')
  const failed=data.items.filter(x=>x.status==='failed')
  const pending=data.items.filter(x=>x.status==='pending').length
  const labeled=data.items.filter(x=>x.status==='labeled').length
  const issue=data.run_log.findLast(x=>['label','merge'].includes(x.source_id)&&x.status==='failed')
  $('#sources').innerHTML=group('yt-','Y',4,t('YouTube 频道','YouTube channels'))+
    group('blog-','B',5,t('官方博客','Official blogs'))+
    origin('G',6,'GitHub',status.github,['partial','failed'].includes(status.github)?githubError?.error:'')+
    origin('M',7,t('标注与归并','Label & merge'),status.label,status.label==='partial'?t('部分条目标注未完成，已保留成功结果','Some labels failed. Successful results were kept.'):status.label==='failed'?issue?.error:'')
  $('#checks summary').textContent=t(`运行详情 · 已标注 ${labeled} · 待标注 ${pending} · 失败 ${failed.length}`,
    `Details · Labeled ${labeled} · Pending ${pending} · Failed ${failed.length}`)
  const row=(text,code)=>`<div class="row">${esc(text)}${state(code)}</div>`
  $('#steps').innerHTML=[['collect','采集','Collection'],['label','标注与归并','Label & merge'],['github','GitHub','GitHub'],
    ['commit','提交','Commit'],['deploy','部署','Deploy']].map(([k,z,e])=>row(t(z,e),status[k])).join('')+
    Object.entries(sources).map(([id,name])=>row(name+(id.startsWith('yt-')?' · YouTube':' · Blog'),logs[id]?.status)).join('')+
    '<h3>'+t('待人工处理','Needs review')+'</h3>'+
    (failed.map(x=>`<p>${link(x.url,x.title)} · ${esc(x.source_id)} · ${esc(x.last_error)} · ${t('累计失败','Failures')} ${esc(x.retry_count)}</p>`).join('')||t('暂无失败条目','No failed items'))
}
function render() {
  renderHeader()
  const latest={}
  for(const entry of data.run_log) {
    const id=entry.source_id
    if(Object.hasOwn(sources,id)&&(!latest[id]||entry.date>=latest[id].date)) latest[id]=entry
  }
  index=new Map(data.items.map(x=>[x.id,x]))
  current=data.events.filter(e=>isToday(e.first_seen_at)).sort((a,b)=>Date.parse(b.first_seen_at)-Date.parse(a.first_seen_at))
  stats(data.items,current,latest)
  renderEvents()
  renderRepos()
  renderStatus(latest)
}
async function start() {
  const root=location.pathname.endsWith('/web/')||location.pathname.endsWith('/web/index.html')?'../data/':'./data/'
  await Promise.all(['items','events','status','github_hot','run_log'].map(async key=>{
    const isStatus=key==='status'
    try {
      const response=await fetch(root+key+'.json',{cache:'no-store'})
      if(!response.ok) throw Error()
      const value=await response.json()
      if(!value||typeof value!=='object'||Array.isArray(value)===isStatus) throw Error()
      data[key]=isStatus?value:listRows(value)
    } catch {
      data[key]=isStatus?{}:[]
      missing.push(key+'.json')
    }
  }))
  render()
  $('#language').onclick=event=>{
    if(!event.target.dataset.lang)return
    lang=event.target.dataset.lang
    try {localStorage.setItem('intel-language',lang)} catch {}
    render()
  }
  $('#search').oninput=renderEvents
  $('#views').onclick=event=>{
    if(!event.target.dataset.view)return
    view=event.target.dataset.view
    expanded=false
    renderRepos()
  }
  $('#more').onclick=()=>{expanded=!expanded;renderRepos()}
  $('#menu').onclick=()=>$('#menu').setAttribute('aria-expanded',String($('#sidebar').classList.toggle('open')))
  $('nav').onclick=e=>{
    if(e.target.closest('[aria-current]')) {
      $('#sidebar').classList.remove('open')
      $('#menu').setAttribute('aria-expanded','false')
      window.scrollTo(0,0)
    }
  }
  $('#add').onclick=e=>{e.preventDefault();$('#submit').showModal()}
  let day=today()
  setInterval(()=>{if(day!==today()){day=today();render()}},30000)
}
$('#ribbon').innerHTML='<defs><linearGradient id="glow"><stop stop-color="#9327ff"/><stop offset=".57" stop-color="#056bff"/><stop offset="1" stop-color="#2539c3"/></linearGradient></defs>'+
  Array.from({length:100},(_,i)=>`<path d="M-5 ${36+i*1.67} C72 ${184+i*.26} 114 ${130-i*.92} 215 ${166-i*.9}" stroke="url(#glow)" opacity="${.05+i*.003}" fill="none"/>`).join('')
start()
