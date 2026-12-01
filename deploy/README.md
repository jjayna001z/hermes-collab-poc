# deploy — Hermes 3 ห้องใน Docker (F-02)

| ห้อง | container | API server บนเครื่อง |
| --- | --- | --- |
| dev | `hermes-dev` | http://127.0.0.1:8642 |
| admin | `hermes-admin` | http://127.0.0.1:8643 |
| owner | `hermes-owner` | http://127.0.0.1:8644 |

แต่ละห้องมีโฟลเดอร์ข้อมูล (`deploy/data/<tenant>/`) และ Docker network ของตัวเอง ห้องหนึ่งมองไม่เห็นไฟล์และเรียกอีกห้องไม่ได้

## สิ่งที่ต้องมี

- Docker Desktop (Windows ใช้ WSL 2) เปิดทิ้งไว้
- Python 3.12 ขึ้นไป
- Claude Code ที่ล็อกอินด้วยบัญชี Claude ของคุณแล้ว (จะมีไฟล์ `~/.claude/.credentials.json`)

## รันครั้งแรก

รันจาก root ของ repo:

```
python deploy/scripts/init_tenants.py
docker compose --env-file .env -f deploy/docker-compose.yml up -d
python deploy/scripts/smoke_test.py
```

- `init_tenants.py` สร้าง `deploy/data/<tenant>/` จาก template, สุ่ม `API_SERVER_KEY` ต่อห้อง, สร้าง `.env` ที่ root และหา path ของ credential ของ Claude ให้ (รันซ้ำได้ ไม่ทับของเดิม)
- `smoke_test.py` ตรวจ acceptance ของ F-02: health, key ข้ามห้องถูกปฏิเสธ, isolation ของไฟล์และ network, และแชตกับ Claude

## คำสั่งที่ใช้บ่อย

| งาน | คำสั่ง |
| --- | --- |
| ดูสถานะ | `docker compose --env-file .env -f deploy/docker-compose.yml ps` |
| ดู log ห้อง dev | `docker logs -f hermes-dev` |
| restart ห้องเดียว | `docker restart hermes-dev` |
| หยุดทั้งหมด | `docker compose --env-file .env -f deploy/docker-compose.yml down` |
| ทดสอบโดยไม่เรียก Claude | `python deploy/scripts/smoke_test.py --no-chat` |

## แก้ config ของห้อง

แก้ที่ `deploy/data/<tenant>/config.yaml` (ไม่ใช่ template ใน `deploy/hermes/`) แล้ว `docker restart hermes-<tenant>`

## ถ้าแชตกับ Claude ไม่ได้

credential ของ Claude Code ถูก mount ไว้ที่ `/opt/data/home/.claude/.credentials.json` ใน container แบบอ่านอย่างเดียว
ถ้า log ของ `hermes-dev` บอกว่าหา credential ไม่เจอ:

1. เช็กว่า `CLAUDE_CREDENTIALS_PATH` ใน `.env` ชี้ไปที่ไฟล์ที่มีอยู่จริง
2. ทางสำรอง: รัน `claude setup-token` แล้วใส่ค่าที่ได้เป็น `ANTHROPIC_TOKEN=` ใน `deploy/data/<tenant>/.env` จากนั้น restart container
3. บันทึกผลว่าแบบไหนใช้ได้ไว้ใน `specs/F-02/SPEC.md` หัวข้อความเสี่ยง

ถ้าเคยใช้ได้แล้วหลุด login ให้รัน `claude` บนเครื่องหลักแล้ว `/login` ใหม่ จากนั้น restart container

## Qwen3 8B (ทางเลือก)

```
docker compose --env-file .env -f deploy/docker-compose.yml --profile qwen up -d
docker exec ollama ollama pull qwen3:8b
```

แล้วแก้ `model:` ใน `deploy/data/<tenant>/config.yaml` ตามตัวอย่างที่ comment ไว้ในไฟล์ และ restart ห้องนั้น
