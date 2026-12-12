# API giá gói cước Internet của fpt.vn (tài liệu bàn giao cho dev)

Đây là dịch vụ mà **chính website fpt.vn** gọi để hiện giá theo khu vực. Nó **không phải API chính thức được FPT công bố**: không có tài liệu, không có cam kết ổn định. Tài liệu này ghi lại những gì đã đo trực tiếp (22-23/10/2026) và các bẫy đã gặp. Trước khi đưa vào sản phẩm, nên hỏi FPT Telecom về quyền sử dụng và kênh API chính thức.

## 1. Cách gọi chung

- Địa chỉ gốc: `https://apis.fpt.vn/ecp/public`
- Phương thức: **POST**, nội dung JSON.
- Header: `Content-Type: application/json`, `Accept: */*`, `client-id: fptvn`
- Không cần đăng nhập, không cần khoá. (Trình duyệt gọi được vì máy chủ cho phép CORS từ `fpt.vn`; gọi từ máy chủ của bạn bằng urllib / requests / curl đều chạy.)
- Mọi phản hồi có dạng: `{"success": true, "error": null, "meta": {...}, "data": ...}`.
- Giá khác nhau **theo phường / xã**, nên luôn gửi mã tỉnh + mã phường (xem mục 2).

`client-id`: website dùng `fptvn`. Link của nhân viên kinh doanh (ví dụ `https://fpt.vn/sale/duynt121`) chuyển về trang chủ và đặt cookie `_ph_cid = fptvn-am`, nên website gửi `client-id: fptvn-am`. Đã so sánh hai giá trị này cho 74 gói Internet ở 2 phường: **giá, chính sách, phí hòa mạng giống hệt 74/74**. Dùng `fptvn` là đủ.

## 2. Danh sách tỉnh và phường (mã khu vực)

```bash
curl -s -X POST https://apis.fpt.vn/ecp/public/v1/locations/provinces/list \
  -H 'Content-Type: application/json' -H 'client-id: fptvn' \
  -d '{"address_level":"Level2"}'
# data: [{"id":511,"text":"Đà Nẵng"}, {"id":4,"text":"Hà Nội"}, ...]   (34 tỉnh / thành sau sáp nhập; Quảng Nam cũ nằm trong Đà Nẵng 511)

curl -s -X POST https://apis.fpt.vn/ecp/public/v1/locations/wards/list \
  -H 'Content-Type: application/json' -H 'client-id: fptvn' \
  -d '{"location_id":511,"address_level":"Level2"}'
# data: [{"id":1000009603,"text":"Phường An Hải"}, ...]   (94 phường / xã của Đà Nẵng)
```

Danh sách này ít đổi: nên nhớ tạm cả ngày.

## 3. Các gói đang bán ở một phường

```bash
curl -s -X POST https://apis.fpt.vn/ecp/public/v1.1/packages/list \
  -H 'Content-Type: application/json' -H 'client-id: fptvn' \
  -d '{"page_size":100,"location":{"province_id":511,"ward_id":1000009603}}'
```

`data` là mảng gói. Các trường cần dùng (đã rút gọn):

```json
{
  "id": 18, "type": "internet", "name": "Internet Meta F1", "code": "goi-meta-f1",
  "tagline": "Nhận Camera AI + Cloud 12T miễn phí",
  "card_description": "dòng 1\ndòng 2 ...",
  "price": {"billing_cycle": "month", "contract_length_months": 1, "price": 340000, "min_price": null, "max_price": null},
  "product_spec_characteristics": [{"name": "Tốc độ download (done)", "value": "1 Gbps"},
                                   {"name": "Tốc độ upload (done)", "value": "1 Gbps"},
                                   {"name": "Thiết bị kết nối", "value": "15"}]
}
```

- Lọc `type == "internet"` (cùng danh sách còn có camera, Smart TV, FPT Play, thiết bị...).
- **`price.price` ở đây là giá mỗi tháng** (đã gồm VAT). Ví dụ 22/10/2026: Gói Giga 195.000đ, Internet Sky 205.000đ (An Hải); Internet Meta F1 340.000đ ở An Hải nhưng 330.000đ ở Phường Quảng Phú.
- Số gói và giá thay đổi theo phường: có gói chỉ bán ở một số nơi.
- `code` là khoá dùng cho bước tiếp theo.

## 4. Chính sách chi tiết của một gói (trả trước, phí hòa mạng...)

```bash
curl -s -X POST https://apis.fpt.vn/ecp/public/v1.1/packages/get \
  -H 'Content-Type: application/json' -H 'client-id: fptvn' \
  -d '{"code":"goi-meta-f1","location":{"province_id":511,"ward_id":1000009603}}'
```

Trường quan trọng trong `data`:

- `product_offering_price[]`: **mỗi phần tử là một chính sách bán** (một hình thức thanh toán + một thời hạn):
  - `billing_type_name`: `"Trả sau"` (trả theo tháng, thời hạn 1) hoặc `"Trả trước"`
  - `contract_length_months`: 1, 3, 6, 13...
  - `summary.service_price.price`: **tổng tiền dịch vụ cho cả thời hạn**
  - `summary.fee_price.price`: **phí hòa mạng (phí lắp đặt Internet)**. Trùng với dòng `sku_name = "Phí lắp đặt Internet"` trong `sku_prices[]`
  - `summary.device_price.price`: tiền thiết bị đi kèm (có ở gói kèm camera)
  - `sale_platform_code`, `name`: mã và tên chính sách; `effective_from` / `effective_to`: hiệu lực, **giờ UTC** (vd `2026-12-30 17:00:00` nghĩa là hết ngày 30/12 giờ Việt Nam)
  - `status`: `"active"`
- `display_contents.promotion_contents[]`: dòng ưu đãi theo (thời hạn, hình thức): `contract_length_months`, `charge_type` (`tra-sau` / `tra-truoc`), `tag_line`.

Cách tính đã dùng (đối chiếu đúng với website):

| Cần | Cách tính |
|---|---|
| Giá một tháng | `price.price` từ **`packages/list`** |
| Bình quân một tháng khi trả trước | `service_price / contract_length_months` |
| Số tháng thực phải đóng | `service_price / giá một tháng` |
| Số tháng được tặng | `contract_length_months - số tháng thực phải đóng` (vd trả trước 13 tháng chỉ đóng 12, tặng 1) |
| Phí hòa mạng | `fee_price.price` của chính sách |
| Chính sách còn hiệu lực | `status` active và `effective_from <= bây giờ <= effective_to` (đổi UTC sang giờ Việt Nam) |

Phí hòa mạng mỗi gói đo được (22-23/10/2026, ổn định ở mọi phường): Gói Giga / Internet Sky / F-Game 300.000đ, Giga F1 / Sky F1 / Meta F1 500.000đ, Sky F2 / Meta F2 700.000đ, SpeedX2 / SpeedX10 / Lux 399.000đ, SpeedX2 Pro / SpeedX10 Pro 660.000đ. Gói doanh nghiệp (Biz) phí **khác theo cách thanh toán**, ví dụ Super300 Biz: trả theo tháng 1.000.000đ, trả trước 6 / 13 tháng 600.000đ.

## 5. Các bẫy đã gặp (đọc trước khi tích hợp)

1. **`packages/get` thỉnh thoảng trả thiếu** (khoảng 1 trong 5 lượt; cùng gói gọi lại lượt sau lại đủ): danh sách chính sách rỗng, hoặc mất dòng `fee_price`, hoặc lẫn một chính sách "Combo Cam / Combo Thể thao" không có `billing_type_name`. Cách xử lý đã dùng: bỏ chính sách không có `billing_type_name`; gọi lại tối đa 4 lần và lấy lượt đầy đủ nhất (có chính sách thật, mọi chính sách đều có `fee_price`, giá trả sau khớp giá tháng). Hết lượt mà vẫn thiếu thì hiện "chưa rõ phí", **đừng suy ra miễn phí khi thiếu số**.
2. **`price.price` trong `packages/get` KHÔNG phải giá tháng**: đó là giá theo thời hạn ngắn nhất của gói. Giá tháng phải lấy từ `packages/list`.
3. Giờ trong `effective_from` / `effective_to` là **UTC**.
4. Tốc độ phản hồi: `list` khoảng 0,2-0,3 giây, `get` khoảng 1-2 giây một lần. Gọi 8 luồng song song chạy ổn, không thấy bị chặn (không có kiểm tra giới hạn tần suất chính thức). Nên nhớ tạm kết quả theo (phường, gói) khoảng 15 phút và đừng quét hàng loạt thường xuyên.
5. Đôi khi bắt tay SSL hết giờ khi gọi dồn: nên đặt timeout 15 giây và thử lại.

## 6. Phân loại gói theo nhóm của website (Internet cá nhân, gia đình, Wifi 7...)

API **không** có trường phân nhóm. Website đọc danh sách từng nhóm từ cấu hình nội dung nằm trong **HTML của trang** (dữ liệu RSC của Next.js, dấu nháy bị escape thành `\"`; thay `\"` thành `"` rồi đọc):

- Trang `https://fpt.vn/vi`, 5 tab (`"type":"tab"`, mỗi tab có `"items":[{"package_id":..,"product_code":"..."}]`): `internet-ca-nhan-trang-chu`, `internet-gia-dinh-trang-chu`, `wifi-7-trang-chu`, `internet-game-thu-trang-chu`, `combo-internet-camera-trang-internet`.
- Trang `https://fpt.vn/internet/doanh-nghiep`, khối `spdv-internet-doanh-nghiep`.
- Trang `https://fpt.vn/internet/ca-nhan`, khối `spdv-internet-truyen-hinh` (Combo Internet + V.VIP).
- `product_code` của website **trùng chuỗi `code`** của API. Một gói có thể nằm ở nhiều nhóm; gói không nằm trong nhóm nào thì xếp "Gói khác"; gói website liệt kê mà phường đó không bán thì bỏ qua.
- Ví dụ ở Phường An Hải, khớp với trang chủ: Internet cá nhân 4 gói (Giga, Sky, Sky F1, Sky F2), Internet gia đình 3 (Sky F1, Sky F2, Meta F1), Wifi 7 3, game thủ 1 (F-Game), Combo Internet Camera 4.
- Cấu hình này có thể đổi bất kỳ lúc nào: nên nhớ tạm vài giờ và có danh sách dự phòng.

## 7. Ví dụ Python tối thiểu

```python
import json, urllib.request

GOC = "https://apis.fpt.vn/ecp/public"

def goi(duong, noi_dung):
    req = urllib.request.Request(
        GOC + duong, data=json.dumps(noi_dung).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "*/*", "client-id": "fptvn"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]

vi_tri = {"province_id": 511, "ward_id": 1000009603}                      # Đà Nẵng, Phường An Hải
ds = goi("/v1.1/packages/list", {"page_size": 100, "location": vi_tri})
for g in (x for x in ds if x["type"] == "internet"):
    print(g["code"], g["name"], g["price"]["price"])

ct = goi("/v1.1/packages/get", {"code": "goi-meta-f1", "location": vi_tri})
for cs in ct["product_offering_price"]:
    if not cs.get("billing_type_name"):
        continue                                                            # bỏ dòng chính sách lẫn vào (xem bẫy 1)
    sm = cs["summary"]
    print(cs["billing_type_name"], cs["contract_length_months"], "tháng",
          "tổng", sm["service_price"]["price"], "phí hòa mạng", (sm.get("fee_price") or {}).get("price"))
```

Cài đặt tham khảo đang chạy thật (có xử lý đủ các bẫy trên): `app/gia_fpt.py` và `app/gia_fpt_nhom.py` trong dự án FTEL.

## 8. Lưu ý trước khi đưa vào sản phẩm

- Dịch vụ không chính thức: FPT có thể đổi đường dẫn, cách trả lời hoặc chặn bất kỳ lúc nào. Cần xử lý lỗi dịu dàng (giữ bản giá lần trước, báo "chưa lấy được giá").
- Giá là **giá niêm yết trên website, đã gồm VAT**, không phải chính sách bán riêng ngoài website hay giá hợp đồng cuối cùng.
- Nên xin FPT Telecom xác nhận bằng văn bản quyền dùng dữ liệu giá này trong app của bên thứ ba, hoặc xin API chính thức.
