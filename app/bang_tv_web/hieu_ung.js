// Chuyển động chồng lên ảnh nền: lửa và vệt sáng ở hai góc, tàn lửa, đèn sân, đèn flash, pháo hoa, tia chạy quanh khung bảng,
// lấp lánh trên cúp, giấy trang kim, quả bóng xoay và quả bóng lửa được "sút" vào. Toạ độ viết theo sân khấu 1920x1080.
// Máy yếu: tự giảm số hạt khi khung hình chậm; ép nhẹ bằng ?nhe=1.
window.HieuUng = (function () {
  "use strict";
  var NHE = !!new URLSearchParams(window.location.search).get("nhe");
  var chatLuong = NHE ? 0.35 : 1;
  var luaX, truocX, bongEl, bayEl;
  var lua = [], tan = [], phao = [], vet = [], chop = [], giay = [];
  var hinh = {}, t0 = null, truocDo = 0, chamDon = 0, khung = 0, trung = -1e9;

  // các vệt lửa đã vẽ sẵn trong ảnh: [điểm ngoài mép, điểm uốn, điểm cuối]
  var VET = [
    [[-20, 860], [220, 975], [620, 1032]], [[-20, 955], [200, 1012], [520, 1085]], [[-20, 765], [110, 842], [430, 902]],
    [[1940, 808], [1765, 958], [1340, 1076]], [[1940, 905], [1805, 1012], [1500, 1092]], [[1940, 700], [1850, 800], [1780, 872]]
  ];
  // viền khung ba bảng: tia sáng chạy vòng quanh
  var KHUNG = [[139, 265, 671, 850], [680, 265, 1208, 846], [1221, 265, 1782, 846]];
  var DEN = [[70, 140, 210], [140, 185, 130], [1850, 135, 210], [1765, 190, 130], [345, 182, 90], [520, 172, 80], [1420, 180, 80], [760, 196, 60], [1165, 196, 60]];

  function ngau(a, b) { return a + Math.random() * (b - a); }

  function dom(mau) {                                    // một đốm sáng tròn vẽ sẵn, dùng lại cho mọi hạt
    var c = document.createElement("canvas");
    c.width = c.height = 64;
    var x = c.getContext("2d"), g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    mau.forEach(function (m) { g.addColorStop(m[0], m[1]); });
    x.fillStyle = g;
    x.fillRect(0, 0, 64, 64);
    return c;
  }

  // vẽ đốm tại toạ độ sân khấu; canvas nửa độ phân giải nên chia đôi
  function ve(x, anh, cx, cy, s, mo) {
    x.globalAlpha = Math.max(0, Math.min(1, mo));
    x.drawImage(anh, (cx - s / 2) / 2, (cy - s / 2) / 2, s / 2, s / 2);
  }

  function tren(d, u) {                                  // điểm trên đường cong bậc hai
    var v = 1 - u;
    return [v * v * d[0][0] + 2 * v * u * d[1][0] + u * u * d[2][0], v * v * d[0][1] + 2 * v * u * d[1][1] + u * u * d[2][1]];
  }

  function hat(ds, moiHat) {
    for (var i = ds.length - 1; i >= 0; i--) {
      var p = ds[i];
      p.x += p.vx;
      p.y += p.vy;
      p.d -= p.g;
      if (p.d <= 0 || p.y < -40) { ds[i] = ds[ds.length - 1]; ds.pop(); continue; }
      moiHat(p);
    }
  }

  function themHat() {
    var i, p;
    for (i = 0; i < 9 * chatLuong; i++) {                // lửa liếm dọc các vệt trong ảnh
      var d = VET[Math.floor(Math.random() * VET.length)], u = Math.pow(Math.random(), 1.5);
      p = tren(d, u);
      lua.push({ x: p[0] + ngau(-18, 18), y: p[1] + ngau(-6, 16), vx: ngau(-1.2, 1.2), vy: -ngau(0.6, 3), s: ngau(30, 86) * (1 - u * 0.55), d: 1, g: ngau(0.035, 0.07) });
    }
    if (Math.random() < 0.9 * chatLuong) {               // tàn lửa bay lên
      var trai = Math.random() < 0.5;
      tan.push({ x: trai ? ngau(0, 560) : ngau(1360, 1920), y: ngau(880, 1080), vx: (trai ? 1 : -1) * ngau(-0.4, 1.6), vy: -ngau(1, 4.2), s: ngau(5, 14), d: 1, g: ngau(0.006, 0.016), p: ngau(0, 6.3) });
    }
    if (Math.random() < 0.3 * chatLuong) {               // đèn flash trên khán đài
      var ben = Math.random() < 0.5;
      chop.push({ x: ben ? ngau(0, 130) : ngau(1790, 1920), y: ngau(250, 700), d: 1 });
    }
    if (giay.length < 70 * chatLuong && Math.random() < 0.5) {
      var k = Math.random(), mep = k < 0.7;               // giấy trang kim chỉ rơi ở hai mép và trên đầu, không che số
      giay.push({ x: mep ? (Math.random() < 0.5 ? ngau(0, 135) : ngau(1790, 1915)) : ngau(140, 1780), y: -20, het: mep ? 1100 : ngau(150, 255),
        vx: ngau(-0.8, 0.8), vy: ngau(2.2, 4.6), r: ngau(0, 6.3), vr: ngau(0.08, 0.24), w: ngau(9, 17), h: ngau(5, 9),
        mau: ["#ff8a1e", "#ffc53d", "#ffffff", "#ff5a1a", "#3b8cff"][Math.floor(Math.random() * 5)] });
    }
  }

  function banPhao(x, y) {
    var mau = Math.random() < 0.55 ? hinh.cam : Math.random() < 0.5 ? hinh.xanh : hinh.vang;
    for (var i = 0; i < 48 * chatLuong; i++) {
      var goc = Math.random() * 6.283, v = ngau(1.2, 6.2);
      phao.push({ x: x, y: y, vx: Math.cos(goc) * v, vy: Math.sin(goc) * v, s: ngau(8, 18), d: 1, g: ngau(0.014, 0.026), mau: mau });
    }
  }

  // điểm cách đầu chu vi khung một đoạn s
  function quanhKhung(k, s) {
    var rong = k[2] - k[0], cao = k[3] - k[1], vong = 2 * (rong + cao);
    s = ((s % vong) + vong) % vong;
    if (s < rong) { return [k[0] + s, k[1]]; }
    if (s < rong + cao) { return [k[2], k[1] + s - rong]; }
    if (s < 2 * rong + cao) { return [k[2] - (s - rong - cao), k[3]]; }
    return [k[0], k[3] - (s - 2 * rong - cao)];
  }

  function veSang(t) {
    var x = luaX, i, n;
    x.clearRect(0, 0, 960, 540);
    x.globalCompositeOperation = "lighter";
    DEN.forEach(function (d, so) { ve(x, hinh.den, d[0], d[1], d[2] * 2, 0.22 + 0.2 * Math.sin(t / (380 + so * 40) + so)); });
    for (i = chop.length - 1; i >= 0; i--) {
      chop[i].d -= 0.14;
      if (chop[i].d <= 0) { chop.splice(i, 1); } else { ve(x, hinh.trang, chop[i].x, chop[i].y, 34, chop[i].d); }
    }
    hat(lua, function (p) {
      p.vx += ngau(-0.2, 0.2);
      ve(x, p.d > 0.66 ? hinh.loi : p.d > 0.33 ? hinh.cam : hinh.do, p.x, p.y, p.s * (0.35 + p.d * 0.75), p.d * 0.45);
    });
    VET.forEach(function (d, so) {                       // luồng sáng lao dọc vệt lửa
      var u = 1.25 - ((t / (1500 + so * 210) + so * 0.37) % 1.5);
      for (n = 0; n < 15; n++) {
        var v = u + n * 0.012;
        if (v < 0 || v > 1) { continue; }
        var p = tren(d, v);
        ve(x, n < 3 ? hinh.loi : hinh.cam, p[0], p[1], 34 - n * 1.6, (1 - n / 15) * 0.95);
      }
    });
    KHUNG.forEach(function (k, so) {
      var s = t * 0.42 + so * 700;
      for (n = 0; n < 22; n++) {
        var p = quanhKhung(k, s - n * 9);
        ve(x, n < 4 ? hinh.loi : hinh.cam, p[0], p[1], 40 - n * 1.4, 1 - n / 22);
      }
    });
    ve(x, hinh.vang, 1571, 100, 250, 0.16 + 0.14 * Math.sin(t / 620));       // hào quang cúp
    [[1541, 48, 0], [1608, 72, 2.1], [1572, 140, 4.2], [1512, 205, 1.1], [1632, 190, 3.3]].forEach(function (c) {
      var a = Math.pow(Math.max(0, Math.sin(t / 420 + c[2])), 6);
      if (a < 0.02) { return; }
      ve(x, hinh.trang, c[0], c[1], 40 * a, a);
      x.globalAlpha = a;
      x.fillStyle = "#fff";
      x.fillRect(c[0] / 2 - 15 * a, c[1] / 2 - 0.6, 30 * a, 1.2);
      x.fillRect(c[0] / 2 - 0.6, c[1] / 2 - 15 * a, 1.2, 30 * a);
    });
    hat(tan, function (p) {
      p.p += 0.09;
      p.x += Math.sin(p.p);
      ve(x, hinh.vang, p.x, p.y, p.s, p.d);
    });
    if (khung % 110 === 30) { banPhao(Math.random() < 0.5 ? ngau(40, 130) : ngau(1790, 1885), ngau(70, 230)); }
    hat(phao, function (p) {
      p.vy += 0.07;
      p.vx *= 0.975;
      ve(x, p.mau, p.x, p.y, p.s * (0.5 + p.d), p.d);
    });
    hat(vet, function (p) { ve(x, p.d > 0.68 ? hinh.loi : p.d > 0.36 ? hinh.cam : hinh.do, p.x, p.y, p.s * (0.3 + p.d * 0.8), p.d * 0.9); });
    x.globalAlpha = 1;
    x.globalCompositeOperation = "source-over";
  }

  function veGiay() {
    var x = truocX;
    x.clearRect(0, 0, 960, 540);
    for (var i = giay.length - 1; i >= 0; i--) {
      var p = giay[i];
      p.x += p.vx + Math.sin(p.r) * 0.6;
      p.y += p.vy;
      p.r += p.vr;
      if (p.y > p.het) { giay.splice(i, 1); continue; }
      x.save();
      x.translate(p.x / 2, p.y / 2);
      x.rotate(p.r * 0.4);
      x.scale(Math.cos(p.r), 1);                         // lật giấy
      x.globalAlpha = Math.min(1, (p.het - p.y) / 40);
      x.fillStyle = p.mau;
      x.fillRect(-p.w / 4, -p.h / 4, p.w / 2, p.h / 2);
      x.restore();
    }
  }

  // cứ 11 giây một quả bóng lửa bay từ trái sang, đập vào quả bóng lớn làm nó nảy lên và xoay một vòng
  function veBong(t) {
    var chuKy = 11000, bayTrong = 1500, p = t % chuKy, batDau = chuKy - bayTrong;
    if (p > batDau) {
      var u = (p - batDau) / bayTrong, cx = -60 + u * 1640, cy = 1010 - Math.sin(u * Math.PI) * 135 - u * 40;
      bayEl.style.visibility = "visible";
      bayEl.style.transform = "translate(" + (cx - 42) + "px," + (cy - 42) + "px) rotate(" + u * 900 + "deg)";
      for (var i = 0; i < 9 * chatLuong; i++) {
        vet.push({ x: cx + ngau(-24, 10), y: cy + ngau(-22, 22), vx: -ngau(0.5, 4), vy: ngau(-1.4, 0.6), s: ngau(24, 82), d: 1, g: ngau(0.045, 0.09) });
      }
    } else if (bayEl.style.visibility === "visible") {
      bayEl.style.visibility = "hidden";
      trung = t;
      no(1600, 950);
      no(1650, 900);
    }
    var sau = (t - trung) / 1000, xoay = Math.sin(t / 900) * 6, to = 1 + 0.012 * Math.sin(t / 450);
    if (sau < 1.2) {
      var e = 1 - Math.pow(1 - sau / 1.2, 3);
      xoay += e * 360;
      to += 0.13 * Math.sin(Math.min(1, sau / 0.5) * Math.PI);
    }
    bongEl.style.transform = "rotate(" + xoay + "deg) scale(" + to + ")";
  }

  function nhip(t) {
    window.requestAnimationFrame(nhip);
    if (t0 === null) { t0 = truocDo = t; }
    var cach = t - truocDo;
    if (cach < 31) { return; }                           // tối đa ~30 khung hình mỗi giây
    truocDo = t;
    khung += 1;
    if (cach > 55 && cach < 500) { chamDon += 1; } else if (chamDon > 0) { chamDon -= 1; }
    if (chamDon > 45 && chatLuong > 0.3) { chatLuong *= 0.6; chamDon = 0; }    // TV yếu: bớt hạt cho mượt
    themHat();
    veBong(t - t0);
    veSang(t - t0);
    veGiay();
  }

  // chùm tàn lửa toé ra tại một điểm, dùng khi công bố hạng 1 và khi bóng chạm nhau
  function no(x, y) {
    for (var i = 0; i < 26 * chatLuong; i++) {
      var goc = Math.random() * 6.283, v = ngau(1.6, 7);
      vet.push({ x: x, y: y, vx: Math.cos(goc) * v, vy: Math.sin(goc) * v * 0.6 - 1.2, s: ngau(16, 40), d: 1, g: ngau(0.025, 0.05) });
    }
  }

  function chay() {
    luaX = document.getElementById("lua").getContext("2d");
    truocX = document.getElementById("truoc").getContext("2d");
    bongEl = document.getElementById("bong");
    bayEl = document.getElementById("bong-bay");
    if (NHE) { document.getElementById("san").classList.add("nhe"); }
    hinh.loi = dom([[0, "rgba(255,255,235,1)"], [0.3, "rgba(255,214,80,.85)"], [1, "rgba(255,130,0,0)"]]);
    hinh.cam = dom([[0, "rgba(255,170,50,1)"], [0.4, "rgba(255,95,10,.7)"], [1, "rgba(220,40,0,0)"]]);
    hinh.do = dom([[0, "rgba(230,60,10,.9)"], [0.5, "rgba(170,20,0,.45)"], [1, "rgba(100,0,0,0)"]]);
    hinh.vang = dom([[0, "rgba(255,250,210,1)"], [0.35, "rgba(255,190,50,.8)"], [1, "rgba(255,120,0,0)"]]);
    hinh.xanh = dom([[0, "rgba(220,245,255,1)"], [0.35, "rgba(60,160,255,.8)"], [1, "rgba(0,80,255,0)"]]);
    hinh.trang = dom([[0, "rgba(255,255,255,1)"], [0.25, "rgba(220,235,255,.6)"], [1, "rgba(160,190,255,0)"]]);
    hinh.den = dom([[0, "rgba(200,225,255,.95)"], [0.3, "rgba(120,170,255,.35)"], [1, "rgba(60,100,255,0)"]]);
    window.requestAnimationFrame(nhip);
  }

  return { chay: chay, no: no, phao: banPhao };
})();
