import serial
import serial.tools.list_ports
import time

def find_pn532_port():
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return None
    for port in ports:
        if any(kw in str(port).upper() for kw in ['CH340', 'CP210', 'FTDI', 'USB-SERIAL', 'UART']):
            return port.device
    if len(ports) == 1:
        return ports[0].device
    print("⚠️ 找到多个串口，请手动选择：")
    for i, p in enumerate(ports):
        print(f"[{i}] {p.device} - {p.description}")
    while True:
        try:
            choice = int(input("请输入序号: "))
            return ports[choice].device
        except:
            pass

def wake_up(ser):
    print("正在唤醒 PN532...")
    ser.setDTR(True)
    ser.setRTS(True)
    time.sleep(0.1)
    ser.setDTR(False)
    ser.setRTS(False)
    time.sleep(0.3)
    ser.write(bytes([0x55] * 30))
    time.sleep(0.2)
    ser.write(bytes([0x55, 0x55, 0x00, 0x00, 0x00, 0x00]))
    time.sleep(0.2)
    ser.reset_input_buffer()
    print("唤醒指令已发送！")

def build_frame(data):
    length = len(data) + 1
    lcs = (~length + 1) & 0xFF
    frame = [0x00, 0x00, 0xFF, length, lcs, 0xD4] + data
    dcs = (~sum(frame[5:]) + 1) & 0xFF
    frame.append(dcs)
    frame.append(0x00)
    return bytes(frame)

def read_frame(ser, timeout=0.5):
    start = time.time()
    buf = b''
    while time.time() - start < timeout:
        chunk = ser.read(ser.in_waiting if ser.in_waiting else 1)
        if chunk:
            buf += chunk
        if buf.startswith(b'\x00\x00\xFF\x00\xFF\x00'):
            buf = buf[6:]
        idx = buf.find(b'\x00\x00\xFF')
        if idx >= 0 and len(buf) >= idx + 7:
            length = buf[idx + 3]
            total = idx + 3 + 1 + length + 2
            if len(buf) >= total:
                return buf[idx:total]
        time.sleep(0.01)
    return buf

def send_command(ser, data):
    frame = build_frame(data)
    ser.reset_input_buffer()
    ser.write(frame)
    ser.flush()
    return read_frame(ser)

def main():
    port = find_pn532_port()
    if not port:
        print("❌ 未找到 PN532 串口")
        return
    
    print(f"✅ 已自动连接串口: {port}")
    ser = serial.Serial(port, 115200, timeout=0.2)
    time.sleep(0.3)
    
    # 自动唤醒
    wake_up(ser)

    print("\n不断寻卡中，贴卡后会打印 UID，按 Ctrl+C 停止\n")
    count = 0
    last_uid = ""
    
    try:
        while True:
            resp = send_command(ser, [0x4A, 0x01, 0x00])
            count += 1
            if b'\xD5\x4B' in resp:
                idx = resp.find(b'\xD5\x4B')
                nbtg = resp[idx + 2]
                if nbtg > 0:
                    p = idx + 3
                    p += 1  # Tg
                    p += 2  # SENS_RES
                    sel = resp[p]; p += 1
                    uid_len = resp[p]; p += 1
                    uid = resp[p:p + uid_len]
                    uid_str = uid.hex().upper()
                    
                    # 避免疯狂刷屏（只有新卡放上去才打印）
                    if uid_str != last_uid:
                        print(f"[{count}] 找到卡片! UID: {uid_str}  SAK: {sel:02X}")
                        last_uid = uid_str
            else:
                # 卡拿开了，重置记录
                last_uid = ""
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n停止寻卡。")
    finally:
        ser.close()

if __name__ == "__main__":
    main()