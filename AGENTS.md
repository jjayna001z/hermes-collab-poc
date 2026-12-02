# AGENTS.md

กติกาสำหรับ coding agent ทุกตัวที่ทำงานใน repo นี้ อ่านไฟล์นี้ให้จบก่อนเริ่มงานทุกครั้ง

## 1. อ่านก่อนลงมือ

1. `specs/PRODUCT.md` — ระบบนี้ทำอะไร ใครใช้ เกณฑ์ผ่านคืออะไร
2. `specs/TECH.md` — สถาปัตยกรรม data model API และการตัดสินใจที่ทำไว้แล้ว
3. `specs/<issue-id>/` — spec ของ issue ที่กำลังทำ (ถ้ามี)

ถ้า issue, spec และโค้ดขัดกัน ให้หยุดและคอมเมนต์ถามใน issue ห้ามเดาเอง

## 2. ขั้นตอนของ factory

| ขั้น | ใครทำ | label / สถานะบนบอร์ด |
| --- | --- | --- |
| 1. เปิด issue | คน | `needs-spec` · Backlog |
| 2. Triage และร่าง spec ใน `specs/<issue-id>/` | agent | `needs-spec` · Spec |
| 3. อนุมัติ spec | คน | `spec-approved` · Ready |
| 4. เขียนโค้ดและเปิด PR | agent | In progress → In review |
| 5. CI (`lint`, `test`, `secret-scan`) | อัตโนมัติ | In review |
| 6. รีวิวและ merge | คน | Done |

- เริ่มเขียนโค้ดได้เฉพาะ issue ที่มี label `spec-approved`
- issue เล็กที่ไม่มีการตัดสินใจเชิงออกแบบ ข้ามขั้น 2–3 ได้ถ้าคนเขียนไว้ใน issue ว่า "ไม่ต้องมี spec"
- ถ้า spec ไม่พอหรือกำกวม ให้คอมเมนต์ใน issue ว่า blocked พร้อมคำถาม ไม่ต้องเดา

## 3. Git และ PR

- ห้าม push เข้า `main` ตรง ๆ (ถูกล็อกด้วย ruleset อยู่แล้ว)
- 1 issue = 1 branch = 1 PR · ชื่อ branch: `feat/f-XX-<สั้น ๆ>` หรือ `fix/<สั้น ๆ>`
- commit message แบบ Conventional Commits เช่น `feat(api): add login endpoint`
- คำอธิบาย PR ต้องมี: `Closes #<issue>`, สรุปสิ่งที่เปลี่ยน, วิธีทดสอบ และ acceptance criteria ข้อไหนผ่านแล้ว
- PR เล็กดีกว่า PR ใหญ่ ถ้า diff เกินราว 400 บรรทัด ให้พิจารณาแยก
- ห้าม merge PR เอง คนเป็นผู้ merge เท่านั้น

## 4. คำสั่งที่ใช้

รันจาก root ของ repo

| งาน | คำสั่ง |
| --- | --- |
| ติดตั้งเครื่องมือ dev | `python -m pip install -r requirements-dev.txt` |
| lint | `python -m ruff check .` |
| format | `python -m ruff format .` |
| test ทั้งหมด | `python -m pytest` (บน Linux หรือใน CI) |
| test บน Windows | `python -m pytest tests` และ `DC run --rm api-tools python -m pytest` |
| เปิดฐานข้อมูล | `DC up -d db` |
| migration ให้ล่าสุด | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini upgrade head` |
| ข้อมูลจำลอง | `DC run --rm -w /repo/apps/api api-tools python -m app.seed` |
| เปิด backend | `DC up -d api` แล้วเปิด http://localhost:8000/docs |
| ดู log ของ backend | `docker logs -f app-api` |
| เปิดหน้าเว็บ | `DC up -d web` แล้วเปิด http://localhost:3000 |
| lint และ TypeScript ของเว็บ | `DC run --rm web npm run lint` และ `DC run --rm web npm run typecheck` |
| build เว็บ | `DC run --rm web npm run build` |

`DC` คือ `docker compose --env-file .env -f deploy/docker-compose.yml` ส่วน `api-tools` คือ container ของ backend
บน Windows ห้ามรันโค้ดใน `apps/api` ตรง ๆ เพราะ Smart App Control บล็อก DLL ของ library (ดู `apps/api/README.md`)

CI รันคำสั่งของเว็บทั้ง 3 ตัวด้วย (lint และ typecheck ใน job `lint`, build ใน job `test`) เว็บก็รันใน container `web` ไม่ต้องลง Node บนเครื่อง

## 5. Definition of done

- [ ] acceptance criteria ใน issue ผ่านครบ และมี test ครอบข้อที่ทดสอบอัตโนมัติได้
- [ ] `python -m ruff check .` และ `python -m pytest` ผ่านในเครื่อง
- [ ] ถ้าแก้ `apps/web` ให้ lint, typecheck และ build ของเว็บผ่านด้วย
- [ ] ไม่มี secret ใน diff
- [ ] ถ้าเปลี่ยน API, data model หรือการตัดสินใจ ให้แก้ `specs/TECH.md` ใน PR เดียวกัน
- [ ] ถ้าเพิ่มตัวแปร environment ให้เพิ่มใน `.env.example` ด้วย
- [ ] ถ้าแก้ `apps/api/app/models.py` ต้องมีไฟล์ migration ใหม่ใน PR เดียวกัน

## 6. ข้อห้าม

- ห้าม commit `.env`, API key, token, ไฟล์ `.credentials.json` หรือ credential ใด ๆ
- ห้ามใส่ข้อมูลลูกค้าจริงหรือข้อมูลส่วนบุคคลจริงในโค้ด test หรือ seed ใช้ข้อมูลจำลองเท่านั้น
- ห้ามแก้ core ของ Hermes Agent ปรับผ่าน config, MCP หรือ skill เท่านั้น (AD-3)
- ห้ามให้เบราว์เซอร์ถือ key ของ Hermes ทุกคำขอต้องผ่าน backend
- ห้ามรับค่า tenant ต้นทางจาก agent ใน Board MCP ให้อ่านจาก `mcp_token` เสมอ
- ห้ามปิดหรือข้าม test เพื่อให้ CI ผ่าน

## 7. โครงสร้าง repo

```
AGENTS.md              กติกานี้
specs/                 PRODUCT.md, TECH.md และ spec ราย issue
apps/web/              Next.js
apps/api/              FastAPI
services/board-mcp/    MCP server ของบอร์ด
deploy/                docker-compose.yml และ config ของ Hermes ต่อห้อง
tests/                 test ระดับ repo
.github/workflows/     CI
```
