/* Bản đồ của trang "Đi thị trường" (/dithitruong). Leaflet và ô nền OpenStreetMap (ảnh nền tải hộ qua máy chủ app) CHỈ được tải khi trang này mở (file này nạp ở mọi trang nên phải nhẹ).
   Bước lưới ô lấy từ thuộc tính của khung bản đồ (máy chủ ghi), không tự tính. Lựa chọn ô được đưa về Dash qua store "dtt-chon". */
(function () {
  "use strict";
  var CDN = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.";
  var MAU = { do: "#C8372D", vang: "#E0A100", minh: "#7A6FB0", chon: "#0072BC", khu: "#0F2742" };
  var MAU_PHONG = ["#0072BC", "#F37021", "#04843F", "#8E44AD", "#00838F", "#AD1457", "#6D4C41", "#455A64"];
  var BD = {}, dang_tai = null, LUOI = null;

  function taiLeaflet() {
    if (window.L) return Promise.resolve();
    if (dang_tai) return dang_tai;
    var css = document.createElement("link");
    css.rel = "stylesheet"; css.href = CDN + "css";
    document.head.appendChild(css);
    dang_tai = new Promise(function (ok, loi) {
      var s = document.createElement("script");
      s.src = CDN + "js"; s.onload = ok;
      s.onerror = function () { dang_tai = null; loi(new Error("khong tai duoc ban do")); };
      document.head.appendChild(s);
    });
    return dang_tai;
  }
  function docLuoi() {
    var e = document.getElementById("dtt-map-dk");
    if (e) LUOI = { vi: parseFloat(e.getAttribute("data-luoi-vi")), kinh: parseFloat(e.getAttribute("data-luoi-kinh")), cc: parseFloat(e.getAttribute("data-ban-kinh-cc")) || 100 };
    return LUOI;
  }
  function oCua(lat, lon) { return Math.floor(lat / LUOI.vi) + ":" + Math.floor(lon / LUOI.kinh); }
  function hopO(o) {
    var p = o.split(":"), h = Number(p[0]), c = Number(p[1]);
    return [[h * LUOI.vi, c * LUOI.kinh], [(h + 1) * LUOI.vi, (c + 1) * LUOI.kinh]];
  }
  function chuAnToan(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }

  function banDo(id) {
    var el = document.getElementById(id);
    if (!el || !window.L) return null;
    var b = BD[id];
    if (b && b.el === el) return b;
    var nho = null;
    try { nho = JSON.parse(localStorage.getItem("dtt-khung") || "null"); } catch (e) { nho = null; }
    var map = L.map(el).setView(nho ? nho.tam : [16.0601, 108.2145], nho ? nho.zoom : 15);
    L.tileLayer("/thi-truong/nen/{z}/{x}/{y}.png", { minZoom: 10, maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(map);
    b = BD[id] = { el: el, map: map, luoi: L.layerGroup().addTo(map), lop: L.layerGroup().addTo(map), chon: null, loai: "khu", da_vua: false };
    map.on("moveend", function () {
      veLuoi(b);
      try { localStorage.setItem("dtt-khung", JSON.stringify({ tam: [map.getCenter().lat, map.getCenter().lng], zoom: map.getZoom() })); } catch (e) { /* bỏ qua */ }
    });
    var nut = L.control({ position: "topright" });
    nut.onAdd = function () {
      var a = L.DomUtil.create("button", "dtt-vi-tri");
      a.type = "button"; a.textContent = "Tới chỗ tôi";
      L.DomEvent.on(a, "click", function (e) { L.DomEvent.stop(e); map.locate({ setView: true, maxZoom: 17 }); });
      return a;
    };
    nut.addTo(map);
    if (id === "dtt-map-dk") map.on("click", function (e) { bamBanDo(b, e.latlng); });
    setTimeout(function () { veLuoi(b); }, 200);
    return b;
  }
  /* lưới ô mờ khi phóng đủ to, để người dùng thấy ô sắp chọn */
  function veLuoi(b) {
    b.luoi.clearLayers();
    if (!LUOI || b.map.getZoom() < 15) return;
    var k = b.map.getBounds(), h0 = Math.floor(k.getSouth() / LUOI.vi), h1 = Math.ceil(k.getNorth() / LUOI.vi),
      c0 = Math.floor(k.getWest() / LUOI.kinh), c1 = Math.ceil(k.getEast() / LUOI.kinh), i;
    if ((h1 - h0) + (c1 - c0) > 160) return;
    var kieu = { color: "#6B7C93", weight: 0.6, opacity: 0.55, interactive: false };
    for (i = h0; i <= h1; i++) L.polyline([[i * LUOI.vi, c0 * LUOI.kinh], [i * LUOI.vi, c1 * LUOI.kinh]], kieu).addTo(b.luoi);
    for (i = c0; i <= c1; i++) L.polyline([[h0 * LUOI.vi, i * LUOI.kinh], [h1 * LUOI.vi, i * LUOI.kinh]], kieu).addTo(b.luoi);
  }

  /* Chọn / bỏ một ô (khu), hoặc chấm vị trí toà nhà (chung cư) */
  function chonMoi(chon, loai, lat, lon, o) {
    if (loai === "chung_cu") return { o: [o], diem: [lat, lon] };
    var ds = ((chon && chon.o) || []).slice(), i = ds.indexOf(o);
    if (chon && chon.diem) ds = [], i = -1;
    if (i >= 0) ds.splice(i, 1); else ds.push(o);
    return { o: ds, diem: null };
  }
  function bamBanDo(b, p) {
    if (!LUOI) return;
    var moi = chonMoi(b.chon, b.loai, p.lat, p.lng, oCua(p.lat, p.lng));
    b.chon = moi;
    window.dash_clientside.set_props("dtt-chon", { data: moi });
  }

  function veDonVi(b, x, mau, day, mo, nhan) {
    var l;
    if (x.loai === "cc" || x.loai === "chung_cu") l = L.circle([x.lat, x.lon], { radius: LUOI.cc, color: mau, weight: day + 1, fillOpacity: mo + 0.2 });
    else l = L.rectangle(hopO(x.o), { color: mau, weight: day, fillOpacity: mo });
    if (nhan) l.bindTooltip(chuAnToan(nhan), { sticky: true });
    l.addTo(b.lop);
  }
  function veDangKy_(du_lieu, chon, loai) {
    var b = banDo("dtt-map-dk");
    if (!b) return;
    b.chon = chon; b.loai = loai; b.map.invalidateSize(); b.lop.clearLayers();
    ((du_lieu && du_lieu.o) || []).forEach(function (x) { veDonVi(b, x, MAU[x.mau], 1, 0.3, x.nhan); });
    ((du_lieu && du_lieu.khu) || []).forEach(function (k) {
      if (k.loai === "chung_cu") veDonVi(b, k, MAU.khu, 3, 0.15, k.ten);
      else k.o.forEach(function (o) { veDonVi(b, { loai: "o", o: o }, MAU.khu, 3, 0.12, k.ten); });
    });
    if (chon && chon.diem) {
      L.circle(chon.diem, { radius: LUOI.cc, color: MAU.chon, weight: 2, fillOpacity: 0.18, interactive: false }).addTo(b.lop);
      L.circleMarker(chon.diem, { radius: 9, color: "#fff", weight: 2, fillColor: MAU.chon, fillOpacity: 1 }).addTo(b.lop);
    }
    else ((chon && chon.o) || []).forEach(function (o) { L.rectangle(hopO(o), { color: MAU.chon, weight: 2, fillOpacity: 0.35, interactive: false }).addTo(b.lop); });
  }
  function veTheoDoi_(du_lieu) {
    var b = banDo("dtt-map-td");
    if (!b || !du_lieu) return;
    b.map.invalidateSize(); b.lop.clearLayers();
    var khung = [];
    du_lieu.o.forEach(function (x) {
      veDonVi(b, x, x.trung ? "#8E0F0F" : MAU_PHONG[x.mau], x.trung ? 4 : 1, 0.28, x.nhan + (x.trung ? " · TRÙNG" : ""));
      khung = khung.concat(x.loai === "cc" ? [[x.lat, x.lon]] : hopO(x.o));
    });
    du_lieu.diem.forEach(function (d) {
      var chu = chuAnToan(d.ten) + " (" + chuAnToan(d.phong) + ") " + chuAnToan(d.gio) + "<br>" + chuAnToan(d.viec) +
        (d.ghi_chu ? "<br>" + chuAnToan(d.ghi_chu) : "") + (d.canh_bao ? "<br><b>" + chuAnToan(d.canh_bao) + "</b>" : "") + (d.hop_le ? "" : "<br>Không tính");
      L.circleMarker([d.lat, d.lon], { radius: 5, color: d.canh_bao ? "#C8372D" : "#fff", weight: 2, fillColor: d.hop_le ? "#0F2742" : "#9AA7B6", fillOpacity: 1 }).bindPopup(chu).addTo(b.lop);
      khung.push([d.lat, d.lon]);
    });
    var khoa = JSON.stringify(khung.slice(0, 4)) + khung.length;
    if (khung.length && b.da_vua !== khoa) { b.da_vua = khoa; b.map.fitBounds(khung, { padding: [30, 30], maxZoom: 17 }); }
  }

  /* Khung bản đồ có thể chưa kịp dựng (hoặc đang ẩn) lúc số liệu về: thử lại vài lần */
  function khiSanSang(id, lam, lan) {
    var el = document.getElementById(id);
    if (el && el.offsetParent !== null && docLuoi()) { taiLeaflet().then(lam).catch(function () { el.textContent = "Chưa tải được bản đồ. Kiểm tra mạng rồi tải lại trang."; }); return; }
    if ((lan || 0) < 20) setTimeout(function () { khiSanSang(id, lam, (lan || 0) + 1); }, 200);
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = { chonMoi: chonMoi }; return; }
  window.dash_clientside = Object.assign(window.dash_clientside || {}, {
    dtt: {
      veDangKy: function (du_lieu, chon, loai, tab) {
        if (tab === "dk") khiSanSang("dtt-map-dk", function () { veDangKy_(du_lieu, chon, loai); });
        return window.dash_clientside.no_update;
      },
      veTheoDoi: function (du_lieu, tab) {
        if (tab === "td") khiSanSang("dtt-map-td", function () { veTheoDoi_(du_lieu); });
        return window.dash_clientside.no_update;
      }
    }
  });
})();
