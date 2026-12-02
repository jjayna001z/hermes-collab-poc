# deploy — Hermes 3 ห้องและฐานข้อมูลของแอปใน Docker (F-02, F-12, F-13, F-03)

| ห้อง | Hermes | API server บนเครื่อง | sandbox ของ agent | ข้อมูลของห้อง (Docker volume) |
| --- | --- | --- | --- | --- |
| dev | `hermes-dev` | http://127.0.0.1:8642 | `sandbox-dev` | `hermes-collab_hermes-dev-data` |
| admin | `hermes-admin` | http://127.0.0.1:8643 | `sandbox-admin` | `hermes-collab_hermes-admin-data` |
| owner | `hermes-owner` | http://127.0.0.1:8644 | `sandbox-owner` | `hermes-collab_hermes-owner-data` |

แต่ละห้องมี volume และ Docker network ของตัวเอง ห้องหนึ่งมองไม่เห็นไฟล์และเรียกอีกห้องไม่ได้

## agent รันคำสั่งที่ไหน (F-13)

```
hermes-dev (มี .env ที่มี API key และ ANTHROPIC_TOKEN, SSH private key)
    │  ssh agent@sandbox-dev
    ▼
sandbox-dev (มีแค่ /home/agent ไม่มีไฟล์ลับ)
```

tool `terminal`, `read_file`, `write_file`, `patch`, `search_files` และ `execute_code` ไปรันที่ sandbox ของห้องทั้งหมด
agent จึงอ่าน `.env` ของห้อง (API key และ token ของ Claude) ไม่ได้ และ Hermes ยังถามอนุมัติก่อนรันคำสั่งเสี่ยงเหมือนเดิม

## ฐานข้อมูลของแอป (F-03)

| service | container | เปิดที่เครื่อง | network | ข้อมูล |
| --- | --- | --- | --- | --- |
| `db` (PostgreSQL 16) | `app-db` | `127.0.0.1:5432` | `net-app` เท่านั้น | volume `hermes-collab_postgres-data` |

- เก็บผู้ใช้ สิทธิ์ และบอร์ด ประวัติแชตยังอยู่กับ Hermes แต่ละห้อง
- Hermes และ sandbox ทุกห้องต่อ DB ไม่ได้ เพราะไม่มี network ร่วมกัน ทุกคำขอต้องผ่าน backend (F-04)
- `init_tenants.py` สุ่ม `POSTGRES_PASSWORD` และสร้าง `DATABASE_URL` ให้ตรงกัน PostgreSQL ใช้รหัสนี้**ตอนสร้าง volume ครั้งแรกเท่านั้น** เปลี่ยนรหัสภายหลังต้องล้าง DB (ดูหัวข้อ "ล้างฐานข้อมูลของแอป")

## ไฟล์อยู่ที่ไหน

- **`.env`** ที่ root: `ANTHROPIC_TOKEN` ใส่ที่นี่ที่เดียว `init_tenants.py` copy ไปทุกห้องให้
- **`deploy/data/<tenant>/`** บนเครื่องคุณ: `config.yaml`, `.env` (API key และ token ของห้อง), `TENANT` และ `ssh/` (SSH key ของห้อง) เป็นต้นฉบับที่คุณแก้ได้ ไม่ขึ้น Git
- **volume `hermes-<tenant>-data`** ใน Docker: `/opt/data` ของ Hermes เก็บประวัติแชต memory skill และ private key
- **volume `sandbox-<tenant>-home`**: `/home/agent` เก็บงานที่ agent สร้างไว้ใน sandbox
- **volume `sandbox-<tenant>-keys`**: host key ของ sshd ใน sandbox
- **`seed-<tenant>`** รันทุกครั้งที่ `up`: copy ไฟล์จาก `deploy/data/<tenant>/` เข้า volume ของ Hermes แล้วตั้งสิทธิ์ให้ถูก ก่อน Hermes จะเริ่ม
- **`deploy/sandbox/`**: Dockerfile และ `sshd_config` ของ sandbox ทุกไฟล์ในโฟลเดอร์นี้ต้องเป็น LF

## สิ่งที่ต้องมี

- Docker Desktop (Windows ใช้ WSL 2) เปิดทิ้งไว้
- Python 3.11 ขึ้นไป
- `ssh-keygen` (Windows 10/11 มีให้แล้ว ถ้าไม่มีให้เปิด OpenSSH Client ใน Optional features)
- Claude Code บนเครื่อง ใช้แค่สร้าง token ด้วย `claude setup-token` (ต้องเป็น Claude Pro หรือ Max)

## รันครั้งแรก

1. สร้าง token ของ Claude บนเครื่อง ทำตามขั้นตอนในเบราว์เซอร์ จะได้ค่าที่ขึ้นต้นด้วย `sk-ant-oat01-`

```
claude setup-token
```

2. รัน init 1 รอบเพื่อสร้าง `.env` ที่ root แล้วเปิด `.env` แก้ `ANTHROPIC_TOKEN=change-me` เป็น token ที่ได้ (ห้ามวาง token ในแชต issue หรือ PR)
3. รันจาก root ของ repo:

```
python deploy/scripts/init_tenants.py
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
python deploy/scripts/smoke_test.py
```

- `init_tenants.py` สร้าง `deploy/data/<tenant>/` จาก template, สุ่ม `API_SERVER_KEY` และสร้าง SSH key ต่อห้อง, สร้าง `.env` ที่ root และ copy `ANTHROPIC_TOKEN` ไปทุกห้อง (รันซ้ำได้ ไม่ทับ key และ config เดิม แต่ token จะถูกอัปเดตตาม root `.env` เสมอ)
- `--build` สร้าง image ของ sandbox จาก `deploy/sandbox/` ใส่ทุกครั้งที่แก้ไฟล์ในโฟลเดอร์นั้น
- `smoke_test.py` ตรวจ 20 ข้อ: health, key ข้ามห้องถูกปฏิเสธ, isolation ของไฟล์และ network, สิทธิ์ของ `/opt/data`, sandbox ไม่มีไฟล์ลับ, แชตกับ Claude, คำสั่งของ agent ไปรันที่ sandbox และขอ `.env` แล้ว key ไม่หลุด
  ข้อที่เรียก Claude ใช้เวลาหลายนาที เพราะ agent ต้องใช้ tool

## ห้องที่สร้างไว้ก่อน F-13

`init_tenants.py` ไม่เขียนทับ `config.yaml` ที่มีอยู่แล้ว ห้องเดิมจึงยังใช้ terminal แบบ `local`

1. ใน `.env` ที่ root ลบบรรทัด `CLAUDE_CREDENTIALS_PATH=...` และเพิ่ม `ANTHROPIC_TOKEN=<token จาก claude setup-token>`
2. copy template ใหม่ทับ (ถ้าเคยแก้ `deploy/data/<tenant>/config.yaml` เอง ให้ย้ายค่าที่แก้ไปใส่อีกรอบ) แล้วสร้างทุกอย่างใหม่:

```
copy /Y deploy\hermes\dev\config.yaml deploy\data\dev\config.yaml
copy /Y deploy\hermes\admin\config.yaml deploy\data\admin\config.yaml
copy /Y deploy\hermes\owner\config.yaml deploy\data\owner\config.yaml
python deploy/scripts/init_tenants.py
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build --force-recreate
```

## คำสั่งที่ใช้บ่อย

| งาน | คำสั่ง |
| --- | --- |
| ดูสถานะ | `docker compose --env-file .env -f deploy/docker-compose.yml ps -a` |
| แชตกับห้อง dev ในหน้าต่างนี้ | `docker exec -it hermes-dev hermes` |
| เข้าไปดู sandbox ของห้อง dev แบบที่ agent เห็น | `docker exec -it -u agent sandbox-dev bash` |
| ดู log ห้อง dev | `docker logs -f hermes-dev` |
| ดู log ของ sandbox | `docker logs sandbox-dev` |
| ดู log ของ seed | `docker logs seed-dev` |
| หยุดทั้งหมด (ข้อมูลยังอยู่) | `docker compose --env-file .env -f deploy/docker-compose.yml down` |
| ทดสอบโดยไม่เรียก Claude | `python deploy/scripts/smoke_test.py --no-chat` |
| ดูว่า DB พร้อมไหม | `docker compose --env-file .env -f deploy/docker-compose.yml ps db` (ต้องเป็น `healthy`) |
| เปิด psql เข้า DB | `docker exec -it app-db psql -U hermes -d hermes_collab` (ออกด้วย `\q`) |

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
docker volume rm hermes-collab_hermes-dev-data hermes-collab_sandbox-dev-home hermes-collab_sandbox-dev-keys
docker compose --env-file .env -f deploy/docker-compose.yml up -d
```

ประวัติแชต memory และงานใน sandbox ของห้องนั้นจะหายหมด ส่วน key และ config ยังอยู่ใน `deploy/data/dev/`
ลบ volume ทั้ง 3 ตัวพร้อมกันเสมอ ถ้าลบแค่ `sandbox-dev-keys` ดูหัวข้อ "agent รันคำสั่งไม่ได้" ข้อ 3

## ล้างฐานข้อมูลของแอป

```
docker compose --env-file .env -f deploy/docker-compose.yml stop db
docker compose --env-file .env -f deploy/docker-compose.yml rm -f db
docker volume rm hermes-collab_postgres-data
docker compose --env-file .env -f deploy/docker-compose.yml up -d db
```

ผู้ใช้และบอร์ดทั้งหมดจะหาย Hermes ทุกห้องไม่ได้รับผลกระทบ ใช้เมื่อเปลี่ยน `POSTGRES_PASSWORD` หรืออยากเริ่มข้อมูลจำลองใหม่

## ถ้าแชตกับ Claude ไม่ได้

Hermes อ่าน `ANTHROPIC_TOKEN` จาก `/opt/data/.env` ซึ่ง seed copy มาจาก `deploy/data/<tenant>/.env`
ข้อควรรู้: ถ้า Hermes ต่อ Claude ไม่ได้ จะตอบข้อความ `⚠️ I couldn't connect to the AI model service` กลับมาเป็น status 200 ดูแค่ status จึงไม่พอ

1. เช็กว่า token อยู่ใน `.env` ที่ root (คำสั่งนี้ไม่พิมพ์ค่า token):
   `findstr /c:"ANTHROPIC_TOKEN=sk-ant-oat" .env && echo token OK`
2. รัน `python deploy/scripts/init_tenants.py` ต้องขึ้น `Claude token: copied to every tenant's .env`
3. ให้ seed copy ใหม่: `docker compose --env-file .env -f deploy/docker-compose.yml up -d --force-recreate seed-dev hermes-dev`
4. ถ้า token หมดอายุ (ราว 1 ปี) หรือถูกยกเลิก: รัน `claude setup-token` ใหม่ แก้ค่าใน `.env` ที่ root แล้วทำข้อ 2 และ 3 ทุกห้อง

อย่ากลับไป mount `~/.claude/.credentials.json` เข้า container (ดู AD-6 ใน `specs/TECH.md`)

## ถ้า agent รันคำสั่งไม่ได้

ดู `docker logs hermes-dev` และ `docker logs sandbox-dev`

1. **sandbox ไม่ขึ้น** และ log มี `Bad configuration option` หรือ `\r`: ไฟล์ใน `deploy/sandbox/` เป็น CRLF
   รัน `git ls-files --eol deploy/sandbox/` ต้องเห็น `w/lf` ทุกไฟล์ แล้ว `up -d --build` ใหม่
2. **`Permission denied (publickey)`**: key ไม่ตรงกัน รัน `init_tenants.py` แล้ว `up -d --force-recreate seed-dev sandbox-dev hermes-dev`
3. **`REMOTE HOST IDENTIFICATION HAS CHANGED`**: host key ของ sandbox เปลี่ยน (เช่น ลบ volume `sandbox-dev-keys`) ลบที่ Hermes จำไว้:
   `docker exec hermes-dev rm -f /opt/data/.ssh/known_hosts /opt/data/home/.ssh/known_hosts`

## ถ้า Hermes ไม่เริ่ม

ดู `docker logs seed-dev` ก่อน seed ใช้ `set -e` ถ้า copy ไฟล์ไม่สำเร็จ (เช่น ยังไม่ได้รัน `init_tenants.py`) seed จะจบแบบ error แล้ว Hermes ห้องนั้นจะไม่เริ่ม

## Qwen3 8B (ทางเลือก)

```
docker compose --env-file .env -f deploy/docker-compose.yml --profile qwen up -d
docker exec ollama ollama pull qwen3:8b
```

แล้วแก้ `model:` ใน `deploy/data/<tenant>/config.yaml` ตามตัวอย่างที่ comment ไว้ในไฟล์ และรันคำสั่งในหัวข้อ "แก้ config ของห้อง"