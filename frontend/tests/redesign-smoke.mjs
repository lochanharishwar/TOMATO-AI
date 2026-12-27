// Read-only browser checks against intercepted fixture APIs. No real provider,
// payment, team-management, or authentication requests leave this test.
import { chromium } from '@playwright/test'
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
const base = process.env.TOMATO_TEST_URL || 'http://127.0.0.1:4173'
const longName = 'Platform Reliability & AI Infrastructure — International Operations'
const team = { id:'team-1', name:longName, status:'active', routing_policy:'cheapest', budget_inr:10000, spent_inr:123.45, token_budget:1000000, tokens_used:240000, rpm_limit:60, blocked_topics:[], pii_redaction:true, cache_enabled:true, cache_threshold:.95, cache_ttl:3600, reserved_tokens:0, reserved_inr:0 }
const providers = ['gemini','groq'].map((name,index) => ({name, display_name:index?'Groq':'Google Gemini',model:index?'qwen/qwen3.8-27b':'gemini-2.5-flash',enabled:true,priority:index+1,quality_score:null,average_latency_ms:480+index*90,input_cost_per_million_inr:150,output_cost_per_million_inr:750,timeout_seconds:30,max_retries:2,circuit_threshold:3,cooldown_seconds:30}))
const gateway = {teams:[team],providers,keys:[{id:'key-1',team_id:team.id,name:'Production API key',key_prefix:'tmt_test',active:true,last_used_at:null,created_at:'2026-12-27T00:00:00Z'}],cache_metrics:[{team_id:team.id,hits:240,misses:360,errors:0,bypasses:50}]}
const trace = {id:'trace-1',request_id:'req_1234567890abcdefghijklmn',team_id:team.id,team_name:team.name,provider:'gemini',model:'gemini-2.5-flash',routing_policy:'cheapest',status:'success',status_code:200,latency_ms:734,ttft_ms:200,gateway_overhead_ms:20,input_tokens:100,output_tokens:200,cost_inr:0.01,cache_hit:false,cache_similarity:null,fallback_count:0,pii_redactions:0,created_at:'2026-12-27T00:00:00Z',error_message:null,metadata:{cache_status:'miss',events:[{event:'provider_succeeded',provider:'gemini'}]}}
const timeline = [104,122,80,134,115,167,142].map((requests,i)=>({timestamp:`2026-12-${21+i}T00:00:00Z`,requests,total_tokens:requests*250,spend_inr:requests*.08,average_latency_ms:460}))
const overview = {total_requests:864,successful_requests:850,errors:14,error_rate:1.62,p50_latency_ms:440,p95_latency_ms:832,p95_gateway_overhead_ms:17,average_latency_ms:500,total_tokens:240000,input_tokens:165000,output_tokens:75000,spend_inr:123.45,fallback_requests:24,cache_hits:240,cache_eligible_requests:600,cache_hit_rate:40,pii_redactions:15,teams:[{team_id:team.id,name:team.name,spend_inr:123.45,total_tokens:240000}],providers:[{provider:'gemini',requests:490,average_latency_ms:430,errors:8,cost_inr:85.32},{provider:'groq',requests:374,average_latency_ms:520,errors:6,cost_inr:38.13}],timeline}
const prompt = {id:'prompt-1',team_id:team.id,name:'Customer service classification',description:'Classify requests'}
const versions = [1,2].map(i=>({id:`version-${i}`,version:i,system_prompt:'Classify requests accurately.',user_prompt:'Classify {{case}}.',configuration:{temperature:0.2,max_tokens:512},status:i===2?'production':'draft'}))
const dataset={id:'dataset-1',team_id:team.id,name:'Support cases',description:'Common requests',item_count:1}
const order={id:'ORD-1001',product_name:'Wireless Headphones',amount_inr:2499,status:'delivered',payment_status:'paid',delivered_at:'2026-12-25T00:00:00Z',refundable:true}
const openapi={info:{title:'Tomato AI',version:'0.1.0'},paths:{'/v1/chat/completions':{post:{summary:'Chat completions',tags:['AI Gateway'],responses:{200:{description:'OK'}}}},'/api/teams':{get:{summary:'List teams',responses:{200:{description:'OK'}}}}}}
const browser = await chromium.launch({headless:true, ...(process.env.TOMATO_CHROMIUM_PATH?{executablePath:process.env.TOMATO_CHROMIUM_PATH}:{}), args:['--no-sandbox']})
let failures=[]
const screenshots=process.env.TOMATO_SCREENSHOTS
if(screenshots) await mkdir(screenshots,{recursive:true})
const scenarios=[['/','Overview'],['/gateway','Gateway & Teams'],['/prompts','Prompts & Evals'],['/traces','Traces'],['/agent','Refund Agent'],['/playground','API Playground'],['/documentation','Documentation']]
try {
  for(const viewport of [{width:1440,height:1000},{width:1024,height:900},{width:768,height:1024},{width:390,height:844},{width:320,height:750}]){
    const context=await browser.newContext({viewport,reducedMotion:viewport.width<500?'reduce':'no-preference'})
    const page=await context.newPage()
    page.on('pageerror',e=>failures.push(`${viewport.width}: ${e.message}`))
    await page.route('**/*', async route=>{
      const url=new URL(route.request().url())
      if(url.origin!==new URL(base).origin){await route.abort();return}
      const p=url.pathname
      let body
      if(p==='/api/auth/login') body={access_token:'test-fixture-token'}
      else if(p==='/api/analytics/overview') body=overview
      else if(p==='/api/admin/gateway') body=gateway
      else if(p==='/api/teams') body=[team]
      else if(p==='/api/observability/health') body={local_queue_size:0,local_queue_capacity:4096,enqueued:864,published:864,persisted:864,dropped:0,errors:0}
      else if(p==='/api/traces') body=[trace]
      else if(p.startsWith('/api/traces/')) body=trace
      else if(p==='/api/prompts') body=[prompt]
      else if(p.endsWith('/versions')) body=versions
      else if(p==='/api/datasets') body=[dataset]
      else if(p.endsWith('/items')) body=[{id:'item-1',input:{case:'Refund request'},expected_output:'refund'}]
      else if(p==='/api/evals/runs') body=[]
      else if(p==='/api/agent/orders') body=[order]
      else if(p==='/api/agent/refunds'||p==='/api/agent/sessions') body=[]
      else if(p==='/openapi.json') body=openapi
      else if(p==='/ready') body={status:'ready',services:{postgresql:true,redis:true}}
      else if(p==='/v1/chat/completions') {
        await route.fulfill({status:200,contentType:'text/event-stream',headers:{'X-Tomato-Provider':'gemini'},body:'data: {"choices":[{"delta":{"content":"Fixture response"}}]}\n\ndata: [DONE]\n\n'});return
      }
      else if(p.startsWith('/api/')||p.startsWith('/v1/')) {failures.push('Unexpected API call: '+p);await route.fulfill({status:500,json:{error:{message:'Unexpected test request'}}});return}
      if(body!==undefined) {await route.fulfill({json:body});return}
      await route.continue()
    })
    await page.goto(base)
    await page.getByRole('heading',{name:'Administrator sign in'}).waitFor()
    if(screenshots && viewport.width===1440) await page.screenshot({path:`${screenshots}/login.png`,fullPage:true})
    await page.getByLabel('Password',{exact:true}).fill('fixture-password')
    await page.getByRole('button',{name:'Show password'}).click()
    assert.equal(await page.locator('#admin-password').getAttribute('type'),'text')
    await page.getByRole('button',{name:'Hide password'}).click()
    await page.getByRole('button',{name:'Sign in',exact:true}).click()
    for(const [route,heading] of scenarios){
      await page.goto(base+route)
      await page.getByRole('heading',{name:heading,exact:true}).waitFor()
      await page.waitForTimeout(650)
      assert.equal(await page.locator('main').count(),1,`${heading}: missing shared layout`)
      assert.equal(await page.locator('nav [aria-current="page"]').textContent(),heading)
      const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth)
      if(overflow>2) failures.push(`${viewport.width}px ${heading}: horizontal overflow ${overflow}px`)
      if(await page.locator('.gw-error,.error-box').count()) failures.push(`${viewport.width}px ${heading}: visible API error`)
      if(screenshots && viewport.width!==320) await page.screenshot({path:`${screenshots}/${viewport.width}-${route.slice(1)||'overview'}.png`,fullPage:true})
      if(viewport.width===1440){
        if(route==='/gateway'){
          await page.getByPlaceholder('Search teams...').fill('no-matching-team')
          await page.getByText('No teams found.',{exact:true}).waitFor()
        }
        if(route==='/prompts'){
          await page.getByRole('button',{name:'Datasets',exact:true}).click()
          await page.getByRole('heading',{name:'Datasets',exact:true}).waitFor()
          await page.getByRole('button',{name:'Evaluations',exact:true}).click()
          await page.getByRole('heading',{name:'New evaluation'}).waitFor()
        }
        if(route==='/traces'){
          await page.locator('tbody tr').first().focus()
          await page.keyboard.press('Enter')
          await page.getByRole('heading',{name:'Trace details'}).waitFor()
          await page.getByRole('button',{name:'Close trace details'}).click()
          await page.getByRole('heading',{name:'Trace details'}).waitFor({state:'detached'})
        }
        if(route==='/agent'){
          await page.getByRole('button',{name:'Refund records',exact:true}).click()
          await page.getByRole('heading',{name:'Mock refund records'}).waitFor()
        }
        if(route==='/playground'){
          await page.getByPlaceholder('Enter a team API key').fill('tmt_fixture')
          await page.getByRole('button',{name:'Run request'}).click()
          await page.getByText('Fixture response',{exact:true}).waitFor()
        }
        if(route==='/documentation'){
          await page.getByRole('button',{name:'API reference',exact:true}).click()
          await page.getByPlaceholder('Search endpoints...').fill('/v1/chat/completions')
          await page.locator('.doc-endpoint').filter({hasText:'/v1/chat/completions'}).waitFor()
        }
      }
      console.log(`PASS ${viewport.width}px ${heading}`)
    }
    if(viewport.width<901){
      await page.getByRole('button',{name:'Open navigation'}).click()
      await page.getByRole('link',{name:'Overview',exact:true}).click()
      await page.getByRole('heading',{name:'Overview',exact:true}).waitFor()
      await page.getByRole('button',{name:'Open navigation'}).click()
      await page.keyboard.press('Escape')
      await page.getByRole('button',{name:'Open navigation'}).waitFor()
      assert.equal(await page.getByRole('button',{name:'Open navigation'}).getAttribute('aria-expanded'),'false')
    }
    await context.close()
  }
  assert.deepEqual(failures,[])
  console.log('Redesign fixture checks passed for all seven pages, 5 viewport sizes and selected interactive controls.')
} finally { await browser.close() }
