/* =====================================================================
   Đội AI thị trường: "phòng điều hành" của bảy tác nhân (nhân vật, terminal gõ chữ, băng chuyền giao việc).
   CHỈ diễn lại nhật ký THẬT máy chủ gửi về (dcc.Store "dtt-ai-du-lieu"): không tự bịa dòng nào. Lượt đang chạy thì
   dòng về tới đâu gõ tới đó; lượt đã xong, tạm dừng hay dừng hẳn thì hiện ngay (xong rồi bấm "Phát lại" để xem lại). Chữ từ dữ liệu luôn đi qua textContent.
   Số hiệu tác nhân (1..7) theo máy chủ; thứ tự bàn theo `thu_tu` máy chủ gửi, nên các mảng MAU, MA, HINH xếp theo SỐ HIỆU.
   ===================================================================== */
(function () {
    'use strict';
    const MAU = ['#2dd4bf', '#fb923c', '#a78bfa', '#38bdf8', '#a3e635', '#facc15', '#f472b6'];
    const MA = ['thu-so-lieu', 'lap-phuong-an', 'phan-bien', 'dieu-phoi', 'hoc-bai-hoc', 'kiem-du-lieu', 'rui-ro'];
    const THU_TU = [1, 6, 5, 2, 3, 7, 4];
    const DAU = {tra: '$', dat: '✓', canh: '!', loi: '✕', ai: '⋯', chuyen: '→', '': '›'};
    const HINH = [
        '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>',
        '<path d="M4 20l4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10zM14 7l3 3"/>',
        '<path d="M12 3l7 3v5c0 5-3 8.5-7 10-4-1.5-7-5-7-10V6zM9 12l2.2 2.2L15.5 10"/>',
        '<path d="M4 12l16-8-6 16-3-6.5zM11 13.5L20 4"/>',
        '<path d="M12 6c-2-1.6-4.8-2-8-1.5v13c3.2-.5 6 .1 8 1.7 2-1.6 4.8-2.200 8-1.700v-13c-3.200-.5-6-.1-8 1.5zM12 6v13"/>',
        '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M8 10.500l1.800 1.800L13.500 9"/>',
        '<path d="M12 4l9 15H3zM12 10v4M12 16.500v.5"/>',
    ];
    const IT_CHUYEN_DONG = typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /** Tác nhân nào đang làm và trạng thái từng bàn (xếp theo thứ tự làm việc), theo vị trí `da` đã diễn tới chứ không theo trạng thái cuối ở máy chủ. */
    function tinhBan(d, da) {
        const nk = d.nk || [];
        const tt = d.thu_tu || THU_TU;
        const dienTiep = Boolean(d.id) && d.tt !== 'tam_dung' && d.tt !== 'dung' && (da < nk.length || d.tt === 'chay');
        if (!d.id) { return {dang: 0, ban: tt.map(() => 'cho'), dienTiep: false}; }
        if (!dienTiep) {
            const ban = tt.map(i => {
                const o = (d.tac_nhan || {})[i];
                if (!o) { return 'chua'; }                                         // lượt chạy từ trước khi có tác nhân này
                if (o.tt !== 'dang') { return o.tt; }
                return d.tt === 'loi' ? 'loi' : d.tt === 'tam_dung' || d.tt === 'dung' ? 'tam' : 'dang';
            });
            return {dang: 0, ban: ban, dienTiep: false};
        }
        const dang = da < nk.length ? nk[da][1] : (nk.length ? nk[nk.length - 1][1] : tt[0]);
        const gap = new Set(nk.slice(0, da).map(x => x[1]));
        const ban = tt.map((i, vi) => (d.tt !== 'chay' && !(d.tac_nhan || {})[i]) ? 'chua' : i === dang ? 'dang' : (gap.has(i) && vi < tt.indexOf(dang)) ? 'xong' : 'cho');
        return {dang: dang, ban: ban, dienTiep: true};
    }

    if (typeof module !== 'undefined') { module.exports = {tinhBan}; return; }                 // để kiểm thử bằng Node

    const s = {d: null, lan: null, da: 0, vi: 0, xem: null, che: false, hen: null, ve: '', dong: null, truoc: 0, nhanLuc: 0};
    const el = id => document.getElementById(id);
    const thuTu = () => (s.d && s.d.thu_tu) || THU_TU;
    const soBan = n => thuTu().indexOf(n) + 1;                       // số hiện trên màn hình = vị trí trong dây chuyền
    const phanTram = vi => vi * 100 / (thuTu().length - 1) + '%';

    function tao(the, lop, chu) {
        const e = document.createElement(the);
        if (lop) { e.className = lop; }
        if (chu !== undefined) { e.textContent = chu; }
        return e;
    }

    function robot() {
        return '<svg class="ctr-robot" viewBox="0 0 160 160" aria-hidden="true">' +
            '<circle class="vong-ngoai" cx="80" cy="80" r="72"/><circle class="vong-trong" cx="80" cy="80" r="60"/>' +
            '<g class="than-may"><path class="net" d="M80 38V26"/><circle class="ang-ten" cx="80" cy="22" r="5"/>' +
            '<rect class="vo" x="50" y="38" width="60" height="44" rx="14"/><rect class="kinh" x="57" y="48" width="46" height="22" rx="11"/>' +
            '<circle class="mat" cx="70" cy="59" r="5"/><circle class="mat" cx="90" cy="59" r="5"/><rect class="quet" x="60" y="50" width="4" height="18" rx="2"/>' +
            '<rect class="vo" x="58" y="88" width="44" height="34" rx="11"/><circle class="loi-nang" cx="80" cy="105" r="8"/>' +
            '<rect class="vo tay-trai" x="40" y="92" width="12" height="26" rx="6"/><rect class="vo tay-phai" x="108" y="92" width="12" height="26" rx="6"/></g>' +
            '<ellipse class="bong" cx="80" cy="136" rx="34" ry="5"/></svg>';
    }

    function dungKhung(goc) {
        goc.innerHTML = '<div class="ctr">' +
            '<div class="ctr-dau"><span class="ctr-ten">Phòng điều hành AI</span><span class="ctr-tt"><i></i><b></b></span><span class="ctr-gio"></span>' +
            '<button type="button" class="ctr-nut"></button></div>' +
            '<div class="ctr-giua"><div class="ctr-nv">' + robot() + '<div class="ctr-nv-chu"><b class="nv-ten"></b><span class="nv-lam"></span><span class="nv-tt"></span><strong class="nv-so"></strong></div></div>' +
            '<div class="ctr-man"><div class="man-dau"><i></i><i></i><i></i><span class="man-ten"></span><button type="button" class="man-doi"></button><span class="man-dem"></span></div>' +
            '<div class="man-than" role="log"></div><div class="man-tien"><i></i></div></div></div>' +
            '<div class="ctr-day"><div class="day-ray"><i class="ray-day"></i><i class="ray-goi"></i></div><div class="day-ban"></div></div>' +
            '<div class="ctr-chan"></div></div>';
        const day = goc.querySelector('.day-ban');
        for (const i of thuTu()) {
            const b = tao('button', 'ban');
            b.type = 'button';
            b.dataset.i = i;
            b.style.setProperty('--mau', MAU[i - 1]);
            b.innerHTML = '<span class="ban-hinh"><svg viewBox="0 0 24 24">' + HINH[i - 1] + '</svg><em>✓</em></span><b></b><span class="ban-so"></span><small></small>';
            b.addEventListener('click', () => { s.xem = s.xem === i ? null : i; s.ve = ''; ve(); });
            day.appendChild(b);
        }
        goc.querySelector('.ctr-nut').addEventListener('click', () => {
            const het = s.d.nk.length;
            if (tinhBan(s.d, s.da).dienTiep && s.da < het) { s.da = het; s.che = false; } else { s.da = 0; s.che = true; }
            s.vi = 0; s.xem = null; s.ve = ''; ve(); lenLich(0);
        });
        goc.querySelector('.man-doi').addEventListener('click', () => { s.xem = s.xem === 'tat' ? null : 'tat'; s.ve = ''; ve(); });
        s.ve = '';
        s.truoc = 0;
    }

    function motDong(x, caDoi) {
        const [gio, n, muc, chu] = x;
        const d = tao('div', 'dong ' + muc);
        d.style.setProperty('--mau', MAU[n - 1]);
        d.appendChild(tao('span', 'd-gio', gio));
        if (caDoi) { d.appendChild(tao('span', 'd-ai', '0' + soBan(n))); }
        d.appendChild(tao('span', 'd-dau', DAU[muc] || DAU['']));
        d.appendChild(tao('span', 'd-chu', chu));
        return d;
    }

    /** Dựng lại hoặc nối thêm các dòng của màn hình đang xem; dòng đang gõ nằm cuối, có con trỏ nháy. */
    function veMan(goc, xem, b) {
        const than = goc.querySelector('.man-than');
        const nk = s.d.nk;
        const hop = x => xem === 'tat' || x[1] === xem;
        const khoa = s.lan + '|' + xem;
        if (s.ve !== khoa) { than.textContent = ''; s.ve = khoa; s.dong = {het: 0}; }
        than.querySelectorAll('.cho, .go, .san-sang').forEach(e => e.remove());
        if (s.dong.het > s.da) { than.textContent = ''; s.dong.het = 0; }
        for (; s.dong.het < s.da; s.dong.het++) {
            if (hop(nk[s.dong.het])) { than.appendChild(motDong(nk[s.dong.het], xem === 'tat')); }
        }
        if (s.da < nk.length && hop(nk[s.da])) {
            const x = nk[s.da];
            const d = motDong([x[0], x[1], x[2], x[3].slice(0, s.vi)], xem === 'tat');
            d.classList.add('go');
            than.appendChild(d);
        } else if (s.d.tt === 'chay' && s.da >= nk.length) {
            const d = tao('div', 'dong cho');
            const giay = Math.floor((Date.now() - s.nhanLuc) / 1000);
            d.appendChild(tao('span', 'd-quay'));
            d.appendChild(tao('span', 'd-chu', (nk.length && nk[nk.length - 1][2] === 'ai' ? 'AI đang suy nghĩ' : 'Đang xử lý') + ' · ' + giay + ' giây'));
            than.appendChild(d);
        }
        if (!than.firstChild || (!b.dienTiep && s.d.id)) {
            const d = tao('div', 'dong san-sang');
            d.appendChild(tao('span', 'd-dau', '$'));
            d.appendChild(tao('span', 'd-chu', !s.d.id ? 'Sẵn sàng. Bấm “Cho đội AI chạy” để bắt đầu.' : than.firstChild ? '' : 'Tác nhân này chưa làm gì trong lượt này.'));
            than.appendChild(d);
        }
        than.scrollTop = than.scrollHeight;
    }

    function veNhanVat(goc, xem, b) {
        const nv = goc.querySelector('.ctr-nv');
        const n = typeof xem === 'number' ? xem : 0;
        const chung = s.d.tt === 'loi' ? 'loi' : s.d.tt === 'tam_dung' || s.d.tt === 'dung' ? 'tam' : 'xong';
        const tt = n ? b.ban[soBan(n) - 1] : !s.d.id ? 'cho' : b.dienTiep ? 'dang' : chung;
        const so = ((s.d.tac_nhan || {})[n || 2] || {}).chu || '';
        nv.dataset.tt = tt;
        nv.style.setProperty('--mau', n ? MAU[n - 1] : '#fb923c');
        goc.querySelector('.nv-ten').textContent = n ? s.d.ten[n] : 'Đội AI thị trường';
        goc.querySelector('.nv-lam').textContent = n ? s.d.lam[n] : 'Bảy tác nhân làm nối tiếp nhau';
        goc.querySelector('.nv-tt').textContent = {dang: 'Đang làm việc', xong: 'Xong', cho: 'Chờ tới lượt', loi: 'Gặp lỗi', chua: 'Chưa chạy', tam: s.d.tt === 'dung' ? 'Đã dừng' : 'Tạm dừng'}[tt];
        goc.querySelector('.nv-so').textContent = tt === 'dang' ? '' : (tt === 'xong' || tt === 'chua') && s.d.id ? so : '';
    }

    function veBan(goc, xem, b) {
        let xaNhat = 0;
        goc.querySelectorAll('.ban').forEach(e => {
            const i = Number(e.dataset.i);
            const tt = b.ban[soBan(i) - 1];
            const chu = ((s.d.tac_nhan || {})[i] || {}).chu || '';
            e.dataset.tt = tt;
            e.classList.toggle('chon', xem === i);
            e.querySelector('b').textContent = (s.d.ten || {})[i] || '';
            e.querySelector('.ban-so').textContent = tt === 'xong' || tt === 'chua' ? chu : '';
            e.querySelector('small').textContent = {dang: 'Đang làm', xong: 'Xong', cho: 'Chờ', loi: 'Lỗi', chua: 'Chưa chạy', tam: 'Đang dừng'}[tt];
            if (tt === 'xong' || tt === 'dang' || tt === 'tam') { xaNhat = Math.max(xaNhat, soBan(i) - 1); }
        });
        goc.querySelector('.ray-day').style.width = phanTram(xaNhat);
        if (b.dang && s.truoc && b.dang !== s.truoc) {                    // gói dữ liệu chạy giữa hai bàn; màu cam khi bị trả ngược về
            const goi = goc.querySelector('.ray-goi');
            goi.className = 'ray-goi';
            goi.style.transition = 'none';
            goi.style.left = phanTram(soBan(s.truoc) - 1);
            void goi.offsetWidth;
            goi.style.transition = '';
            goi.classList.add('bay');
            if (soBan(b.dang) < soBan(s.truoc)) { goi.classList.add('nguoc'); }
            goi.style.left = phanTram(soBan(b.dang) - 1);
        }
        if (b.dang) { s.truoc = b.dang; }
    }

    function veDau(goc, b) {
        const phat = b.dienTiep && s.d.tt !== 'chay';
        const tt = !s.d.id ? 'cho' : s.d.tt === 'chay' ? 'chay' : phat ? 'phat' : s.d.tt;
        const nhan = goc.querySelector('.ctr-tt');
        nhan.dataset.tt = tt;
        nhan.querySelector('b').textContent = {cho: 'Sẵn sàng', chay: 'Đang chạy trực tiếp', phat: 'Đang phát nhật ký', xong: 'Hoàn tất', loi: 'Bị lỗi', tam_dung: 'Đang tạm dừng', dung: 'Đã dừng'}[tt];
        const giay = s.d.tt === 'chay' ? s.d.giay + Math.floor((Date.now() - s.nhanLuc) / 1000) : s.d.giay;
        const dh = String(Math.floor(giay / 60)).padStart(2, '0') + ':' + String(giay % 60).padStart(2, '0');
        goc.querySelector('.ctr-gio').textContent = s.d.id ? ['Lượt #' + s.d.id, s.d.gio, 'chạy ' + dh, s.d.chi_phi ? s.d.chi_phi + ' USD' : ''].filter(Boolean).join(' · ') : '';
        const nut = goc.querySelector('.ctr-nut');
        nut.hidden = !s.d.id || !s.d.nk.length || s.d.tt === 'tam_dung' || (s.d.tt === 'chay' && s.da >= s.d.nk.length);
        nut.textContent = b.dienTiep && s.da < s.d.nk.length ? 'Bỏ qua hiệu ứng' : 'Phát lại';
        goc.querySelector('.ctr-chan').textContent = s.che ? 'Phương án hiện ra khi đội làm xong.' : 'Bấm vào một tác nhân để xem màn hình riêng của nó.';
    }

    function ve() {
        const noi = el('dtt-ai-san');
        if (!noi || !s.d) { return; }
        if (!noi.firstChild) { dungKhung(noi); }
        const b = tinhBan(s.d, s.da);
        const xem = s.xem !== null ? s.xem : b.dang || 'tat';
        if (!b.dienTiep) { s.che = false; }
        veDau(noi, b);
        veNhanVat(noi, xem, b);
        veMan(noi, xem, b);
        veBan(noi, xem, b);
        noi.querySelector('.man-ten').textContent = xem === 'tat' ? 'doi-ai · nhật ký cả đội' : 'agent-0' + soBan(xem) + ' · ' + MA[xem - 1];
        const doi = noi.querySelector('.man-doi');
        doi.textContent = s.xem === 'tat' ? 'Theo tác nhân đang làm' : 'Xem cả đội';
        doi.style.visibility = xem === 'tat' && !b.dienTiep ? 'hidden' : '';      // xong rồi và đang xem cả đội thì không còn gì để đổi
        noi.querySelector('.man-dem').textContent = Math.min(s.da, s.d.nk.length) + ' / ' + s.d.nk.length + ' dòng';
        noi.querySelector('.man-tien i').style.width = (s.d.nk.length ? s.da * 100 / s.d.nk.length : 0) + '%';
        const vung = el('dtt-vung-ai');
        if (vung) { if (s.che) { vung.dataset.phat = '1'; } else { delete vung.dataset.phat; } }
    }

    function lenLich(cho) {
        clearTimeout(s.hen);
        s.hen = setTimeout(nhip, cho);
    }

    /** Một nhịp: gõ thêm vài chữ của dòng kế tiếp; hết dòng thì (nếu lượt còn chạy) đếm giây chờ. */
    function nhip() {
        if (!el('dtt-ai-san') || !s.d) { return; }
        const nk = s.d.nk;
        let cho = 1000;
        if (s.da < nk.length) {
            const con = nk.length - s.da;
            const chu = nk[s.da][3];
            s.vi += IT_CHUYEN_DONG ? chu.length : Math.max(2, Math.ceil(chu.length / 22)) * (con > 30 ? 3 : con > 12 ? 2 : 1);
            if (s.vi >= chu.length) {
                const muc = nk[s.da][2];
                s.da += 1;
                s.vi = 0;
                cho = IT_CHUYEN_DONG ? 0 : muc === 'chuyen' ? 650 : con > 30 ? 60 : 170;
            } else {
                cho = 24;
            }
        } else if (s.d.tt !== 'chay') {
            ve();
            return;
        }
        ve();
        lenLich(cho);
    }

    function nhan(d) {
        if (!d) { return; }
        const lanDau = s.lan === null;
        const moi = s.lan !== d.id;
        s.d = d;
        s.nhanLuc = Date.now();
        if (d.tt === 'tam_dung' || d.tt === 'dung') { s.da = d.nk.length; s.vi = 0; s.che = false; }      // dừng là dừng: hiện đúng chỗ đã làm tới
        if (moi) {
            const dien = d.id && (d.tt === 'chay' || !lanDau);            // mở trang thấy lượt cũ thì không diễn lại
            s.lan = d.id;
            s.da = dien ? 0 : d.nk.length;
            s.vi = 0; s.xem = null; s.ve = ''; s.truoc = 0;
            s.che = Boolean(dien);
        }
        s.da = d.tt === 'tam_dung' || d.tt === 'dung' ? d.nk.length : Math.min(s.da, d.nk.length);
        setTimeout(() => { ve(); lenLich(0); }, 0);
    }

    window.dash_clientside = window.dash_clientside || {};
    window.dash_clientside.doiAi = {nhan: d => { nhan(d); return window.dash_clientside.no_update; }};
})();
