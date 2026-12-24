// Evaluate this trusted file as a function in the host's JS tool runtime.
// Read-only catalog metadata. No preview, download, generative or upload calls.
(async function searchLibraries({catalog, tools, needs, libraries=[], sonniss=null, online=true, epidemic=true, chatcut=true, inspect=false}) {
  const bad = why => { throw Error(why) }
  if (!Array.isArray(catalog) || typeof online!=='boolean' || typeof chatcut!=="boolean" || typeof epidemic!=='boolean')
    bad("Pass the current tool catalog and explicit boolean permissions")
  const candidates = catalog.filter(t => {
    const desc = (t.description||"").split(/This tool is part|MCP server instructions|exec tool declaration/)[0]
    const hint = t.name+" "+desc
    return /epidemic|sonniss|sound[\s_-]*effects?|sfx|audio[\s_-]*(?:catalog|library|assets?)|sounds?\b/i.test(hint)
        && /search|browse|find|catalog|lookup|list_sounds/i.test(t.name)
  }).map(t=>t.name)
  const hf = "mcp__codex_apps__higgsfield_search_sound_effects"
  const available = catalog.some(t=>t.name===hf) && typeof tools?.[hf]==="function"
  // A discovery hint by itself never authorizes calling an unknown endpoint.
  const cut="mcp__chatcut__browse_library"
  const hasCut=catalog.some(t=>t.name===cut) && typeof tools?.[cut]==="function"
  const ep=catalog.filter(t=>/epidemic/i.test(t.name) && /search|browse|find/i.test(t.name)).map(t=>t.name)
  if (inspect) return {inspectOnly:true,candidates,epidemicCandidates:ep,higgsfieldSearch:available,chatcutSearch:hasCut}
  if (!Array.isArray(needs) || !needs.length || needs.length>32) bad("Use groups of 1 to 32 distinct needs")
  const keys=new Set()
  for (const n of needs) {
    if (typeof n.key!=="string" || !n.key.trim() || keys.has(n.key)) bad("Need a distinct cue key")
    keys.add(n.key)
    if (typeof n.query!=="string" || !n.query.trim() || n.query.length>240 ||
        /[\r\n\\/@]|:\/\//.test(n.query)) bad("Use short generic sound descriptions only")
  }
  // Optional trusted local finder from the installed sonniss-sfx-finder skill.
  // An adapter supplied by the host takes precedence, including on non-Windows systems.
  if(sonniss && !libraries.some(l=>l.provider==="sonniss")) {
    if(typeof sonniss!=="string" || !/^[A-Za-z]:[\\/][\p{L}\p{N}_ .()\\/-]+[\\/]find_sfx\.py$/iu.test(sonniss) ||
       /['"\x00-\x1f\u2018\u2019\u201a\u201b]/.test(sonniss) || typeof tools?.exec_command!=="function")
      bad("Use absolute trusted Windows finder path or provide a local adapter")
    libraries=[...libraries,{provider:"sonniss",name:"Sonniss",kind:"local",search:async list=>{
      const cache=new Map()
      const rows=[]
      for(const n of list){
        const term=n.local||n.query
        if(typeof term!=="string" || !/^[\p{L}\p{N}][\p{L}\p{N} _-]{0,90}$/u.test(term))
          bad("Supply simple local keywords")
        if(!cache.has(term)){
          const res=await tools.exec_command({cmd:"python -B -X utf8 '"+sonniss+"' '"+term+"' --limit 5 --json",max_output_tokens:5000})
          if(res?.exit_code!==0) {
            const err=/PermissionError|AccessDenied|WinError 5/.test(res?.output||"")?"access_denied":"unavailable"
            return rows.concat(list.slice(rows.length).map(()=>({error:err})))
          }
          const parsed=JSON.parse(res.output)
          cache.set(term,{items:parsed.items.map(x=>({id:x.id,title:x.original_filename,seconds:x.duration_sec}))})
        }
        rows.push(cache.get(term))
      }
      return rows
    }}]
  }
  const names=new Set(), providers=new Set()
  for(const lib of libraries) {
    if(typeof lib.name!=="string" || !lib.name.trim() || names.has(lib.name) ||
       !["local","online"].includes(lib.kind) || typeof lib.search!=="function")
      bad("Check source name, kind and reviewed search adapter")
    if(lib.provider){
      if(providers.has(lib.provider)) bad("Supply only one search per provider")
      providers.add(lib.provider)
    }
    names.add(lib.name)
  }
  const direct=libraries.some(l=>l.provider==="epidemic" && l.kind==="online")
  const routes=libraries.filter(l=>(online || l.kind==="local") && (epidemic || l.provider!=="epidemic") && (chatcut || l.provider!=="chatcut"))
  const report={candidates,epidemic:!epidemic?"excluded":!online?"offline":direct?"adapter":available?"higgsfield":"no_linked_search",rows:[]}
  if(report.epidemic==="higgsfield") {
    if(names.has("Epidemic Sound (Higgsfield)")) bad("Duplicate provider")
    routes.push({name:"Epidemic Sound (Higgsfield)",kind:"online",provider:"epidemic",search:async list=>{
      const response=await tools[hf]({queries:list.map(n=>n.query)})
      const data=response?.structuredContent
      if(response?.isError || !data || data.error || !Array.isArray(data.groups))
        return list.map(()=>({error:data?.error==="rate_limited"?"rate_limited":"search_failed"}))
      return list.map((_,i)=>{
        const found=data.groups.filter(g=>g?.index===i)
        if(found.length!==1) return {error:"bad_response"}
        const group=found[0]
        if(group.error) return {error:group.error}
        if(!Array.isArray(group.items) || group.items.some(x=>x?.provider!=="epidemic_sound"))
          return {error:"bad_response"}
        return {items:group.items.map(x=>({id:x.id,title:x.title,seconds:x.duration_seconds}))}
      })
    }})
  }
  if(online && chatcut && hasCut && !libraries.some(l=>l.provider==="chatcut")){
    if(names.has("ChatCut")) bad("Duplicate provider")
    routes.push({name:"ChatCut",kind:"online",provider:"chatcut",search:async list=>{
      const rows=[]
      for(const need of list){
        try{
          const r=await tools[cut]({category:"sound-effects",query:need.query,limit:5})
          if(r?.isError) return rows.concat(list.slice(rows.length).map(()=>({error:"search_failed"})))
          const body=r?.structuredContent?.results?r.structuredContent:JSON.parse(r.content[0].text)
          if(!Array.isArray(body.results) || body.results.some(i=>i.category!=="sound-effects"))
            rows.push({error:"bad_response"})
          else rows.push({items:body.results.map(i=>({id:i.id,title:i.name}))})
        } catch { return rows.concat(list.slice(rows.length).map(()=>({error:"search_failed"}))) }
      }
      return rows
    }})
  }
  // Explicit adapters return one ordered group per need. Errors stay distinct from no matches.
  const results=await Promise.all(routes.map(async lib=>{
    let groups
    try {
      if(lib.kind==="local") groups=await lib.search(needs.map(n=>({...n})))
      else {
        const qs=[...new Set(needs.map(n=>n.query.trim()))]
        const data=await lib.search(qs.map(query=>({query})))
        if(Array.isArray(data) && data.length===qs.length)
          groups=needs.map(n=>data[qs.indexOf(n.query.trim())])
      }
    }
    catch(e){groups=needs.map(()=>({error:e?.code==="rate_limited"?"rate_limited":"search_failed"}))}
    return needs.map((n,i)=>{
      const group=Array.isArray(groups) && groups.length===needs.length ? groups[i] : null
      const row={key:n.key,library:lib.name,kind:lib.kind,items:[],status:"bad_response"}
      if(!group) return row
      if(group.error) {
        row.status=["rate_limited","access_denied","unavailable","bad_response"].includes(group.error)?group.error:"search_failed"
        return row
      }
      if(!Array.isArray(group.items)) return row
      const unique=new Map()
      for(const x of group.items) {
        if(!x || !["string","number"].includes(typeof x.id) || !String(x.id).trim() ||
           typeof x.title!=="string" || !x.title.trim() || /https?:\/\//i.test(String(x.id)+x.title))
          return row
        const id=String(x.id)
        if(!unique.has(id)) unique.set(id,{id,title:x.title,seconds:Number.isFinite(x.seconds)?x.seconds:null})
      }
      row.items=[...unique.values()]
      row.status=row.items.length?"found":"empty"
      return row
    })
  }))
  report.rows=results.flat()
  report.scope="catalog metadata only; no audition or license inferred"
  return report
})
