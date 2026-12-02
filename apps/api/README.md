# apps/api — backend ของ Hermes Collab

ตอนนี้ (F-03) มีแค่ฐานข้อมูล: ตาราง, migration, การเข้ารหัส และข้อมูลจำลอง ตัว FastAPI จะมาใน F-04

```
apps/api/
  app/
    config.py     อ่านค่าจาก environment หรือ .env ที่ root
    security.py   hash รหัสผ่าน, เข้ารหัส hermes_key, hash mcp_token
    models.py     ตารางทั้ง 8 ตาราง
    db.py         การเชื่อมต่อ DB
    seed.py       ข้อมูลจำลอง
  migrations/     Alembic: env.py, template และ versions/
  tests/          test ที่รันกับ PostgreSQL จริง
  alembic.ini
  Dockerfile      image ของ backend (ใช้กับ service api-tools)
  requirements.txt
```

## รันที่ไหน

ทุกคำสั่งของ backend รันใน container `api-tools` (Linux) ไม่ได้รันบน Windows โดยตรง
เพราะ Smart App Control ของ Windows บล็อก DLL ของ SQLAlchemy และ library อื่น
container mount repo ไว้ที่ `/repo` แก้โค้ดใน VS Code แล้วรันได้เลย ไม่ต้อง build ใหม่
build ใหม่เฉพาะตอนแก้ `requirements.txt` หรือ `Dockerfile`

คำสั่งด้านล่างใช้ `DC` แทน `docker compose --env-file .env -f deploy/docker-compose.yml`
ตั้งชื่อย่อใน cmd ได้ด้วย `doskey DC=docker compose --env-file .env -f deploy/docker-compose.yml $*`

## ก่อนเริ่ม

```
python deploy/scripts/init_tenants.py
DC up -d db
DC build api-tools
```

## คำสั่ง

รันจาก root ของ repo

| งาน | คำสั่ง |
| --- | --- |
| สร้างหรืออัปเดตตารางให้ล่าสุด | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini upgrade head` |
| ตรวจว่าตารางตรงกับ `models.py` | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini check` |
| ย้อนกลับทั้งหมด (ลบทุกตาราง) | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini downgrade base` |
| ใส่ข้อมูลจำลอง | `DC run --rm -w /repo/apps/api api-tools python -m app.seed` |
| test ทั้งหมด | `DC run --rm api-tools python -m pytest` |
| ดูตารางใน DB | `docker exec -it app-db psql -U hermes -d hermes_collab -c "\dt"` |

## ข้อมูลจำลอง

| username | ห้อง | admin |
| --- | --- | --- |
| `somchai` | dev | |
| `suda` | admin | |
| `prasert` | owner | |
| `sysadmin` | — | ✓ |

ทุกคนใช้รหัสผ่าน `SEED_USER_PASSWORD` ใน `.env` และเป็นคนสมมติทั้งหมด รัน seed ซ้ำได้ ไม่สร้างซ้ำ
ทุกครั้งที่รัน seed จะเข้ารหัส `HERMES_<ห้อง>_KEY` จาก `.env` ใหม่

## เก็บ secret ยังไง

| ข้อมูล | วิธี | ย้อนกลับได้ไหม |
| --- | --- | --- |
| รหัสผ่านผู้ใช้ | argon2 | ไม่ได้ |
| `hermes_key` ของห้อง | Fernet ด้วย `APP_ENCRYPTION_KEY` | ได้ ถ้ามี key |
| `mcp_token` | SHA-256 | ไม่ได้ |

ถ้า `APP_ENCRYPTION_KEY` หาย ให้ลบบรรทัดนั้นใน `.env` แล้วรัน init เพื่อสุ่มใหม่ จากนั้นรัน seed อีกรอบ

## เพิ่มหรือแก้ตาราง

1. แก้ `app/models.py`
2. `DC run --rm -w /repo/apps/api api-tools python -m alembic revision --autogenerate --rev-id <เลขถัดไป> -m "อธิบายสั้น ๆ"`
3. `python -m ruff format apps` แล้ว**เปิดไฟล์ที่ได้มาอ่านก่อนใช้ทุกครั้ง** Alembic เดาบางอย่างผิดได้ เช่น การเปลี่ยนชื่อคอลัมน์จะกลายเป็นลบแล้วสร้างใหม่
4. ถ้าแก้ models แล้วลืมสร้าง migration `test_migrations_match_the_models` จะ fail

## test

- test แต่ละตัวสร้าง DB ใหม่ชื่อ `test_<สุ่ม>` แล้วลบทิ้งเมื่อจบ ไม่แตะข้อมูลใน `hermes_collab`
- ถ้าไม่ได้เปิด `db` test ที่ต่อ DB จะขึ้นว่า skipped
- ใน CI (`CI=true`) ถ้าต่อ DB ไม่ได้ test จะ fail ทันที ไม่มีการข้ามเงียบ ๆ
- test ใน `tests/` ที่ root ยังรันบน Windows ได้ด้วย `python -m pytest tests`
