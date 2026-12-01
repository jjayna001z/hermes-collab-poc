# F-02 — docker-compose: Hermes 3 ห้อง

Issue: #2 · Milestone: M0 เตรียม factory · ขึ้นกับ: F-01 (merge แล้ว)

> spec นี้แทนข้อความเดิมใน issue #2 เรื่องโมเดล: ช่วงพัฒนาใช้ Claude ผ่านบัญชีที่เชื่อมไว้แล้ว
> ส่วน Ollama + Qwen3 8B เป็นทางเลือกที่เปิดด้วย compose profile (ตาม AD-4 ใน `specs/TECH.md`)

## 1. เป้าหมาย

รัน Hermes Agent 3 ห้อง (`dev`, `admin`, `owner`) แยก container กันด้วย `docker compose up` คำสั่งเดียว
แต่ละห้องเปิด API server ของตัวเอง และคุยกับ Claude ได้

## 2. สิ่งที่จะสร้าง

| ไฟล์ | หน้าที่ |
| --- | --- |
| `deploy/docker-compose.yml` | service `hermes-dev`, `hermes-admin`, `hermes-owner` (+ `ollama` ใน profile `qwen`) |
| `deploy/hermes/<tenant>/config.yaml` | template config ต่อห้อง: provider, model, toolsets |
| `deploy/hermes/<tenant>/.env.example` | template ตัวแปรต่อห้อง (ไม่มีค่าจริง) |
| `deploy/scripts/init_tenants.py` | copy template ไป `deploy/data/<tenant>/` และสร้าง `API_SERVER_KEY` สุ่มต่อห้อง (ไม่ทับของเดิม) |
| `deploy/scripts/smoke_test.py` | ทดสอบ acceptance ข้อ 1, 2, 4 กับ container ที่รันอยู่ |
| `deploy/README.md` | วิธีรันบน Windows และ Mac/Linux |
| `tests/test_compose.py` | test แบบ static ที่รันใน CI ได้ (ไม่ต้องมี Docker) |

## 3. การออกแบบ

**Image:** `nousresearch/hermes-agent` pin tag ผ่านตัวแปร `HERMES_IMAGE_TAG` (ค่าเริ่มต้น `stable`)

**ข้อมูลต่อห้อง:** container ใช้ `/opt/data` เป็น Hermes home
- bind mount `deploy/data/<tenant>/` → `/opt/data` (โฟลเดอร์นี้อยู่ใน `.gitignore` แล้ว)
- template ใน `deploy/hermes/<tenant>/` อยู่ใน Git ส่วนของจริงใน `deploy/data/` ไม่ขึ้น Git

**API server:** ทุกห้องตั้ง `API_SERVER_ENABLED=true`, `API_SERVER_HOST=0.0.0.0`, port 8642 ภายใน container
เปิดออกเครื่องหลักเฉพาะ `127.0.0.1` เท่านั้น:

| ห้อง | port บนเครื่องหลัก |
| --- | --- |
| dev | `127.0.0.1:8642` |
| admin | `127.0.0.1:8643` |
| owner | `127.0.0.1:8644` |

**Network:** แต่ละห้องอยู่ network ของตัวเอง (`net-dev`, `net-admin`, `net-owner`) container ห้องหนึ่งเรียกอีกห้องไม่ได้
backend (F-05) จะเข้าร่วมทุก network ทีหลัง

**โมเดล:** `config.yaml` ทุกห้องตั้ง `provider: anthropic`
credential ของ Claude Code บนเครื่องหลัก mount เข้า container แบบอ่านอย่างเดียว ผ่านตัวแปร `CLAUDE_CREDENTIALS_PATH`
ทางสำรองถ้า mount ไม่ได้: ใส่ `ANTHROPIC_TOKEN` ใน `deploy/data/<tenant>/.env`

**Qwen (ทางเลือก):** `docker compose --profile qwen up` เปิด `ollama` พร้อม `OLLAMA_CONTEXT_LENGTH=65536`
การสลับห้องไปใช้ Qwen ทำโดยแก้ `config.yaml` ของห้องนั้นเท่านั้น

## 4. Acceptance criteria

1. [ ] `docker compose up -d` แล้ว `GET /health` ของทั้ง 3 ห้องตอบสำเร็จ
2. [ ] เรียก API ของห้อง dev ด้วย key ของห้อง admin ได้ 401
3. [ ] container ห้อง dev มองไม่เห็นไฟล์ใน `/opt/data` ของห้อง admin และเรียก `hermes-admin` ทาง network ไม่ได้
4. [ ] ส่งคำถามสั้น ๆ เข้า `/v1/chat/completions` ของแต่ละห้องแล้วได้คำตอบจาก Claude
5. [ ] `git status` หลังรันทั้งหมดไม่มีไฟล์ใน `deploy/data/` และไม่มี key จริงใน diff
6. [ ] CI ผ่าน: `tests/test_compose.py` ตรวจว่ามีครบ 3 service, network แยก, volume แยก, port ผูก `127.0.0.1`, ไม่มี key เขียนตายใน compose

## 5. ความเสี่ยงและสิ่งที่ต้องลองก่อน

- ~~path ของ credential ใน container ยังไม่ยืนยัน~~ **ยืนยันแล้ว (2026-12-01):** mount credential ของ Claude Code ไว้ที่
  `/opt/data/home/.claude/.credentials.json` แบบอ่านอย่างเดียว แล้วทั้ง 3 ห้องแชตกับ Claude ได้ (`smoke_test.py` ผ่าน 12/12 บน Windows + Docker Desktop)
  ไม่ต้องใช้ทางสำรอง `ANTHROPIC_TOKEN`
- **SQLite บน bind mount ของ Docker Desktop:** Hermes เตือนและเปลี่ยนเป็น `journal_mode=DELETE` เอง ข้อมูลไม่เสียแต่ช้ากว่า
  แก้ได้โดยย้าย `/opt/data` ไปเป็น named volume (ทำเป็น issue แยก)
- **agent อ่านไฟล์ใน container ได้ทั้งหมด** รวมถึง `.env` และ credential ที่ mount เข้ามา (terminal backend เป็น `local` ภายใน container)
  ต้องจำกัดใน F-06 และตรวจใน F-10
- **การต่ออายุ login พร้อมกันหลาย container** อาจทำให้หลุด login ถ้าเจอ ให้ login ใหม่บนเครื่องหลักแล้ว restart container
- **ทุกห้องใช้บัญชี Claude เดียวกัน** ใช้ได้ช่วงพัฒนาคนเดียวเท่านั้น

## 6. ไม่อยู่ใน F-02

- backend, Board MCP, PostgreSQL (F-03 ถึง F-07)
- การตั้ง toolset และ approval ละเอียดต่อห้อง (F-06)
