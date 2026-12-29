import time
import framebuf
from machine import Pin, SPI

SCK_PIN = 14
MOSI_PIN = 15
CS_PIN = 13
DC_PIN = 17
RST_PIN = 18
BUSY_PIN = 16


class EPaperDisplay:
    def __init__(self, spi, cs, dc, rst, busy):
        self.spi = spi
        self.cs = cs
        self.dc = dc
        self.rst = rst
        self.busy = busy

        self.cs.init(Pin.OUT, value=1)
        self.dc.init(Pin.OUT, value=0)
        self.rst.init(Pin.OUT, value=1)
        self.busy.init(Pin.IN)

        self.width = 128
        self.height = 296
        self.buffer = bytearray(self.width * self.height // 8)
        self.fb = framebuf.FrameBuffer(
            self.buffer, self.width, self.height, framebuf.MONO_HLSB
        )

        self.init_hardware()

    def send_cmd(self, command, data=None):
        self.dc(0)
        self.cs(0)
        self.spi.write(bytearray([command]))
        self.cs(1)
        if data is not None:
            self.send_data(data)

    def send_data(self, data):
        self.dc(1)
        self.cs(0)
        self.spi.write(bytearray(data))
        self.cs(1)

    def wait_until_idle(self):
        deadline = time.ticks_add(time.ticks_ms(), 5000)
        while self.busy.value() == 1:
            if time.ticks_diff(time.ticks_ms(), deadline) >= 0:
                raise RuntimeError("Display timed out waiting for BUSY pin")
            time.sleep_ms(10)

    def hardware_reset(self):
        self.rst(0)
        time.sleep_ms(10)
        self.rst(1)
        time.sleep_ms(10)

    def init_hardware(self):
        self.hardware_reset()
        self.wait_until_idle()

        self.send_cmd(0x12)
        self.wait_until_idle()

        self.send_cmd(0x01, [0x27, 0x01, 0x00])
        self.send_cmd(0x11, [0x03])
        self.send_cmd(0x44, [0x00, 0x0F])
        self.send_cmd(0x45, [0x00, 0x00, 0x27, 0x01])

        self.send_cmd(0x3C, [0x05])
        self.send_cmd(0x18, [0x80])
        self.send_cmd(0x21, [0x00, 0x80])
        self.wait_until_idle()

    def draw_landscape(self, img_data, rotate_270=True):
        if len(img_data) != 4736:
            raise ValueError("Image buffer needs to be 4736 bytes")

        self.fb.fill(1)

        for y in range(128):
            row_offset = y * 37
            for x in range(296):
                byte_val = img_data[row_offset + (x // 8)]
                is_white = (byte_val >> (x % 8)) & 1

                if not is_white:
                    if rotate_270:
                        self.fb.pixel(y, 295 - x, 0)
                    else:
                        self.fb.pixel(127 - y, x, 0)

        self.send_cmd(0x4E, [0x00])
        self.send_cmd(0x4F, [0x00, 0x00])
        self.send_cmd(0x24)
        self.send_data(self.buffer)

        self.send_cmd(0x22, [0xF7])
        self.send_cmd(0x20)
        self.wait_until_idle()

        self.send_cmd(0x10, [0x01])


def show_image(image_path):
    with open(image_path, "rb") as f:
        raw_image = bytearray(f.read())

    if len(raw_image) != 4736:
        raise ValueError(f"Bad image size: got {len(raw_image)} bytes, expected 4736")

    spi = SPI(
        1,
        baudrate=4_000_000,
        polarity=0,
        phase=0,
        sck=Pin(SCK_PIN),
        mosi=Pin(MOSI_PIN),
    )

    display = EPaperDisplay(
        spi, Pin(CS_PIN), Pin(DC_PIN), Pin(RST_PIN), Pin(BUSY_PIN)
    )

    display.draw_landscape(raw_image, rotate_270=True)
    spi.deinit()


