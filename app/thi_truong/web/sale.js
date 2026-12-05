/* Trang ghi điểm của sale (/thi-truong/s/<mã>). Vị trí CHỈ được lấy khi bấm "Ghi điểm" (không watchPosition).
   Mỗi điểm vào hàng chờ trên máy trước rồi mới gửi: mất mạng thì giữ lại, có mạng / mở lại trang thì gửi tiếp. Máy chủ bỏ qua điểm gửi trùng theo mã. */
(function () {
  "use strict";

  /* ---- các hàm thuần (có test bằng Node) */
  function oCua(lat, lon, luoi) { return Math.floor(lat / luoi.buoc_vi) + ":" + Math.floor(lon / luoi.buoc_kinh); }
  function hopO(o, luoi) {
    var p = o.split(":"), h = Number(p[0]), c = Number(p[1]);
    return [[h * luoi.buoc_vi, c * luoi.buoc_kinh], [(h + 1) * luoi.buoc_vi, (c + 1) * luoi.buoc_kinh]];
  }
  /* Sau một lượt gửi: bỏ khỏi hàng chờ mọi điểm máy chủ đã trả lời (nhận hay từ chối hẳn), giữ điểm chưa được trả lời. */
  function conCho(hang, ketQua) {
    var da = {};
    (ketQua || []).forEach(function (r) { da[r.ma] = true; });
    return hang.filter(function (d) { return !da[d.ma]; });
  }
  function cachMet(a, b, c, d) {
    var r = Math.PI / 180, x = Math.sin((c - a) * r / 2), y = Math.sin((d - b) * r / 2);
    return 2 * 6371000 * Math.asin(Math.sqrt(x * x + Math.cos(a * r) * Math.cos(c * r) * y * y));
  }
  /* Điểm thuộc khu của đội: trong ô đã chọn, hoặc trong bán kính quanh chung cư (giống máy chủ). */
  function trongKhu(khu, lat, lon, o, banKinh) {
    return khu.some(function (k) { return k.loai === "chung_cu" ? cachMet(lat, lon, k.lat, k.lon) <= banKinh : k.o.indexOf(o) >= 0; });
  }
  function trongApp(ua) { return /Zalo|FBAN|FBAV|Instagram|Line\//i.test(ua || ""); }

  if (typeof module !== "undefined" && module.exports) { module.exports = { oCua: oCua, hopO: hopO, conCho: conCho, trongApp: trongApp, trongKhu: trongKhu }; return; }

  var MA = decodeURIComponent(location.pathname.split("/").pop() || "");
  var KHOA_CHO = "tt_cho_" + MA.split(".")[0];
  var TT = { du_lieu: null, ban_do: null, toi: null, vong: null, dang_gui: false, viec: { sticker: true }, doi_thu: "", bo_nho: [] };

  function el(id) { return document.getElementById(id); }
  function ngauNhien(n) {
    var a = new Uint8Array(n);
    (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
  }
  function maMay() {
    try {
      var m = localStorage.getItem("tt_may");
      if (!m) { m = ngauNhien(16); localStorage.setItem("tt_may", m); }
      return m;
    } catch (e) { TT.may_tam = TT.may_tam || ngauNhien(16); return TT.may_tam; }
  }
  function docCho() { try { return JSON.parse(localStorage.getItem(KHOA_CHO) || "[]"); } catch (e) { return TT.bo_nho; } }
  function luuCho(ds) { TT.bo_nho = ds; try { localStorage.setItem(KHOA_CHO, JSON.stringify(ds)); } catch (e) { /* máy chặn bộ nhớ: giữ trong trang */ } }

  function goi(duong, than) {
    than.ma = MA; than.may = maMay();
    return fetch(duong, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(than) })
      .then(function (r) { return r.json().then(function (j) { j.ma_http = r.status; return j; }); });
  }
  function hienLoi(chu) { var e = el("loi"); e.textContent = chu; e.hidden = !chu; }
  function tin(chu, loai) { var e = el("tin"); e.textContent = chu || ""; e.className = loai || ""; }
  function veDem(dem) {
    if (dem) TT.du_lieu.dem = dem;
    var d = TT.du_lieu.dem, e = el("dem");
    e.textContent = "";
    var b = document.createElement("b"); b.textContent = d.hop_le;
    e.appendChild(b);
    e.appendChild(document.createTextNode(" điểm được tính hôm nay" + (d.khong_hop_le ? " · " + d.khong_hop_le + " điểm không tính" : "")));
    var n = docCho().length;
    el("cho").textContent = n ? n + " điểm đang chờ gửi (sẽ tự gửi khi có mạng, hãy giữ trang này hoặc mở lại sau)." : "";
  }

  function nutChon(vung, ma, chu, dangChon, bam) {
    var b = document.createElement("button");
    b.type = "button"; b.textContent = chu; b.setAttribute("aria-pressed", dangChon ? "true" : "false"); b.dataset.ma = ma;
    b.addEventListener("click", bam);
    vung.appendChild(b);
  }
  function veLuaChon() {
    var v = el("viec"), dt = el("doi-thu");
    v.textContent = ""; dt.textContent = "";
    TT.du_lieu.viec.forEach(function (cap) {
      var k = cap[0];
      nutChon(v, k, cap[1], !!TT.viec[k], function () { TT.viec[k] = !TT.viec[k]; veLuaChon(); });
    });
    TT.du_lieu.doi_thu.forEach(function (ten) {
      nutChon(dt, ten, ten, TT.doi_thu === ten, function () { TT.doi_thu = TT.doi_thu === ten ? "" : ten; veLuaChon(); });
    });
    dt.hidden = !TT.viec.doi_thu;
  }

  function veKhu() {
    var e = el("khu"), d = TT.du_lieu;
    e.textContent = "";
    var dau = document.createElement("b");
    dau.textContent = d.co_buoi ? "Khu của đội hôm nay " + d.ngay : "Hôm nay " + d.ngay + " bạn chưa có tên trong buổi nào. Nhờ trưởng phòng thêm rồi tải lại trang.";
    e.appendChild(dau);
    if (!d.khu.length) return;
    var ul = document.createElement("ul"); ul.className = "khu";
    d.khu.forEach(function (k) {
      var li = document.createElement("li");
      li.textContent = k.ten + " · " + k.phuong + (k.loai === "chung_cu" ? " (chung cư)" : " (" + k.o.length + " ô)") + (k.trang_thai === "cho_duyet" ? " · đang chờ Ban Giám đốc duyệt" : "");
      ul.appendChild(li);
    });
    e.appendChild(ul);
  }

  function veBanDo() {
    if (!window.L) { el("ban-do").textContent = "Chưa tải được bản đồ (vẫn ghi điểm được)."; return; }
    var d = TT.du_lieu, khung = [];
    TT.ban_do = TT.ban_do || L.map("ban-do", { attributionControl: true }).setView([16.0601, 108.2145], 14);
    L.tileLayer("/thi-truong/nen/{z}/{x}/{y}.png", { minZoom: 10, maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(TT.ban_do);
    d.khu.forEach(function (k) {
      k.o.forEach(function (o) {
        if (k.loai !== "khu") return;
        var h = hopO(o, d.luoi);
        L.rectangle(h, { color: "#0072BC", weight: 1, fillOpacity: 0.18 }).bindTooltip(k.ten).addTo(TT.ban_do);
        khung.push(h[0], h[1]);
      });
      if (k.loai === "chung_cu") {
        L.circle([k.lat, k.lon], { radius: d.ban_kinh_chung_cu, color: "#0072BC", weight: 1, fillOpacity: 0.12 }).addTo(TT.ban_do);
        L.marker([k.lat, k.lon]).bindTooltip(k.ten).addTo(TT.ban_do); khung.push([k.lat, k.lon]);
      }
    });
    if (khung.length) TT.ban_do.fitBounds(khung, { padding: [20, 20], maxZoom: 17 });
  }
  function veViTri(lat, lon, saiSo) {
    var d = TT.du_lieu, o = oCua(lat, lon, d.luoi);
    var trong = trongKhu(d.khu, lat, lon, o, d.ban_kinh_chung_cu);
    el("vi-tri").textContent = "Lần ghi gần nhất: sai số ±" + Math.round(saiSo) + " m · " + (trong ? "trong khu của đội." : "ngoài khu đã đăng ký.");
    if (!TT.ban_do || !window.L) return;
    if (TT.toi) { TT.ban_do.removeLayer(TT.toi); TT.ban_do.removeLayer(TT.vong); }
    TT.vong = L.circle([lat, lon], { radius: saiSo, color: "#F37021", weight: 1, fillOpacity: 0.12 }).addTo(TT.ban_do);
    TT.toi = L.circleMarker([lat, lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#F37021", fillOpacity: 1 }).addTo(TT.ban_do);
    TT.ban_do.setView([lat, lon], Math.max(TT.ban_do.getZoom(), 16));
  }

  function gui() {
    var hang = docCho();
    if (!hang.length || TT.dang_gui) return;
    TT.dang_gui = true;
    var lo = hang.slice(0, 50);
    goi("/api/thi-truong/diem", { diem: lo }).then(function (j) {
      TT.dang_gui = false;
      if (!j.ok) { tin(j.loi || "Chưa gửi được.", "xau"); veDem(); return; }
      luuCho(conCho(docCho(), j.kq));
      var cuoi = j.kq[j.kq.length - 1], hong = j.kq.filter(function (r) { return !r.ok; });
      if (hong.length) tin("Không nhận " + hong.length + " điểm: " + hong[0].loi, "xau");
      else if (cuoi && cuoi.hop_le === false) tin("Đã ghi nhưng KHÔNG tính: " + cuoi.canh_bao + ". Ra chỗ thoáng hoặc đi tiếp rồi bấm lại.", "xau");
      else if (cuoi) tin("Đã ghi điểm" + (cuoi.canh_bao ? " (cảnh báo: " + cuoi.canh_bao + ")" : "") + ".", "tot");
      veDem(j.dem);
      if (docCho().length) gui();
    }).catch(function () { TT.dang_gui = false; tin("Chưa có mạng, điểm đã được giữ trên máy.", "xau"); veDem(); });
  }

  function ghi() {
    var nut = el("ghi"), viec = Object.keys(TT.viec).filter(function (k) { return TT.viec[k]; });
    if (!viec.length) { tin("Chọn ít nhất một việc bạn vừa làm.", "xau"); return; }
    if (!navigator.geolocation) { tin("Trình duyệt này không lấy được vị trí. Hãy dùng Chrome hoặc Safari.", "xau"); return; }
    nut.disabled = true; nut.textContent = "Đang lấy vị trí…"; tin("");
    function xong() { nut.disabled = false; nut.textContent = "📍 Ghi điểm tại đây"; }
    navigator.geolocation.getCurrentPosition(function (p) {
      var hang = docCho();
      hang.push({ ma: ngauNhien(12), lat: p.coords.latitude, lon: p.coords.longitude, sai_so: p.coords.accuracy, luc: Date.now(), hanh_dong: viec,
                  doi_thu: TT.viec.doi_thu ? TT.doi_thu : "", ghi_chu: el("ghi-chu").value });
      luuCho(hang);
      veViTri(p.coords.latitude, p.coords.longitude, p.coords.accuracy);
      el("ghi-chu").value = ""; TT.viec = { sticker: true }; TT.doi_thu = ""; veLuaChon(); veDem(); xong(); gui();
    }, function (e) {
      xong();
      tin(e.code === 1 ? "Bạn chưa cho phép lấy vị trí. Bật quyền Vị trí cho trình duyệt rồi bấm lại." : "Chưa lấy được vị trí, kiểm tra đã bật GPS rồi bấm lại.", "xau");
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
  }

  function khoiDong() {
    el("trong-app").hidden = !trongApp(navigator.userAgent);
    goi("/api/thi-truong/toi", {}).then(function (j) {
      if (!j.ok) { el("toi").textContent = ""; hienLoi(j.loi || "Không mở được link."); return; }
      TT.du_lieu = j;
      el("toi").textContent = j.ten + " · " + j.phong;
      el("noi-dung").hidden = false;
      veKhu(); veLuaChon(); veBanDo(); veDem(); gui();
    }).catch(function () { el("toi").textContent = ""; hienLoi("Không kết nối được máy chủ. Kiểm tra mạng rồi tải lại trang."); });
    el("ghi").addEventListener("click", ghi);
    window.addEventListener("online", gui);
    setInterval(gui, 30000);
  }
  khoiDong();
})();
