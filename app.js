'use strict'
const $ = id => document.getElementById(id)
const storage = localStorage
const prefix = 'gapfinder:v1:'
const read = k => JSON.parse(storage.getItem(prefix+k))
const write = (k,v) => storage.setItem(prefix+k,JSON.stringify(v))
const message = s => { $('message').textContent = s }
const esc = s => String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const num = n => n == null ? '—' : n.toLocaleString('en-US')
const link = (url,text) => /^https?:\/\//i.test(url)
  ? '<a target="_blank" rel="noopener noreferrer" href="'+esc(url)+'">'+esc(text)+'</a>' : esc(text)
let report, visible = [], locked = !!read('vault')
const bytes = new TextEncoder()
const random = n => crypto.getRandomValues(new Uint8Array(n))

async function derive(salt) {
  const base = await crypto.subtle.importKey('raw',bytes.encode($('key').value),'PBKDF2',false,['deriveKey'])
  return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},
    base,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])
}
function vaultUI() {
  $('login').disabled = $('password').disabled = locked
  $('save').checked = locked || $('save').checked
  $('save').disabled = locked
  $('locker').hidden = !$('save').checked
  $('lock').textContent = locked ? 'Unlock' : 'Save & lock'
  $('run').disabled = locked
  $('credentials').querySelector('summary').textContent = locked ? 'Unlock saved DataForSEO credentials' : 'DataForSEO credentials'
}
async function seal(){
  const login = $('login').value.trim(), password = $('password').value
  if(!login || !password || $('key').value.length<12 || $('key').value===password)
    throw Error('Enter your API credentials and a separate local passphrase of at least 12 characters.')
  const salt=random(16), iv=random(12)
  const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv},await derive(salt),bytes.encode(JSON.stringify({login,password})))
  write('vault',{salt:[...salt],iv:[...iv],cipher:[...new Uint8Array(cipher)]})
  $('key').value=''
}
$('lock').onclick=async()=>{
  try{
    if(locked){
      const v=read('vault')
      const data=await crypto.subtle.decrypt({name:'AES-GCM',iv:new Uint8Array(v.iv)},await derive(new Uint8Array(v.salt)),new Uint8Array(v.cipher))
      const auth=JSON.parse(new TextDecoder().decode(data))
      $('login').value=auth.login
      $('password').value=auth.password
      $('key').value=''
      $('credentials').open=false
      message('Unlocked for this tab.')
    }else{
      await seal()
      $('password').value=$('login').value=''
      message('Saved and locked. Enter the local passphrase to unlock.')
    }
    locked=!locked
    vaultUI()
  }catch(e){message(locked?'Could not unlock. Check your passphrase.':e.message)}
}
$('save').onchange=()=>{
  if(!$('save').checked) storage.removeItem(prefix+'vault')
  vaultUI()
}
for(const id of ['password','login']) $(id).oninput=()=>{
  if(read('vault')){ storage.removeItem(prefix+'vault'); $('save').checked=false; vaultUI() }
}
$('forget').onclick=()=>{
  for(const k of ['vault','settings','report']) storage.removeItem(prefix+k)
  $('form').reset()
  location.reload()
}
function render(data){
  report=data
  $('intro').hidden=true
  $('results').hidden=false
  $('heading').textContent=data.site+' · '+data.country
  $('meta').textContent=[data.time,data.rivals.join(' + '),data.pages+' URLs checked',
    data.focus?'Topic: '+data.focus:'',data.warning].filter(Boolean).join(' · ')
  $('stats').innerHTML=[[data.groups.filter(g=>g.action==='New page').length,'New page ideas'],
    [data.groups.reduce((n,g)=>n+g.terms.length,0),'Unique keywords'],
    ['$'+data.cost.toFixed(5),'Reported API cost']].map(([n,t])=>'<div><b>'+n+'</b>'+t+'</div>').join('')
  filter()
}
function filter(){
  if(!report) return
  const q=$('filter').value.toLowerCase(), type=$('type').value
  visible=report.groups.filter(g=>(type==='All actions'||type===g.action)&&
    g.terms.some(t=>t.q.includes(q)||t.hits.some(h=>h.host.includes(q))))
  $('export').disabled=!visible.length
  $('cards').innerHTML=visible.map(g=>{
    const rows=g.terms.flatMap(t=>t.hits.map(h=>'<tr><td>'+esc(t.q)+'</td><td>'+num(t.volume)+'</td><td>'+
      (t.cpc==null?'—':'$'+num(t.cpc))+'</td><td>'+link(h.url,h.host)+'</td><td>'+num(h.rank)+'</td></tr>')).join('')
    const advice=g.action==='Improve'?'Compare this page with the competing results before adding a URL.':
      g.action==='Review'?'Check existing pages manually. The URL match is inconclusive.':
      'Check intent and product fit before creating /'+esc(g.slug)
    return '<details><summary><span data-kind="'+esc(g.action)+'">'+esc(g.action)+'</span>'+esc(g.topic)+
      '<small>'+num(g.volume)+' searches/mo · '+g.sites+' rival'+(g.sites===1?'':'s')+'</small></summary><p>'+advice+
      '</p><p>'+(g.page?'Closest URL · '+link(g.page,g.page):'No close URL found in the sample.')+
      '</p><div class="scroll"><table><thead><tr><th>Keyword</th><th>Volume</th><th>CPC</th><th>Ranking page</th><th>Rank</th></tr></thead><tbody>'+rows+'</tbody></table></div></details>'
  }).join('') || (report.groups.length?'No matches. Clear filters.':'No keyword gaps returned. Check the market, topic or competitors.')
}
$('type').onchange=$('filter').oninput=filter
$('export').onclick=()=>{
  const rows=[['Site','Market','Action','Topic','Closest URL','Keyword','Volume','CPC','Rival','Rank','Ranking page']]
  for(const g of visible) for(const t of g.terms) for(const h of t.hits)
    rows.push([report.site,report.country,g.action,g.topic,g.page,t.q,t.volume,t.cpc,h.host,h.rank,h.url])
  const cell=v=>'"'+String(v??'').replace(/^([\s]*[=+@-])/,"'$1").replaceAll('"','""')+'"'
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv'}))
  a.download=report.site+'-keyword-gaps.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
$('form').oninvalid=()=>{$('credentials').open=true}
$('form').addEventListener('invalid',()=>{$('credentials').open=true},true)
$('form').onsubmit=async e=>{
  e.preventDefault()
  if(locked||$('run').disabled)return
  $('run').disabled=$('forget').disabled=true
  try{
    if($('save').checked&&(!read('vault')||$('key').value)) await seal()
    const settings=Object.fromEntries(['site','market','rivals','focus','pages'].map(k=>[k,$(k).value.trim()]))
    const country=$('market').selectedOptions[0].text
    write('settings',settings)
    $('credentials').open=false
    message('Checking competitors, ranking pages and keyword gaps…')
    const response=await fetch('/scan',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...settings,login:$('login').value,password:$('password').value})})
    const data=await response.json()
    if(data.error)throw Error(data.error)
    data.time=new Date().toLocaleString()
    data.country=country
    $('filter').value=''
    $('type').selectedIndex=0
    render(data)
    write('report',data)
    message(data.warning?'See the incomplete scan details below.':'Scan complete. This report is saved in this browser.')
  }catch(e){message(e.message+' Check task history before retrying. Any prior report remains below.')}
  finally{$('run').disabled=locked;$('forget').disabled=false}
}
for(const [k,v] of Object.entries(read('settings')||{})) if(['site','market','focus','rivals','pages'].includes(k))$(k).value=v
if(read('report')){render(read('report'));message('Saved report · no credits used to reopen.')}
vaultUI()
