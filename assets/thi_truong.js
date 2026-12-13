/* Bản đồ của trang "Đi thị trường" (/dithitruong). Leaflet và ô nền OpenStreetMap (ảnh nền tải hộ qua máy chủ app) CHỈ được tải khi trang này mở (file này nạp ở mọi trang nên phải nhẹ).
   Bước lưới ô lấy từ thuộc tính của khung bản đồ (máy chủ ghi), không tự tính. Lựa chọn ô được đưa về Dash qua store "dtt-chon". */
(function () {
  "use strict";
  var CDN = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.";
  var MAU = { do: "#C8372D", vang: "#E0A100", minh: "#7A6FB0", chon: "#0072BC", khu: "#0F2742" };
  var MAU_PHONG = ["#0072BC", "#F37021", "#04843F", "#8E44AD", "#00838F", "#AD1457", "#6D4C41", "#455A64"];
  var BD = {}, dang_tai = null, LUOI = null, RANH = null;
  var MAU_PORT = { con: "#04843F", it: "#E0A100", het: "#C8372D" }, PHONG_HA_TANG = 15, PHONG_TACH_TQ = 17;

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

  /* ---- lớp hộp cáp (Ban Giám đốc, trưởng phòng): chỉ hỏi máy chủ phần đang xem. Nhìn xa thì gộp thành vòng có số như map.fpt.net, phóng to thì tách từng hộp */
  function chuHaTang(d) {
    if (!d || !d.den) return d ? "Chưa nạp dữ liệu hạ tầng" : "";
    if (d.nhieu) return "Phóng to thêm để thấy hộp cáp";
    return (d.so == null ? d.hop.length : d.so) + " hộp trong khung · số ngày " + d.den;
  }
  function veCum(b, c) {
    var so = c[2], co = so >= 100 ? 40 : so >= 10 ? 34 : 28, mau = so >= 100 ? "to" : so >= 10 ? "vua" : "nho";
    var m = L.marker([c[0], c[1]], { pane: "ha-tang", keyboard: false, icon: L.divIcon({ className: "dtt-cum dtt-cum-" + mau, html: String(Number(so)), iconSize: [co, co] }) });
    m.bindTooltip(chuAnToan(so + " hộp cáp · bấm để phóng to"));
    m.on("click", function () { b.map.setView([c[0], c[1]], b.map.getZoom() + 2); });
    m.addTo(b.ha_tang);
  }
  function veHaTang(b) {
    var lan = ++b.lan_ht;
    if (!b.bat_ht) { b.ha_tang.clearLayers(); if (b.chu_ht) b.chu_ht.textContent = ""; return; }
    var k = b.map.getBounds(), z = b.map.getZoom(), gop = z < (b.el.id === "dtt-map-nhiet" ? PHONG_TACH_TQ : PHONG_HA_TANG);   // bản đồ đi thực địa giữ mức tách cũ
    fetch("/thi-truong/ha-tang?s=" + k.getSouth() + "&w=" + k.getWest() + "&n=" + k.getNorth() + "&e=" + k.getEast() + (gop ? "&z=" + z : ""))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (lan !== b.lan_ht) return;                       // đã kéo sang chỗ khác
        b.ha_tang.clearLayers(); b.chu_ht.textContent = chuHaTang(d);
        ((d && d.hop) || []).forEach(function (h) {
          L.circleMarker([h[0], h[1]], { pane: "ha-tang", radius: z >= 17 ? 6 : gop ? 5 : 3.5, color: "#fff", weight: 1, fillColor: MAU_PORT[h[4]], fillOpacity: 1 })
            .bindTooltip(chuAnToan(h[5] + " · còn " + h[2] + "/" + h[3] + " port")).addTo(b.ha_tang);
        });
        ((d && d.cum) || []).forEach(function (c) { veCum(b, c); });
      })
      .catch(function () { if (lan === b.lan_ht) b.chu_ht.textContent = "Chưa tải được hộp cáp"; });
  }
  function nutHaTang(b) {
    var nut = L.control({ position: "bottomleft" });
    nut.onAdd = function () {
      var o = L.DomUtil.create("div", "dtt-ha-tang"), nhan = document.createElement("label"), tich = document.createElement("input");
      tich.type = "checkbox"; tich.checked = b.bat_ht;
      nhan.appendChild(tich); nhan.appendChild(document.createTextNode(" Hộp cáp"));
      var mau = document.createElement("div");
      mau.innerHTML = '<i class="dtt-m-con"></i>còn port <i class="dtt-m-vang"></i>còn ít <i class="dtt-m-do"></i>hết';
      b.chu_ht = document.createElement("div");
      var cum = document.createElement("div");
      cum.innerHTML = 'Vòng số hộp (càng to càng nhiều): <i class="dtt-cum-nho"></i>dưới 10 <i class="dtt-cum-vua"></i>10 đến 99 <i class="dtt-cum-to"></i>từ 100';
      o.appendChild(nhan); o.appendChild(mau); o.appendChild(cum); o.appendChild(b.chu_ht);
      L.DomEvent.disableClickPropagation(o);
      L.DomEvent.on(tich, "change", function () {
        b.bat_ht = tich.checked;
        try { localStorage.setItem("dtt-ha-tang", tich.checked ? "1" : "0"); } catch (e) { /* bỏ qua */ }
        veHaTang(b);
      });
      return o;
    };
    nut.addTo(b.map);
  }

  function banDo(id) {
    var el = document.getElementById(id);
    if (!el || !window.L) return null;
    var b = BD[id];
    if (b && b.el === el) return b;
    var rieng = id === "dtt-map-pop" || id === "dtt-map-xh";                      // bản đồ POP / xếp hạng: tự vừa khung theo dữ liệu đang xem, không lớp hộp cáp chung, không lưới ô
    var nho = null, giu_khung = id !== "dtt-map-nhiet" && !rieng;            // bản đồ tổng quan tự vừa khung theo bộ lọc, không dùng chung chỗ đang xem của bản đồ đi thực địa
    try { nho = giu_khung ? JSON.parse(localStorage.getItem("dtt-khung") || "null") : null; } catch (e) { nho = null; }
    var map = L.map(el).setView(nho ? nho.tam : [16.0601, 108.2145], nho ? nho.zoom : 15);
    L.tileLayer("/thi-truong/nen/{z}/{x}/{y}.png", { minZoom: 9, maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(map);
    b = BD[id] = { el: el, map: map, luoi: L.layerGroup().addTo(map), lop: L.layerGroup().addTo(map), chon: null, loai: "khu", da_vua: false, lan_ht: 0, lan_ve: 0, bat_ht: true };
    try { b.bat_ht = localStorage.getItem("dtt-ha-tang") !== "0"; } catch (e) { /* máy chặn bộ nhớ: để bật */ }
    if (rieng) b.bat_ht = false;
    map.createPane("ha-tang").style.zIndex = 450;          // trên các ô tô màu, dưới nhãn
    map.createPane("diem").style.zIndex = 460;             // điểm sale ghi không bị hộp cáp che
    b.ha_tang = L.layerGroup().addTo(map);
    if (!rieng) nutHaTang(b);
    map.on("moveend", function () {
      veLuoi(b); veHaTang(b);
      if (giu_khung) try { localStorage.setItem("dtt-khung", JSON.stringify({ tam: [map.getCenter().lat, map.getCenter().lng], zoom: map.getZoom() })); } catch (e) { /* bỏ qua */ }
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
    setTimeout(function () { veLuoi(b); veHaTang(b); }, 200);
    return b;
  }
  /* lưới ô mờ khi phóng đủ to, để người dùng thấy ô sắp chọn (bản đồ đăng ký và theo dõi) */
  function veLuoi(b) {
    b.luoi.clearLayers();
    if (!LUOI || b.map.getZoom() < 15 || b.el.id === "dtt-map-nhiet" || b.el.id === "dtt-map-pop") return;      // bản đồ tổng quan tô theo phường, không kẻ lưới ô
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
    (du_lieu.tuyen || []).forEach(function (t, idx) {
      if (!t.toa_do || t.toa_do.length < 2) return;
      var mau = MAU_PHONG[idx % MAU_PHONG.length];
      var chu = "<b>" + chuAnToan(t.ten) + "</b> (" + chuAnToan(t.phong) + ")<br>Quãng đường: " + t.km + " km (" + t.so_diem + " điểm)";
      L.polyline(t.toa_do, { color: mau, weight: 3.5, opacity: 0.85, dashArray: "6 4" }).bindPopup(chu).addTo(b.lop);
      t.toa_do.forEach(function (pt) { khung.push(pt); });
    });
    du_lieu.diem.forEach(function (d) {
      var chu = chuAnToan(d.ten) + " (" + chuAnToan(d.phong) + ") " + chuAnToan(d.gio) + "<br>" + chuAnToan(d.viec) +
        (d.ghi_chu ? "<br>" + chuAnToan(d.ghi_chu) : "") + (d.canh_bao ? "<br><b>" + chuAnToan(d.canh_bao) + "</b>" : "") + (d.hop_le ? "" : "<br>Không tính");
      L.circleMarker([d.lat, d.lon], { pane: "diem", radius: 5, color: d.canh_bao ? "#C8372D" : "#fff", weight: 2, fillColor: d.hop_le ? "#0F2742" : "#9AA7B6", fillOpacity: 1 }).bindPopup(chu).addTo(b.lop);
      khung.push([d.lat, d.lon]);
    });
    var khoa = JSON.stringify(khung.slice(0, 4)) + khung.length;
    if (khung.length && b.da_vua !== khoa) { b.da_vua = khoa; b.map.fitBounds(khung, { padding: [30, 30], maxZoom: 17 }); }
  }

  /* ---- tổng quan: tô theo ranh phường (máy chủ tính màu và chữ, ghép theo tên); ranh tải một lần */
  function taiRanh() {
    if (!RANH) RANH = fetch("/assets/ranh_phuong.json").then(function (r) { if (!r.ok) throw new Error("khong tai duoc ranh phuong"); return r.json(); })
      .catch(function (e) { RANH = null; throw e; });
    return RANH;
  }
  // Xa thì tô đậm viền trắng. Phóng tới mức thấy hộp cáp thì tô nhạt để đọc tên đường, nhưng viền đổi sang CHÍNH màu của phường và dày hơn, nếu không màu nhạt lẫn vào nền bản đồ.
  function kieu(b, p) {
    return b.map.getZoom() >= PHONG_HA_TANG ? { color: p.mau, weight: 4, opacity: 0.95, fillColor: p.mau, fillOpacity: 0.38 } : { color: "#fff", weight: 1.2, opacity: 1, fillColor: p.mau, fillOpacity: 0.66 };
  }
  function veNhiet_(du_lieu) {
    var b = banDo("dtt-map-nhiet");
    if (!b || !du_lieu) return;
    var lan = ++b.lan_ve;
    if (!b.nghe_phong) { b.nghe_phong = true; b.map.on("zoomend", function () { b.lop.eachLayer(function (l) { if (l._p) l.setStyle(kieu(b, l._p)); }); }); }
    taiRanh().then(function (ranh) {
      if (lan !== b.lan_ve) return;                          // đã đổi bộ lọc trong lúc chờ
      b.map.invalidateSize(); b.lop.clearLayers();
      var khung = L.latLngBounds([]);
      ranh.phuong.forEach(function (w) {
        var p = du_lieu.phuong[w.ten], nen = { color: "#8795A8", weight: 1, opacity: 0.7, fill: false, interactive: false };
        var l = L.polygon(w.vong.map(function (v) { return [v]; }), p ? kieu(b, p) : nen).addTo(b.lop);
        if (!p) return;
        l._p = p;                                      // phường không có số: chỉ vẽ đường ranh
        l.bindTooltip(p.chu.map(chuAnToan).join("<br>"), { sticky: true });
        l.on("mouseover", function () { l.setStyle({ color: "#0F2742", weight: 3 }); l.bringToFront(); });
        l.on("mouseout", function () { l.setStyle(kieu(b, p)); });
        l.on("click", function () { window.dash_clientside.set_props("dtt-nhiet-chon", { data: { khoa: p.khoa, lan: Date.now() } }); });
        khung.extend(l.getBounds());
      });
      if (khung.isValid() && b.da_vua !== du_lieu.vua) { b.da_vua = du_lieu.vua; b.map.fitBounds(khung, { padding: [20, 20], maxZoom: 15 }); }
    }).catch(function () { var e = document.getElementById("dtt-nhiet-phu"); if (e) e.textContent = "Chưa tải được ranh phường. Tải lại trang."; });
  }

  /* ---- vị trí POP trong màn "Chọn POP" & "Xếp hạng": chấm POP (màu theo kết luận), hộp cáp của nó và các phường có hợp đồng của nó */
  var MAU_KL = { nen: "#04843F", can_nhac: "#B54708", chua: "#B42318", uu_tien: "#04843F", giu_khach: "#D97706", tam_tranh: "#B42318" };
  function chamPop(b, d) {
    var lop = "dtt-pop-cham " + d.muc + (d.chac ? "" : " uoc") + (d.dang_chon ? " dang-chon" : "");
    var chu = d.nhan != null ? d.nhan : (d.so == null ? "•" : d.so);
    var m = L.marker([d.lat, d.lon], { icon: L.divIcon({ className: lop, html: "<span>" + chuAnToan(chu) + "</span>", iconSize: [30, 30], iconAnchor: [15, 15] }), zIndexOffset: d.dang_chon ? 1200 : 800 });
    m.bindTooltip(chuAnToan(d.chu + (d.chac ? "" : " (vị trí ước theo phường)")), { direction: "top", offset: [0, -16] });
    m.on("click", function () {
      if (d.so != null || d.chon_duoc) window.dash_clientside.set_props("dtt-cp-pin", { data: { pop: d.pop, tab: b.el.id, lan: Date.now() } });
    });
    m.addTo(b.lop);
  }
  function vePop_(du_lieu, idMap) {
    var b = banDo(idMap || "dtt-map-pop");
    if (!b) return;
    var lan = ++b.lan_ve;
    taiRanh().catch(function () { return { phuong: [] }; }).then(function (ranh) {
      if (lan !== b.lan_ve) return;
      b.map.invalidateSize(); b.lop.clearLayers();
      var khung = L.latLngBounds([]);
      ranh.phuong.forEach(function (w) {
        var ty = (du_lieu.phuong || {})[w.ten];
        if (ty == null) return;
        L.polygon(w.vong.map(function (v) { return [v]; }), { color: MAU.chon, weight: 2, fillColor: MAU.chon, fillOpacity: 0.06 + 0.2 * ty })
          .bindTooltip(chuAnToan(w.ten + " · " + Math.round(ty * 100) + "% hợp đồng của POP"), { sticky: true }).addTo(b.lop);
      });
      (du_lieu.hop || []).forEach(function (h) {
        L.circleMarker([h[0], h[1]], { pane: "ha-tang", radius: 4.5, color: "#fff", weight: 1, fillColor: MAU_PORT[h[4]], fillOpacity: 1 })
          .bindTooltip(chuAnToan(h[5] + " · còn " + h[2] + "/" + h[3] + " port")).addTo(b.lop);
        khung.extend([h[0], h[1]]);
      });
      (du_lieu.diem || []).forEach(function (d) { chamPop(b, d); if (!(du_lieu.hop || []).length) khung.extend([d.lat, d.lon]); });
      if (du_lieu.phong_hop && du_lieu.phong_hop.lat && du_lieu.phong_hop.lon) {
        b.da_vua = du_lieu.khoa;
        b.map.setView([du_lieu.phong_hop.lat, du_lieu.phong_hop.lon], 18);
      } else if (khung.isValid() && b.da_vua !== du_lieu.khoa) {
        b.da_vua = du_lieu.khoa;
        b.map.fitBounds(khung, { padding: [40, 40], maxZoom: du_lieu.mot ? ((du_lieu.hop || []).length ? 16 : 13) : 13 });
      }
    });
  }
  function choHien(id, lam, lan) {
    var el = document.getElementById(id);
    if (el && el.offsetParent !== null) { taiLeaflet().then(lam).catch(function () { el.textContent = "Chưa tải được bản đồ. Kiểm tra mạng rồi tải lại trang."; }); return; }
    if ((lan || 0) < 20) setTimeout(function () { choHien(id, lam, (lan || 0) + 1); }, 200);
  }

  /* Khung bản đồ có thể chưa kịp dựng (hoặc đang ẩn) lúc số liệu về: thử lại vài lần */
  function khiSanSang(id, lam, lan) {
    var el = document.getElementById(id);
    if (el && el.offsetParent !== null && docLuoi()) { taiLeaflet().then(lam).catch(function () { el.textContent = "Chưa tải được bản đồ. Kiểm tra mạng rồi tải lại trang."; }); return; }
    if ((lan || 0) < 20) setTimeout(function () { khiSanSang(id, lam, (lan || 0) + 1); }, 200);
  }

  // đổi lớp ngay trên trang (đợi Dash vẽ lại thì trễ cả giây); máy chủ không bao giờ gửi lại các lớp này
  function veBuoc(i) {
    var nav = document.getElementById("dtt-nav");
    if (!nav || i < 0) return;
    nav.className = "dtt-nav nhom-" + i;
    nav.querySelectorAll(".dtt-buoc").forEach(function (b, j) { b.classList.toggle("active", j === i); });
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = { chonMoi: chonMoi, chuHaTang: chuHaTang }; return; }
  /* ---- đồng bộ 1 nút từ map.fpt.net qua tiện ích cầu nối ---- */
  if (typeof document !== "undefined") {
    var choSync = null;
    function hienSyncTb(chu, kieu) {
      var el = document.getElementById("dtt-nd-sync-tb");
      if (!el) return;
      var mau = kieu === "ok" ? ["#ECFDF3", "#027A48", "#A6F4C5"] : kieu === "bad" ? ["#FEF3F2", "#B42318", "#FECDCA"] : ["#EFF8FF", "#175CD3", "#B2DDFF"];
      el.innerHTML = "";
      var box = document.createElement("div");
      box.style.cssText = "padding:8px 10px;border-radius:8px;font-size:12.5px;background:" + mau[0] + ";color:" + mau[1] + ";border:1px solid " + mau[2];
      box.textContent = chu;
      el.appendChild(box);
    }
    document.addEventListener("click", function (ev) {
      var nut = ev.target && ev.target.closest ? ev.target.closest("#dtt-nd-sync-now") : null;
      if (!nut) return;
      var api = nut.getAttribute("data-api"), token = nut.getAttribute("data-token");
      if (!api || !token) return;
      nut.disabled = true;
      hienSyncTb("Đang gọi tiện ích cầu nối lấy dữ liệu Đà Nẵng 1 & Đà Nẵng 2 từ map.fpt.net...", "info");
      if (choSync) clearTimeout(choSync);
      choSync = setTimeout(function () {
        choSync = null;
        nut.disabled = false;
        hienSyncTb("Chưa thấy tiện ích cầu nối trên Chrome. Hãy bấm 'Tải tiện ích cầu nối (.zip)' bên cạnh để cài 1 lần (10 giây), hoặc mở mục Dấu trang ngay bên dưới.", "bad");
      }, 2500);
      window.postMessage({ type: "FTEL_DONG_BO_MAP", api: api, token: token }, window.location.origin);
    });
    window.addEventListener("message", function (ev) {
      if (ev.source !== window || !ev.data) return;
      if (ev.data.type === "FTEL_DONG_BO_MAP_ACK") {
        if (choSync) { clearTimeout(choSync); choSync = null; }
        hienSyncTb("Đã kết nối tiện ích. Đang tải hạ tầng DNG 1 & DNG 2 từ map.fpt.net và đẩy lên app...", "info");
        return;
      }
      if (ev.data.type !== "FTEL_DONG_BO_MAP_KQ") return;
      if (choSync) { clearTimeout(choSync); choSync = null; }
      var nut = document.getElementById("dtt-nd-sync-now");
      if (nut) nut.disabled = false;
      if (ev.data.ok) {
        hienSyncTb("✓ " + (ev.data.thong_bao || "Đã đồng bộ xong!"), "ok");
        if (window.dash_clientside && window.dash_clientside.set_props) {
          window.dash_clientside.set_props("dtt-nd-moi", { data: Date.now() });
        }
      } else {
        hienSyncTb("Không đồng bộ được: " + (ev.data.loi || "kiểm tra lại đăng nhập http://map.fpt.net"), "bad");
      }
    });
  }

  window.dash_clientside = Object.assign(window.dash_clientside || {}, {
    dtt: {
      // menu nhỏ hai tầng: bước đang mở suy ra từ tab đang mở, bấm bước khác thì mở tab đầu của bước đó
      toBuoc: function (tab, nhom) {
        veBuoc(nhom.findIndex(function (ds) { return ds.indexOf(tab) >= 0; }));
        return window.dash_clientside.no_update;
      },
      chonBuoc: function (bam, nhom, tab) {
        var t = window.dash_clientside.callback_context.triggered_id;
        if (!t || !bam.some(Boolean) || nhom[t.i].indexOf(tab) >= 0) return window.dash_clientside.no_update;
        veBuoc(t.i);
        return nhom[t.i][0];
      },
      veDangKy: function (du_lieu, chon, loai, tab) {
        if (tab === "dk") khiSanSang("dtt-map-dk", function () { veDangKy_(du_lieu, chon, loai); });
        return window.dash_clientside.no_update;
      },
      veNhiet: function (du_lieu, tab) {
        if (tab === "tq") khiSanSang("dtt-map-nhiet", function () { veNhiet_(du_lieu); });
        return window.dash_clientside.no_update;
      },
      vePop: function (du_lieu, tab) {
        if (tab === "cp" && du_lieu) choHien("dtt-map-pop", function () { vePop_(du_lieu, "dtt-map-pop"); });
        return window.dash_clientside.no_update;
      },
      veXh: function (du_lieu, tab) {
        if (tab === "xh" && du_lieu) choHien("dtt-map-xh", function () { vePop_(du_lieu, "dtt-map-xh"); });
        return window.dash_clientside.no_update;
      },
      veTheoDoi: function (du_lieu, tab) {
        if (tab === "td") khiSanSang("dtt-map-td", function () { veTheoDoi_(du_lieu); });
        return window.dash_clientside.no_update;
      }
    }
  });
})();
