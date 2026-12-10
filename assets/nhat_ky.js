// Form Nhật ký thị trường: thanh thị phần, thêm dòng giá, mở mục "Ghi thêm" khi có lỗi, hỏi lại trước khi đóng khi đang nhập dở.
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

  // Thanh thị phần + câu "đã ghi X trên Y hộ gặp"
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
      setTimeout(tinh, 60);
      return window.dash_clientside.no_update;
    },
    buoc: function (d) {
      var them = d && d.buoc && than() && than().querySelector(".nk-them");
      if (them) them.open = true;                          // ô bị báo lỗi có thể đang nằm trong mục đóng
      return window.dash_clientside.no_update;
    }
  };
})();
