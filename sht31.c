#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <linux/i2c-dev.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

static uint8_t crc8(const uint8_t *word)
{
    uint8_t crc = 0xff;
    for (int i = 0; i < 2; ++i) {
        crc ^= word[i];
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc & 0x80) ? (crc << 1) ^ 0x31 : (crc << 1);
    }
    return crc;
}

int main(int argc, char **argv)
{
    int address = 0x44;
    if (argc == 2 && strcmp(argv[1], "0x45") == 0)
        address = 0x45;
    else if (argc != 1 && !(argc == 2 && strcmp(argv[1], "0x44") == 0)) {
        fprintf(stderr, "Usage: sht31 [0x44|0x45]\n");
        return 2;
    }
    int fd = open("/dev/i2c-1", O_RDWR);
    if (fd < 0 || ioctl(fd, I2C_SLAVE, address) < 0) {
        perror("open/select I2C");
        return 1;
    }
    uint8_t command[] = {0x24, 0x00};
    if (write(fd, command, sizeof command) != sizeof command) {
        fprintf(stderr, "I2C measurement command failed at 0x%02x\n", address);
        return 1;
    }
    struct timespec delay = {.tv_nsec = 20000000};
    while (nanosleep(&delay, &delay) < 0 && errno == EINTR) {}
    uint8_t data[6];
    if (read(fd, data, sizeof data) != sizeof data) {
        fprintf(stderr, "Incomplete I2C reading\n");
        return 1;
    }
    close(fd);
    if (crc8(data) != data[2] || crc8(data + 3) != data[5]) {
        fprintf(stderr, "CRC mismatch\n");
        return 1;
    }
    double t = -45.0 + 175.0 * (data[0] * 256 + data[1]) / 65535.0;
    double rh = 100.0 * (data[3] * 256 + data[4]) / 65535.0;
    printf("%.2f %.2f\n", t, rh);
    return 0;
}
