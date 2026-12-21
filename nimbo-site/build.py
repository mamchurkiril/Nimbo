import hashlib, random
random.seed(7)
h=hashlib.sha256(open('docs/download/Nimbo.exe','rb').read()).hexdigest()
size=round(len(open('docs/download/Nimbo.exe','rb').read())/1048576)

def pine(x,base,hgt,w):
    out=[f'<g transform="translate({x} {base})">','<rect x="-5" y="-14" width="10" height="16" fill="#241a33"/>']
    tiers=4
    for i in range(tiers):
        th=hgt/tiers*1.45; ty=-14-i*hgt/tiers*0.78; tw=w*(1-i*0.2)
        out.append(f'<polygon points="0,{ty-th:.0f} {tw/2:.0f},{ty:.0f} {-tw/2:.0f},{ty:.0f}" fill="#12304a"/>')
        out.append(f'<polygon points="0,{ty-th:.0f} {tw*0.27:.0f},{ty-th*0.62:.0f} {tw*0.1:.0f},{ty-th*0.66:.0f} 0,{ty-th*0.5:.0f} {-tw*0.12:.0f},{ty-th*0.67:.0f} {-tw*0.27:.0f},{ty-th*0.62:.0f}" fill="#eaf2ff"/>')
    out.append('</g>'); return ''.join(out)

stars=''.join(f'<circle cx="{random.randint(10,1190)}" cy="{random.randint(8,250)}" r="{random.choice([.8,1,1.2,1.6])}" fill="#fff" opacity="{random.choice([.4,.6,.9])}"/>' for _ in range(70))
pines_back=''.join(pine(x,430,random.randint(110,150),70) for x in (40,150,260,980,1090,1170))
pines_front=''.join(pine(x,470,random.randint(190,240),110) for x in (70,210,1010,1140))
cols=['#ff9fb5','#ffe7a8','#8fd3ff','#ffffff','#b9a6ff']
bulbs=''.join(f'<circle class="bulb" style="animation-delay:{(i*.37)%3:.2f}s" cx="{x}" cy="{34+int(18*__import__("math").sin(i*.9)+ (x/1200)*0)}" r="5" fill="{cols[i%5]}"/>' for i,x in enumerate(range(30,1200,48)))
scene=f'''<svg class="scene" viewBox="0 0 1200 520" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1b45"/><stop offset=".6" stop-color="#1f4aa8"/><stop offset="1" stop-color="#5b8de0"/></linearGradient>
<radialGradient id="moon" cx=".5" cy=".5" r=".5"><stop offset=".55" stop-color="#ffe7a8" stop-opacity=".35"/><stop offset="1" stop-color="#ffe7a8" stop-opacity="0"/></radialGradient>
<radialGradient id="win" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ffd27a" stop-opacity=".9"/><stop offset="1" stop-color="#ffd27a" stop-opacity="0"/></radialGradient>
</defs>
<rect width="1200" height="520" fill="url(#sky)"/>{stars}
<path d="M0 400 Q200 340 400 392 T800 380 T1200 372 V520 H0z" fill="#3d68b8"/>
{pines_back}
<path d="M0 440 Q300 400 600 436 T1200 424 V520 H0z" fill="#dfeaff"/>
<g transform="translate(560 330)">
<circle cx="70" cy="95" r="70" fill="url(#win)"/>
<rect x="150" y="-10" width="26" height="60" fill="#3a2b4d"/><rect x="146" y="-18" width="34" height="12" rx="3" fill="#f4f8ff"/>
<rect x="0" y="40" width="190" height="100" fill="#4a3566"/>
<polygon points="-18,46 95,-30 208,46" fill="#2d2145"/>
<polygon points="-18,46 95,-30 208,46 196,46 95,-18 -6,46" fill="#f4f8ff"/>
<rect x="38" y="68" width="42" height="40" rx="3" fill="#ffd27a"/><path d="M59 68v40M38 88h42" stroke="#4a3566" stroke-width="3"/>
<rect x="124" y="82" width="34" height="58" rx="4" fill="#2d2145"/>
</g>
<path d="M0 468 Q300 440 640 466 T1200 456 V520 H0z" fill="#f6f9ff"/>
{pines_front}
<path d="M0 500 Q400 478 800 498 T1200 490 V520 H0z" fill="#ffffff"/>
<path d="M0 30 Q300 70 600 30 T1200 30" fill="none" stroke="#0b1b45" stroke-width="2" opacity=".6"/>
{bulbs}
</svg>'''

faces=''.join(f'@font-face{{font-family:"Inter";font-style:normal;font-weight:100 900;font-display:swap;src:url(./assets/inter-{n}.woff2) format("woff2");unicode-range:{r}}}' for n,r in [
 ('cyrillic-ext','U+0460-052F,U+1C80-1C8A,U+20B4,U+2DE0-2DFF,U+A640-A69F,U+FE2E-FE2F'),
 ('cyrillic','U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116'),
 ('latin-ext','U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF'),
 ('latin','U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD')])

css='''
:root{--night:#0b1b45;--sea:#1f4aa8;--moon:#ffe7a8;--snow:#f3f7ff;--cloud:#fff;--blush:#ff9fb5;--ink:#10224f;--mute:#4d5f8a;--line:#d5e0f5}
*{box-sizing:border-box}html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;font:400 17px/1.6 Inter,system-ui,"Segoe UI",sans-serif;color:var(--ink);background:var(--snow)}
a{color:inherit}:focus-visible{outline:3px solid var(--moon);outline-offset:3px}
.skip{position:absolute;left:-999px}.skip:focus{left:12px;top:12px;background:#fff;padding:8px 12px;border-radius:8px;z-index:9}
.sky{position:relative;background:var(--night);color:#fff;overflow:hidden;isolation:isolate}
.sky .scene{position:absolute;inset:0;width:100%;height:100%;z-index:-2}
canvas.snow{position:absolute;inset:0;width:100%;height:100%;z-index:-1;pointer-events:none}
.nav{display:flex;align-items:center;gap:28px;max-width:1160px;margin:0 auto;padding:48px 24px 0}
.brand{display:flex;align-items:center;gap:12px;font-weight:800;font-size:22px;letter-spacing:-.02em;text-decoration:none}
.brand img{width:36px;height:36px;border-radius:9px}
.nav nav{margin-left:auto;display:flex;gap:26px;font-weight:500;font-size:15px}
.nav nav a{text-decoration:none;opacity:.88}.nav nav a:hover{opacity:1;text-decoration:underline;text-underline-offset:5px}
.hero{max-width:1160px;margin:0 auto;padding:48px 24px 330px;min-height:760px}
.hero h1{font-size:clamp(40px,6.2vw,76px);line-height:1.02;letter-spacing:-.035em;font-weight:800;margin:0 0 20px;max-width:12ch;text-wrap:balance}
.hero p.lead{font-size:clamp(18px,2vw,22px);max-width:34ch;margin:0 0 34px;color:#dbe6ff}
.dl{display:inline-flex;align-items:center;gap:12px;background:var(--moon);color:#2a1d00;font-weight:800;font-size:19px;padding:17px 28px;border-radius:999px;text-decoration:none;box-shadow:0 10px 30px rgba(0,0,0,.35);transition:transform .15s}
.dl:hover{transform:translateY(-2px)}.dl svg{width:22px;height:22px}
.fine{margin:16px 0 0;font-size:15px;color:#c3d3f6}
.cloud-hero{height:auto;position:absolute;right:max(24px,calc(50% - 560px));top:120px;width:min(300px,34vw);filter:drop-shadow(0 20px 40px rgba(0,0,0,.35));animation:bob 6s ease-in-out infinite}
@keyframes bob{50%{transform:translateY(-12px)}}
.bulb{animation:tw 3s ease-in-out infinite}@keyframes tw{50%{opacity:.35}}
.pause{position:absolute;right:20px;bottom:18px;background:rgba(11,27,69,.55);color:#fff;border:1px solid rgba(255,255,255,.35);border-radius:999px;padding:8px 14px;font:600 14px Inter,sans-serif;cursor:pointer;backdrop-filter:blur(6px)}
section{padding:96px 24px}.wrap{max-width:1000px;margin:0 auto}
h2{font-size:clamp(30px,4vw,46px);letter-spacing:-.03em;line-height:1.1;margin:0 0 14px}
.split{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:56px}
.split>div:first-child p{color:var(--mute);max-width:28ch}
.feat{list-style:none;margin:0;padding:0}
.feat li{padding:22px 0;border-top:1px solid var(--line)}.feat li:last-child{border-bottom:1px solid var(--line)}
.feat h3{margin:0 0 4px;font-size:20px;letter-spacing:-.01em}.feat p{margin:0;color:var(--mute);max-width:52ch}
.steps{background:#fff}.steps ol{margin:36px 0 0;padding:0;list-style:none;counter-reset:s;display:grid;grid-template-columns:repeat(3,1fr);gap:28px}
.steps li{counter-increment:s;padding-top:18px;border-top:3px solid var(--sea)}
.steps li::before{content:counter(s);display:block;font-weight:800;font-size:15px;color:var(--sea);margin-bottom:6px}
.steps h3{margin:0 0 6px;font-size:20px}.steps p{margin:0;color:var(--mute)}
details{border-top:1px solid var(--line);padding:18px 0}details:last-of-type{border-bottom:1px solid var(--line)}
summary{cursor:pointer;font-weight:700;font-size:18px;list-style:none;display:flex;justify-content:space-between;gap:16px}
summary::-webkit-details-marker{display:none}summary::after{content:"+";font-weight:400;font-size:26px;line-height:1;color:var(--sea)}details[open] summary::after{content:"−"}
details p{margin:10px 0 0;color:var(--mute);max-width:62ch}
code{font:500 .9em ui-monospace,Consolas,monospace;background:#e6eeff;padding:2px 6px;border-radius:6px;word-break:break-all}
footer{background:var(--night);color:#c3d3f6;padding:48px 24px;font-size:15px}
footer .wrap{display:flex;flex-wrap:wrap;gap:24px 48px;align-items:flex-start}
footer b{color:#fff;display:block;margin-bottom:6px}footer code{background:rgba(255,255,255,.1);color:#fff;display:block;max-width:560px}
@media(max-width:820px){.split,.steps ol{grid-template-columns:1fr}.hero{padding-bottom:300px}.cloud-hero{position:static;display:block;width:150px;margin:0 0 20px}.nav nav{display:none}.hero{min-height:0}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;scroll-behavior:auto}}
'''

dl_icon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m0 0l-5-5m5 5l5-5M5 20h14"/></svg>'
js='''
(function(){var c=document.getElementById("snow"),x=c.getContext("2d"),btn=document.getElementById("pause"),
rm=matchMedia("(prefers-reduced-motion: reduce)").matches,run=!rm,fl=[],W,H,raf;
function size(){W=c.width=c.clientWidth;H=c.height=c.clientHeight;var n=Math.round(W*H/9000);fl=[];for(var i=0;i<n;i++)fl.push({x:Math.random()*W,y:Math.random()*H,r:.8+Math.random()*2.4,v:.25+Math.random()*.9,p:Math.random()*6.28})}
function draw(t){x.clearRect(0,0,W,H);x.fillStyle="rgba(255,255,255,.85)";for(var i=0;i<fl.length;i++){var f=fl[i];if(run){f.y+=f.v;f.x+=Math.sin(t/1800+f.p)*.35;if(f.y>H){f.y=-4;f.x=Math.random()*W}}x.beginPath();x.arc(f.x,f.y,f.r,0,6.28);x.fill()}
if(run)raf=requestAnimationFrame(draw)}
function label(){btn.textContent=run?"Пауза снігу":"Запустити сніг";btn.setAttribute("aria-pressed",String(!run))}
btn.onclick=function(){run=!run;label();cancelAnimationFrame(raf);draw(performance.now())};
addEventListener("resize",function(){size();draw(performance.now())});size();label();draw(0)})();
'''

html=f'''<!doctype html><html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nimbo — зима на вашому робочому столі</title>
<meta name="description" content="Nimbo: лагідний сніг, затишна хатинка, гірлянди й новорічна музика просто на робочому столі Windows. Завантажте Nimbo.exe.">
<meta name="theme-color" content="#0b1b45"><link rel="icon" href="./assets/favicon-32.png">
<meta property="og:title" content="Nimbo — зима на вашому робочому столі"><meta property="og:description" content="Сніг, гірлянди й новорічна музика на робочому столі Windows.">
<style>{faces}{css}</style></head><body>
<a class="skip" href="#main">Перейти до вмісту</a>
<header class="sky"><canvas class="snow" id="snow" aria-hidden="true"></canvas>{scene}
<div class="nav"><a class="brand" href="#top"><img src="./assets/nimbo-icon.png" alt="" width="36" height="36">Nimbo</a>
<nav aria-label="Основне"><a href="#features">Можливості</a><a href="#install">Встановлення</a><a href="#faq">Питання</a></nav></div>
<div class="hero" id="top"><img class="cloud-hero" src="./assets/nimbo-icon.png" alt="Nimbo — хмаринка, що солодко спить під місяцем" width="300" height="300">
<h1>Зима вже на вашому екрані</h1>
<p class="lead">Лагідний сніг, хатинка з вогником у вікні, гірлянди й новорічна музика — поверх усіх ваших вікон.</p>
<a class="dl" href="./download/Nimbo.exe" download>{dl_icon}Завантажити для Windows</a>
<p class="fine">Nimbo.exe · {size} МБ · Windows, 64-розрядна</p></div>
<button class="pause" id="pause" type="button" aria-pressed="false">Пауза снігу</button></header>
<main id="main">
<section id="features"><div class="wrap split"><div><h2>Що вміє Nimbo</h2><p>Усе українською: від налаштувань до підказок у треї.</p></div>
<ul class="feat">
<li><h3>Сніг, що не заважає</h3><p>Сніжинки літають над екраном, а ви працюєте як завжди — кліки проходять крізь них.</p></li>
<li><h3>Зимові сцени</h3><p>Хатинка, сосни, гірлянди та сніговик. Обирайте настрій на сторінці «Жива зима».</p></li>
<li><h3>Новорічна музика</h3><p>Шість мелодій. Один перемикач вимикає всю музику, а повзунок налаштовує гучність. Кожну мелодію можна вимкнути окремо.</p></li>
<li><h3>Годинник, прогноз і плеєр</h3><p>Віджети можна перетягувати куди завгодно й закріплювати на місці. Плеєр показує трек і круглу обкладинку.</p></li>
<li><h3>Відлік до свята</h3><p>Окрема картка рахує, скільки лишилось до Нового року чи іншої дати.</p></li>
<li><h3>Єдині налаштування</h3><p>Усі вкладки й картки відліку зроблені в одному стилі, щоб нічого не доводилось шукати.</p></li>
</ul></div></section>
<section class="steps" id="install"><div class="wrap"><h2>Три кроки до зими</h2>
<ol><li><h3>Завантажте</h3><p>Натисніть кнопку вгорі й збережіть <b>Nimbo.exe</b>.</p></li>
<li><h3>Запустіть</h3><p>Двічі клацніть по файлу. Якщо Windows попередить, дивіться відповідь нижче.</p></li>
<li><h3>Налаштуйте</h3><p>Керуйте Nimbo з іконки в треї: сцени, музика, віджети.</p></li></ol>
<p style="margin-top:36px"><a class="dl" href="./download/Nimbo.exe" download>{dl_icon}Завантажити Nimbo.exe</a></p></div></section>
<section id="faq"><div class="wrap"><h2>Питання</h2>
<details><summary>Windows пише «Windows захистила ваш ПК»</summary><p>Файл ще не має цифрового підпису, тому Windows так реагує на нові програми. Натисніть «Докладніше», потім «Все одно виконати». Якщо хочете переконатися, що файл не змінено, звірте контрольну суму (наступне питання).</p></details>
<details><summary>Як перевірити файл?</summary><p>Відкрийте PowerShell у папці із завантаженням і виконайте <code>Get-FileHash .\\Nimbo.exe -Algorithm SHA256</code>. Результат має збігатися з сумою внизу сторінки.</p></details>
<details><summary>Де Nimbo зберігає налаштування?</summary><p>У папці <code>%APPDATA%\\Nimbo</code>. Якщо раніше ви користувались попередньою версією, налаштування переносяться автоматично.</p></details>
<details><summary>Як вийти або видалити програму?</summary><p>Закрийте Nimbo з меню іконки в треї. Щоб видалити повністю, видаліть Nimbo.exe та папку налаштувань.</p></details>
<details><summary>На якій Windows працює?</summary><p>Файл зібрано для 64-розрядної Windows.</p></details>
</div></section></main>
<footer><div class="wrap"><div><b>Nimbo</b>Зима на робочому столі.</div>
<div><b>SHA-256 для Nimbo.exe</b><code>{h}</code></div></div></footer>
<script>{js}</script></body></html>'''
open('docs/index.html','w',encoding='utf8').write(html)
print(len(html),h,size)
