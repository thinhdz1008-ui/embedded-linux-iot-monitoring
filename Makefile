CC = gcc
CFLAGS = -std=c11 -Wall -Wextra -O2

.PHONY: build test
build: sht31

sht31: sht31.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $< -o $@

test:
	python3 -m unittest -v test_delivery
