import json,os,sys
from playwright.sync_api import sync_playwright
B='http://localhost:8123/'
def s(x): x=min(1,max(0,x)); return x*x*x*(x*(6*x-15)+10)
def kurve(pts,t):
    for (a,ya),(b,yb) in zip(pts,pts[1:]):
        if t<=b: return ya+(yb-ya)*s((t-a)/(b-a)) if t>=a else ya
    return pts[-1][1]
with sync_playwright() as p:
    b=p.chromium.launch(args=['--lang=de-DE'],env={**os.environ,'LANGUAGE':'de','LANG':'de_DE.UTF-8'})
    c=b.new_context(viewport={'width':412,'height':892},device_scale_factor=1.75,is_mobile=True,has_touch=True,locale='de-DE')
    pg=c.new_page(); pg.route('**/*',lambda r:r.continue_() if 'localhost' in r.request.url else r.abort())
    def shot(o,i): pg.screenshot(path=f'/tmp/tr/{o}/{i:04d}.jpg',type='jpeg',quality=92)
    def auf(u):
        pg.goto(B+u);pg.wait_for_timeout(900)
        pg.add_style_tag(content='video{visibility:visible}html{scroll-behavior:auto!important}::-webkit-scrollbar{display:none}')
        pg.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i=>i.loading='eager')");pg.wait_for_timeout(1500)
    def top(q): return pg.evaluate("q=>{const e=[...document.querySelectorAll('h1,h2,h3,.step-title,.meta-bar')].find(e=>e.offsetParent&&(e.className==q||e.textContent.trim().startsWith(q)));return e?Math.round(e.getBoundingClientRect().top+scrollY):null}",q)
    for o in 'ABC': os.makedirs(f'/tmp/tr/{o}',exist_ok=True)
    auf('')
    tier,rez=top('Nach Tierart'),[x for x in [pg.evaluate("[...document.querySelectorAll('h2')].filter(e=>e.offsetParent&&e.textContent.trim()=='Rezepte').map(e=>e.getBoundingClientRect().top+scrollY)[0]")]][0]
    print('tier',tier,'rez',rez)
    # A: 7.0 - 15.3
    pts=[(0,0),(.35,0),(1.3,tier-60),(3.3,tier+330),(5.2,rez+7600),(8.4,rez+9300)]
    for i in range(0,249):
        pg.evaluate(f"window.scrollTo(0,{kurve(pts,i/30)})"); shot('A',i)
    # B1: Suche, 15.3 - 18.2
    pg.evaluate("window.scrollTo(0,0)");pg.wait_for_timeout(200)
    n=0
    for i in range(0,18): shot('B',n);n+=1
    pg.click('#searchInput')
    for ch in 'Steak':
        pg.keyboard.type(ch);pg.wait_for_timeout(60)
        for _ in range(3): shot('B',n);n+=1
    pg.click('#searchBtn');pg.wait_for_timeout(700)
    y0=pg.evaluate("scrollY");res=pg.evaluate("[...document.querySelectorAll('h2')].filter(e=>e.offsetParent).map(e=>e.textContent.trim()+' '+Math.round(e.getBoundingClientRect().top+scrollY))");print('suche',y0,res)
    k=pg.evaluate("()=>{const a=[...document.querySelectorAll('a,article,div')].filter(e=>e.offsetParent&&e.children.length<8&&/Cowboy/.test(e.textContent)&&e.getBoundingClientRect().height>150&&e.getBoundingClientRect().height<700)[0];if(!a)return null;const r=a.getBoundingClientRect();return [a.tagName+'.'+a.className,r.top+scrollY,r.height]}")
    print('karte',k)
    ziel=(k[1]-250) if k else rez
    for i in range(54): pg.evaluate(f"window.scrollTo(0,{kurve([(0,y0),(.9,ziel),(2,ziel)],i/30)})"); shot('B',n);n+=1
    print('B1 bis',n)
    auf('rezepte/cowboy-steak-vom-holzkohlegrill/')
    zu,be,mt=top('Zutaten'),top('Zubereitung'),top('meta-bar');print('zut',zu,'zub',be,'meta',mt)
    pts=[(0,0),(.45,0),(1.0,zu-120),(1.9,zu+40),(2.5,be-120),(4.2,be+420)]
    for i in range(0,120): pg.evaluate(f"window.scrollTo(0,{kurve(pts,i/30)})"); shot('B',n);n+=1
    print('B2 bis',n)
    # C: Einreichen
    auf('');pg.evaluate("(()=>{const i=document.querySelector('#submitFile');const s=document.createElement('span');s.textContent='Dateien auswählen';s.style.cssText='display:inline-block;padding:7px 12px;border:1px solid #8a7a60;border-radius:8px;background:#f3e6cc;font-size:14px';i.style.display='none';i.after(s)})()");ka=top('Dein Rezept in der');pg.evaluate(f"window.scrollTo(0,{ka-330})");n=0
    for i in range(20): shot('C',n);n+=1
    print('knopf',pg.evaluate("(()=>{const r=document.querySelector('#submitOpenBtn').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()"))
    pg.click('#submitOpenBtn');pg.wait_for_timeout(500);yf=pg.evaluate("document.querySelector('#submitForm').getBoundingClientRect().top+scrollY")
    y1=pg.evaluate("scrollY")
    for i in range(10): pg.evaluate(f"window.scrollTo(0,{kurve([(0,y1),(.33,yf-60)],i/30)})"); shot('C',n);n+=1
    pg.evaluate("document.querySelector('#submitTitle').focus({preventScroll:true})")
    for ch in 'Omas Gulasch': pg.keyboard.type(ch);[shot('C',n+j) for j in range(2)];n+=2
    pg.evaluate("[...document.querySelectorAll('#submitMethods label')].find(l=>/Dutch/.test(l.textContent)).click()")
    for i in range(8): shot('C',n);n+=1
    pg.evaluate("document.querySelector('#submitIngredients').focus({preventScroll:true})")
    for t in ('1 kg Rindfleisch\n','500 g Zwiebeln\n','2 EL Paprika\n'):
        for j in range(0,len(t),3): pg.keyboard.type(t[j:j+3]);shot('C',n);n+=1
    pg.evaluate("document.querySelector('#submitSteps').value='Fleisch scharf anbraten, Zwiebeln dazu, ablöschen und 2,5 Std bei 160 °C schmoren.'")
    pg.evaluate("document.querySelector('#submitAuthor').value='@grillmeister';document.querySelector('#submitConsent').checked=true")
    ys=pg.evaluate("document.querySelector('#submitSendBtn').getBoundingClientRect().top+scrollY");y2=pg.evaluate("scrollY")
    for i in range(85): pg.evaluate(f"window.scrollTo(0,{kurve([(0,y2),(.3,y2),(1.5,ys-560),(3,ys-560)],i/30)})"); shot('C',n);n+=1
    print('C bis',n,'senden',pg.evaluate("(()=>{const r=document.querySelector('#submitSendBtn').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()"))
