// Màn hình LED bảng thi đua: ba bảng trên một màn, nạp số mới mỗi 10 giây, định kỳ diễn lại hiệu ứng vào sân.
// Không dùng ?. / ?? để chạy được trên TV đời cũ. Địa chỉ: /tv/<mã>. Thêm ?nhe=1 cho TV yếu.
// F, Enter hoặc bấm chuột = toàn màn hình; phím cách = diễn lại hiệu ứng.
(function () {
  "use strict";
  var NAP_MS = 10000, TAI_LAI_MS = 6 * 3600 * 1000;
  var duongSo = window.location.pathname.replace(/\/+$/, "") + "/so";
  // Vị trí đo trên ảnh nền (sân khấu 1920x1080). y = tâm từng dòng, h = chiều cao dòng.
  // Cột: huy (huy hiệu), hang, v1 / v2 (vạch ngăn), ten → tenHet, so (tâm con số), mt (tâm mũi tên).
  var Y10 = [383, 433.5, 484, 533, 578, 623, 667.5, 711.5, 753.5, 795];
  var H10 = [48, 48, 48, 43, 43, 43, 43, 42, 41, 41];
  var BANG = [
    { id: "bang-phong", ma: "phong", x: 156, rong: 501, y: [386, 448, 509.5, 569.5, 623.5, 676.5, 730.5, 783.5], h: [60, 60, 60, 52, 52, 52, 52, 52],
      huy: 213, huyRong: 62, hang: 275, v1: 308, ten: 320, tenHet: 486, v2: 495, so: 548, mt: 624 },
    { id: "bang-tren", ma: "tren_12", x: 696, rong: 501, y: Y10, h: H10, huy: 737, huyRong: 52, hang: 804, v1: 843, ten: 864, tenHet: 1040, v2: 1050, so: 1102, mt: 1162 },
    { id: "bang-duoi", ma: "duoi_12", x: 1236, rong: 530, y: Y10, h: H10, huy: 1279, huyRong: 52, hang: 1352, v1: 1395, ten: 1423, tenHet: 1604, v2: 1614, so: 1667, mt: 1730 }
  ];
  var duLieu = null, dauVet = "", henDien = null, hen = [];

  function $(id) { return document.getElementById(id); }
  function tao(the, lop, chu) {
    var e = document.createElement(the);
    if (lop) { e.className = lop; }
    if (chu !== undefined && chu !== null) { e.textContent = chu; }
    return e;
  }
  function hai(n) { return (n < 10 ? "0" : "") + n; }
  function datSau(ham, ms) { hen.push(window.setTimeout(ham, ms)); }

  function coMan() {
    var k = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    $("san").style.transform = "scale(" + k + ")";
  }

  // số chạy từ 0 tới đích
  function chaySo(e, dich, hau) {
    var bat = null;
    function buoc(t) {
      if (bat === null) { bat = t; }
      var p = Math.min(1, (t - bat) / 1400);
      e.textContent = Math.round(dich * (1 - Math.pow(1 - p, 3))) + hau;
      if (p < 1) { window.requestAnimationFrame(buoc); }
    }
    window.requestAnimationFrame(buoc);
  }

  function kieuMuiTen(r) {
    if (r.moi_vao) { return "len"; }
    if (r.hang_truoc === null || r.hang_truoc === undefined || r.hang_truoc === r.hang) { return "yen"; }
    return r.hang_truoc > r.hang ? "len" : "xuong";
  }

  // một ô chữ đặt theo toạ độ sân khấu; trái / phải là hai mép ô
  function o(ruot, b, lop, trai, phai, chu) {
    var e = tao("div", "o " + lop, chu);
    e.style.left = (trai - b.x) + "px";
    e.style.width = (phai - trai) + "px";
    ruot.appendChild(e);
    return e;
  }

  function datTai(ruot, b, e, x) {
    e.style.left = (x - b.x) + "px";
    ruot.appendChild(e);
  }

  function oSo(ruot, b, gt, hau) {
    var e = o(ruot, b, "so", b.so - 55, b.so + 55, "0" + hau);
    e.setAttribute("data-so", gt);
    e.setAttribute("data-hau", hau);
  }

  // hạng 1 vương miện, hạng 2 và 3 nguyệt quế (cắt từ chính ảnh mẫu)
  function dongMoi(b, r) {
    var dong = tao("div", "dong" + (r.hang === 3 ? " ba" : "")), ruot = tao("div", "ruot");
    dong.style.left = b.x + "px";
    dong.style.width = b.rong + "px";
    if (r.hang <= 3) {
      var huy = tao("img", "huy");
      huy.src = "/tv/huy" + r.hang + ".png";
      huy.alt = "";
      huy.style.width = b.huyRong + "px";
      datTai(ruot, b, huy, b.huy - b.huyRong / 2);
    }
    o(ruot, b, "hang", b.hang - 34, b.hang + 34, hai(r.hang));
    datTai(ruot, b, tao("i", "vach"), b.v1);
    o(ruot, b, "ten", b.ten, b.tenHet, r.ten);
    datTai(ruot, b, tao("i", "vach"), b.v2);
    if (b.ma === "phong") {
      o(ruot, b, "dem", b.ten + 90, b.tenHet, r.mt ? r.online + "/" + r.mt : String(r.online));
      if (r.ht === null) { o(ruot, b, "so", b.so - 55, b.so + 55, "–"); } else { oSo(ruot, b, r.ht, "%"); }
    } else {
      oSo(ruot, b, r.online, "");
    }
    datTai(ruot, b, tao("i", "muiten " + kieuMuiTen(r)), b.mt);
    dong.appendChild(ruot);
    return dong;
  }

  function thuNho(e) {                                   // mã account quá dài thì thu chữ cho vừa cột
    if (e.scrollWidth > e.clientWidth + 1) {
      e.style.fontSize = Math.floor(parseFloat(window.getComputedStyle(e).fontSize) * e.clientWidth / e.scrollWidth) + "px";
    }
  }

  function datDong(dong, b, i) {
    dong.style.height = b.h[i] + "px";
    dong.style.transform = "translateY(" + (b.y[i] - b.h[i] / 2) + "px)";
  }

  function veBang(b, ds, tre) {
    var khungBang = $(b.id);
    khungBang.textContent = "";
    ds = ds.slice(0, b.y.length);
    // vào sân theo thứ tự của ngày hôm trước rồi trượt lên / xuống đúng hạng hôm nay
    var cu = ds.map(function (r, i) { return i; }).sort(function (x, y) {
      return (ds[x].hang_truoc || 999) - (ds[y].hang_truoc || 999) || x - y;
    });
    var viTriCu = [];
    cu.forEach(function (chiSo, i) { viTriCu[chiSo] = i; });

    ds.forEach(function (r, i) {
      var dong = dongMoi(b, r);
      datDong(dong, b, viTriCu[i]);
      khungBang.appendChild(dong);
      thuNho(dong.querySelector(".ten"));
      datSau(function () {
        dong.classList.add("vao");
        var so = dong.querySelector("[data-so]");
        if (so) { chaySo(so, Number(so.getAttribute("data-so")), so.getAttribute("data-hau")); }
      }, tre + viTriCu[i] * 110);
      datSau(function () {
        datDong(dong, b, i);
        dong.style.zIndex = String(100 - i);
        dong.classList.add("doi-xong");
        if (r.hang === 1) {
          dong.classList.add("nhat");
          [0.02, 0.5, 0.98].forEach(function (p) { window.HieuUng.no(b.x + b.rong * p, b.y[i]); });
        }
      }, tre + 2300);
    });
  }

  // chữ đầu trang và chân trang: đổi ngay mỗi lần nạp, kể cả khi số trong bảng không đổi
  function veChu(d) {
    var dong = $("thong-diep").querySelectorAll("span");
    (d.thong_diep || []).forEach(function (c, i) { dong[i].textContent = c; });
    $("tieu-phu").querySelector("span").textContent = d.dia_danh + " • THÁNG " + hai(d.thang) + "/" + d.nam;
    $("moc-so").querySelector("span").textContent = (d.dang_cap_nhat ? "Số tạm ngày " : "Số tới ngày ") + hai(d.ngay) + "/" + hai(d.thang)
      + (d.nap_luc ? "  •  Cập nhật " + d.nap_luc.replace(" ", " ngày ") : "");
  }

  function dien() {
    hen.forEach(window.clearTimeout);
    hen = [];
    window.clearTimeout(henDien);
    var d = duLieu;
    if (!d) { return; }
    BANG.forEach(function (b, i) { veBang(b, d[b.ma], 500 + i * 350); });
    datSau(function () { window.HieuUng.phao(80, 200); window.HieuUng.phao(1840, 160); }, 3400);
    henDien = window.setTimeout(dien, Math.max(20, d.giay || 45) * 1000);
  }

  function loeNgauNhien() {                              // thỉnh thoảng quét sáng một dòng cho bảng không đứng im
    var ds = document.querySelectorAll(".dong.doi-xong:not(.nhat)");
    if (!ds.length) { return; }
    var d = ds[Math.floor(Math.random() * ds.length)];
    d.classList.add("loe");
    window.setTimeout(function () { d.classList.remove("loe"); }, 1700);
  }

  function hienPhu(chu) {
    var p = $("phu");
    p.hidden = !chu;
    p.textContent = chu || "";
  }

  function nap() {
    window.fetch(duongSo, { cache: "no-store" }).then(function (r) {
      if (r.status === 404) {
        hienPhu("Link này không còn dùng được. Lấy link mới ở Quản trị → Bảng TV.");
        window.clearTimeout(henDien);
        duLieu = null;
        return null;
      }
      if (!r.ok) { throw new Error("loi " + r.status); }
      return r.json();
    }).then(function (kq) {
      if (!kq) { return; }
      $("trang-thai").textContent = "";
      if (!kq.du_lieu) { hienPhu("Chưa có dữ liệu."); return; }
      hienPhu("");
      var moi = JSON.stringify([kq.du_lieu.phong, kq.du_lieu.tren_12, kq.du_lieu.duoi_12, kq.du_lieu.ngay]);
      duLieu = kq.du_lieu;
      veChu(duLieu);
      if (moi !== dauVet) { dauVet = moi; dien(); }      // số đổi thì diễn ngay, không đổi thì chờ lượt định kỳ
    }).catch(function () {
      $("trang-thai").textContent = "Mất kết nối, đang thử lại…";
      if (!duLieu) { window.setTimeout(nap, 10000); }
    });
  }

  function toanManHinh() {
    var e = document.documentElement;
    if (!document.fullscreenElement && e.requestFullscreen) { e.requestFullscreen().catch(function () {}); }
  }

  function giuSang() {
    if (navigator.wakeLock && !document.hidden) { navigator.wakeLock.request("screen").catch(function () {}); }
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.key === " ") { ev.preventDefault(); dien(); }
    else if (ev.key === "f" || ev.key === "F" || ev.key === "Enter") { toanManHinh(); }
  });
  document.addEventListener("click", toanManHinh);
  document.addEventListener("visibilitychange", giuSang);
  window.addEventListener("resize", coMan);

  coMan();
  window.HieuUng.chay();
  giuSang();
  nap();
  window.setInterval(nap, NAP_MS);
  window.setInterval(loeNgauNhien, 1400);
  window.setTimeout(function () { window.location.reload(); }, TAI_LAI_MS);   // lấy bản mới của trang sau mỗi lần cập nhật app
})();
