/* Thuyết trình AI (trang /thuyettrinh): đọc to slide bằng GIỌNG AI TIẾNG VIỆT (Gemini, máy chủ tạo từng câu, người nghe chọn giọng), hiện PHỤ ĐỀ từng câu cạnh hình con cáo, tự chuyển slide, nghe giọng nói để tạo bài / ra lệnh / đặt câu hỏi.
   Nghe dùng Web Speech API của trình duyệt (miễn phí, âm thanh không gửi lên máy chủ: chỉ chữ đã nhận dạng được gửi đi như một yêu cầu hoặc câu hỏi gõ tay). Mọi nút là nút Dash; ở đây chỉ bấm hộ và đặt giá trị ô nhập. */
(function () {
  /* traLoi: câu trả lời đang chờ slide bổ sung hiện ra; dangTraLoi: đang đọc câu trả lời; sauTraLoi: vừa đọc xong, bấm Tiếp tục thì sang slide kế; dauSan: đoạn giọng đầu đã có, bắt đầu được */
  var TT = { phat: false, ma: 0, san: false, dauSan: false, xong: 0, tong: 0, maChuan: 0, loiChuan: "", loiTatCa: [], daBd: false, ketThuc: false, moi: false, pause: false, coTamDung: false, cho: null, nghe: null, dangNghe: false,
    traLoi: null, dangTraLoi: false, sauTraLoi: false };
  var SO_CHU = { mot: 1, hai: 2, ba: 3, bon: 4, nam: 5, sau: 6, bay: 7, tam: 8, chin: 9, muoi: 10 };

  function el(id) { return document.getElementById(id); }
  function boDau(s) { return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").toLowerCase().trim(); }
  function bao(chu) { var e = el("tt-js-bao"); if (e) e.textContent = chu || ""; }
  function bam(id) { var e = el(id); if (e && !e.disabled) e.click(); }
  function datGiaTri(id, v) {
    var e = el(id);
    if (!e) return;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, v);
    e.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function tocDo() { var e = el("tt-toc-do"); return e ? parseFloat(e.value) || 1 : 1; }
  function tuChuyen() { var c = document.querySelector("#tt-tu-chuyen input"); return !c || c.checked; }
  function coBai() { return !!document.querySelector("#tt-slide .tt-slide"); }
  function loiHienTai() { var e = el("tt-loi"); return e ? e.textContent : ""; }
  function loiHien() { var e = el("tt-loi-hien"); return e ? e.textContent : ""; }

  /* ---- phụ đề: chip trạng thái, câu người dùng vừa yêu cầu / hỏi, câu đang đọc */
  function chip(chu, kieu) { var e = el("tt-chip"); if (e) { e.textContent = chu; e.className = "tt-chip " + (kieu || ""); } }
  function yeuCau(chu) { var e = el("tt-yc-hien"); if (e) e.textContent = chu ? "🗣 " + chu : ""; }
  function phuDe(chu) { var e = el("tt-phu-de-chu"); if (e) e.textContent = chu || ""; }
  function dangChuan() { return TT.tong > 0 && !TT.san && !TT.loiChuan; }
  /* slide đã hiện nhưng máy chủ còn đang viết lời (máy chủ gắn lớp tt-cho-loi) */
  function dangViet() { return !!document.querySelector("#tt-slide .tt-slide.tt-cho-loi"); }
  function veNut() {
    var m = el("tt-mic"), f = el("tt-phu-de"), viet = dangViet(), cho = (viet || (dangChuan() && !TT.dauSan)) && !TT.phat && !TT.daBd;
    var chu = TT.phat ? "⏸ Tạm dừng" : TT.daBd ? "▶ Tiếp tục" : TT.ketThuc ? "↻ Thuyết trình lại" : "▶ Bắt đầu thuyết trình";
    var b = el("tt-phat"), b2 = el("tt-phat2");
    if (b) { b.textContent = !cho ? chu : viet ? "⏳ Fox đang viết lời…" : "⏳ Đang chuẩn bị giọng slide đầu…"; b.disabled = cho; b.classList.toggle("dang-noi", TT.phat); }
    if (b2) { b2.textContent = !cho ? chu : viet ? "⏳ Đang viết lời…" : "▶ Bắt đầu ngay"; b2.disabled = cho && viet; b2.classList.toggle("dang-noi", TT.phat); }
    if (m) m.classList.toggle("dang-nghe", TT.dangNghe);
    if (f) f.classList.toggle("dang-noi", TT.phat);
  }
  /* Thông báo trạng thái chuẩn bị giọng (chỉ khi chưa bắt đầu thuyết trình, không chen ngang lúc đang trả lời) */
  function chipChuan() {
    if (TT.phat || TT.daBd || TT.traLoi || TT.dangTraLoi) return;
    if (TT.loiChuan) { chip("Chưa chuẩn bị xong giọng đọc", "loi"); phuDe(TT.loiChuan + " Bấm Bắt đầu thuyết trình để thử lại."); return; }
    if (dangChuan() && !TT.dauSan) { chip("Em đang chuẩn bị giọng đọc cho slide đầu…", "nghi"); phuDe("Chuẩn bị xong slide đầu là anh bấm Bắt đầu được ngay."); return; }
    if (dangChuan()) { chip("Bắt đầu được rồi. Em chuẩn bị tiếp giọng đọc: " + TT.xong + "/" + TT.tong, "dung"); phuDe("Anh bấm “Bắt đầu thuyết trình” luôn được, các slide sau em tạo trong lúc đọc."); return; }
    if (TT.tong > 0) { chip("Giọng đọc đã sẵn sàng", "dung"); phuDe("Đã chuẩn bị xong giọng đọc cho cả bài. Bấm “Bắt đầu thuyết trình” để nghe."); }
  }

  /* ---- giọng đọc: CHỈ giọng AI tiếng Việt (Gemini) do máy chủ tạo, người nghe chọn ở bảng "Giọng của Fox" (nhớ trên máy này). Không dùng giọng của trình duyệt: máy hay không có giọng Việt và đọc bằng giọng nước ngoài. */
  var GIONG_MAC_DINH = "Sulafat";
  var MAU_THU = "Dạ, em là Fox, trợ lý của FTEL Đà Nẵng. Hôm nay chi nhánh mình đạt một nghìn bốn trăm ba mươi tám online, phòng IBB 7 đang dẫn đầu. Anh cần em báo cáo thêm gì không ạ?";
  /* giọng chọn sẵn do máy chủ ghi ở bảng giọng (giọng Google Cloud nếu có mã). Khoá lưu "tt-giong-v2" (khác khoá cũ) để lựa chọn giọng Gemini cũ không đè lên giọng Google mới. */
  function giongMacDinh() { var d = el("tt-giong-ds"); return (d && d.getAttribute("data-mac-dinh")) || GIONG_MAC_DINH; }
  function giongDangDung() {
    var s = "";
    try { s = localStorage.getItem("tt-giong-v2") || ""; } catch (e) { /* bỏ qua */ }
    if (s && (!el("tt-giong-ds") || document.querySelector('.tt-gv[data-giong="' + s + '"]'))) return s;
    return giongMacDinh();
  }
  function veGiong() {
    var d = giongDangDung();
    document.querySelectorAll(".tt-gv").forEach(function (g) {
      var la = g.getAttribute("data-giong") === d, t = g.querySelector(".tt-gv-dang");
      g.classList.toggle("dang-dung", la);
      if (t) t.style.display = la ? "" : "none";
    });
  }
  function baoGiong(chu, kieu) { var e = el("tt-gv-bao"); if (e) { e.textContent = chu || ""; e.className = "tt-gv-bao" + (kieu ? " " + kieu : ""); } bao(chu); }
  function datGiong(ten) {
    try { localStorage.setItem("tt-giong-v2", ten); } catch (e) { /* bỏ qua */ }
    veGiong(); baoGiong("Đã chọn giọng " + ten + ". Giọng này dùng từ câu đọc tiếp theo.", "ok");
    if (TT.loiTatCa && TT.loiTatCa.length && !TT.phat && !TT.daBd) batDauChuanBi();
  }
  /* Mở khoá phát âm thanh ngay trong lúc bấm (một số trình duyệt chặn phát tiếng sau khi chờ mạng): cho phần tử audio phát một đoạn im lặng rồi dùng lại chính nó. */
  var IM_LANG = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";
  function moKhoa(a) { try { a.src = IM_LANG; var p = a.play(); if (p && p.catch) p.catch(function () { /* bỏ qua */ }); } catch (e) { /* bỏ qua */ } }

  function dung() {
    TT.ma++;
    TT.pause = false; TT.cho = null; TT.coTamDung = false;
    [TT.am, TT.thu].forEach(function (a) { if (a) { a.onended = null; a.onerror = null; a.ontimeupdate = null; try { a.pause(); } catch (e) { /* bỏ qua */ } } });
  }
  /* Tạm dừng giữ nguyên chỗ đang đọc: Tiếp tục sẽ phát tiếp đúng chỗ đó (không tạo lại giọng, không tốn thêm). */
  function tamDung() {
    if (!TT.phat) return;
    TT.pause = true; TT.coTamDung = true; TT.phat = false;
    if (TT.am) { try { TT.am.pause(); } catch (e) { /* bỏ qua */ } }
    veNut(); chip("Đã tạm dừng. Bấm Tiếp tục hoặc nói “đọc tiếp”.", "dung");
  }

  /* xin âm thanh từng ĐOẠN (vài câu gộp lại, nhớ trong trang). Gemini giới hạn số lần xin mỗi phút (gói miễn phí chỉ 3) nên phải gom câu, không xin từng câu. */
  function layAm(chu, giong) {
    TT.dem = TT.dem || {};
    var kh = giong + "|" + chu;
    if (!TT.dem[kh]) {
      var p = fetch("/api/thuyet-trinh/doc", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chu: chu, giong: giong }), credentials: "same-origin" })
        .then(function (r) {
          if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(j.loi || ("Lỗi " + r.status)); });
          return r.blob();
        })
        .then(function (b) { return URL.createObjectURL(b); });
      p.catch(function () { delete TT.dem[kh]; });
      TT.dem[kh] = p;
      var ks = Object.keys(TT.dem);
      if (ks.length > 120) delete TT.dem[ks[0]];
    }
    return TT.dem[kh];
  }

  function tachCau(chu) { return (chu || "").split(/(?<=[.!?])\s+/).map(function (c) { return c.trim(); }).filter(Boolean); }
  var DOAN_TOI_DA = 1100;         /* ký tự mỗi lần xin giọng: gần như mỗi slide chỉ một lần (giọng đều hơn, ít yêu cầu hơn); tạo sẵn cả bài nên không lo chờ lâu */
  function gomDoan(cau) {
    var ds = [], cur = null;
    cau.forEach(function (c, i) {
      if (cur && cur.chu.length + c.length + 1 <= DOAN_TOI_DA) { cur.chu += " " + c; cur.den = i; }
      else { cur = { tu: i, den: i, chu: c }; ds.push(cur); }
    });
    return ds;
  }

  /* Tạo sẵn giọng đọc cho cả bài theo thứ tự slide ngay khi bài có lời (mỗi slide thường một lần tạo duy nhất nên giọng đều hơn). Có đoạn đầu là BẮT ĐẦU được, phần sau tạo trong lúc đọc.
     Làm hai luồng để không vượt giới hạn của Google; lỗi thì dừng và báo, vẫn cho bấm Bắt đầu để thử lại. */
  function batDauChuanBi() {
    var ds = TT.loiTatCa || [], giong = giongDangDung(), hang = [], ma = ++TT.maChuan;
    ds.forEach(function (chu) { gomDoan(tachCau(chu)).forEach(function (d) { hang.push(d.chu); }); });
    TT.xong = 0; TT.tong = hang.length; TT.san = hang.length === 0; TT.dauSan = false; TT.loiChuan = "";
    veNut(); chipChuan();
    if (!hang.length) return;
    var k = 0;
    function chay() {
      if (ma !== TT.maChuan) return;
      if (k >= hang.length) return;
      var thu = k++, chu = hang[thu];
      layAm(chu, giong).then(function () {
        if (ma !== TT.maChuan) return;
        TT.xong++;
        if (thu === 0) TT.dauSan = true;
        if (TT.xong >= TT.tong) { TT.san = true; }
        veNut(); chipChuan();
        chay();
      }).catch(function (e) {
        if (ma !== TT.maChuan) return;
        TT.maChuan++;
        TT.loiChuan = "Chưa tạo được giọng đọc: " + ((e && e.message) || "lỗi") + ".";
        veNut(); chipChuan(); baoGiong(TT.loiChuan, "loi");
      });
    }
    chay(); chay();
  }

  /* Đọc theo đoạn; phụ đề hiện đúng câu đang đọc (chia theo độ dài câu trên thời lượng đoạn âm thanh). `hien` là bản chữ đẹp (cùng số câu với bản đọc thì dùng), `sau` là lời của slide kế tiếp
     (xin sẵn đoạn đầu của nó khi đang đọc đoạn cuối để chuyển slide liền mạch). Lỗi (chưa có mã, hết hạn mức, mất mạng...) thì DỪNG và báo rõ, không chạy im lặng. */
  function noi(chu, xong, hien, sau) {
    if (!chu) { if (xong) xong(); return; }
    dung();
    var ma = TT.ma, cau = tachCau(chu), dep = tachCau(hien), giong = giongDangDung(), ds = gomDoan(cau), dsSau = sau ? gomDoan(tachCau(sau)) : [], k = 0;
    if (dep.length !== cau.length) dep = cau;
    function loi(e) {
      if (ma !== TT.ma) return;
      TT.phat = false; TT.coTamDung = false; TT.dangTraLoi = false; veNut();
      var m = (e && e.message) || "lỗi";
      chip("Chưa đọc được bằng giọng " + giong, "loi"); phuDe(m); baoGiong("Chưa đọc được bằng giọng " + giong + ": " + m, "loi");
    }
    function hienCau(d, ti) {
      var tong = 0, moc = [], i, j;
      for (i = d.tu; i <= d.den; i++) { tong += cau[i].length; moc.push(tong); }
      for (j = 0; j < moc.length - 1 && ti * tong > moc[j]; j++);
      phuDe(dep[d.tu + j]);
    }
    function tiep() {
      if (ma !== TT.ma) return;
      if (k >= ds.length) { if (xong) xong(); return; }
      var d = ds[k++], ke = k < ds.length ? ds[k].chu : (dsSau[0] && dsSau[0].chu);
      phuDe(dep[d.tu]); chip(TT.dangTraLoi ? "Em đang tạo giọng trả lời…" : "Em đang chuẩn bị giọng đọc…", "nghi");
      var cho = setTimeout(function () { if (ma === TT.ma) phuDe("Đang chờ Gemini tạo giọng đọc (gói miễn phí chỉ được 3 lượt mỗi phút, có thể chờ tới 1 phút)…"); }, 25000);
      layAm(d.chu, giong).then(function (url) {
        clearTimeout(cho);
        if (ma !== TT.ma) return;
        function chay() {
          if (ma !== TT.ma) return;
          var a = TT.am || (TT.am = new Audio());
          a.src = url; a.defaultPlaybackRate = a.playbackRate = tocDo();
          a.onended = tiep; a.onerror = function () { loi(new Error("không phát được âm thanh.")); };
          a.ontimeupdate = function () { if (a.duration > 0) hienCau(d, a.currentTime / a.duration); };
          var p = a.play();
          if (p && p.catch) p.catch(function () { loi(new Error("trình duyệt chặn phát âm thanh, bấm Tiếp tục để thử lại.")); });
          chip(TT.dangTraLoi ? "Em đang trả lời…" : "Em đang thuyết trình…", "noi");
          if (ke) layAm(ke, giong).catch(function () { /* lỗi sẽ báo khi tới đoạn đó */ });
        }
        if (TT.pause) TT.cho = chay; else chay();
      }).catch(function (e) { clearTimeout(cho); loi(e); });
    }
    tiep();
  }

  function ngheThu(ten, nut) {
    dung(); TT.phat = false; veNut();
    var a = TT.thu || (TT.thu = new Audio()), chu = nut ? nut.textContent : "";
    moKhoa(a);
    function xong() { if (nut) { nut.disabled = false; nut.textContent = chu; } }
    if (nut) { nut.disabled = true; nut.textContent = "Đang tạo…"; }
    baoGiong("Đang tạo giọng " + ten + " (lần đầu mất khoảng 8 giây)…");
    layAm(MAU_THU, ten).then(function (url) {
      xong();
      a.onended = function () { baoGiong("Thấy giọng " + ten + " hợp thì bấm “Dùng giọng này”.", "ok"); };
      a.onerror = function () { baoGiong("Không phát được âm thanh của giọng " + ten + ". Kiểm tra loa hoặc âm lượng của trình duyệt.", "loi"); };
      a.src = url; a.playbackRate = tocDo();
      var p = a.play();
      if (p && p.catch) p.catch(function (e) { baoGiong("Trình duyệt không cho phát âm thanh (" + ((e && e.name) || "lỗi") + "). Bấm Nghe thử lần nữa.", "loi"); });
      baoGiong("Đang phát giọng " + ten + "…", "ok");
    }).catch(function (e) { xong(); baoGiong("Chưa nghe thử được giọng " + ten + ": " + ((e && e.message) || "lỗi"), "loi"); });
  }

  function xongSlide() {
    var tiep = el("tt-tiep");
    if (TT.phat && tuChuyen() && tiep && !tiep.disabled) { bam("tt-tiep"); return; }
    var het = !tiep || tiep.disabled;
    TT.phat = false; TT.daBd = false; TT.ketThuc = het; veNut();
    chip(het ? "Em đã thuyết trình xong. Anh có thể hỏi thêm hoặc bấm Thuyết trình lại." : "Đã dừng. Bấm Bắt đầu thuyết trình để nghe tiếp.", "dung");
  }

  function docSlideHienTai() {
    TT.phat = true; TT.daBd = true; TT.ketThuc = false; veNut(); chip("Em đang thuyết trình…", "noi");
    var s = el("tt-loi-sau");
    noi(loiHienTai(), xongSlide, loiHien(), s ? s.textContent : "");
  }

  /* Câu trả lời cho câu hỏi: đọc to trên slide bổ sung rồi dừng; bấm Tiếp tục thì sang slide kế. */
  function docTraLoi(chu, hien) {
    TT.dangTraLoi = true; TT.phat = true; TT.daBd = true; TT.ketThuc = false; TT.sauTraLoi = false; veNut();
    noi(chu, xongTraLoi, hien);
  }
  function xongTraLoi() {
    TT.dangTraLoi = false; TT.phat = false; TT.daBd = true; TT.coTamDung = false; TT.sauTraLoi = true; veNut();
    chip("Em trả lời xong. Anh hỏi tiếp, hoặc bấm Tiếp tục để sang slide kế.", "dung");
  }
  /* Bắt đầu một câu hỏi: dừng đọc, tạm ngưng tạo giọng nền (để giọng trả lời được tạo trước) và mở khoá phát âm thanh ngay trong lúc bấm. */
  function batDauHoi(chu) {
    dung(); TT.phat = false; TT.daBd = false; TT.ketThuc = false; TT.sauTraLoi = false; TT.traLoi = null; TT.dangTraLoi = false;
    TT.maChuan++; TT.tong = 0; TT.xong = 0;
    moKhoa(TT.am || (TT.am = new Audio()));
    veNut(); yeuCau(chu); chip("Em đang tra số để trả lời…", "nghi"); phuDe("Tra xong em trả lời bằng giọng, kèm một slide bổ sung.");
  }
  function batDauBai(chu) {
    dung(); TT.phat = false; TT.daBd = false; TT.ketThuc = false; TT.sauTraLoi = false; TT.traLoi = null; TT.dangTraLoi = false;
    TT.moi = true; TT.maChuan++; TT.san = false; TT.dauSan = false; TT.tong = 0; TT.xong = 0; TT.loiChuan = ""; TT.loiTatCa = [];
    veNut(); chip("Em đang dựng slide…", "nghi"); yeuCau(chu || "Báo cáo toàn bộ chi nhánh"); phuDe("Slide hiện sau vài giây, sau đó em viết lời thuyết trình.");
  }
  function boTraLoi() { TT.traLoi = null; TT.dangTraLoi = false; TT.sauTraLoi = false; }

  /* Nút Bắt đầu thuyết trình / Tạm dừng / Tiếp tục (bấm là mở khoá phát âm thanh của trình duyệt). */
  function phatHoacDung() {
    if (!coBai()) { bam("tt-tao"); return; }
    if (dangViet()) { bao("Fox đang viết lời, chờ ít giây rồi bấm Bắt đầu."); return; }
    if (TT.phat) { tamDung(); return; }
    var a = TT.am || (TT.am = new Audio());
    if (TT.sauTraLoi) {       /* vừa trả lời xong: sang slide kế và đọc tiếp */
      var sau = el("tt-tiep");
      TT.sauTraLoi = false; dung(); moKhoa(a);       /* dung() gỡ việc "đọc xong" của câu trả lời, nếu không đoạn im lặng mở khoá sẽ gọi lại nó */
      if (sau && !sau.disabled) { TT.phat = true; TT.daBd = true; veNut(); bam("tt-tiep"); } else docSlideHienTai();
      return;
    }
    if (TT.daBd && TT.coTamDung) {
      TT.pause = false; TT.coTamDung = false; TT.phat = true; veNut(); chip("Em đang thuyết trình…", "noi");
      if (TT.cho) { var f = TT.cho; TT.cho = null; f(); }
      else if (a.paused && a.src && a.src.indexOf("data:") !== 0 && !a.ended) { var p = a.play(); if (p && p.catch) p.catch(function () { /* bỏ qua */ }); }
      return;
    }
    moKhoa(a);
    if (TT.ketThuc) {       /* thuyết trình lại từ slide đầu */
      var lui = el("tt-lui");
      if (lui && !lui.disabled) { TT.phat = true; TT.daBd = true; TT.ketThuc = false; veNut(); datGiaTri("tt-nhay", "1:" + Date.now()); return; }
    }
    docSlideHienTai();
  }

  /* ---- lệnh bằng giọng nói. `phanTich` là hàm thuần (có test bằng Node): chưa có bài thì mọi câu là YÊU CẦU tạo bài; có bài rồi thì câu ngắn khớp lệnh là lệnh, câu bắt đầu bằng
     "thuyết trình / báo cáo / tạo bài" là yêu cầu bài mới, còn lại là câu hỏi cho AI. */
  function phanTich(chu, coBaiRoi) {
    var n = boDau(chu), tu = n.split(/\s+/).length, m;
    if (!coBaiRoi) return { lenh: "tao", chu: chu };
    if (/^(thuyet trinh|bao cao|tao bai|lam bai|trinh bay)\b/.test(n) && tu >= 3) return { lenh: "tao", chu: chu };
    if (tu <= 7) {
      if ((m = n.match(/slide\s*(so\s*)?(\d+|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)/))) return { lenh: "slide", so: SO_CHU[m[2]] || parseInt(m[2], 10) };
      if (/^(tiep tuc|doc tiep|phat|bat dau)/.test(n)) return { lenh: "phat" };
      if (/^(dung|tam dung|nghi|im)/.test(n)) return { lenh: "dung" };
      if (/^(noi lai|doc lai|lai di)/.test(n)) return { lenh: "lai" };
      if (/^(tiep|slide tiep|sang tiep|qua tiep|tiep theo|next)/.test(n)) return { lenh: "tiep" };
      if (/^(lui|quay lai|slide truoc|truoc do|back)/.test(n)) return { lenh: "lui" };
    }
    return { lenh: "hoi", chu: chu };
  }

  function taoTuYeuCau(chu) { yeuCau(chu); datGiaTri("tt-yeu-cau", chu); setTimeout(function () { bam("tt-tao"); }, 80); }

  function xuLy(chu) {
    var l = phanTich(chu, coBai());
    if (l.lenh === "tao") taoTuYeuCau(l.chu);
    else if (l.lenh === "slide") { boTraLoi(); if (TT.daBd) { dung(); TT.phat = true; veNut(); } datGiaTri("tt-nhay", l.so + ":" + Date.now()); }
    else if (l.lenh === "phat") { if (!TT.phat) phatHoacDung(); }
    else if (l.lenh === "dung") tamDung();
    else if (l.lenh === "lai") { boTraLoi(); docSlideHienTai(); }
    else if (l.lenh === "tiep") { boTraLoi(); if (TT.daBd) { dung(); TT.phat = true; veNut(); } bam("tt-tiep"); }
    else if (l.lenh === "lui") { boTraLoi(); if (TT.daBd) { dung(); TT.phat = true; veNut(); } bam("tt-lui"); }
    else {
      datGiaTri("tt-cau-hoi", l.chu);
      setTimeout(function () { bam("tt-hoi"); }, 80);       /* bấm nút Hỏi sẽ gọi batDauHoi */
    }
  }

  function nghe() {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { bao("Trình duyệt này chưa hỗ trợ nghe giọng nói. Hãy dùng Chrome hoặc Edge."); return; }
    if (TT.dangNghe && TT.nghe) { TT.nghe.stop(); return; }
    tamDung();
    var r = new SR();
    r.lang = "vi-VN"; r.interimResults = false; r.maxAlternatives = 1;
    r.onresult = function (e) { var t = e.results[0][0].transcript; bao("Đã nghe: “" + t + "”"); xuLy(t); };
    r.onerror = function (e) { chip("Sẵn sàng", ""); bao(e.error === "not-allowed" ? "Trình duyệt chưa được cấp quyền dùng micro cho trang này." : "Chưa nghe rõ, bạn bấm mic và nói lại nhé."); };
    r.onend = function () { TT.dangNghe = false; veNut(); };
    TT.nghe = r; TT.dangNghe = true; veNut(); chip("Em đang nghe anh nói…", "nghe"); bao(coBai() ? "Đang nghe… hãy nói lệnh hoặc câu hỏi." : "Đang nghe… hãy nói yêu cầu, ví dụ “phân tích phòng IBB7”.");
    try { r.start(); } catch (e) { TT.dangNghe = false; veNut(); }
  }

  /* ---- sự kiện: bấm trên toàn trang (nút do Dash dựng lại nên gắn ở document) */
  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest("button") : null;
    if (!b || !b.id || b.id.indexOf("tt-") !== 0) return;
    if (b.id === "tt-phat" || b.id === "tt-phat2") phatHoacDung();
    else if (b.id === "tt-mic") nghe();
    else if (b.id === "tt-tao") { var y = el("tt-yeu-cau"); batDauBai(y && y.value); }
    else if (b.id === "tt-lui" || b.id === "tt-tiep") { if (e.isTrusted) { dung(); boTraLoi(); } }
    else if (b.id === "tt-hoi") { var q = el("tt-cau-hoi"); if (q && q.value.trim()) batDauHoi(q.value); }
    else if (b.id === "tt-toan-man") { var k = el("tt-khung"); if (k && k.requestFullscreen) k.requestFullscreen(); }
  }, true);

  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest(".tt-gv-nghe, .tt-gv-dung") : null;
    if (!b) return;
    var ten = b.getAttribute("data-giong");
    if (b.classList.contains("tt-gv-nghe")) ngheThu(ten, b); else datGiong(ten);
  });
  if (window.MutationObserver) new MutationObserver(function () {
    var viet = document.querySelector("#tt-slide .tt-slide.tt-cho-loi:not([data-ve])");
    if (viet) { viet.setAttribute("data-ve", "1"); veNut(); chip("Slide đã dựng xong. Em đang viết lời thuyết trình…", "nghi"); phuDe("Anh xem trước các slide trong lúc chờ."); }
    if (document.querySelector(".tt-gv:not([data-ve])")) {
      document.querySelectorAll(".tt-gv").forEach(function (g) { g.setAttribute("data-ve", "1"); });
      veGiong();
      if (TT.loiTatCa && TT.loiTatCa.length && !TT.phat && !TT.daBd) batDauChuanBi();      /* bảng giọng vừa đổi (vừa lưu mã) thì chuẩn bị lại theo giọng đang dùng */
    }
  }).observe(document.documentElement, { childList: true, subtree: true });

  document.addEventListener("keydown", function (e) {
    if (!el("tt-khung")) return;
    var o = e.target && e.target.tagName;
    if (o === "INPUT" || o === "TEXTAREA" || o === "SELECT") {
      if (e.key === "Enter" && e.target.id === "tt-cau-hoi" && e.target.value.trim()) { var h = el("tt-hoi"); if (h && !h.disabled) batDauHoi(e.target.value); }
      if (e.key === "Enter" && e.target.id === "tt-yeu-cau") batDauBai(e.target.value);
      return;
    }
    if (e.key === "ArrowRight") bam("tt-tiep");
    else if (e.key === "ArrowLeft") bam("tt-lui");
    else if (e.key === " ") { e.preventDefault(); phatHoacDung(); }
  });


  window.dash_clientside = Object.assign(window.dash_clientside || {}, {
    tt: {
      phanTich: phanTich,
      /* slide mới hiện ra: đang ở chế độ phát (hoặc vừa tạo bài xong) thì đọc luôn */
      /* lời đọc của cả bài (JSON) vừa về: bắt đầu tạo sẵn giọng */
      chuanBi: function (json) {
        var ds = [];
        try { ds = JSON.parse(json || "[]"); } catch (e) { ds = []; }
        TT.loiTatCa = ds;
        if (ds.length) batDauChuanBi();
        return window.dash_clientside.no_update;
      },
      noiSlide: function (chu) {
        veNut();
        if (TT.traLoi && chu) { TT.traLoi = null; docTraLoi(chu, loiHien()); }       /* slide bổ sung vừa hiện: đọc câu trả lời */
        else if (TT.phat && chu) { var s = el("tt-loi-sau"); chip("Em đang thuyết trình…", "noi"); noi(chu, xongSlide, loiHien(), s ? s.textContent : ""); }
        else if (chu) {
          phuDe(loiHien());
          if (TT.moi) { TT.moi = false; if (TT.tong > 0) chipChuan(); else chip("Bài thuyết trình đã dựng xong. Đang chuẩn bị giọng đọc…", "nghi"); }
        }
        return window.dash_clientside.no_update;
      },
      /* câu trả lời của AI về slide: LUÔN đọc to. Có slide bổ sung thì chờ slide đó hiện ra rồi đọc (noiSlide); không có thì đọc ngay. */
      noiTraLoi: function (du_lieu) {
        if (du_lieu && du_lieu.text) {
          if (du_lieu.slide) { TT.traLoi = du_lieu; chip("Em đang tạo giọng trả lời…", "nghi"); }
          else { docTraLoi(du_lieu.text, du_lieu.hien); if (TT.loiTatCa.length) batDauChuanBi(); }
        }
        return window.dash_clientside.no_update;
      }
    }
  });
})();
