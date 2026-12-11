/* =====================================================================
   Khung "AI Agent" của màn Chọn POP (/dithitruong): bấm nút thì terminal gõ từng bước, chờ máy chủ, rồi mới mở bài.
   CHỈ diễn kịch bản máy chủ gửi (số thật của POP) và kết quả thật; chữ luôn đi qua textContent. Dùng chung kiểu terminal của Đội AI (.ctr).
   ===================================================================== */
(function () {
    'use strict';
    var DAU = {tra: '$', dat: '✓', canh: '!', loi: '✕', ai: '⋯', chuyen: '→'};
    var CHO_TOI_DA = 150;               // giây; quá thì coi như máy chủ không trả lời
    var S = {};                         // trạng thái từng khung: "chon", "pop"
    var DA_CHAY = {};                   // danh sách POP đã chạy trong phiên này: quay lại thì hiện luôn, khỏi chạy lại

    function el(id) { return document.getElementById(id); }
    function tao(the, lop, chu) {
        var e = document.createElement(the);
        if (lop) e.className = lop;
        if (chu !== undefined) e.textContent = chu;
        return e;
    }
    function gio() { return new Date().toTimeString().slice(0, 8); }
    function nut(ma, chu, khoa) {
        var n = el('dtt-ag-' + ma + '-chay');
        if (n) { n.textContent = chu; n.disabled = khoa; }
    }
    /* chưa chạy thì chưa đưa POP ra (CEO 11/12/2026); chỉ giấu bằng CSS, bản đồ vẫn có kích thước để vẽ sẵn */
    function giau(co) {
        var v = el('dtt-vung-cp');
        if (v) v.classList.toggle('ag-giau', co);
    }
    function khoa(kb) { return JSON.stringify([kb.ten, kb.dong]); }
    function dung(ma) {
        var s = S[ma];
        if (s) { clearInterval(s.go); clearInterval(s.dem); }
    }

    function dungMan(s) {
        var goc = el('dtt-ag-' + s.kb.ma + '-man');
        goc.textContent = '';
        var vo = tao('div', 'ctr ag-ctr'), buoc = tao('div', 'ag-buoc'), man = tao('div', 'ctr-man'), dau = tao('div', 'man-dau');
        s.kb.buoc.forEach(function (b, i) { buoc.appendChild(tao('span', 'ag-b', (i + 1) + ' · ' + b)); });
        dau.appendChild(tao('i')); dau.appendChild(tao('i')); dau.appendChild(tao('i'));
        dau.appendChild(tao('span', 'man-ten', 'agent@ftel-thi-truong: ' + s.kb.lenh));
        s.than = tao('div', 'man-than');
        man.appendChild(dau); man.appendChild(s.than);
        vo.appendChild(buoc); vo.appendChild(man); goc.appendChild(vo);
        s.buoc = buoc.children;
    }
    function sangBuoc(s, i, xong) {
        Array.prototype.forEach.call(s.buoc, function (b, j) { b.className = 'ag-b' + (j < i || (xong && j === i) ? ' xong' : j === i ? ' dang' : ''); });
    }

    /* gõ lần lượt các dòng trong hàng đợi; hết hàng thì chờ máy chủ hoặc kết thúc */
    function chayHang(s) {
        var d = null, chu = '', vi = 0;
        s.go = setInterval(function () {
            if (!d) {
                var x = s.hang.shift();
                if (!x) {
                    clearInterval(s.go); s.go = null;
                    if (s.ket) ketThuc(s); else cho(s);
                    return;
                }
                sangBuoc(s, x[2]);
                d = tao('div', 'dong go ' + x[0]);
                d.appendChild(tao('span', 'd-gio', gio())); d.appendChild(tao('span', 'd-dau', DAU[x[0]] || '›')); d.appendChild(tao('span', 'd-chu', ''));
                s.than.appendChild(d); chu = x[1]; vi = 0;
            }
            vi += 3;
            d.lastChild.textContent = chu.slice(0, vi);
            s.than.scrollTop = s.than.scrollHeight;
            if (vi >= chu.length) { d.classList.remove('go'); d = null; }
        }, 24);
    }
    function cho(s) {
        var d = tao('div', 'dong cho'), t = tao('span', 'd-chu', s.kb.cho + '…'), giay = 0;
        d.appendChild(tao('i', 'd-quay')); d.appendChild(t);
        s.than.appendChild(d); s.than.scrollTop = s.than.scrollHeight; s.dong_cho = d;
        sangBuoc(s, 2);
        s.dem = setInterval(function () {
            giay += 1; t.textContent = s.kb.cho + '… ' + giay + 's';
            if (giay >= CHO_TOI_DA) { s.ket = {dong: [['loi', 'Máy chủ không trả lời. Bấm chạy lại.', 3]], loi: true}; xepKet(s); }
        }, 1000);
    }
    function xepKet(s) {
        clearInterval(s.dem);
        if (s.dong_cho) { s.dong_cho.remove(); s.dong_cho = null; }
        s.hang = s.hang.concat(s.ket.dong);
        if (!s.go) chayHang(s);
    }
    function ketThuc(s) {
        if (s.hang.length) { chayHang(s); return; }
        var khung = el('dtt-ag-' + s.kb.ma);
        sangBuoc(s, s.ket.loi ? 2 : 3, !s.ket.loi);
        nut(s.kb.ma, '↻ Chạy lại', false);
        if (!s.ket.loi && khung) khung.classList.remove('cho');
        if (s.kb.ma === 'chon') {
            giau(false);                                                    // AI lỗi vẫn đưa danh sách theo luật ra
            if (!s.ket.loi) DA_CHAY[khoa(s.kb)] = true;
        }
        s.xong = true;
    }

    function dat(kb, ma) {                  // máy chủ vẽ lại màn (đổi POP, phòng, khu): khung trở về nút bấm, bài cũ bị xoá cùng lúc
        dung(ma); delete S[ma];
        if (ma === 'chon') giau(Boolean(kb) && !DA_CHAY[khoa(kb)]);
        var khung = el('dtt-ag-' + ma);
        if (!khung) return;
        khung.classList.add('cho');
        el('dtt-ag-' + ma + '-man').textContent = '';
        nut(ma, '▶ Chạy AI Agent', false);
        el('dtt-ag-' + ma + '-ten').textContent = !kb ? '' : ma === 'pop' ? 'Quét toàn bộ số liệu của POP và lập kế hoạch cho phòng' : kb.ten;
        if (kb) S[ma] = {kb: kb, hang: [], go: null, ket: null, xong: false};
    }
    function chay(ma) {
        var s = S[ma];
        if (!s) return;
        dung(ma);
        s.hang = s.kb.dong.slice(); s.ket = null; s.xong = false; s.go = null; s.dong_cho = null;
        el('dtt-ag-' + ma).classList.add('cho');
        nut(ma, 'Đang chạy…', true);
        dungMan(s);
        chayHang(s);
    }
    function xong(x) {
        var s = x && S[x.ma];
        if (!s || s.xong || !s.than) return;
        s.ket = x;
        xepKet(s);
    }

    if (typeof module !== 'undefined' && module.exports) { module.exports = {dat: dat, chay: chay, xong: xong}; return; }
    var khong = function () { return window.dash_clientside.no_update; };
    window.dash_clientside = Object.assign(window.dash_clientside || {}, {
        dtt_ag: {
            datChon: function (kb) { dat(kb, 'chon'); return khong(); },
            datPop: function (kb) { dat(kb, 'pop'); return khong(); },
            chayChon: function (n) { if (n) chay('chon'); return khong(); },
            chayPop: function (n) { if (n) chay('pop'); return khong(); },
            xong: function (x) { xong(x); return khong(); }
        }
    });
})();
