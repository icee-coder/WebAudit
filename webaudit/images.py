"""Read common image dimensions from bounded response bytes."""
import struct


def dimensions(data):
    try:
        if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
            return struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
            return struct.unpack("<HH", data[6:10])
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and data[12:16] == b"VP8X" and len(data) >= 30:
            return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
        if data.startswith(b"\xff\xd8"):
            pos = 2
            while pos + 4 <= len(data):
                if data[pos] != 0xff:
                    break
                while pos < len(data) and data[pos] == 0xff:
                    pos += 1
                if pos >= len(data):
                    break
                marker = data[pos]
                pos += 1
                if marker in (0xd8, 0xd9) or 0xd0 <= marker <= 0xd7:
                    continue
                length = int.from_bytes(data[pos:pos+2], "big")
                if length < 2 or pos + length > len(data):
                    break
                if marker in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
                    height, width = struct.unpack(">HH", data[pos+3:pos+7])
                    return width, height
                pos += length
    except (IndexError, struct.error):
        pass
    return None
