"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { login } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    const { status } = await login(String(form.get("username")), String(form.get("password")));
    setBusy(false);
    if (status === 200) {
      router.replace("/");
    } else if (status === 401 || status === 422) {
      // one message for every wrong input: never say whether the username exists
      setError("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง");
    } else {
      setError("ระบบขัดข้อง ลองใหม่อีกครั้ง");
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-6 p-6">
      <h1 className="text-2xl font-semibold">เข้าสู่ระบบ Hermes Collab</h1>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1">
          <span>ชื่อผู้ใช้</span>
          <input
            name="username"
            autoComplete="username"
            required
            className="rounded-md border border-gray-400 bg-transparent px-3 py-2"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>รหัสผ่าน</span>
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            className="rounded-md border border-gray-400 bg-transparent px-3 py-2"
          />
        </label>
        {error && (
          <p role="alert" className="text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-sky-700 px-4 py-2 font-medium text-white disabled:opacity-50"
        >
          {busy ? "กำลังเข้าสู่ระบบ…" : "เข้าสู่ระบบ"}
        </button>
      </form>
    </main>
  );
}
