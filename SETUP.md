# Cài đặt trạm SHT31 trên Pi 3B và Ubuntu

Pi 3B chạy Raspberry Pi OS. Ubuntu chạy Mosquitto, ứng dụng nhận và dashboard. Các lệnh trên Ubuntu giả sử Terminal đang ở thư mục chứa mã nguồn. Nếu đã có dữ liệu, giữ lại file `receiver.db` đang dùng và truyền đúng đường dẫn cho cả ứng dụng nhận lẫn dashboard.

## 1. Nối dây và chuẩn bị Pi

Tắt Pi, rút nguồn rồi nối theo số chân vật lý trên hàng GPIO 40 chân. Đối chiếu chữ in trên module.

| Pi 3B | SHT31-D |
|---|---|
| 1 · 3,3 V | VIN hoặc VCC |
| 3 · GPIO2 | SDA |
| 5 · GPIO3 | SCL |
| 6 · GND | GND |

Với thẻ mới, dùng Raspberry Pi Imager chọn Raspberry Pi 3 và Raspberry Pi OS 32-bit. Tạo tài khoản, bật SSH và cấu hình Wi-Fi 2,4 GHz. Sau khi khởi động, đăng nhập vào Pi. Trên Pi chạy lần lượt các lệnh sau.

```bash
sudo apt update
sudo apt install -y build-essential python3 sqlite3 i2c-tools mosquitto-clients
sudo raspi-config
```

Chọn **Interface Options → I2C → Yes → Finish**. Thêm tài khoản vào nhóm i2c rồi khởi động lại.

```bash
sudo usermod -aG i2c "$USER"
sudo reboot
```

## 2. Chuẩn bị máy nhận Ubuntu

Nếu dùng VirtualBox, chọn mạng Bridged để Pi có thể truy cập IP của Ubuntu trong mạng LAN. Dùng `ip -br -4 addr` trên Ubuntu để xem IP. Cho phép Pi kết nối TCP/1883 nếu firewall đang chặn cổng này.

Với Mosquitto mới cài trên máy thực hành, cấu hình một tài khoản tên `tram`. Nếu đã có broker, dùng lại tài khoản và listener phù hợp.

```bash
sudo apt update
sudo apt install -y mosquitto mosquitto-clients sqlite3 python3 openssh-client
sudo touch /etc/mosquitto/tram.passwd
sudo mosquitto_passwd /etc/mosquitto/tram.passwd tram
sudo chown root:mosquitto /etc/mosquitto/tram.passwd
sudo chmod 640 /etc/mosquitto/tram.passwd
sudo tee /etc/mosquitto/conf.d/tram.conf >/dev/null <<'CONF'
listener 1883
allow_anonymous false
password_file /etc/mosquitto/tram.passwd
CONF
sudo systemctl restart mosquitto
systemctl is-active mosquitto
```

Khi broker hiển thị `active`, tạo cấu hình client ngoài thư mục mã nguồn bằng Bash. Nếu đã có hai tệp cấu hình, có thể chuyển sang phần chạy ứng dụng.

```bash
export XDG_CONFIG_HOME="$HOME/.config/tram-iot-lab"
mkdir -p "$XDG_CONFIG_HOME"
chmod 700 "$XDG_CONFIG_HOME"
read -rsp 'Mật khẩu MQTT của tram: ' mqtt_pass
echo
(umask 077; printf '%s\n' '-u tram' "-P $mqtt_pass" > "$XDG_CONFIG_HOME/mosquitto_pub")
unset mqtt_pass
cp "$XDG_CONFIG_HOME/mosquitto_pub" "$XDG_CONFIG_HOME/mosquitto_sub"
chmod 600 "$XDG_CONFIG_HOME"/mosquitto_{pub,sub}
```

**Terminal A trên Ubuntu** chạy ứng dụng nhận. Giữ cửa sổ này mở.

```bash
export XDG_CONFIG_HOME="$HOME/.config/tram-iot-lab"
python3 station.py receive --host localhost --db receiver.db
```

**Terminal B trên Ubuntu** chạy dashboard trong cùng thư mục. Mở http://127.0.0.1:8000 bằng Firefox của Ubuntu.

```bash
python3 dashboard.py --db receiver.db
```

## 3. Chép mã và cài dịch vụ trên Pi

**Terminal C trên Ubuntu** dùng tên đăng nhập và địa chỉ thực tế của Pi thay cho ví dụ bên dưới.

```bash
PI_HOST=pi@raspberrypi.local
ssh "$PI_HOST" 'mkdir -p ~/tram-iot-v2'
scp sht31.c Makefile sampler.py station.py install-pi.sh tram-iot@.service "$PI_HOST:~/tram-iot-v2/"
ssh "$PI_HOST"
```

**Trên Pi**, khi chỉ nối module SHT31 cho bài thử, kiểm tra địa chỉ và biên dịch bộ đọc.

```bash
cd ~/tram-iot-v2
i2cdetect -y 1
make -B build
./sht31 0x44
```

Đổi `0x44` thành `0x45` nếu bảng quét hiện 45. Kết quả là hai số lần lượt theo °C và %RH. Sau khi đọc thành công, nhập IP của Ubuntu và mật khẩu MQTT đã tạo ở phần 2.

```bash
read -rp 'IP của Ubuntu chạy Mosquitto: ' broker_ip
sudo bash install-pi.sh "$broker_ip"
systemctl is-active tram-iot@sample tram-iot@forward tram-iot@ack
```

Đối với địa chỉ 0x45, thay dòng cài bằng `sudo SHT31_ADDRESS=0x45 bash install-pi.sh "$broker_ip"`. Bộ cài tạo tài khoản hệ thống tram-iot, đưa chương trình vào /opt/tram-iot, lưu cấu hình trong /etc/tram-iot và bật ba dịch vụ. Khi nâng cấp từ bản chỉ theo dõi sent, dữ liệu cũ cũng được đưa vào hàng đợi xác nhận.

## 4. Kiểm tra khi chạy

Trên Pi, tìm một mẫu có `acked=1` rồi tìm ID đó trên dashboard. So cả thời điểm và giá trị đo. SQLite lưu UTC và dashboard hiển thị UTC+7.

```bash
sudo sqlite3 -readonly -header -column /var/lib/tram-iot/station.db \
  'SELECT id,ts,temp_c,rh_pct,acked FROM samples ORDER BY id DESC LIMIT 5;'
```

Nếu có mẫu trên Pi mà laptop chưa nhận, kiểm tra log ba dịch vụ, địa chỉ broker, thông tin đăng nhập và cửa sổ Terminal A.

```bash
sudo journalctl -u tram-iot@sample -u tram-iot@forward -u tram-iot@ack -n 30 --no-pager
```

Xem [các phép thử phục hồi](TESTS.md).
