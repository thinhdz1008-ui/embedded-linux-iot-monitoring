#!/usr/bin/env python3
"""Trang theo dõi SHT31. Chạy trên Ubuntu, cùng máy với station.py receive."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit


def as_point(row):
    """Chuyển ISO UTC thành mili giây để vẽ đúng khoảng cách giữa các mẫu."""
    seq, stamp, temp, humidity = row
    measured = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if measured.tzinfo is None:
        measured = measured.replace(tzinfo=timezone.utc)
    if not math.isfinite(temp) or not math.isfinite(humidity):
        raise ValueError("Số đo không hợp lệ")
    return dict(id=seq, time=int(measured.timestamp() * 1000), t=temp, h=humidity)


def snapshot(uri, minutes, first, last, fixed_stream):
    """Mỗi lần đọc dùng một kết nối chỉ đọc. Đóng trước khi gửi JSON cho trình duyệt."""
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        stream = fixed_stream
        if not stream:
            row = db.execute("SELECT stream FROM readings ORDER BY rowid DESC LIMIT 1").fetchone()
            if not row:
                return dict(stream="", points=[], rows=[])
            stream = row[0]

        # Dự án đo 10 giây/lần. Đọc một khoảng ID gần nhất, gồm cả mẫu gửi bù.
        raw = db.execute(
            """SELECT id,ts,temp_c,rh_pct FROM readings
               WHERE stream=? ORDER BY id DESC LIMIT ?""",
            (stream, minutes * 6 + 1),
        ).fetchall()
        points = [as_point(row) for row in reversed(raw)]
        if points:
            cutoff = points[-1]["time"] - minutes * 60000
            points = [p for p in points if p["time"] >= cutoff]
        if first is None:
            rows = [as_point(row) for row in raw[:6]]
        else:
            selected = db.execute(
                """SELECT id,ts,temp_c,rh_pct FROM readings
                   WHERE stream=? AND id BETWEEN ? AND ? ORDER BY id""",
                (stream, first, last),
            )
            rows = [as_point(row) for row in selected]
    return dict(stream=stream, points=points, rows=rows)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_body(self, status, media, body):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            self.send_body(200, "text/html", PAGE)
            return
        if url.path != "/data":
            self.send_error(404)
            return
        query = parse_qs(url.query)
        try:
            minutes = int(query.get("minutes", ["15"])[0])
            if minutes not in (15, 60, 1440):
                raise ValueError
            first = last = None
            if "first" in query or "last" in query:
                first = int(query["first"][0])
                last = int(query["last"][0])
                if not (1 <= first <= last < 2**63 and last - first < 200):
                    raise ValueError
        except (ValueError, KeyError):
            self.send_body(400, "text/plain", "Chọn tối đa 200 ID liên tiếp, bắt đầu từ 1.")
            return
        try:
            result = snapshot(self.server.uri, minutes, first, last, self.server.stream)
            self.send_body(200, "application/json", json.dumps(result, allow_nan=False))
        except (sqlite3.Error, ValueError, TypeError, OverflowError) as exc:
            print(f"Lỗi đọc mẫu: {exc}", flush=True)
            self.send_body(503, "text/plain", "Chưa đọc được dữ liệu. Xem Terminal chạy dashboard.")


PAGE = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Trạm IoT · SHT31</title>
<style>
*{box-sizing:border-box}
:root{--ink:#162e30;--muted:#536a70;--line:#dce5e4;--green:#086957}
body{margin:0;background:#f3f6f5;color:var(--ink);font:15px/1.45 Inter,"Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}
header{background:#103c3b;color:#fff}
.wrap{width:min(1120px,93%);margin:auto}
nav,.row,.flex,.measure,.stats,.toolbar{display:flex;align-items:center}
nav,.row,.stats,.toolbar{justify-content:space-between;gap:14px}
nav{min-height:68px}
.flex{gap:12px}
.brand{font-size:21px;font-weight:700;letter-spacing:-.7px}
.mark{height:30px;display:flex;gap:4px;align-items:center}
.mark i{width:5px;height:15px;background:#8fe1c8;border-radius:8px}
.mark i:nth-child(2){height:27px}
.mark i:nth-child(3){height:20px}
.hardware{color:#c6e2db;border-left:1px solid #64807c;padding-left:16px;margin-left:5px;font-size:14px}
button,input{font:inherit;color:inherit}
button{border:1px solid #c7d7d3;border-radius:9px;background:white;padding:8px 14px;cursor:pointer;font-size:14px;font-weight:600}
button:hover{filter:brightness(.95)}
button:focus-visible,input:focus-visible,canvas:focus-visible{outline:3px solid #56a792;outline-offset:2px}
nav button{background:#194a47;color:#fff;border-color:#47706e}
main{padding:28px 0 40px}
h1,h2,p{margin:0}
h1{font-size:clamp(23px,3vw,31px);letter-spacing:-1px;line-height:1.25}
h2{font-size:18px;letter-spacing:-.25px}
.small,.sub{color:var(--muted);font-size:13px}
.sub{margin-top:6px;font-size:14px}
#fresh{display:flex;align-items:center;gap:8px;font-size:13px;color:#436160;font-weight:600}
#fresh:before{content:"";width:9px;height:9px;border-radius:50%;background:currentColor;box-shadow:0 0 0 4px #829f9520}
#fresh.live{color:#067457}
#fresh.old{color:#a04a10}
#alarm{background:#fff2e4;border:1px solid #eed1ab;padding:12px 16px;border-radius:10px;color:#8a3a0d;margin-top:18px}
.toolbar{margin:23px 0 12px;flex-wrap:wrap}
.tabs{padding:3px;background:#dfe8e5;border-radius:10px;display:flex}
.tabs button{border:0;min-width:68px;background:transparent;padding:6px 11px;font-size:13px;color:#506563}
.tabs button[aria-pressed=true]{background:#fff;box-shadow:0 1px 4px #25433916;color:#133a35;border-radius:7px}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
article,.records,dialog{background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:0 2px 5px #15352e04}
article{padding:21px 23px 17px;min-width:0;--color:#cc561f;--pale:#fff0e7}
article.humidity{--color:#1873b7;--pale:#e7f3ff}
.icon{height:32px;width:32px;border-radius:10px;background:var(--pale);display:grid;place-items:center;color:var(--color)}
.thermo{width:8px;height:17px;border:2px solid currentColor;border-radius:8px;position:relative;margin-top:-2px}
.thermo:after{content:"";position:absolute;background:currentColor;width:8px;height:8px;bottom:-3px;left:-2px;border-radius:50%}
.drop{width:13px;height:13px;border-radius:100% 0 100% 100%;background:currentColor;transform:rotate(-45deg)}
.limit{font-size:13px;color:var(--muted)}
.measure{gap:8px;margin:10px 0 5px;align-items:baseline}
.measure strong{font-size:42px;letter-spacing:-1.8px;line-height:1.25}
.measure span{font-weight:600;color:var(--color);font-size:21px}
.chart{position:relative}
canvas{width:100%;height:163px;display:block;touch-action:pan-y}
.tip{pointer-events:none;position:absolute;background:#142f32;color:white;padding:6px 10px;border-radius:7px;font-size:12px;top:0;white-space:nowrap}
.stats{border-top:1px solid #e7eeec;margin-top:9px;padding-top:12px}
.stats span{display:block;color:var(--muted);font-size:12px}
.stats b{font-size:15px}
.records{margin-top:18px;overflow:hidden}
.records .row{padding:18px 23px;flex-wrap:wrap}
.records .small{margin-top:3px}
form.flex{flex-wrap:wrap;gap:8px}
label{font-size:13px;color:var(--muted);font-weight:600}
input{background:#fff;border:1px solid #cad9d6;border-radius:7px;padding:7px 8px;width:85px;font-weight:500;font-size:14px}
.primary{background:var(--green);color:#fff;border-color:var(--green)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;white-space:nowrap;text-align:right;font-size:14px}
td,th{padding:10px 22px;border-top:1px solid #e5ece9}
th{color:#455f60;background:#f6f9f8;font-size:13px;font-weight:600}
td:nth-child(-n+2),th:nth-child(-n+2){text-align:left}
tr:hover{background:#f7fbfa}
td:first-child{color:var(--green);font-weight:600}
#summary{padding:11px 23px;background:#ecf7f1;color:#126248}
#summary.missing{background:#fff2df;color:#954010}
dialog{width:min(400px,92vw);padding:22px;color:var(--ink)}
dialog::backdrop{background:#142e3280}
dialog label{margin:17px 0;display:block}
dialog input{width:100%;margin-top:6px;padding:10px;font-size:16px}
dialog .flex{justify-content:flex-end}
[hidden]{display:none!important}
@media(max-width:760px){
 .grid{grid-template-columns:1fr;gap:13px}
 .hardware{display:none}
 .intro{align-items:flex-start;flex-direction:column}
 .toolbar{margin-top:16px}
 main{padding-top:21px}
 article,.records .row{padding:16px}
 td,th{padding:10px 13px}
 .measure strong{font-size:36px}
 canvas{height:150px}
 .toolbar .small{font-size:12px}
 .brand{font-size:19px}
 nav button{padding:7px 10px;font-size:13px}
}
</style>
</head>
<body>
<header><nav class="wrap">
  <div class="flex"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>
    <span class="brand">Trạm IoT</span><span class="hardware">Raspberry Pi 3B · SHT31</span>
  </div>
  <button id="settings">Ngưỡng cảnh báo</button>
</nav></header>
<main class="wrap">
  <div class="row intro">
    <div><h1>Giám sát môi trường</h1><p id="stamp" class="sub">Đang đọc dữ liệu…</p></div>
    <span id="fresh" role="status">Đang kết nối</span>
  </div>
  <div id="alarm" role="alert" hidden></div>
  <div class="toolbar">
    <div class="tabs" aria-label="Khoảng thời gian">
      <button data-min="15" aria-pressed="true">15 phút</button>
      <button data-min="60" aria-pressed="false">1 giờ</button>
      <button data-min="1440" aria-pressed="false">24 giờ</button>
    </div>
    <span id="range" class="small"></span>
  </div>
  <section class="grid" id="charts" aria-label="Biểu đồ cảm biến"></section>
  <section class="records">
    <div class="row">
      <div><h2 id="heading">Mẫu gần nhất</h2><div class="small" id="source">Đang tìm trạm…</div></div>
      <form id="lookup" class="flex">
        <input id="first" type="number" min="1" placeholder="Từ ID" aria-label="Từ ID" required>
        <input id="last" type="number" min="1" placeholder="Đến ID" aria-label="Đến ID" required>
        <button class="primary">Tra cứu</button><button type="button" id="reset" hidden>Đặt lại</button>
      </form>
    </div>
    <div id="summary" role="status" hidden></div>
    <div class="scroll"><table>
      <thead><tr><th>ID</th><th>Thời điểm đo (UTC+7)</th><th>Nhiệt độ (°C)</th><th>Độ ẩm (%RH)</th></tr></thead>
      <tbody id="history"></tbody>
    </table></div>
  </section>
</main>
<dialog id="dialog">
  <form id="limits">
    <h2>Ngưỡng cảnh báo</h2>
    <p class="sub">Trang sẽ báo khi mẫu mới nhất vượt một trong hai ngưỡng. Cài đặt lưu trong trình duyệt này.</p>
    <label>Nhiệt độ tối đa (°C)<input id="maxT" type="number" step="0.1" min="-40" max="125" required></label>
    <label>Độ ẩm tối đa (%RH)<input id="maxH" type="number" step="0.1" min="0" max="100" required></label>
    <div class="flex"><button type="button" id="cancel">Hủy</button><button class="primary">Lưu ngưỡng</button></div>
  </form>
</dialog>
<script>
"use strict";
const el = id => document.getElementById(id);
const metrics = [
  {key:"t", name:"Nhiệt độ", symbol:"°C", icon:"thermo"},
  {key:"h", name:"Độ ẩm", symbol:"%RH", icon:"drop"}
];
const clock = new Intl.DateTimeFormat("vi-VN", {
  timeZone:"Asia/Ho_Chi_Minh", hour:"2-digit", minute:"2-digit", second:"2-digit", hourCycle:"h23"
});
const date = new Intl.DateTimeFormat("vi-VN", {
  timeZone:"Asia/Ho_Chi_Minh", day:"2-digit", month:"2-digit", year:"numeric"
});
const number = x => x.toFixed(2).replace(".", ",");
let limits = {t:30, h:80};
try {
  const stored = JSON.parse(localStorage.getItem("sht31-limits"));
  if (stored && Number.isFinite(stored.t) && Number.isFinite(stored.h)) limits = stored;
} catch {}
let minutes = 15;
let selection = null;
let current = {points:[], rows:[], stream:""};
let busy = false;
let pending = false;

for (const metric of metrics) {
  const card = document.createElement("article");
  if (metric.key === "h") card.className = "humidity";
  card.innerHTML = `<div class="row"><div class="flex">
    <span class="icon" aria-hidden="true"><i class="${metric.icon}"></i></span>
    <h2>${metric.name}</h2></div><span class="limit"></span></div>
    <div class="measure"><strong>—</strong><span>${metric.symbol}</span></div>
    <div class="chart"><canvas role="img"></canvas><div class="tip" hidden></div></div>
    <div class="stats"><div><span>Thấp nhất</span><b>—</b></div>
      <div><span>Trung bình</span><b>—</b></div><div><span>Cao nhất</span><b>—</b></div></div>`;
  el("charts").appendChild(card);
  metric.card = card;
  const canvas = card.querySelector("canvas");
  canvas.addEventListener("pointermove", event => draw(metric, event.clientX - canvas.getBoundingClientRect().left));
  canvas.addEventListener("pointerleave", () => draw(metric));
  new ResizeObserver(() => draw(metric)).observe(canvas);
}

function draw(metric, hoverX) {
  const points = current.points;
  const {card, key} = metric;
  const canvas = card.querySelector("canvas");
  const tip = card.querySelector(".tip");
  tip.hidden = true;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  if (width < 120 || !points.length) return;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const color = getComputedStyle(card).getPropertyValue("--color").trim();
  const left = 48, right = width-10, top = 12, bottom = height-24;
  const end = points.at(-1).time, start = end - minutes*60000;
  const x = t => left + (t-start)/(end-start)*(right-left);
  const values = points.map(p => p[key]);
  const low = Math.min(...values), high = Math.max(...values);
  const pad = Math.max(0.1, (high-low)*0.12);
  const y = value => top + (high+pad-value)/(high-low+2*pad)*(bottom-top);
  ctx.font = "11px Arial, sans-serif";
  ctx.fillStyle = "#596f76";
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (let i=0;i<=3;i++) {
    const v = high+pad-(high-low+2*pad)*i/3;
    ctx.fillText(number(v), left-8, y(v));
    ctx.strokeStyle = "#e3ebe9";
    ctx.beginPath(); ctx.moveTo(left,y(v)); ctx.lineTo(right,y(v)); ctx.stroke();
  }
  const ticks = width < 380 ? 3 : 5;
  for (let i=0;i<ticks;i++) {
    const t = start + i*(end-start)/(ticks-1);
    ctx.textAlign = i===0 ? "left" : i===ticks-1 ? "right" : "center";
    ctx.fillText(clock.format(t).slice(0,5), x(t), height-8);
  }
  const gradient = ctx.createLinearGradient(0,top,0,bottom);
  gradient.addColorStop(0,color+"30"); gradient.addColorStop(1,color+"03");
  function dot(p, radius) {
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(x(p.time),y(p[key]),radius,0,Math.PI*2); ctx.fill();
  }
  // Không vẽ đường nối qua những lần Pi ngừng đo.
  let first = 0;
  for (let i=1;i<=points.length;i++) {
    if (i<points.length && points[i].time-points[i-1].time<=25000 &&
        points[i].time>points[i-1].time) continue;
    const a = points[first], b = points[i-1];
    ctx.beginPath(); ctx.moveTo(x(a.time),y(a[key]));
    for (let j=first+1;j<i;j++) ctx.lineTo(x(points[j].time),y(points[j][key]));
    ctx.lineWidth = 2; ctx.strokeStyle = color; ctx.lineJoin = "round"; ctx.stroke();
    ctx.lineTo(x(b.time),bottom); ctx.lineTo(x(a.time),bottom);
    ctx.fillStyle = gradient; ctx.fill();
    if (first===i-1) dot(a,2.5);
    first = i;
  }
  dot(points.at(-1),3.5);
  if (hoverX===undefined) return;
  const p = points.reduce((best,p) => Math.abs(x(p.time)-hoverX)<Math.abs(x(best.time)-hoverX) ? p : best);
  if (Math.abs(x(p.time)-hoverX)>20) return;
  dot(p,4);
  tip.textContent = clock.format(p.time)+" · "+number(p[key])+" "+metric.symbol;
  tip.hidden = false;
  tip.style.left = Math.max(0,Math.min(width-tip.offsetWidth,hoverX-tip.offsetWidth/2))+"px";
}

function render() {
  const {points, stream, rows} = current;
  const latest = points.at(-1);
  const age = latest ? Math.floor((Date.now()-latest.time)/1000) : 0;
  const warnings = [];
  el("fresh").className = latest && age>=-5 && age<=35 ? "live" : "old";
  el("fresh").textContent = !latest ? "Chưa có mẫu" : age < -5 ? "Kiểm tra đồng hồ Pi" :
      age>35 ? "Chưa có mẫu mới" : "Mẫu mới · "+Math.max(0,age)+" giây trước";
  el("stamp").textContent = latest ? "Đo lúc "+clock.format(latest.time)+" · "+date.format(latest.time)+" (UTC+7)" :
      "Chờ ứng dụng nhận ghi mẫu vào SQLite.";
  el("source").textContent = stream ? "Mã nguồn dữ liệu: "+stream.slice(0,8) : "Đang chờ trạm";
  el("range").textContent = latest ? points.length+" mẫu · đến "+clock.format(latest.time) : "";
  for (const metric of metrics) {
    const {card, key, symbol} = metric;
    card.querySelector(".limit").textContent = "Ngưỡng "+limits[key]+" "+symbol;
    card.querySelector("strong").textContent = latest ? number(latest[key]) : "—";
    const canvas = card.querySelector("canvas");
    canvas.setAttribute("aria-label",metric.name+" trong "+minutes+" phút đến mẫu mới nhất");
    const values = points.map(p => p[key]);
    const stats = [Math.min(...values), values.reduce((a,b)=>a+b,0)/values.length, Math.max(...values)];
    card.querySelectorAll(".stats b").forEach((b,i) => b.textContent = latest ? number(stats[i]) : "—");
    if (latest && latest[key]>limits[key]) warnings.push(metric.name+" vượt "+limits[key]+" "+symbol);
    draw(metric);
  }
  el("alarm").hidden = !warnings.length;
  el("alarm").textContent = "Mẫu gần nhất · "+warnings.join(" · ");
  const body = el("history");
  body.replaceChildren();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of [row.id, clock.format(row.time)+" · "+date.format(row.time), number(row.t), number(row.h)]) {
      tr.insertCell().textContent = value;
    }
  }
  el("heading").textContent = selection ? "Tra cứu mẫu" : "Mẫu gần nhất";
  el("summary").hidden = !selection;
  if (selection) {
    const {first,last} = selection;
    const ids = new Set(rows.map(p=>p.id));
    const missing = [];
    for (let i=first;i<=last;i++) if (!ids.has(i)) missing.push(i);
    el("summary").className = missing.length ? "missing" : "";
    el("summary").textContent = "Đã lưu "+rows.length+"/"+(last-first+1)+" ID từ "+first+" đến "+last+
        (missing.length ? " · ID thiếu: "+missing.join(", ") : " · Đủ dãy ID");
  }
}

async function update() {
  if (busy) { pending = true; return; }
  busy = true;
  const params = new URLSearchParams({minutes,...selection});
  try {
    const response = await fetch("/data?"+params);
    if (!response.ok) throw new Error(await response.text());
    const next = await response.json();
    if (!pending) { current = next; render(); }
  } catch (error) {
    el("fresh").className = "old";
    el("fresh").textContent = "Lỗi cập nhật";
    el("alarm").hidden = false;
    el("alarm").textContent = error instanceof TypeError ? "Mất kết nối đến dashboard. Kiểm tra Terminal trên Ubuntu." : error.message;
  } finally {
    busy = false;
    if (pending) { pending=false; update(); }
  }
}
el("settings").onclick = () => {
  el("maxT").value = limits.t;
  el("maxH").value = limits.h;
  el("dialog").showModal();
};
el("cancel").onclick = () => el("dialog").close();
el("limits").onsubmit = event => {
  event.preventDefault();
  limits = {t:el("maxT").valueAsNumber,h:el("maxH").valueAsNumber};
  try { localStorage.setItem("sht31-limits",JSON.stringify(limits)); } catch {}
  el("dialog").close();
  render();
};
document.querySelectorAll("[data-min]").forEach(button => {
  button.onclick = () => {
    minutes = Number(button.dataset.min);
    document.querySelectorAll("[data-min]").forEach(item => item.setAttribute("aria-pressed",String(item===button)));
    update();
  };
});
el("lookup").onsubmit = event => {
  event.preventDefault();
  const first = el("first").valueAsNumber, last = el("last").valueAsNumber;
  if (!Number.isSafeInteger(first) || !Number.isSafeInteger(last) || first>last || last-first>=200) {
    el("last").setCustomValidity("ID cuối cần lớn hơn hoặc bằng ID đầu. Mỗi lần tra tối đa 200 ID.");
    el("last").reportValidity();
    return;
  }
  selection = {first,last};
  el("reset").hidden = false;
  update();
};
el("lookup").oninput = () => el("last").setCustomValidity("");
el("reset").onclick = () => {
  el("lookup").reset();
  selection = null;
  el("reset").hidden = true;
  update();
};
update();
setInterval(update, 3000);
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description="Theo dõi dữ liệu trên máy nhận SHT31")
    parser.add_argument("--db", type=Path, default=Path("receiver.db"), help="SQLite của máy nhận")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--stream", help="Cố định mã stream, mặc định dùng nguồn vừa ghi gần nhất")
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error(f"Không tìm thấy {args.db.resolve()}. Hãy chạy trong thư mục chứa receiver.db.")
    uri = args.db.resolve().as_uri() + "?mode=ro"
    try:
        snapshot(uri, 15, None, None, args.stream)
    except (sqlite3.Error, ValueError, TypeError, OverflowError) as exc:
        parser.error(f"Kiểm tra file receiver.db và bảng readings: {exc}")
    if not 1 <= args.port <= 65535:
        parser.error("Cổng phải nằm trong khoảng 1–65535.")
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        parser.error(f"Không mở được cổng {args.port}: {exc}. Thử --port 8080.")
    server.uri = uri
    server.stream = args.stream
    print(f"Mở http://127.0.0.1:{args.port} trong trình duyệt trên Ubuntu. Ctrl+C để dừng.", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
