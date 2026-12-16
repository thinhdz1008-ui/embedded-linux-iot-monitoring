# Kiểm thử truyền và phục hồi dữ liệu

## Kết quả đã ghi nhận trên Pi 3B và Ubuntu

Các số liệu dưới đây được tổng hợp từ màn hình terminal và dashboard trong buổi thử ngày 16/12/2026. Mỗi dòng trong bảng dùng một phép đo riêng.

| Phép thử | Dữ liệu quan sát | Kết quả |
|---|---|---|
| Đối chiếu sau bài thử ngắt Wi-Fi | Chạy compare.py với ID 1–81 | Pi có 81 mẫu, Ubuntu có 81 ID duy nhất. Danh sách ID thiếu, ID dư và ID sai nội dung đều trống. Khoảng cách lớn nhất giữa hai lần đo là 10,0 giây. |
| Reboot khi ứng dụng nhận đang dừng | ID 112–125, từ 13:25:10 đến 13:27:20 UTC | Cả 14 mẫu có acked=0 trước và sau reboot. Sau khi chạy lại ứng dụng nhận, 14/14 mẫu chuyển sang acked=1. Ba dịch vụ trên Pi hiện active. |
| Đọc dashboard | Khoảng xem 15 phút, kết thúc lúc 20:44:08 UTC+7 | 89 mẫu, nhiệt độ 21,86–22,58 °C, độ ẩm 74,38–78,04 %RH. |
| Kiểm tra cập nhật | ID 223 lúc 20:44:08 và ID 224 lúc 20:44:18 UTC+7 | Nhiệt độ lần lượt 22,44 và 22,47 °C. Cả hai mẫu có độ ẩm 75,03 %RH. |
| Cảnh báo trên trình duyệt | 20:48:38 UTC+7, 16/12/2026. Mẫu mới nhất có nhiệt độ 22,40 °C và độ ẩm 74,64 %RH. | Khi đặt ngưỡng thử 20 °C và 70 %RH, trang hiển thị đồng thời cảnh báo nhiệt độ và độ ẩm. Mức vượt lần lượt là 2,40 °C và 4,64 điểm phần trăm. |

Khoảng ID 1–81 bao gồm cả thời gian trước và sau khi ngắt mạng. Phép đối chiếu đo số hàng duy nhất và nội dung đã lưu. Để đo số lần truyền lại qua MQTT cần ghi riêng log của các bản tin. Khoảng ID 112–125 thuộc phép thử khởi động lại có chủ đích bằng lệnh reboot.

## Chạy lại phép đối chiếu

1. Ghi lại ID đầu và cuối của khoảng cần kiểm tra. Chờ Pi nhận ACK cho ID cuối. Nếu ghi hình, giữ cửa sổ hiển thị số ID đang chờ ở phía Pi.
2. Trên Pi, tạo một bản sao SQLite nhất quán. Dùng tên khác cho mỗi lần cần lưu bằng chứng.

```bash
sudo sqlite3 -readonly /var/lib/tram-iot/station.db ".backup '$HOME/edge-snapshot.db'"
sudo chown "$USER" "$HOME/edge-snapshot.db"
```

3. Trong thư mục mã nguồn trên Ubuntu, thay địa chỉ Pi, đường dẫn máy nhận và hai ID bằng dữ liệu thực tế.

```bash
scp pi@raspberrypi.local:~/edge-snapshot.db .
python3 compare.py edge-snapshot.db receiver.db 1 81
```

Công cụ tìm đúng stream của Pi, so các trường thời gian, nhiệt độ và độ ẩm theo ID, rồi tính khoảng cách thời gian lớn nhất. Đánh giá đồng thời số ID và khoảng cách thời gian để phát hiện trường hợp Pi dừng lấy mẫu.

## Bài thử khởi động lại có mẫu chờ

1. Dừng ứng dụng receive bằng Ctrl+C trên Ubuntu, giữ Mosquitto đang chạy.
2. Chờ ít nhất ba mẫu. Trên Pi ghi lại các ID và giá trị còn chờ bằng lệnh sau.

```bash
sudo sqlite3 -readonly -header -column /var/lib/tram-iot/station.db \
  'SELECT id,ts,temp_c,rh_pct,acked FROM samples WHERE acked=0 ORDER BY id;'
```

3. Chạy `sudo reboot`. Sau khi đăng nhập lại vào Pi, chạy cùng truy vấn trước khi khởi động lại receive. Kiểm tra ba dịch vụ bằng `systemctl is-active tram-iot@sample tram-iot@forward tram-iot@ack`.
4. Mở lại receive trên Ubuntu theo [hướng dẫn](SETUP.md). Tìm dải ID đã ghi bằng ô **Tra cứu** trên dashboard và đối chiếu trạng thái acked trên Pi. Ví dụ với dải ID trong buổi thử:

```bash
sudo sqlite3 -readonly /var/lib/tram-iot/station.db \
  'SELECT COUNT(*), SUM(acked=1), SUM(acked=0) FROM samples WHERE id BETWEEN 112 AND 125;'
```

Kết quả mong đợi cho 14 mẫu là `14|14|0`, lần lượt là tổng số mẫu, số đã xác nhận và số còn chờ.

## Bài thử mất ACK và cảnh báo

- Để mô phỏng mất ACK, dừng riêng tiến trình nhận xác nhận trên Pi bằng `sudo systemctl stop tram-iot@ack`. Chờ ít nhất 15 giây rồi kiểm tra cùng khóa (stream, id) trên máy nhận chỉ có một hàng. Chạy `sudo systemctl start tram-iot@ack` để tiếp tục. So sánh log MQTT với số hàng để thấy bản tin gửi lại.
- Để thử cảnh báo trên dashboard, đặt ngưỡng nhiệt độ thấp hơn mẫu hiện tại, kiểm tra thanh cảnh báo rồi khôi phục giới hạn cũ. Cảnh báo được tính trong trình duyệt theo mẫu mới nhất. Thử khôi phục ngưỡng mặc định 30 °C và 80 %RH. Nếu cả hai số đo cùng nằm dưới ngưỡng, thanh cảnh báo sẽ biến mất. Thử thêm trường hợp chỉ một trong hai số đo vượt ngưỡng.

## Kiểm thử phần mềm

Chạy `make test` trên máy có Python 3 và Make. Năm bài kiểm thử chạy trong thư mục tạm, kiểm tra hàng đợi 30 mẫu, gửi lại sau mất ACK, mở lại cơ sở dữ liệu Pi, sai mã nguồn hoặc xung đột dữ liệu, và nâng cấp từ bảng cũ.
