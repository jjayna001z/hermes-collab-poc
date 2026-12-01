# hermes-collab-poc

PoC เว็บแอป Hermes Agent แบบ multi-tenant สำหรับใช้ภายในองค์กร แต่ละหน่วยงานมี agent ที่แยกข้อมูลกัน ทำงานร่วมกันผ่านบอร์ดกลาง และพัฒนาด้วยกระบวนการ AI software factory

- สิ่งที่ระบบทำ: [`specs/PRODUCT.md`](specs/PRODUCT.md)
- สถาปัตยกรรมและ API: [`specs/TECH.md`](specs/TECH.md)
- กติกาสำหรับ coding agent: [`AGENTS.md`](AGENTS.md)

## สถานะ

อยู่ระหว่าง M0 (เตรียม factory) วิธีติดตั้งและรันฉบับเต็มจะเพิ่มใน F-11

## พัฒนาในเครื่อง

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```
