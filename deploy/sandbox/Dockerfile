# Sandbox ที่ agent ใช้รันคำสั่ง (F-13)
# ในนี้ไม่มีไฟล์ลับของ Hermes เลย Hermes สั่งงานเข้ามาทาง SSH
FROM debian:bookworm-slim

# sshd สำหรับรับคำสั่ง และเครื่องมือพื้นฐานที่ agent ใช้ทำงาน
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openssh-server bash python3 git ca-certificates curl procps \
    && rm -rf /var/lib/apt/lists/*

# user ของ agent: '*' แปลว่าไม่มีรหัสผ่านให้ใช้ แต่บัญชีไม่ถูกล็อก จึงยังเข้าด้วย key ได้
# ลบ host key ที่ติดมากับ package ออก เพราะจะสร้างใหม่ต่อห้องใน volume ตอนเริ่ม
RUN useradd --create-home --uid 1000 --shell /bin/bash agent \
    && usermod -p '*' agent \
    && mkdir -p /run/sshd /etc/ssh/keys \
    && rm -f /etc/ssh/ssh_host_*

COPY sshd_config /etc/ssh/sshd_config

EXPOSE 22

# -D ทำงานค้างไว้ไม่แยกตัวไปเบื้องหลัง  -e ส่ง log ออก docker logs
CMD ["/usr/sbin/sshd", "-D", "-e"]