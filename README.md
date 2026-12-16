# Trạm giám sát nhiệt độ và độ ẩm trên Raspberry Pi 3B

Pi đọc cảm biến SHT31-D mỗi 10 giây, ghi mẫu vào SQLite và chuyển dữ liệu qua MQTT đến Ubuntu. Khi đường truyền gián đoạn, Pi tiếp tục đo. Khi máy nhận hoạt động trở lại, Pi gửi lần lượt những mẫu còn thiếu xác nhận.

**Kết quả trên phần cứng thật** · 81/81 mẫu khớp giữa hai cơ sở dữ liệu trong khoảng ID 1–81. Trong phép thử khởi động lại riêng, cả 14 mẫu chờ từ ID 112 đến 125 được giữ lại và nhận xác nhận sau khi mở lại ứng dụng nhận.

[Hướng dẫn cài đặt](SETUP.md) · [Kết quả và cách kiểm thử](TESTS.md) · [Theo dõi một mẫu trong mã nguồn](CODE.md)

## Dashboard và lịch sử đo

![Biểu đồ nhiệt độ và độ ẩm trong 15 phút trên Raspberry Pi 3B](./image(20261216-134425).webp)

Lúc 20:44:08, dashboard hiển thị 22,44 °C và 75,03 %RH. Hai giá trị này khớp với mẫu 223 trong bảng bên dưới. Mẫu 224 được ghi sau 10 giây.

<details>
<summary>Xem bảng số đo từ ID 219 đến 224</summary>

![Bảng sáu mẫu nhiệt độ và độ ẩm, cách nhau 10 giây](./image(20261216-134436).webp)

</details>

## Ví dụ cảnh báo trên dashboard

![Cảnh báo khi nhiệt độ vượt 20 °C và độ ẩm vượt 70 %RH](./image(20261216-134851).webp)

Ở lần kiểm thử lúc 20:48:38 ngày 16/12/2026 (UTC+7), trình duyệt hiển thị hai cảnh báo cùng lúc. Các ngưỡng dưới đây được đặt tạm để kiểm tra giao diện.

| Đại lượng | Số đo mới nhất | Ngưỡng thử | Mức vượt |
|---|---:|---:|---:|
| Nhiệt độ | 22,40 °C | 20 °C | 2,40 °C |
| Độ ẩm tương đối | 74,64 %RH | 70 %RH | 4,64 điểm phần trăm |

## Một mẫu đi qua hệ thống như thế nào?

```mermaid
sequenceDiagram
    participant P as Pi 3B
    participant B as Mosquitto
    participant U as Ubuntu
    P->>P: Đọc SHT31, kiểm tra CRC, lưu SQLite
    P->>B: Mẫu có stream và id
    B->>U: Chuyển mẫu
    U->>U: Ghi SQLite và commit
    U->>B: ACK cho stream và id
    B->>P: Chuyển ACK
    P->>P: Đặt acked = 1
```

Nếu laptop đã lưu mẫu nhưng ACK bị mất, Pi sẽ gửi lại. Khóa chính `(stream, id)` giúp máy nhận nhận ra mẫu cũ. Máy nhận kiểm tra thời gian, nhiệt độ và độ ẩm đã lưu trước khi gửi lại ACK. Nếu cùng khóa nhưng khác nội dung, ứng dụng báo lỗi và giữ mẫu ở trạng thái chờ để kiểm tra.

- Dữ liệu đi qua topic `lab/pi01/v2/data`. Xác nhận ứng dụng đi qua `lab/pi01/v2/ack`. Cả hai sử dụng MQTT QoS 1.
- Mã `stream` được tạo một lần cho mỗi cơ sở dữ liệu của Pi và giữ qua lần khởi động lại. Khi tạo cơ sở dữ liệu mới, cùng ID có thể được dùng lại trong luồng khác.
- Dashboard đọc SQLite trên Ubuntu ở chế độ chỉ đọc, làm mới mỗi 3 giây và hiển thị giờ Việt Nam. Biểu đồ có ba khung thời gian, thống kê thấp nhất, trung bình và cao nhất. Người dùng có thể tra cứu tối đa 200 ID liên tiếp.

## Chạy thử trên Ubuntu

Ở thư mục gốc của dự án, chạy bộ kiểm thử bằng Python 3. Các bài thử dùng hai cơ sở dữ liệu tạm và mô phỏng việc chuyển mẫu.

```bash
python3 -m unittest -v test_delivery
```

Nếu đã có `receiver.db` do ứng dụng nhận tạo, mở dashboard bằng lệnh dưới. Có thể thay tên file bằng đường dẫn đến cơ sở dữ liệu đang dùng.

```bash
python3 dashboard.py --db receiver.db
```

Mở [dashboard cục bộ](http://127.0.0.1:8000) trên Ubuntu. Nút **Ngưỡng cảnh báo** đặt giới hạn trong trình duyệt. Mặc định là 30 °C và 80 %RH. Khi có nhiều nguồn, trang chọn nguồn vừa ghi gần nhất. Dùng `--stream` kèm mã đầy đủ để cố định nguồn.

## Các thành phần

| Tệp | Vai trò |
|---|---|
| [sht31.c](sht31.c), [Makefile](Makefile) | Đọc 6 byte qua I²C, kiểm tra hai mã CRC-8 rồi chuyển thành °C và %RH. |
| [sampler.py](sampler.py) | Gọi chương trình C, ghi thời gian UTC và giá trị vào SQLite trên Pi. |
| [station.py](station.py) | Quản lý hàng đợi, truyền MQTT, lưu mẫu và xử lý ACK. |
| [tram-iot@.service](tram-iot@.service), [install-pi.sh](install-pi.sh) | Cài và quản lý ba tiến trình sample, forward và ack trên Pi. |
| [dashboard.py](dashboard.py) | Phục vụ trang web cục bộ và dữ liệu biểu đồ bằng thư viện chuẩn Python. |
| [compare.py](compare.py), [test_delivery.py](test_delivery.py) | Đối chiếu SQLite ở hai đầu và kiểm thử logic gửi lại. |

## Phạm vi triển khai

Mô hình thực hành gồm một trạm, một ứng dụng nhận và một broker trên mạng LAN tin cậy. MQTT dùng cổng 1883 với mật khẩu, truyền dữ liệu dạng rõ. Pi gửi lần lượt từng mẫu và giữ lịch sử trên thẻ sau khi có ACK. Máy nhận lưu một dòng cho mỗi khóa, dù bản tin MQTT có thể được truyền nhiều lần. Kết quả kiểm thử bên trên áp dụng cho các khoảng ID đã đo.
