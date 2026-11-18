# -*- coding: utf-8 -*-
"""탭 줄 = 링크(웹/index.html #tabs, 2026-11-19) — 헤드리스 크롬에 index.html 을 file:// 로 띄우고 fetch 를 가짜로 바꿔
CDP 로 진짜 마우스 · 키보드를 보낸다. 서버 · 실제 캐시는 쓰지 않고, 바깥 주소는 크롬 DNS 에서 막는다(새 탭도).
크롬 · node(22+, WebSocket 내장)가 없으면 건너뛴다.

보는 것:
- 탭은 <a href="?co=종목코드&tab=탭"> — 회사를 고르면(pick) 주소가 그 회사로 바뀐다.
- 그냥 누르면 이 창에서 탭이 바뀌고 주소 · 창 수는 그대로.
- 가운데 단추 · Ctrl+클릭은 새 탭(그 회사 그 탭)을 열고 이 창의 탭은 그대로.
- 회사를 고르기 전 첫 화면의 '전체' 줄도 — 가운데 단추면 ?tab=탭 새 탭이 그 탭으로 뜬다.
- Space · Enter 로도 바뀐다(단추였을 때처럼). Space 를 꾹 눌러도 한 번, 화면은 안 내려간다. Shift+Space 도.
- 누른 채 조금 미끄러져도(8px) 클릭이 된다 — 링크 끌기가 클릭을 삼키지 않는다.
- 주소가 낡아도(회사를 바꾼 뒤 등) 누르는 순간 지금 회사로 맞춘다.
- 바로가기 주소(?co=&tab=)로 열면 그 회사 그 탭. co 없는 ?tab= 은 '전체' 줄 탭만."""
import os, json, shutil, socket, subprocess
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(BASE, "웹", "index.html")
CHROMES = [os.environ.get("CHROME") or "", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
CHROME = next((p for p in CHROMES if p and os.path.isfile(p)), None)
NODE = shutil.which("node")


def _co(code, name):
    return {"code": code, "name": name, "from": "2020-03", "to": "2026-08", "count": 0, "bytes": 0, "reports": [], "sections": []}


# 회사 둘 — 하나면 시작이 저절로 pick 하므로 둘을 둔다
COMPANY = {"005070": _co("005070", "코스모신소재"), "000660": _co("000660", "SK하이닉스")}

HARNESS = r'''
const fs=require('fs'), {spawn}=require('child_process'), {pathToFileURL}=require('url');
const [,, PORT, HTML, FIX, PROF, CHROME]=process.argv;
if(typeof WebSocket!=='function'){ console.log(JSON.stringify({skip:'node 에 WebSocket 없음(22+ 필요)'})); process.exit(0); }
const P=JSON.parse(fs.readFileSync(FIX,'utf8'));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
// 새 탭은 아래 setBlockedURLs 밖이다 — 바깥 주소(구글 글꼴 · CDN)는 DNS 에서 막는다(file:// · 127.0.0.1 은 그대로)
const ch=spawn(CHROME,['--headless=new','--remote-debugging-port='+PORT,'--user-data-dir='+PROF,'--no-first-run','--no-default-browser-check','--disable-extensions',
  '--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost','--window-size=1500,1200','about:blank'],{stdio:'ignore'});
const guard=setTimeout(()=>{ try{ ch.kill(); }catch(e){} console.log(JSON.stringify({error:'timeout'})); process.exit(3); },100000);
const STUB=`(()=>{ const P=${JSON.stringify(P)};
  const R=o=>new Response(JSON.stringify(o),{headers:{'content-type':'application/json'}});
  window.fetch=u=>{ u=String(u);
    if(/\\/api\\/status/.test(u)) return Promise.resolve(R({ready:true,companies:2,reports:0}));
    if(/\\/api\\/companies/.test(u)) return Promise.resolve(R(Object.values(P.company).map(c=>({code:c.code,name:c.name}))));
    const m=u.match(/\\/api\\/company\\?code=(\\w+)/);
    if(m){ const c=P.company[m[1]]; return Promise.resolve(c?R(c):new Response('',{status:404})); }
    return new Promise(()=>{}); }; })();`;
const ST=`(()=>({tab:S.tab, co:S.co&&S.co.code, url:location.href, welcome:!!document.getElementById('welcome'),
  on:[...document.querySelectorAll('#tabs [data-t]')].filter(x=>x.classList.contains('on')).map(x=>x.dataset.t)}))()`;
const LINKS=`(()=>[...document.querySelectorAll('#tabs [data-t]')].map(x=>({t:x.dataset.t, tag:x.tagName, href:x.getAttribute('href'), hidden:x.hidden})))()`;
const CENTER=t=>`(()=>{ const e=document.querySelector('#tabs [data-t="${t}"]'); const r=e.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2,w:r.width}; })()`;
const SCROLL=`$('main').scrollTop+document.scrollingElement.scrollTop`;
(async()=>{ let out={};
  try{
    const targets=async()=>(await (await fetch('http://127.0.0.1:'+PORT+'/json/list')).json()).filter(t=>t.type==='page');
    let list=null; for(let i=0;i<200&&!list;i++){ try{ list=await targets(); }catch(e){ await sleep(100); } }
    const main=list[0]; const ws=new WebSocket(main.webSocketDebuggerUrl); await new Promise((res,rej)=>{ ws.onopen=res; ws.onerror=rej; });
    let id=0; const pend=new Map(), ev=[];
    ws.onmessage=m=>{ const d=JSON.parse(m.data); if(d.id&&pend.has(d.id)){ pend.get(d.id)(d); pend.delete(d.id); } else ev.push(d); };
    const send=(method,params={})=>new Promise(res=>{ const i=++id; pend.set(i,res); ws.send(JSON.stringify({id:i,method,params})); });
    const js=async x=>{ const r=await send('Runtime.evaluate',{expression:x,awaitPromise:true,returnByValue:true}); if(r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0,600)); return r.result.result.value; };
    const W=async(x,n=100)=>{ for(let i=0;i<n;i++){ const v=await js(x); if(v) return v; await sleep(50); } return null; };
    const load=async url=>{ ev.length=0; await send('Page.navigate',{url}); for(let i=0;i<200;i++){ await sleep(50); if(ev.some(e=>e.method==='Page.loadEventFired')) break; } };
    const exc=()=>ev.filter(e=>e.method==='Runtime.exceptionThrown').map(e=>JSON.stringify(e.params.exceptionDetails).slice(0,300));
    // 새로 뜬 탭 — 앞서 본 적 없는 page 대상. 주소에 tab= 이 붙을 때까지 기다렸다가 닫는다(못 닫아도 seen 이라 다음에 다시 세지 않는다)
    const seen=new Set([main.id]);
    const fresh=async(ms=6000)=>{ const t0=Date.now(); let got=[];
      while(Date.now()-t0<ms){ got=(await targets()).filter(t=>!seen.has(t.id)); if(got.length&&got.every(t=>/tab=/.test(t.url))) break; await sleep(100); }
      got.forEach(t=>seen.add(t.id));
      const urls=got.map(t=>t.url); for(const t of got){ try{ await fetch('http://127.0.0.1:'+PORT+'/json/close/'+t.id); }catch(e){} } await sleep(200); return urls; };
    const click=async(t,button,modifiers=0)=>{ const p=await js(CENTER(t)); const b={left:1,middle:4}[button];
      await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:p.x,y:p.y});
      await send('Input.dispatchMouseEvent',{type:'mousePressed',x:p.x,y:p.y,button,buttons:b,clickCount:1,modifiers});
      await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:p.x,y:p.y,button,buttons:0,clickCount:1,modifiers}); await sleep(350); };
    // 누른 채 dx 만큼 옆으로 미끄러진 뒤 뗀다(탭 안에서) — 단추는 클릭, 끌 수 있는 링크면 끌기가 시작돼 클릭이 사라진다
    const slip=async(t,dx)=>{ const p=await js(CENTER(t));
      await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:p.x,y:p.y});
      await send('Input.dispatchMouseEvent',{type:'mousePressed',x:p.x,y:p.y,button:'left',buttons:1,clickCount:1});
      for(const d of [2,4,6,dx]){ await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:p.x+d,y:p.y,button:'left',buttons:1}); await sleep(20); }
      await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:p.x+dx,y:p.y,button:'left',buttons:0,clickCount:1}); await sleep(350); return p.w; };
    const KEYS={' ':{key:' ',code:'Space',windowsVirtualKeyCode:32,text:' '},'Enter':{key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r'}};
    // o.repeat = 꾹 누를 때 따라오는 자동 반복 keydown 수, o.modifiers = Shift 8 …
    const key=async(k,o={})=>{ const K=KEYS[k], m=o.modifiers||0;
      await send('Input.dispatchKeyEvent',Object.assign({type:'keyDown',modifiers:m},K));
      for(let i=0;i<(o.repeat||0);i++){ await send('Input.dispatchKeyEvent',Object.assign({type:'keyDown',modifiers:m,autoRepeat:true},K)); await sleep(30); }
      await send('Input.dispatchKeyEvent',Object.assign({type:'keyUp',modifiers:m},K,{text:undefined})); await sleep(350); };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
    await send('Network.setBlockedURLs',{urls:['*fonts.googleapis.com*','*fonts.gstatic.com*','*cdnjs*','*jsdelivr*','*unpkg*']});
    await send('Emulation.setDeviceMetricsOverride',{width:1500,height:1200,deviceScaleFactor:1,mobile:false});
    await send('Page.addScriptToEvaluateOnNewDocument',{source:STUB});
    const FILE=pathToFileURL(HTML).href;
    await load(FILE);
    await W(`S.companies.length===2`);
    out.path=await js('location.pathname');
    out.initLinks=await js(LINKS);
    // 회사 고르기 전 — 첫 화면에도 '전체' 줄은 보인다. 가운데 단추 → 그 탭만 새 탭(?tab=), 이 창은 첫 화면 그대로
    await click('fear','middle'); out.pre=await js(ST); out.preNew=await fresh();
    await js(`pick('005070')`); await W(`!!(S.co&&S.co.code==='005070'&&!$('#tabs').hidden)`);
    out.links=await js(LINKS);
    // 그냥 누르기 — 이 창에서
    await click('land','left'); out.left=await js(ST); out.leftNew=await fresh(1200);
    // 가운데 단추 — 새 탭, 이 창은 그대로
    await click('brief','middle'); out.mid=await js(ST); out.midNew=await fresh();
    // Ctrl+클릭 — 새 탭
    await click('druck','left',2); out.ctrl=await js(ST); out.ctrlNew=await fresh();
    // 키보드 — Space · Enter
    await js(`document.querySelector('#tabs [data-t="qtr"]').focus()`); await key(' '); out.space=await js(ST);
    await js(`document.querySelector('#tabs [data-t="traj"]').focus()`); await key('Enter'); out.enter=await js(ST); out.keyNew=await fresh(1200);
    // Space 꾹(자동 반복 4번) — 한 번만 바꾸고 main 은 안 내려간다. Shift+Space 도 바꾼다(단추처럼)
    await js(`(()=>{ const m=$('main'), d=document.createElement('div'); d.id='tallPad'; d.style.height='6000px'; m.appendChild(d); m.scrollTop=0;
      window.__tabClicks=0; $('#tabs').addEventListener('click',()=>window.__tabClicks++,true); return true; })()`);
    await js(`document.querySelector('#tabs [data-t="qtr"]').focus()`); await key(' ',{repeat:4});
    out.hold=await js(ST); out.holdClicks=await js('window.__tabClicks'); out.holdScroll=await js(SCROLL);
    await js(`$('main').scrollTop=0`);
    await js(`document.querySelector('#tabs [data-t="orbit"]').focus()`); await key(' ',{modifiers:8});
    out.shiftSpace=await js(ST); out.shiftScroll=await js(SCROLL);
    await js(`$('#tallPad').remove()`); out.holdNew=await fresh(1200);
    // 누른 채 8px 미끄러지기 — 끌기는 가로채서(시작되면 Input.dragIntercepted) 세고, 시작됐으면 취소해 뒤 시험을 지킨다
    await send('Input.setInterceptDrags',{enabled:true}); ev.length=0;
    out.slipW=await slip('land',8); out.slip=await js(ST); out.slipSel=await js('String(getSelection())');
    const drags=ev.filter(e=>e.method==='Input.dragIntercepted'); out.slipDrag=drags.length;
    for(const d of drags) await send('Input.dispatchDragEvent',{type:'dragCancel',x:0,y:0,data:d.params.data});
    await send('Input.setInterceptDrags',{enabled:false}); out.slipNew=await fresh(1200);
    // 회사를 바꾸면 주소도
    await js(`pick('000660')`); await W(`!!(S.co&&S.co.code==='000660')`); out.links2=await js(LINKS);
    // 주소가 낡아도 누르는 순간 맞춘다 — 이 창의 탭은 그대로(앞 시험이 어디서 끝났든)
    await js(`document.querySelector('#tabs [data-t="story"]').setAttribute('href','?tab=stale')`);
    out.preStale=await js(ST); await click('story','middle'); out.staleNew=await fresh(); out.stale=await js(ST);
    // 바로가기 주소로 열기
    await load(FILE+'?co=000660&tab=orbit2'); await W(`!!(S.co&&S.co.code==='000660')`); await sleep(200); out.deep=await js(ST); out.deepLinks=await js(LINKS);
    await load(FILE+'?co=005070&tab=fear'); await W(`!!(S.co&&S.co.code==='005070')`); await sleep(200); out.deepMkt=await js(ST);
    // 회사 없이 ?tab= — '전체' 줄 탭만 연다. '이 회사' 줄 탭 · 목록에 없는 종목코드면 무시(첫 화면)
    await load(FILE+'?tab=fear'); await W(`S.companies.length===2`); await W(`S.tab==='fear'`,40); await sleep(300); out.deepNoCo=await js(ST); out.deepNoCoExc=exc();
    await load(FILE+'?tab=brief'); await W(`S.companies.length===2`); await sleep(300); out.deepNoCoCo=await js(ST);
    await load(FILE+'?co=999999&tab=fear'); await W(`S.companies.length===2`); await sleep(300); out.deepBadCo=await js(ST);
    await send('Browser.close').catch(()=>{});
  }catch(e){ out={error:String(e&&e.message||e)}; }
  clearTimeout(guard); try{ ch.kill(); }catch(e){}
  console.log(JSON.stringify(out)); process.exit(0);
})();
'''


@pytest.fixture(scope="module")
def ui(tmp_path_factory):
    if not (CHROME and NODE):
        pytest.skip("크롬 · node 가 없다")
    d = tmp_path_factory.mktemp("tabui")
    js, fx = d / "harness.js", d / "fix.json"
    js.write_text(HARNESS, encoding="utf-8")
    fx.write_text(json.dumps({"company": COMPANY}, ensure_ascii=False), encoding="utf-8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.run([NODE, str(js), str(port), HTML, str(fx), str(d / "prof"), CHROME],
                       capture_output=True, text=True, encoding="utf-8", timeout=130)
    lines = [x for x in (p.stdout or "").splitlines() if x.startswith("{")]
    assert lines, "harness 출력 없음: " + (p.stderr or "")[-800:]
    out = json.loads(lines[-1])
    if out.get("skip"):
        pytest.skip(out["skip"])
    assert not out.get("error"), out.get("error")
    return out


def _href(ui, code, t):
    return ui["path"] + "?co=" + code + "&tab=" + t


def test_tabs_are_links_to_this_company(ui):
    assert len(ui["links"]) >= 20 and all(x["tag"] == "A" for x in ui["links"])
    assert all(x["href"] == "?tab=" + x["t"] for x in ui["initLinks"])        # 회사 고르기 전 — 탭만
    assert all(x["href"] == _href(ui, "005070", x["t"]) for x in ui["links"])  # 고른 뒤 — 그 회사


def test_plain_click_switches_here(ui):
    st = ui["left"]
    assert st["tab"] == "land" and st["on"] == ["land"] and st["co"] == "005070"
    assert "?" not in st["url"]                       # 주소는 그대로(이 창은 바로가기로 연 게 아니다)
    assert ui["leftNew"] == []                        # 새 탭 없음


def test_middle_click_opens_new_tab_and_keeps_this_one(ui):
    assert len(ui["midNew"]) == 1 and ui["midNew"][0].endswith("index.html?co=005070&tab=brief")
    st = ui["mid"]
    assert st["tab"] == "land" and st["on"] == ["land"] and "?" not in st["url"]


def test_ctrl_click_opens_new_tab(ui):
    assert len(ui["ctrlNew"]) == 1 and ui["ctrlNew"][0].endswith("index.html?co=005070&tab=druck")
    assert ui["ctrl"]["tab"] == "land" and ui["ctrl"]["on"] == ["land"]


def test_middle_click_before_picking_opens_that_market_tab(ui):
    # 첫 화면(회사 고르기 전)에도 '전체' 줄은 보인다 — 가운데 단추면 ?tab= 새 탭, 이 창은 첫 화면 그대로
    assert len(ui["preNew"]) == 1 and ui["preNew"][0].endswith("index.html?tab=fear")
    st = ui["pre"]
    assert st["co"] is None and st["tab"] == "orbit" and st["welcome"] and "?" not in st["url"]


def test_space_and_enter_switch_like_buttons(ui):
    assert ui["space"]["tab"] == "qtr" and ui["space"]["on"] == ["qtr"]
    assert ui["enter"]["tab"] == "traj" and ui["enter"]["on"] == ["traj"]
    assert ui["keyNew"] == [] and "?" not in ui["enter"]["url"]


def test_space_hold_switches_once_without_scrolling(ui):
    # 꾹 누르면 자동 반복 keydown 이 따라온다 — 한 번만 바꾸고, 반복이 main 을 내리지 않는다
    assert ui["hold"]["tab"] == "qtr" and ui["hold"]["on"] == ["qtr"] and ui["holdClicks"] == 1
    assert ui["holdScroll"] == 0
    assert ui["shiftSpace"]["tab"] == "orbit" and ui["shiftSpace"]["on"] == ["orbit"]   # Shift+Space 도(단추처럼)
    assert ui["shiftScroll"] == 0 and ui["holdNew"] == []


def test_press_and_slip_still_clicks(ui):
    # 누른 채 8px(탭 안) 미끄러져도 클릭 — 링크 끌기가 시작되면 클릭이 사라진다
    assert ui["slipW"] > 24                           # 8px 가 탭 안에 머문다
    assert ui["slipDrag"] == 0 and ui["slip"]["tab"] == "land" and ui["slip"]["on"] == ["land"] and ui["slip"]["co"] == "005070"
    assert ui["slipSel"] == "" and ui["slipNew"] == []


def test_links_follow_company_even_when_stale(ui):
    assert all(x["href"] == _href(ui, "000660", x["t"]) for x in ui["links2"])
    assert len(ui["staleNew"]) == 1 and ui["staleNew"][0].endswith("index.html?co=000660&tab=story")
    assert ui["stale"]["co"] == "000660" and ui["stale"]["tab"] == ui["preStale"]["tab"]
    assert ui["stale"]["on"] == ui["preStale"]["on"] == [ui["stale"]["tab"]]


def test_deep_link_opens_that_company_and_tab(ui):
    assert ui["deep"]["co"] == "000660" and ui["deep"]["tab"] == "orbit2" and ui["deep"]["on"] == ["orbit2"]
    assert all(x["href"] == _href(ui, "000660", x["t"]) for x in ui["deepLinks"])
    assert ui["deepMkt"]["co"] == "005070" and ui["deepMkt"]["tab"] == "fear" and ui["deepMkt"]["on"] == ["fear"]


def test_deep_link_without_company_opens_market_tab_only(ui):
    st = ui["deepNoCo"]
    assert st["co"] is None and st["tab"] == "fear" and st["on"] == ["fear"] and not st["welcome"]
    assert ui["deepNoCoExc"] == []
    for st in (ui["deepNoCoCo"], ui["deepBadCo"]):    # '이 회사' 줄 탭 · 목록에 없는 종목코드 — 무시하고 첫 화면
        assert st["co"] is None and st["tab"] == "orbit" and st["on"] == ["orbit"] and st["welcome"]
