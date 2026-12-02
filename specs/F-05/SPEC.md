# F-05 — แชตกับ agent ของห้องผ่าน Runs API พร้อม streaming

Issue: #5 · Milestone: M1 แกนหลัก · ขึ้นกับ: F-02, F-04 (merge แล้ว) · User story: US-2

## 1. เป้าหมาย

ผู้ใช้เปิดห้องของตัวเองในหน้าเว็บ พิมพ์คุยกับ agent ของห้องนั้น และเห็นคำตอบทยอยขึ้นทีละส่วน
backend เป็นคนเลือก container และ key ของห้องจาก `{tenant}` ใน URL เบราว์เซอร์ไม่เคยเห็น key
ประวัติแชตเก็บใน Hermes ของห้อง (SessionDB ใน volume) ฐานข้อมูลของแอปเก็บแค่ว่า session ไหนเป็นของใคร

## 2. แบ่งเป็น 2 PR

| PR | เนื้อหา | ทำไมแยก |
| --- | --- | --- |
| A | Backend: endpoint แชต 5 ตัว, ตัวเรียก Hermes, ตาราง `chat_run`, network ระหว่าง backend กับ Hermes และ test ด้วย Hermes ปลอม | ทดสอบอัตโนมัติได้ครบโดยไม่ต้องเรียกโมเดลจริง |
| B | หน้าเว็บ: หน้าห้องที่มีรายการแชต กล่องแชต และ streaming | ต้องลองกับ Hermes และ Claude จริงบนเครื่อง |

PR A ใช้ `Refs #5` ส่วน PR B ใช้ `Closes #5`

## 3. Hermes API ที่ใช้ (ตรวจจาก source ของ v0.23.5)

| Hermes | ใช้ทำอะไร |
| --- | --- |
| `POST /api/sessions` | สร้าง session ว่าง คืน `session.id` |
| `GET /api/sessions/{id}/messages` | ประวัติข้อความของ session |
| `POST /v1/runs` body `{"input": "...", "session_id": "..."}` | เริ่มตอบ คืน 202 `{"run_id": ...}` ทันที Hermes โหลดประวัติของ session มาเป็น context และบันทึกข้อความใหม่ลง session เดียวกัน |
| `GET /v1/runs/{run_id}/events` | SSE: `message.delta` (ข้อความทีละส่วน), `tool.started`, `tool.completed`, `approval.request`, แล้วจบด้วย `run.completed`, `run.failed` หรือ `run.cancelled` |

ทุกคำขอใช้ `Authorization: Bearer <API_SERVER_KEY ของห้อง>`

## 4. การตัดสินใจ

| เรื่อง | เลือก | เหตุผล |
| --- | --- | --- |
| ประวัติแชตเก็บที่ไหน | ใน Hermes ของห้อง (ตามเดิมใน `specs/TECH.md`) · DB ของแอปเก็บแค่ `chat_session` ที่ผูก session กับ user และห้อง | ประวัติแชตไม่ข้ามห้อง และไม่ต้องเก็บข้อความซ้ำ 2 ที่ |
| เห็น session ของใครได้บ้าง | ของตัวเองในห้องนั้นเท่านั้น · id ของ session หรือ run ที่ไม่ใช่ของเราได้ 404 | คนในห้องเดียวกันใช้ Hermes ตัวเดียวกันและ key เดียวกัน Hermes จึงแยกคนไม่ได้ backend ต้องแยกเอง · 404 ไม่บอกว่ามี id นี้อยู่ |
| id ที่เบราว์เซอร์เห็น | `chat_session.id` (ตัวเลขของแอป) ไม่ใช่ id ของ Hermes · run ใช้ `run_id` ของ Hermes ที่สุ่มยาว | เบราว์เซอร์อ้างถึง session ของ Hermes ตรง ๆ ไม่ได้ |
| ตรวจว่า run เป็นของใคร | ตารางใหม่ `chat_run` (run_id, chat_session_id) บันทึกตอนส่งข้อความ | ตอนขอ stream ต้องรู้ว่า run นี้เป็นของ session ไหน · F-06 (อนุมัติ) ใช้ต่อได้ |
| ส่ง stream ยังไง | backend เปิด SSE ไปหา Hermes แล้วส่งต่อทีละ event ให้เบราว์เซอร์ทันที (`text/event-stream`, `Cache-Control: no-cache, no-transform`) · เว็บส่งต่อผ่าน rewrite เดิม | ลองแล้ว rewrite ของ Next.js 16.4 ส่งต่อ SSE ทันทีโดยไม่รอจนจบ · เบราว์เซอร์ใช้ `EventSource` ที่แนบ cookie เอง |
| เรียก Hermes ด้วยอะไร | `httpx2` แบบ async ย้ายจาก dev ไปเป็น library หลัก | ตัวเดียวกับที่ TestClient ใช้ · stream ได้ และ test ใส่ Hermes ปลอมแทนได้ |
| backend คุยกับ Hermes ทาง network ไหน | network ใหม่ห้องละวง `link-dev`, `link-admin`, `link-owner` มีแค่ backend กับ Hermes ของห้องนั้น · backend ไม่เข้า `net-<ห้อง>` | ถ้า backend เข้า `net-dev` sandbox ของ agent จะยิงหา backend ได้ · Hermes ห้องหนึ่งยังมองไม่เห็นอีกห้อง |
| ชื่อแชต | ข้อความแรกที่ส่ง ตัดเหลือ 60 ตัวอักษร เก็บใน `chat_session.title` | ไม่ต้องเรียกโมเดลเพิ่มเพื่อตั้งชื่อ |
| ความยาวข้อความ | 1–8,000 ตัวอักษร | กันคนส่งข้อความยาวมากจนเปลือง token |
| Hermes ไม่ตอบ | 502 `Agent is not reachable` ไม่ส่งรายละเอียด error ของ Hermes ต่อ | error ของ Hermes อาจมี URL ภายในหรือข้อมูลที่ไม่ควรออกไปนอกระบบ |
| `approval.request` | F-05 แค่แสดงว่า "agent รออนุมัติ (มาใน F-06)" | ปุ่มอนุมัติเป็นงานของ F-06 |

## 5. API ใน PR A

ทุก endpoint อยู่ใต้ router `/tenants/{tenant}` ของ F-04 จึงผ่านการตรวจ membership และ test ที่ไล่ทุก route ก่อน

| Method | Path | ผลลัพธ์ | เรียก Hermes |
| --- | --- | --- | --- |
| GET | `/tenants/{tenant}/sessions` | `[{"id","title","created_at"}]` เฉพาะของเราในห้องนี้ ใหม่สุดก่อน | — |
| POST | `/tenants/{tenant}/sessions` | 201 `{"id","title","created_at"}` | `POST /api/sessions` |
| GET | `/tenants/{tenant}/sessions/{id}/messages` | `[{"role","content","timestamp"}]` เฉพาะข้อความของ user และ assistant ที่มีเนื้อหา | `GET /api/sessions/{hermes_id}/messages` |
| POST | `/tenants/{tenant}/sessions/{id}/messages` | body `{"text"}` · 202 `{"run_id"}` | `POST /v1/runs` |
| GET | `/tenants/{tenant}/runs/{run}/events` | SSE ส่งต่อจาก Hermes ทีละ event | `GET /v1/runs/{run_id}/events` |

## 6. ตารางใหม่ (migration `0003`)

| ตาราง | คอลัมน์ | ข้อบังคับ |
| --- | --- | --- |
| `chat_run` | run_id (primary key), chat_session_id, created_at | ลบ chat_session แล้ว run หายตาม |

## 7. PR A: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `specs/F-05/SPEC.md` | ใหม่ | เอกสารนี้ |
| `apps/api/requirements.txt`, `requirements-dev.txt` | แก้ | ย้าย `httpx2` ไปเป็น library หลัก |
| `apps/api/app/models.py` | แก้ | เพิ่ม class `ChatRun` |
| `apps/api/migrations/versions/0003_chat_run.py` | ใหม่ | สร้างตาราง `chat_run` (Alembic เขียนให้) |
| `apps/api/app/hermes.py` | ใหม่ | ตัวเรียก Hermes ของห้อง: ถอดรหัส key, สร้าง session, อ่านประวัติ, เริ่ม run, stream event |
| `apps/api/app/routes/chat.py` | ใหม่ | endpoint แชตทั้ง 5 ตัว ต่อเข้า router `/tenants/{tenant}` |
| `apps/api/app/routes/tenants.py` | แก้ | รวม router แชตเข้ามา |
| `apps/api/app/main.py` | แก้ | `create_app()` รับ transport ของ Hermes ปลอมได้ (ใช้ใน test) |
| `apps/api/tests/fake_hermes.py` | ใหม่ | Hermes ปลอมที่จด URL, key และ body ที่ได้รับ |
| `apps/api/tests/conftest.py` | แก้ | `client` ใช้ Hermes ปลอมเสมอ · fixture `add_user` เพิ่มคนจำลองอีกคนในห้องเดียวกัน |
| `apps/api/tests/test_chat.py` | ใหม่ | test ตาม acceptance criteria ข้อ 1–5 |
| `apps/api/tests/test_migration.py` | แก้ | เพิ่ม `chat_run` |
| `deploy/docker-compose.yml` | แก้ | network `link-<ห้อง>` 3 วง: Hermes ห้องนั้น + `api` |
| `deploy/scripts/count_sessions.py` | ใหม่ | นับ session ใน Hermes ของแต่ละห้อง ใช้ดูว่าแชตไปถึง container ไหน (AC1) |
| `tests/test_compose.py` | แก้ | ตรวจว่า `link-<ห้อง>` มีแค่ 2 ตัวนั้น และ sandbox ไม่อยู่ในวง link |
| `apps/api/README.md`, `specs/TECH.md` | แก้ | API แชต, `chat_run`, network และ AD-10 |

## 8. PR B: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `apps/web/lib/api.ts` | แก้ | ฟังก์ชันเรียก endpoint แชต |
| `apps/web/lib/stream.ts` | ใหม่ | เปิด `EventSource` ไปที่ `/api/tenants/{tenant}/runs/{run}/events` แล้วแปลงเป็น callback |
| `apps/web/app/rooms/[slug]/room-view.tsx` | แก้ | หน้า Workspace: แถบซ้ายเป็นห้องของฉันและรายการแชต ตรงกลางเป็นข้อความและช่องพิมพ์ |
| `apps/web/app/rooms/[slug]/chat.tsx` | ใหม่ | กล่องแชต: แสดงประวัติ ส่งข้อความ และต่อข้อความที่ stream มาทีละส่วน |
| `apps/web/README.md` | แก้ | วิธีลองแชต |

## 9. Acceptance criteria

1. [ ] ข้อความไปถึง container ของห้องที่เลือกเท่านั้น: test ยืนยันว่า Hermes ปลอมได้ URL และ key ของห้องนั้น · บนเครื่องดูได้จาก `count_sessions.py` ที่นับ session ในแต่ละห้อง (PR A, มี test)
2. [ ] คำตอบทยอยแสดงทีละส่วน ไม่ต้องรอจนจบ: backend ส่ง event ต่อทันที (PR A, มี test) · หน้าเว็บต่อข้อความทีละส่วน (PR B, ทดสอบด้วยมือ)
3. [ ] refresh หน้าแล้วประวัติแชตยังอยู่: ประวัติอ่านจาก Hermes (PR A, มี test) · เปิดแชตเดิมแล้วเห็นข้อความครบ (PR B, ทดสอบด้วยมือ)
4. [ ] response และ network log ฝั่งเบราว์เซอร์ไม่มี `API_SERVER_KEY`: test ไล่ทุก response ของ endpoint แชต (PR A) · ค้นใน DevTools (PR B, ทดสอบด้วยมือ)
5. [ ] session และ run ของคนอื่นได้ 404 · route แชตทุกตัวได้ 401/403 ตามกติกา F-04 โดยไม่ต้องเขียน test เพิ่ม (PR A, มี test)
6. [ ] CI ผ่านทั้ง 2 PR

## 10. ความเสี่ยง

- ถ้าห้องตั้ง `approvals.mode: manual` และ agent ขอรันคำสั่งเสี่ยง run จะค้างรออนุมัติจนหมดเวลา เพราะปุ่มอนุมัติมาใน F-06 หน้าเว็บจะบอกว่ารออนุมัติ
- `HERMES_IMAGE_TAG=stable` เลื่อนตาม Hermes รุ่นใหม่ (ตอนนี้มี v0.23.6 แล้ว) ถ้า Runs API เปลี่ยนรูปแบบ test ด้วย Hermes ปลอมจะไม่รู้ ต้องลองกับของจริงทุกครั้งที่อัปเดต Hermes
- ถ้าเบราว์เซอร์หลุดระหว่าง stream คำตอบยังเขียนลง session ใน Hermes ต่อจนจบ เปิดแชตใหม่จะเห็นคำตอบเต็ม
- คำตอบแต่ละครั้งใช้ quota ของ Claude subscription ตอนลองให้ถามสั้น ๆ
- Hermes เห็น `api:8000` ผ่าน `link-<ห้อง>` ทุก endpoint ยกเว้น `/health` และ `/auth/login` ต้องล็อกอินก่อน แต่ยังไม่มีการจำกัดจำนวนครั้งที่ล็อกอินผิด (ความเสี่ยงเดิมของ F-04)
