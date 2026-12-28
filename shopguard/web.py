"""Local web page for the shop's own network: alerts with clips, live view, and the zone editor.

Uses only the Python standard library. No internet is needed or used.
"""
import base64
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .logic import Bills

CSS = """body{margin:0;font:16px/1.5 system-ui,Arial,sans-serif;background:#11131c;color:#e8eafa}
header{display:flex;gap:16px;align-items:center;padding:12px 18px;background:#191c2b;flex-wrap:wrap}
header b{font-size:18px}a{color:#9aa0ff}main{padding:18px;max-width:1100px;margin:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.card{background:#191c2b;border:1px solid #2b3048;border-radius:10px;padding:12px}
.card img,canvas{width:100%;border-radius:6px;display:block;background:#000}
button,select,input{font:inherit;padding:8px 12px;border-radius:7px;border:1px solid #3a3f63;background:#232750;color:#e8eafa;cursor:pointer}
button.on{background:#9aa0ff;color:#11131c}.bad{color:#ff9a62}.ok{color:#86efac}.dim{color:#9aa0bd;font-size:14px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:8px}h2{margin:22px 0 10px}"""

INDEX = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>ShopGuard</title><style>%s</style>
<header><b>ShopGuard</b><span class=dim>offline &middot; video stays on this machine</span><a href="/zones">Set up zones</a></header>
<main><h2>Live</h2><div class=grid id=live></div>
<h2>Check a recording</h2><div class=card>
<div class=row><input type=file id=recfile accept="video/*,.dav,.h264,.264,.mkv,.avi">
<input id=reclabel list=labels maxlength=40 placeholder="Camera name, e.g. counter"><datalist id=labels></datalist>
<button id=recgo class=on>Upload and check</button><span id=recmsg class=dim></span></div>
<div class=row><label class=dim for=recbills>Bills for this video (optional CSV):</label><input type=file id=recbills accept=".csv,text/csv,text/plain"></div>
<div class=dim style="margin-top:6px">Upload a past video from your recorder. Use the same camera name for videos from the same camera, so its zones are reused. The video stays on this machine and is deleted after the check. To compare picks with bills, add a CSV with one line per bill: <b>time,items</b>, where time is counted from the start of the video (for example 12:34,3).</div>
<div id=recs></div></div>
<h2>Alerts</h2><div class=grid id=alerts></div></main>
<script>
const $=s=>document.querySelector(s);let seen='';
async function live(){const s=await (await fetch('/api/status')).json();
 $('#live').innerHTML=s.cameras.map(c=>`<div class=card><img src="/snapshot/${encodeURIComponent(c.name)}.jpg?${Date.now()}"><div class=row><b>${c.name}</b><span class=dim>${c.status}</span>${c.status==='running'?`<span class="${c.rate<c.target*0.7?'bad':'dim'}" title="pictures analysed per second, target ${c.target}">${c.rate}/s · ${c.device}</span>`:''}</div></div>`).join('')||'<p class=dim>No live cameras.</p>';
 $('#labels').innerHTML=s.zone_sources.map(n=>`<option value="${n}">`).join('');
 const T={'needs zones':r=>`<span class=bad>needs zones</span><a href="/zones?cam=${encodeURIComponent(r.label)}">Draw zones</a><button onclick="startRec(${r.id})">Start check</button>`,
  queued:r=>'<span class=dim>waiting</span>',running:r=>`<span class=ok>checking ${Math.round(r.progress*100)}%%</span>`,
  done:r=>`<span class=ok>done</span><span>${r.alerts} alert${r.alerts===1?'':'s'}</span>`,failed:r=>'<span class=bad>could not be read</span>'};
 $('#recs').innerHTML=s.recordings.map(r=>`<div class=row><b>${r.file}</b><span class=dim>${r.label}${r.bills?' &middot; '+r.bills+' bill'+(r.bills===1?'':'s'):''}</span>${T[r.state](r)}</div>`).join('')}
async function startRec(id){const r=await fetch('/api/recording/start',{method:'POST',body:JSON.stringify({id})});if(!r.ok)$('#recmsg').textContent='Draw a shelf zone and an exit zone for this camera name first.';live()}
$('#recgo').onclick=async()=>{const f=$('#recfile').files[0],l=$('#reclabel').value.trim(),b=$('#recbills').files[0];if(!f||!l){$('#recmsg').textContent='Choose a video file and type a camera name.';return}
 let tok='';if(b){const r=await fetch('/api/bills_csv',{method:'POST',body:b});const j=await r.json().catch(()=>({}));if(!r.ok){$('#recmsg').textContent=j.error||'The bills file could not be read.';return}tok='&bills='+encodeURIComponent(j.token)}
 const x=new XMLHttpRequest();x.open('POST','/api/upload?label='+encodeURIComponent(l)+'&name='+encodeURIComponent(f.name)+tok);
 x.upload.onprogress=e=>{$('#recmsg').textContent='Uploading '+Math.round(e.loaded/e.total*100)+'%%'};
 x.onload=()=>{let r={};try{r=JSON.parse(x.responseText)}catch(e){}$('#recmsg').textContent=x.status===200?'Uploaded.':(r.error||'Upload failed.');live()};
 x.onerror=()=>{$('#recmsg').textContent='Upload failed.'};x.send(f)};
async function alerts(){const a=await (await fetch('/api/alerts')).json();const key=JSON.stringify(a.map(x=>[x.id,x.verdict]));if(key===seen)return;seen=key;
 $('#alerts').innerHTML=a.map(x=>`<div class=card><img data-id=${x.id} data-n=${x.frames} src="/clips/${x.id}/0.jpg">
 <div class=row><b class=bad>${x.rule}</b><span class=dim>${new Date(x.created*1000).toLocaleString()} &middot; ${x.camera}</span></div>
 <div>${x.message}</div><div class=row><button class="${x.verdict==='real'?'on':''}" onclick="v(${x.id},'real')">Real theft</button>
 <button class="${x.verdict==='false'?'on':''}" onclick="v(${x.id},'false')">False alarm</button><a href="/clips/${x.id}/clip.mp4" download>Download</a></div></div>`).join('')||'<p class=dim>No alerts yet.</p>'}
async function v(id,verdict){await fetch('/api/verdict',{method:'POST',body:JSON.stringify({id,verdict})});seen='';alerts()}
let f=0;setInterval(()=>{f++;document.querySelectorAll('img[data-id]').forEach(i=>{i.src=`/clips/${i.dataset.id}/${f%%i.dataset.n}.jpg`})},200);
live();alerts();setInterval(live,1500);setInterval(alerts,3000);
</script>"""

ZONES = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>ShopGuard zones</title><style>%s</style>
<header><b>Set up zones</b><a href="/">Back to alerts</a></header>
<main><p class=dim>Pick a camera and a zone type, then click the corners of the area. Press "Finish zone" after at least three corners, then Save.<br>
<b>shelf</b>: the floor where people stand at a shelf. <b>billing</b>: the floor in front of the counter. <b>exit</b>: the floor at the door.
<b>products</b> (optional, for counting picks): the front of the shelf where the goods are and hands reach in. Keep it off the floor where people walk.</p>
<div class=row><select id=cam></select><select id=kind><option>shelf<option>products<option>billing<option>exit</select>
<button id=fin>Finish zone</button><button id=undo>Undo point</button><button id=clr>Delete all zones</button><button id=save class=on>Save</button><span id=msg class=ok></span></div>
<div style="margin-top:12px"><canvas id=cv></canvas></div><div id=list class=dim></div></main>
<script>
const $=s=>document.querySelector(s),cv=$('#cv'),g=cv.getContext('2d'),COL={shelf:'#3ca0ff',products:'#c850c8',billing:'#5ac85a',exit:'#ff8c3c'};
let all={},zones=[],cur=[],img=new Image();
function draw(){if(!img.width)return;cv.width=img.width;cv.height=img.height;g.drawImage(img,0,0);g.lineWidth=3;g.font='16px sans-serif';
 const poly=(p,c,closed)=>{if(!p.length)return;g.strokeStyle=c;g.fillStyle=c+'33';g.beginPath();p.forEach((q,i)=>g[i?'lineTo':'moveTo'](q[0]*cv.width,q[1]*cv.height));if(closed){g.closePath();g.fill()}g.stroke();p.forEach(q=>{g.fillStyle=c;g.fillRect(q[0]*cv.width-4,q[1]*cv.height-4,8,8)})};
 zones.forEach(z=>{poly(z.points,COL[z.kind],true);g.fillStyle=COL[z.kind];g.fillText(z.name,z.points[0][0]*cv.width+6,z.points[0][1]*cv.height+18)});poly(cur,COL[$('#kind').value],false);
 $('#list').textContent=zones.length?zones.map(z=>z.name).join(', '):'No zones yet.'}
function load(){const c=$('#cam').value;zones=(all[c]||[]).slice();cur=[];img=new Image();img.onload=draw;img.src='/snapshot/'+encodeURIComponent(c)+'/raw.jpg?'+Date.now()}
cv.onclick=e=>{const r=cv.getBoundingClientRect();cur.push([(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height]);draw()};
$('#fin').onclick=()=>{if(cur.length<3)return;const k=$('#kind').value,n=zones.filter(z=>z.kind===k).length+1;zones.push({name:k+' '+n,kind:k,points:cur});cur=[];draw()};
$('#undo').onclick=()=>{cur.pop();draw()};$('#clr').onclick=()=>{zones=[];cur=[];draw()};$('#cam').onchange=load;$('#kind').onchange=draw;
$('#save').onclick=async()=>{const c=$('#cam').value;const r=await fetch('/api/zones',{method:'POST',body:JSON.stringify({camera:c,zones})});all[c]=zones.slice();$('#msg').textContent=r.ok?'Saved. Active now.':'Save failed.'};
(async()=>{const s=await (await fetch('/api/status')).json();all=await (await fetch('/api/zones')).json();
 $('#cam').innerHTML=s.zone_sources.map(n=>`<option>${n}</option>`).join('');
 const want=new URLSearchParams(location.search).get('cam');if(want&&s.zone_sources.includes(want))$('#cam').value=want;load()})();
</script>"""


def make_server(app):
    cfg = app.cfg.get("web", {})
    password = str(cfg.get("password") or "")
    max_upload = int(float(cfg.get("max_upload_mb", 4096))) << 20

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=b"", ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _auth(self):
            if not password:
                return True
            h = self.headers.get("Authorization", "")
            try:
                ok = h.startswith("Basic ") and base64.b64decode(h[6:]).decode().split(":", 1)[1] == password
            except Exception:
                ok = False
            if not ok:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="ShopGuard"')
                self.end_headers()
            return ok

        def _cam(self, name):
            from urllib.parse import unquote
            return app.cameras.get(unquote(name))

        def do_GET(self):
            if not self._auth():
                return
            p = self.path.split("?")[0]
            if p == "/":
                return self._send(200, INDEX % CSS, "text/html; charset=utf-8")
            if p == "/zones":
                return self._send(200, ZONES % CSS, "text/html; charset=utf-8")
            if p == "/api/status":
                return self._send(200, {"cameras": [{"name": c.name_, "status": c.status, "frames": c.frames, "rate": round(c.rate, 1),
                                                     "target": c.fps, "device": c.detector.device,
                                                     "alerts": c.alerts} for c in app.cameras.values()],
                                        "recordings": app.recordings.status(),
                                        "zone_sources": sorted(set(app.cameras) | set(app.snapshots))})
            if p == "/api/alerts":
                return self._send(200, app.store.list())
            if p == "/api/zones":
                return self._send(200, app.zones.raw())
            m = re.fullmatch(r"/snapshot/([^/]+?)(/raw)?\.jpg", p)
            if m:
                cam = self._cam(m.group(1))
                jpg = cam and (cam.latest_raw if m.group(2) else cam.latest)
                if not cam:
                    from urllib.parse import unquote
                    jpg = app.snapshots.get(unquote(m.group(1)))
                return self._send(200, jpg, "image/jpeg") if jpg else self._send(404, {"error": "no picture yet"})
            m = re.fullmatch(r"/clips/(\d+)/(\d+)\.jpg", p)
            if m:
                path = app.store.frame_path(m.group(1), m.group(2))
                if os.path.exists(path):
                    with open(path, "rb") as f:
                        return self._send(200, f.read(), "image/jpeg")
            m = re.fullmatch(r"/clips/(\d+)/clip\.mp4", p)
            if m:
                path = os.path.join(app.store.clips, m.group(1), "clip.mp4")
                if os.path.exists(path):
                    with open(path, "rb") as f:
                        return self._send(200, f.read(), "video/mp4")
            self._send(404, {"error": "not found"})

        def _upload(self):
            """Receive a recording as the raw request body and hand it to the checker."""
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            label = (q.get("label") or [""])[0].strip()
            name = (q.get("name") or ["recording.mp4"])[0]
            try:
                size = int(self.headers.get("Content-Length", 0))
            except ValueError:
                size = 0
            if not re.fullmatch(r"[A-Za-z0-9 _-]{1,40}", label):
                return self._send(400, {"error": "Camera name: use letters, numbers, spaces, - or _ (max 40)."})
            if size <= 0 or size > max_upload:
                return self._send(400, {"error": "The file is empty or larger than %d MB." % (max_upload >> 20)})
            path = app.recordings.new_path(name)
            left = size
            with open(path, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                os.remove(path)
                return self._send(400, {"error": "Upload was cut off."})
            bills = app.recordings.take_bills((q.get("bills") or [""])[0])
            try:
                return self._send(200, app.recordings.add(path, name, label, bills))
            except ValueError as e:
                return self._send(400, {"error": str(e)})

        def _bills_csv(self):
            """Receive the bills of one recording (CSV text: time,items). Returns a token for /api/upload."""
            try:
                n = int(self.headers.get("Content-Length", 0))
            except ValueError:
                n = 0
            if n <= 0 or n > (1 << 20):
                return self._send(400, {"error": "The bills file is empty or larger than 1 MB."})
            rows = Bills.parse_csv(self.rfile.read(n).decode("utf-8", "ignore"))
            if not rows:
                return self._send(400, {"error": "No bills found. Each line needs: time,items (for example 12:34,3)."})
            return self._send(200, {"token": app.recordings.put_bills(rows), "rows": len(rows)})

        def do_POST(self):
            if not self._auth():
                return
            if self.path.split("?")[0] == "/api/upload":
                return self._upload()
            if self.path.split("?")[0] == "/api/bills_csv":
                return self._bills_csv()
            try:
                n = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(min(n, 1 << 20)) or b"{}")
            except Exception:
                return self._send(400, {"error": "bad JSON"})
            p = self.path.split("?")[0]
            if not isinstance(data, dict):
                return self._send(400, {"error": "expected a JSON object"})
            if p == "/api/verdict":
                ok = app.store.verdict(data.get("id", 0), data.get("verdict", ""))
                return self._send(200 if ok else 400, {"ok": ok})
            if p == "/api/zones":
                if data.get("camera") not in app.cameras and data.get("camera") not in app.snapshots:
                    return self._send(400, {"error": "unknown camera"})
                app.zones.save(data["camera"], data.get("zones", []))
                return self._send(200, {"ok": True})
            if p == "/api/recording/start":
                try:
                    ok = app.recordings.start(int(data.get("id", 0)))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 400, {"ok": ok})
            if p == "/api/bill":            # the billing software can call this after each bill
                try:
                    app.bills.add(data.get("time", time.time()), data.get("items", 1))
                except (TypeError, ValueError):
                    return self._send(400, {"error": "expected a valid time and positive whole item count"})
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

    return ThreadingHTTPServer((cfg.get("host", "0.0.0.0"), int(cfg.get("port", 8080))), H)
