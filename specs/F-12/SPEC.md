# F-12 — ย้ายข้อมูล Hermes ไปเก็บใน Docker volume

Issue: #14 · Milestone: M1 แกนหลัก · ขึ้นกับ: F-02 (merge แล้ว)

## 1. ปัญหา

ตอนนี้ `/opt/data` ของแต่ละห้องคือโฟลเดอร์ `deploy/data/<tenant>/` บน Windows (bind mount)
Docker Desktop แสดงโฟลเดอร์แบบนี้เป็นสิทธิ์ `0777` และใช้ระบบไฟล์ข้ามเครื่องเสมือน ทำให้เกิด 3 ปัญหา:

1. `docker exec -it hermes-dev hermes` ใช้ไม่ได้: `unsafe_control_permissions (/opt/data has mode 0777)`
2. SQLite ใช้โหมด WAL ไม่ได้ Hermes จึงเปลี่ยนไปใช้ `journal_mode=DELETE` ที่ช้ากว่า
3. โฟลเดอร์ที่เก็บ key เปิดให้ทุกคนเขียนได้

## 2. แนวทาง

- `/opt/data` ของแต่ละห้องย้ายไปอยู่ใน named volume: `hermes-dev-data`, `hermes-admin-data`, `hermes-owner-data`
- `deploy/data/<tenant>/` บนเครื่องยังเป็นที่ที่คุณแก้ `config.yaml` และ `.env` เหมือนเดิม
- เพิ่ม service `seed-<tenant>` (image `busybox`) ที่รันครั้งเดียวก่อน Hermes ทุกครั้งที่ `up`
  copy `config.yaml`, `.env` และ `TENANT` จาก `deploy/data/<tenant>/` เข้า volume แล้วตั้งเจ้าของเป็น user `hermes` (UID 10000)
- Hermes แต่ละห้องรอให้ seed ของห้องตัวเองเสร็จก่อนค่อยเริ่ม (`depends_on` + `service_completed_successfully`)
- credential ของ Claude ยัง mount แบบอ่านอย่างเดียวที่ path เดิม

## 3. ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `specs/F-12/SPEC.md` | ใหม่ | เอกสารนี้ |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม `seed-<tenant>` และ named volume 3 ตัว |
| `deploy/scripts/smoke_test.py` | แก้ | เพิ่มข้อ 5: `/opt/data` ต้องไม่ใช่สิทธิ์ที่ใครก็เขียนได้ |
| `tests/test_compose.py` | แก้ | ตรวจ volume แบบใหม่และ service seed |
| `deploy/README.md` | แก้ | วิธีแก้ config แบบใหม่ |

## 4. Acceptance criteria

1. [ ] `smoke_test.py` ผ่าน 13/13 (12 ข้อเดิม + ข้อใหม่เรื่องสิทธิ์ของ `/opt/data`)
2. [ ] `docker exec -it hermes-dev hermes` เปิดแชตได้
3. [ ] log ของ `hermes-dev` ไม่มีคำว่า `cross-VM filesystem`
4. [ ] `down` แล้ว `up` ใหม่ ประวัติแชตในห้อง dev ยังอยู่
5. [ ] แก้ `deploy/data/dev/config.yaml` แล้ว `up -d` ใหม่ ค่าที่แก้เข้าไปถึง container
6. [ ] CI ผ่าน

## 5. ข้อควรรู้

- ประวัติแชตเดิมที่อยู่ใน `deploy/data/<tenant>/` จะไม่ย้ายเข้า volume ห้องจะเริ่มใหม่ ส่วน key และ config ยังเหมือนเดิม
- ลบข้อมูลทั้งหมดของห้องได้ด้วย `docker volume rm hermes-collab_hermes-dev-data` (ต้อง `down` ก่อน)