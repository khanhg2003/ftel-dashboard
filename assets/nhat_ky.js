// Form Nhật ký thị trường: chuyển bước, thanh thị phần, dấu "đã điền", thêm dòng giá, hỏi lại trước khi đóng khi đang nhập dở.
// Chỉ đổi lớp CSS và vẽ vào #nk-thanh (ô trống của Dash); giá trị các ô vẫn do Dash giữ.
(function () {
  "use strict";
  var MAU = { tp_fpt: ["FPT", "#F37021"], tp_viettel: ["Viettel", "#C8102E"], tp_vnpt: ["VNPT", "#0066B3"], tp_khac: ["Mạng khác", "#7A6FB0"], tp_chua: ["Chưa có mạng", "#9AA7B6"] };
  var dirty = false;

  function than() { return document.getElementById("dtt-nk-than"); }
  function so(k) {
    var o = than() && than().querySelector('.nk-o[data-k="' + k + '"] input');
    var v = o ? o.value.replace(/[.,\s]/g, "") : "";
    return /^\d+$/.test(v) ? parseInt(v, 10) : null;
  }

  function moBuoc(n) {
    var goc = than();
    if (!goc) return;
    n = Math.max(1, Math.min(4, n));
    goc.querySelectorAll(".nk-buoc, .nk-buoc-nut").forEach(function (e) { e.classList.toggle("mo", e.getAttribute("data-buoc") === String(n)); });
    var truoc = goc.querySelector('[data-di="-1"]'), sau = goc.querySelector('[data-di="1"]');
    if (truoc) truoc.disabled = n === 1;
    if (sau) sau.disabled = n === 4;
    var hop = goc.closest(".modal-than");
    if (hop) hop.scrollTop = 0;
  }

  function buocDangMo() {
    var e = than() && than().querySelector(".nk-buoc.mo");
    return e ? parseInt(e.getAttribute("data-buoc"), 10) : 1;
  }

  // Thanh thị phần + câu "đã ghi X trên Y hộ gặp" + dấu ✓ ở nút bước 1, 2
  function tinh() {
    var goc = than();
    if (!goc) return;
    var tong = 0, phan = [];
    Object.keys(MAU).forEach(function (k) { var v = so(k) || 0; tong += v; if (v) phan.push([k, v]); });
    var thanh = goc.querySelector("#nk-thanh"), gap = so("ho_gap");
    if (thanh) {
      var thua = gap !== null && tong > gap;
      var chu = !tong ? "Ghi số hộ, app tự tính phần trăm." : "Đã ghi " + tong + (gap !== null ? " trên " + gap + " hộ gặp được" : " hộ") + (thua ? ": NHIỀU HƠN số hộ gặp, kiểm tra lại." : ".");
      thanh.innerHTML = (tong ? '<div class="nk-thanh">' + phan.map(function (p) { return '<i style="width:' + (p[1] * 100 / tong) + "%;background:" + MAU[p[0]][1] + '"></i>'; }).join("") + "</div>" +
        '<div class="nk-giai">' + phan.map(function (p) { return '<span><i style="background:' + MAU[p[0]][1] + '"></i>' + MAU[p[0]][0] + " " + Math.round(p[1] * 100 / tong) + "%</span>"; }).join("") + "</div>" : "") +
        '<div class="nk-goi-y' + (thua ? " nk-sai" : "") + '">' + chu + "</div>";
    }
    var du1 = ["ho_ghe", "ho_gap", "ho_tu_van", "ky_nong", "data_khtn"].every(function (k) { return so(k) !== null; }) && !!goc.querySelector('.nk-buoc[data-buoc="1"] input[type="radio"]:checked');
    var du2 = (tong > 0 && !(gap !== null && tong > gap)) || (gap === 0 && !tong);
    [du1, du2].forEach(function (du, i) {
      var nut = goc.querySelector('.nk-buoc-nut[data-buoc="' + (i + 1) + '"]');
      if (nut) nut.classList.toggle("du", du);
    });
  }

  document.addEventListener("click", function (e) {
    var goc = than();
    if (!goc) return;
    var dong = e.target.closest("#dtt-nk-md-huy, #dtt-nk-md-dong");
    if (dong && dirty && !window.confirm("Đóng mà không lưu? Những gì vừa nhập sẽ mất. (Bấm Lưu nháp để giữ lại.)")) {
      e.stopPropagation();
      e.preventDefault();
      return;
    }
    if (!goc.contains(e.target)) return;
    var buoc = e.target.closest(".nk-buoc-nut");
    if (buoc) { moBuoc(parseInt(buoc.getAttribute("data-buoc"), 10)); return; }
    var di = e.target.closest("[data-di]");
    if (di) { moBuoc(buocDangMo() + parseInt(di.getAttribute("data-di"), 10)); return; }
    var them = e.target.closest("[data-them-gia]");
    if (them) {
      var an = goc.querySelector(".nk-gia.an");
      if (an) an.classList.remove("an");
      if (!goc.querySelector(".nk-gia.an")) them.style.display = "none";
    }
  }, true);

  ["input", "change"].forEach(function (loai) {
    document.addEventListener(loai, function (e) {
      var goc = than();
      if (goc && goc.contains(e.target)) { dirty = true; setTimeout(tinh, 0); }
    }, true);
  });

  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.nk = {
    moi: function () {
      dirty = false;
      setTimeout(function () { moBuoc(1); tinh(); }, 60);
      return window.dash_clientside.no_update;
    },
    buoc: function (d) {
      if (d && d.buoc) moBuoc(d.buoc);
      return window.dash_clientside.no_update;
    }
  };
})();
