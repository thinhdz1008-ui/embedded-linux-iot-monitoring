#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ $# != 1 || $EUID != 0 ]]; then
    echo 'Cách dùng: sudo bash install-pi.sh IP_LAPTOP' >&2
    exit 2
fi
if [[ ! $1 =~ ^[a-zA-Z0-9.-]+$ ]]; then echo 'IP/tên máy không hợp lệ' >&2; exit 2; fi
read -rsp 'Mật khẩu MQTT của tài khoản tram: ' mqtt_password
echo
[[ -n $mqtt_password ]] || { echo 'Cần nhập mật khẩu'; exit 2; }
if ! id tram-iot >/dev/null 2>&1; then
    useradd --system --user-group --no-create-home --shell /usr/sbin/nologin tram-iot
fi
cc -O2 -std=c11 -Wall -Wextra sht31.c -o sht31
systemctl stop tram-iot@sample.service tram-iot@forward.service tram-iot@ack.service 2>/dev/null || true
install -d /opt/tram-iot
install -m 755 sht31 /opt/tram-iot/sht31
install -m 644 station.py sampler.py /opt/tram-iot/
install -d -m 750 -o root -g tram-iot /etc/tram-iot
umask 077
printf '%s\n' '-u tram' "-P $mqtt_password" > /etc/tram-iot/mosquitto_pub
cp /etc/tram-iot/mosquitto_pub /etc/tram-iot/mosquitto_sub
unset mqtt_password
printf 'BROKER=%s\nSHT31_ADDRESS=%s\n' "$1" "${SHT31_ADDRESS:-0x44}" > /etc/tram-iot/station.env
chown root:tram-iot /etc/tram-iot/{mosquitto_pub,mosquitto_sub,station.env}
chmod 640 /etc/tram-iot/{mosquitto_pub,mosquitto_sub,station.env}
install -m 644 tram-iot@.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable tram-iot@sample.service tram-iot@forward.service tram-iot@ack.service
systemctl restart tram-iot@sample.service tram-iot@forward.service tram-iot@ack.service
