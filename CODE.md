# Theo dõi một mẫu từ cảm biến đến trình duyệt

Trên Pi, mẫu **112** có thời gian đo **13:25:10 UTC**, nhiệt độ **21,76 °C** và độ ẩm **77,03 %RH**. Trong bài thử reboot, mẫu này có `acked=0` khi ứng dụng nhận đang dừng. Sau khi ứng dụng nhận hoạt động lại, mẫu chuyển sang `acked=1`. Có thể dùng chính ID này để đọc từng phần của chương trình.

## 1. Đọc cảm biến trên Pi

[Makefile](Makefile) dùng đích `build` để tạo chương trình `sht31`. Trong lệnh biên dịch, `$<` đại diện cho tệp nguồn đầu tiên và `$@` là tên đích. Lệnh `make -nB build` in lệnh GCC dự kiến mà không ghi tệp.

Trong [sht31.c](sht31.c), đọc hàm `main` theo thứ tự sau.

| Đoạn mã | Câu hỏi cần trả lời |
|---|---|
| `open("/dev/i2c-1", O_RDWR)` | Mở bus nào? Số 1 chỉ bộ điều hợp I²C mà Linux cung cấp. |
| `ioctl(fd, I2C_SLAVE, address)` | Nói chuyện với thiết bị nào trên bus? Cảm biến đã thử ở địa chỉ 0x44. |
| `write`, `nanosleep`, `read` | Pi gửi 0x24 và 0x00, đợi 20 ms rồi nhận 6 byte. |
| `crc8` | Mỗi cặp byte dữ liệu có một byte kiểm tra. Nếu có lỗi, chương trình thoát với mã lỗi, tránh đưa kết quả hỏng vào SQLite. |
| `printf` | Chương trình in hai số theo thứ tự nhiệt độ và độ ẩm. |

Đây là chương trình C chạy trong user space, giao tiếp qua giao diện i2c-dev của Linux.

## 2. Gắn thời gian và lưu mẫu

Trong [sampler.py](sampler.py), hàm `sample` gọi chương trình C với thời hạn 3 giây. Python tách kết quả thành hai số, lấy thời gian UTC và chạy `INSERT INTO samples`. SQLite cấp ID cho bản ghi. Sau khi giao dịch thành công, Pi có thể khôi phục mẫu đó từ đĩa qua lần khởi động lại.

`time.monotonic()` dùng để tính thời gian còn lại đến lần đo kế tiếp. `datetime.now(timezone.utc)` ghi thời điểm đo để đối chiếu giữa hai máy. Vì vậy, dữ liệu gửi bù vẫn nằm ở thời điểm đo ban đầu trên biểu đồ.

## 3. Gửi lại đến khi máy nhận xác nhận

Trong [station.py](station.py), theo dõi lần lượt các hàm sau.

1. `open_edge` lấy mã `stream` của cơ sở dữ liệu trên Pi. Hai lần khởi động với cùng cơ sở dữ liệu dùng chung mã này.
2. `next_sample` tìm mẫu có `acked=0` với ID nhỏ nhất. Nếu 112 còn chờ, Pi xử lý 112 trước 113.
3. `forward` và `publish` gửi mẫu qua MQTT QoS 1. Khi cùng mẫu còn chờ sau lần gửi, chương trình thử lại sau khoảng 3 giây.
4. `store_reading` trên Ubuntu ghi vào bảng `readings`. Khóa chính `(stream,id)` ngăn tạo hai hàng cho cùng một mẫu. Nếu khóa đã có, chương trình kiểm tra lại nội dung trước khi xác nhận.
5. Trong hàm `receive`, lời gọi `publish` cho ACK nằm sau khi `store_reading` đã thoát khối giao dịch thành công.
6. `mark_acked` trên Pi kiểm tra `stream` rồi cập nhật `acked` và `sent` cùng lúc. Bản ghi vẫn nằm trong SQLite để đối chiếu về sau.

**Nếu ACK mất giữa đường thì sao?** Pi gửi lại mẫu 112. Khi máy nhận thấy cùng khóa và cùng nội dung, nó trả ACK lần nữa. Có thể quan sát nhiều bản tin trên MQTT và vẫn chỉ có một hàng cho mẫu này trong SQLite.

## 4. Tự chạy sau khi bật nguồn

[install-pi.sh](install-pi.sh) cài các tệp vào /opt/tram-iot và cấu hình MQTT ở /etc/tram-iot. [tram-iot@.service](tram-iot@.service) là mẫu dịch vụ. systemd thay `%i` trong ExecStart bằng `sample`, `forward` hoặc `ack`. Ba tiến trình cùng dùng cơ sở dữ liệu ở /var/lib/tram-iot. Khi mạng chậm, tiến trình lấy mẫu vẫn có thể tiếp tục.

Trên Pi, xem log lấy mẫu và kiểm tra một ID cụ thể.

```bash
sudo journalctl -u tram-iot@sample -n 5 --no-pager
sudo sqlite3 -readonly -header -column /var/lib/tram-iot/station.db \
  'SELECT stream,id,ts,temp_c,rh_pct,acked FROM samples CROSS JOIN identity WHERE id=112;'
```

## 5. Đối chiếu với Ubuntu và đọc dashboard

Trên Ubuntu, từ thư mục dữ liệu của tiến trình receive, dùng lệnh dưới rồi đối chiếu `stream`, ID, thời gian và hai số đo với Pi.

```bash
sqlite3 -readonly -header -column receiver.db \
  'SELECT stream,id,ts,temp_c,rh_pct FROM readings WHERE id=112;'
```

Trong [dashboard.py](dashboard.py), Python đọc SQLite bằng `snapshot` và trả JSON qua đường dẫn `/data`. Trong phần JavaScript, `update` yêu cầu dữ liệu mỗi 3 giây, `render` cập nhật số và thông báo, còn `draw` vẽ biểu đồ. Chu kỳ đo mặc định là 10 giây. Vì vậy, một số lần làm mới liên tiếp có thể hiển thị cùng ID.

Điều kiện làm xuất hiện cảnh báo trong hàm `render` là `latest[key] > limits[key]`. Khóa `t` ứng với nhiệt độ, `h` ứng với độ ẩm. Tại thời điểm thử cảnh báo, 22,40 lớn hơn 20 và 74,64 lớn hơn 70 nên trang hiển thị cả hai. Nếu số đo bằng đúng giới hạn, điều kiện đó trả về sai. Các ngưỡng lưu trong trình duyệt và có thể khác giữa hai máy.

## 6. Giải thích số liệu kiểm thử

[compare.py](compare.py) so hai bản dữ liệu SQLite cùng nguồn và cùng khoảng ID. Kết quả 81/81 cho biết hai đầu khớp trong phạm vi kiểm tra. Để kiểm tra việc lấy mẫu có đều hay không, đọc thêm khoảng cách thời gian tối đa giữa hai mẫu. Trong lần thử ID 1–81, giá trị này là 10,0 giây.

[test_delivery.py](test_delivery.py) kiểm tra riêng logic lưu và xác nhận bằng SQLite tạm. Muốn thử đúng tình huống mất ACK từ đầu đến cuối ở tầng lưu trữ, chạy lệnh sau trong thư mục mã nguồn.

```bash
python3 -m unittest -v test_delivery.DeliveryTest.test_ack_loss_and_receiver_restart
```

Để lặp lại bài thử bằng phần cứng và MQTT, xem [TESTS.md](TESTS.md).
