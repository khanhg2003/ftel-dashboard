/* Nút "Đồng bộ ngay" ở trang Nạp dữ liệu: nhờ tiện ích trình duyệt lấy dữ liệu từ inside rồi đẩy lên App (app/ingest/inside_dong_bo.py). */
(function () {
  if (typeof document === "undefined") return;
  var cho = null, dangChay = false;
  function hien(dong, loi, xong) {
    var el = document.getElementById("ins-tb");
    if (!el) return;
    el.innerHTML = "";
    (dong || []).forEach(function (c) { var d = document.createElement("div"); d.textContent = c; el.appendChild(d); });
    el.style.color = loi ? "#B42318" : xong ? "#027A48" : "#475467";
  }
  function bat(b) {
    dangChay = !b;
    ["ins-chay", "ins-thu"].forEach(function (id) { var n = document.getElementById(id); if (n) n.disabled = !b; });
  }
  document.addEventListener("click", function (ev) {
    var nut = ev.target && ev.target.closest ? ev.target.closest("#ins-chay, #ins-thu") : null;
    if (!nut || dangChay) return;
    bat(false);
    hien(["Đang gọi tiện ích..."]);
    if (cho) clearTimeout(cho);
    cho = setTimeout(function () {
      cho = null; bat(true);
      hien(["Chưa thấy tiện ích. Tải tiện ích bên dưới, cài vào Chrome / Edge (hoặc bấm tải lại tiện ích nếu vừa có bản mới), rồi tải lại trang này."], true);
    }, 2500);
    window.postMessage({ type: "FTEL_INSIDE_DONG_BO", thu: nut.id === "ins-thu" }, window.location.origin);
  });
  window.addEventListener("message", function (ev) {
    if (ev.source !== window || !ev.data) return;
    var t = ev.data.type;
    if (t === "FTEL_INSIDE_ACK") { if (cho) { clearTimeout(cho); cho = null; } return; }
    if (t === "FTEL_INSIDE_NGAT") { bat(true); return; }
    if (t !== "FTEL_INSIDE_TIEN_DO") return;
    hien(ev.data.dong || [ev.data.chu || ""], ev.data.loi, ev.data.xong);
    if (ev.data.xong || ev.data.loi) bat(true);
  });
})();
