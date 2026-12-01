# deploy — Hermes 3 ห้องใน Docker (F-02, F-12)

| ห้อง | container | API server บนเครื่อง | ข้อมูลของห้อง (Docker volume) |
| --- | --- | --- | --- |
| dev | `hermes-dev` | http://127.0.0.1:8642 | `hermes-collab_hermes-dev-data` |
| admin | `hermes-admin` | http://127.0.0.1:8643 | `hermes-collab_hermes-admin-data` |
| owner | `hermes-owner` | http://127.0.0.1:8644 | `hermes-collab_hermes-owner-data` |

แต่ละห้องมี volume และ Docker network ของตัวเอง ห้องหนึ่งมองไม่เห็นไฟล์และเรียกอีกห้องไม่ได้

## ไฟล์อยู่ที่ไหน

- **`deploy/data/<tenant>/`** บนเครื่องคุณ: `config.yaml`, `.env` (key ของห้อง) และ `TENANT` เป็นต้นฉบับที่คุณแก้ได้ ไม่ขึ้น Git
- **volume `hermes-<tenant>-data`** ใน Docker: `/opt/data` ของ Hermes เก็บประวัติแชต memory และ skill
- **`seed-<tenant>`** รันทุกครั้งที่ `up`: copy 3 ไฟล์จาก `deploy/data/<tenant>/` เข้า volume แล้วตั้งสิทธิ์ให้ถูก ก่อน Hermes จะเริ่ม

## สิ่งที่ต้องมี

- Docker Desktop (Windows ใช้ WSL 2) เปิดทิ้งไว้
- Python 3.11 ขึ้นไป
- Claude Code ที่ล็อกอินด้วยบัญชี Claude ของคุณแล้ว (จะมีไฟล์ `~/.claude/.credentials.json`)

## รันครั้งแรก

รันจาก root ของ repo:

```
python deploy/scripts/init_tenants.py
docker compose --env-file .env -f deploy/docker-compose.yml up -d
python deploy/scripts/smoke_test.py
```

- `init_tenants.py` สร้าง `deploy/data/<tenant>/` จาก template, สุ่ม `API_SERVER_KEY` ต่อห้อง, สร้าง `.env` ที่ root และหา path ของ credential ของ Claude ให้ (รันซ้ำได้ ไม่ทับของเดิม)
- `smoke_test.py` ตรวจ 13 ข้อ: health, key ข้ามห้องถูกปฏิเสธ, isolation ของไฟล์และ network, สิทธิ์ของ `/opt/data` และแชตกับ Claude

## คำสั่งที่ใช้บ่อย

| งาน | คำสั่ง |
| --- | --- |
| ดูสถานะ | `docker compose --env-file .env -f deploy/docker-compose.yml ps -a` |
| แชตกับห้อง dev ในหน้าต่างนี้ | `docker exec -it hermes-dev hermes` |
| ดู log ห้อง dev | `docker logs -f hermes-dev` |
| ดู log ของ seed | `docker logs seed-dev` |
| หยุดทั้งหมด (ข้อมูลยังอยู่) | `docker compose --env-file .env -f deploy/docker-compose.yml down` |
| ทดสอบโดยไม่เรียก Claude | `python deploy/scripts/smoke_test.py --no-chat` |

## แก้ config ของห้อง

1. แก้ `deploy/data/<tenant>/config.yaml` (ไม่ใช่ template ใน `deploy/hermes/`)
2. ให้ seed copy ใหม่และเริ่ม Hermes ห้องนั้นใหม่:

```
docker compose --env-file .env -f deploy/docker-compose.yml up -d --force-recreate seed-dev hermes-dev
```

เปลี่ยน `dev` เป็นชื่อห้องที่แก้

## ล้างข้อมูลของห้อง (เริ่มห้องใหม่ทั้งหมด)

```
docker compose --env-file .env -f deploy/docker-compose.yml down
docker volume rm hermes-collab_hermes-dev-data
docker compose --env-file .env -f deploy/docker-compose.yml up -d
```

ประวัติแชตและ memory ของห้องนั้นจะหายหมด ส่วน key และ config ยังอยู่ใน `deploy/data/dev/`

## ถ้าแชตกับ Claude ไม่ได้

credential ของ Claude Code ถูก mount ไว้ที่ `/opt/data/home/.claude/.credentials.json` ใน container แบบอ่านอย่างเดียว

1. เช็กว่า `CLAUDE_CREDENTIALS_PATH` ใน `.env` ชี้ไปที่ไฟล์ที่มีอยู่จริง
2. ถ้าเคยใช้ได้แล้วหลุด login: รัน `claude` บนเครื่องหลักแล้ว `/login` ใหม่ จากนั้น restart container
3. ทางสำรอง: รัน `claude setup-token` แล้วใส่ค่าที่ได้เป็น `ANTHROPIC_TOKEN=` ใน `deploy/data/<tenant>/.env` แล้วรันคำสั่งในหัวข้อ "แก้ config ของห้อง"

## ถ้า Hermes ไม่เริ่ม

ดู `docker logs seed-dev` ก่อน seed ใช้ `set -e` ถ้า copy ไฟล์ไม่สำเร็จ (เช่น ยังไม่ได้รัน `init_tenants.py`) seed จะจบแบบ error แล้ว Hermes ห้องนั้นจะไม่เริ่ม

## Qwen3 8B (ทางเลือก)

```
docker compose --env-file .env -f deploy/docker-compose.yml --profile qwen up -d
docker exec ollama ollama pull qwen3:8b
```

แล้วแก้ `model:` ใน `deploy/data/<tenant>/config.yaml` ตามตัวอย่างที่ comment ไว้ในไฟล์ และรันคำสั่งในหัวข้อ "แก้ config ของห้อง"