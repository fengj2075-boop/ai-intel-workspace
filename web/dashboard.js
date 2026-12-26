'use strict'
const $ = s => document.querySelector(s)
// Public fields from data/sources.csv, available even when GitHub limits anonymous reads.
let directory = [
  ["yt-openai", "OpenAI", "youtube", true],
  ["yt-anthropic", "Anthropic", "youtube", true],
  ["yt-deepmind", "Google DeepMind", "youtube", true],
  ["yt-huggingface", "Hugging Face", "youtube", true],
  ["yt-karpathy", "Andrej Karpathy", "youtube", true],
  ["yt-two-minute-papers", "Two Minute Papers", "youtube", true],
  ["yt-yannic-kilcher", "Yannic Kilcher", "youtube", true],
  ["yt-ai-explained", "AI Explained", "youtube", true],
  ["blog-openai", "OpenAI News", "blog", true],
  ["blog-deepmind", "Google DeepMind", "blog", true],
  ["blog-huggingface", "Hugging Face Blog", "blog", true],
  ["blog-google-research", "Google Research", "blog", true],
  ["blog-nvidia", "NVIDIA Technical Blog", "blog", true],
  ["repo-openai", "openai/openai-python", "github_repo", false],
].map(([id,name,kind,enabled])=>({id,name,kind,enabled}))
const sources = Object.fromEntries(directory.filter(x=>x.enabled).map(x=>[x.id,x.name]))
const routes=['overview','feed','events','sources','github','status']
const shortcuts={
  'feed?today':['今日新条目','New items today'],
  'events?today':['今日新事件','New events today'],
  'sources?healthy':['正常来源','Healthy sources'],
  'events?unverified':['待核实事件','Unverified events']
}
const route=()=>location.hash?.slice(1)||'overview'
const activePage=()=>routes.includes(route())?route():Object.hasOwn(shortcuts,route())?route().split('?')[0]:'overview'
let page=activePage()
const filters={source_id:'',info_type:'',relevance:''}
const term=()=>$('#search').value.toLowerCase().trim()
const matches=(...fields)=>fields.join(' ').toLowerCase().includes(term())
const paths = {
  home:'M2 11 12 2l10 9-2 1v9h-6v-7h-4v7H4v-9Z',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  calendar:'M3 5h18v16H3zM7 2v6m10-6v6M3 10h18m-11 6 2-2 2 2-2 2z',
  folder:'M2 5h8l3 3h9v13H2Z',
  box:'M12 2 2 7v11l10 5 10-5V7ZM2 7l10 5 10-5m-10 5v11',
  pulse:'M1 13h5l3-10 5 18 3-12 2 4h4',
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
const data={status:{},items:[],events:[],run_log:[],github_hot:[]}, missing=[]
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
  const second=lang==='both'&&zh&&en&&zh!==en?en:''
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
  $('#closeMenu').setAttribute('aria-label',t('关闭菜单','Close menu'))
  $('#menu').setAttribute('aria-label',t('菜单','Menu'))
  $('.search').hidden=page==='status'
  $('#search').placeholder=page==='github'?t('搜索项目、主题','Search projects and topics'):
    page==='sources'?t('搜索来源','Search sources'):t('搜索条目、事件、来源','Search items, events, sources')
  $('#search').setAttribute('aria-label',$('#search').placeholder)
  document.querySelectorAll('[data-lang]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.lang===lang)))
  const nav=[['home','今日总览','Overview'],['layers','信息流','Feed'],['calendar','事件','Events'],
    ['folder','来源档案','Sources'],['box','GitHub 热门','GitHub'],['pulse','运行状态','Status']]
  $('nav').innerHTML=nav.map(([key,zh,en],i)=>`<a href="#${routes[i]}" ${page===routes[i]?'aria-current="page"':''}>${icon(key)}${t(zh,en)}</a>`).join('')
  const [,zh,en]=nav[routes.indexOf(page)]
  const scoped=Object.hasOwn(shortcuts,route())
  const heading=scoped?t(...shortcuts[route()]):t(zh,en)
  document.title=heading+' · '+$('#brand').textContent
  $('h1').innerHTML=(page==='overview'?t('今日事件','Today’s events'):heading)+'<span id="resultCount"></span>'+
    (scoped?`<a class="allResults" href="#${page}">${t('查看全部','Show all')} →</a>`:'')
  const overview=page==='overview'
  $('#stats').hidden=!overview
  $('.columns').className=overview?'columns':'columns single'
  $('.events').hidden=['github','status'].includes(page)
  $('.right').hidden=!overview&&!$('.events').hidden
  $('#githubPanel').hidden=!overview&&page!=='github'
  $('#statusPanel').hidden=!overview&&page!=='status'
  $('#filters').hidden=page!=='feed'
  $('#ghTitle').innerHTML=icon('code')+t('GitHub 热门','GitHub')
  $('#stateTitle').innerHTML=icon('layers')+t('来源运行状态','Source status')
  $('#notice').hidden=!missing.length
  $('#notice').textContent=t('部分数据暂不可用 · ','Unavailable data · ')+missing.join(', ')
  $('#updated').textContent=t('数据最后更新时间 · 北京时间 ','Last data update · Beijing time ')+(beijing(data.status.last_success_at)||'—')
}
function stats(rows,events,logs) {
  const cards=[
    ['feed?today','file','#348dff',t('今日新条目','New items'),rows.filter(r=>isToday(r.fetched_at)).length],
    ['events?today','calendar','#ae61ff',t('今日新事件','New events'),events.length],
    ['sources?healthy','check','#00e49c',t('来源正常','Healthy feeds'),Object.values(logs).filter(r=>r.status==='success').length+'/'+Object.keys(sources).length],
    ['events?unverified','alert','#ffa336',t('待核实','Unverified'),data.events.filter(e=>e.status==='待核实').length]]
  $('#stats').innerHTML=cards.map(([target,key,tone,label,value])=>`
    <a href="#${target}" class="stat" style="--tone:${tone}">
      <span class="square">${icon(key)}</span><div><span class="statLabel">${label}</span><strong>${value}</strong></div>
      <svg class="wave" viewBox="0 0 300 48" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="${key}" x1="0" y1="0" x2="0" y2="1">
          <stop stop-color="${tone}" stop-opacity=".8"/><stop offset=".57" stop-color="${tone}" stop-opacity=".1"/>
          <stop offset="1" stop-color="${tone}" stop-opacity=".36"/></linearGradient></defs>
        <path fill="url(#${key})" d="M0 48Q175 50 210 31T265 12T310 24V48Z"/>
        <path fill="none" stroke="${tone}" stroke-opacity=".72" d="M0 48Q175 50 210 31T265 12T310 24"/>
      </svg>
    </a>`).join('')
}
let current=[],index=new Map()
function renderEvents() {
  const feed=page==='feed'
  const term=$('#search').value.toLowerCase().trim()
  const cards=[]
  for(const event of current) {
    const items=(Array.isArray(event.item_ids)?event.item_ids:[]).map(id=>index.get(id)).filter(Boolean)
    const first=items.find(x=>x.source_id===event.first_source_id)||items[0]||{}
    if(feed&&Object.entries(filters).some(([key,value])=>value&&String(first[key]??'')!==value)) continue
    const name=sourceName(event.first_source_id)
    const haystack=[name,event.title_zh,event.title_en,...items.flatMap(r=>[r.title,r.headline_zh,r.headline_en,r.summary_zh,r.summary_en,sourceName(r.source_id),r.info_type,r.credibility])]
    if(term&&!haystack.join(' ').toLowerCase().includes(term)) continue
    const [primary,secondary]=titles(first.headline_zh||event.title_zh||first.title,first.headline_en||event.title_en||first.title)
    const sentence=t(first.summary_zh,first.summary_en)
    const count=new Set(items.map(r=>r.source_id)).size||'—'
    const clock=beijing(route()==='feed?today'?first.fetched_at:event.first_seen_at).slice(page==='overview'?11:0,16).replaceAll('-','&#8209;')
    const byline=feed?'':count+' '+t('个来源',count===1?'source':'sources')+' · '+t('首发','First')+' '
    const score=first.relevance!=null?t('相关度 ','Relevance ')+first.relevance+'/5':
      first.status==='failed'?t('标注失败','Failed'):t('待标注','Pending')
    const tags=[first.info_type,first.credibility].filter(Boolean).map(v=>tag(t(v,labels[v]||v),
      ({'官方发布':'#00d688','本人发布':'#018cff','媒体转述':'#ff9b25','传闻待核实':'#fa618a'})[v]||'#9a4bff')).join('')
    cards.push(`<article class="card">${avatar(name[0],cards.length%4)}
      <div class="cardBody"><h3 class="clip" title="${esc(primary)}">${esc(primary)}</h3>
      ${secondary?`<p class="subtitle clip" lang="en" title="${esc(secondary)}">${esc(secondary)}</p>`:''}
      ${sentence?`<p class="sentence">${esc(sentence)}</p>`:''}
      <div class="tags">${tags}${feed?tag(score,'#56abff'):''}</div>
      <div class="cardEnd"><div class="meta">${byline}${esc(name)} · ${route()==='feed?today'?t('入库 · ','Collected · '):''}${t('北京时间','Beijing')} ${clock}</div>
      ${link(first.url,t('查看原文 ↗','Original ↗'))}</div></div></article>`)
  }
  if(page!=='overview') $('#resultCount').textContent=cards.length
  $('#cards').innerHTML=cards.join('')||empty(page!=='overview'?t('暂无符合条件的内容','No matching results'):term?t('没有匹配的今日事件','No matches today'):t('今天暂无新事件','No new events today'))
}
function renderRepos() {
  const rows=data.github_hot.filter(r=>typeof r.full_name==='string'&&r.full_name.includes('/')&&
    (page!=='github'||matches(r.full_name,r.description,r.summary_zh,r.summary_en,r.tags))&&
    (view==='hot'||Date.parse(r.created_at)>Date.now()-90*86400000))
  document.querySelectorAll('[data-view]').forEach((b,i)=>{
    b.textContent=i?t('新兴','New'):t('热门','Hot')
    b.setAttribute('aria-pressed',String(b.dataset.view===view))
  })
  $('#more').hidden=page==='github'||rows.length<=5
  $('#more').textContent=expanded?t('收起 ↑','Less ↑'):t('查看全部 →','All →')
  $('#more').setAttribute('aria-expanded',String(expanded))
  $('#repos').innerHTML=rows.slice(0,expanded||page==='github'?rows.length:5).map((r,i)=>{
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
function renderFilters() {
  const options=[
    ['source_id',t('来源','Source'),[...new Set(data.items.map(x=>x.source_id))],sourceName],
    ['info_type',t('信息类型','Type'),[...new Set(data.items.map(x=>x.info_type).filter(Boolean))],v=>t(v,labels[v]||v)],
    ['relevance',t('相关度','Relevance'),[5,4,3,2,1],v=>v+'/5']
  ]
  $('#filters').innerHTML=options.map(([key,title,values,name])=>
    `<label>${title}<select name="${key}"><option value="">${t('全部','All')}</option>`+
    values.map(v=>`<option value="${esc(v)}" ${filters[key]===String(v)?'selected':''}>${esc(name(v))}</option>`).join('')+
    '</select></label>').join('')+`<button type="button" id="clearFilters">${t('重置','Reset')}</button>`
  $('#clearFilters').disabled=!Object.values(filters).some(Boolean)
}

// Quoted fields may contain commas, line breaks or escaped quotes.
function parseDirectory(text) {
  const rows=[]
  let row=[],field='',quoted=false
  text=text.replace(/^\uFEFF/,'')+'\n'
  for(let i=0;i<text.length;i++){
    const ch=text[i]
    if(ch==='"'){
      if(quoted&&text[i+1]==='"'){field+='"';i++}
      else quoted=!quoted
    }else if(!quoted&&(ch===','||ch==='\n')){
      row.push(field.trim())
      field=''
      if(ch==='\n'){if(row[0])rows.push(row);row=[]}
    }else field+=ch
  }
  const header=rows.shift()||[]
  if(quoted||!rows.length||!['id','name','kind','enabled'].every(k=>header.includes(k))) throw Error()
  return rows.map(fields=>{
    const get=k=>fields[header.indexOf(k)]
    if(!get('name')||!get('id')||!get('kind'))throw Error()
    return {id:get('id'),name:get('name'),kind:get('kind'),enabled:get('enabled')?.toLowerCase()==='true'}
  })
}
let directoryState='idle'
async function loadDirectory(){
  directoryState='loading'
  try {
    const local=['localhost','127.0.0.1'].includes(location.hostname)
    const url=local?root+'sources.csv':'https://api.github.com/repos/fengj2075-boop/ai-intel-workspace/contents/data/sources.csv?ref=main'
    const response=await fetch(url,{headers:{Accept:'application/vnd.github.raw+json'},
      credentials:'omit',signal:AbortSignal.timeout(8000)})
    if(!response.ok)throw Error()
    directory=parseDirectory(await response.text())
    directoryState='ready'
  }catch{directoryState='fallback'}
  if(page==='sources') renderProfiles()
}
let latest={}
function renderProfiles(){
  const cards=[]
  for(const {id,name,kind,enabled} of directory){
    if(route()==='sources?healthy'&&(!enabled||latest[id]?.status!=='success'))continue
    const type=({youtube:'YouTube',blog:t('官方博客','Blog'),github_repo:'GitHub'})[kind]||kind
    if(!matches(name,id,type)) continue
    const items=data.items.filter(x=>x.source_id===id)
    const fetched=items.map(x=>beijing(x.fetched_at)).sort().at(-1)
    const log=latest[id]
    cards.push(`<article class="profile panel">
      <div><strong>${esc(name)}</strong><small>${esc(type)}</small></div>
      <div><small>${t('最近入库 · 北京时间','Last item · Beijing')}</small>${fetched||'—'}</div>
      <div><small>${t('条目数','Items')}</small>${items.length}</div>
      <div><small>${t('最近抓取','Last fetch')} ${esc(log?.date)}${log?' UTC':''}</small>
      ${enabled?state(log?.status):t('已停用','Disabled')} ${esc(log?.error)}</div>
    </article>`)
  }
  const note=directoryState==='ready'?'':empty(directoryState==='loading'?t('正在读取来源档案…','Loading sources…'):
    t('暂时无法读取 CSV，显示随页面保存的来源名单。','CSV unavailable. Showing the bundled source list.'))
  $('#resultCount').textContent=cards.length
  $('#cards').innerHTML=note+(cards.join('')||empty(t('没有匹配的来源','No matching sources')))
}
function results(){
  if(page==='sources') renderProfiles()
  else if(page==='github') renderRepos()
  else if(page!=='status') renderEvents()
}
function render() {
  renderHeader()
  latest=Object.create(null)
  for(const entry of data.run_log) {
    const id=entry.source_id
    if(!latest[id]||entry.date>=latest[id].date) latest[id]=entry
  }
  index=new Map(data.items.map(x=>[x.id,x]))
  if(page==='overview'||page==='events'){
    current=data.events.filter(e=>{
      if(page==='overview'||route()==='events?today')return isToday(e.first_seen_at)
      return route()!=='events?unverified'||e.status==='待核实'
    }).sort((a,b)=>Date.parse(b.first_seen_at)-Date.parse(a.first_seen_at))
    if(page==='overview')stats(data.items,current,Object.fromEntries(Object.keys(sources).filter(id=>latest[id]).map(id=>[id,latest[id]])))
  }
  if(page==='feed'){
    current=data.items.filter(x=>route()!=='feed?today'||isToday(x.fetched_at))
      .map(x=>({item_ids:[x.id],first_source_id:x.source_id,first_seen_at:x.published_at}))
      .sort((a,b)=>Date.parse(b.first_seen_at)-Date.parse(a.first_seen_at))
    renderFilters()
  }
  if(page==='sources'&&directoryState==='idle')loadDirectory()
  if(page==='overview')renderRepos()
  if(page==='overview'||page==='status')renderStatus(latest)
  results()
}
function menu(open){
  $('#sidebar').classList.toggle('open',open)
  $('#menu').setAttribute('aria-expanded',String(open))
  $('#shade').hidden=!open
}
const root=location.pathname.endsWith('/web/')||location.pathname.endsWith('/web/index.html')?'../data/':'./data/'
async function start() {
  page=activePage()
  $('#checks').open=page==='status'
  let loading=true
  function paint(){
    if(!loading)return render()
    renderHeader()
    $('#notice').hidden=false
    $('#notice').textContent=t('正在加载数据…','Loading data…')
  }
  paint()
  globalThis.onhashchange=()=>{
    page=activePage()
    $('#search').value=''
    for(const key of Object.keys(filters))filters[key]=''
    $('#checks').open=page==='status'
    expanded=false
    menu(false)
    paint()
    globalThis.scrollTo(0,0)
  }
  $('#language').onclick=event=>{
    if(!event.target.dataset.lang)return
    lang=event.target.dataset.lang
    try {localStorage.setItem('intel-language',lang)} catch {}
    paint()
  }
  $('#search').oninput=()=>{if(!loading)results()}
  $('#filters').onchange=e=>{
    filters[e.target.name]=e.target.value
    $('#clearFilters').disabled=!Object.values(filters).some(Boolean)
    results()
  }
  $('#filters').onclick=e=>{
    if(e.target.id!=='clearFilters')return
    for(const key of Object.keys(filters))filters[key]=''
    renderFilters()
    results()
  }
  $('#views').onclick=event=>{
    if(!event.target.dataset.view)return
    view=event.target.dataset.view
    expanded=false
    renderRepos()
  }
  $('#more').onclick=()=>{expanded=!expanded;renderRepos()}
  $('#menu').onclick=()=>menu(!$('#sidebar').classList.contains('open'))
  $('#shade').onclick=()=>menu(false)
  $('#closeMenu').onclick=()=>{menu(false);$('#menu').focus()}
  document.onkeydown=e=>{if(e.key==='Escape')menu(false)}
  $('nav').onclick=e=>{
    if(e.target.closest('a')){
      if(e.target.closest('a').hash===location.hash){
        $('#search').value=''
        for(const key of Object.keys(filters))filters[key]=''
        paint()
      }
      menu(false)
      globalThis.scrollTo(0,0)
    }
  }
  await Promise.all(['items','events','status','github_hot','run_log'].map(async key=>{
    const isStatus=key==='status'
    try {
      const response=await fetch(root+key+'.json',{cache:'no-store',signal:globalThis.AbortSignal?.timeout?.(15000)})
      if(!response.ok) throw Error()
      const value=await response.json()
      if(!value||typeof value!=='object'||Array.isArray(value)===isStatus) throw Error()
      data[key]=isStatus?value:listRows(value)
    } catch {
      data[key]=isStatus?{}:[]
      missing.push(key+'.json')
    }
  }))
  loading=false
  render()
  let day=today()
  setInterval(()=>{if(day!==today()){day=today();render()}},30000)
}
$('#ribbon').innerHTML='<defs><linearGradient id="glow"><stop stop-color="#9327ff"/><stop offset=".57" stop-color="#056bff"/><stop offset="1" stop-color="#2539c3"/></linearGradient></defs>'+
  Array.from({length:100},(_,i)=>`<path d="M-5 ${36+i*1.67} C72 ${184+i*.26} 114 ${130-i*.92} 215 ${166-i*.9}" stroke="url(#glow)" opacity="${.05+i*.003}" fill="none"/>`).join('')
start()
