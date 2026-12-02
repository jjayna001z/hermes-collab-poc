"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { room, type Room } from "@/lib/api";

type State = { kind: "loading" } | { kind: "ok"; room: Room } | { kind: "forbidden" };

export default function RoomView() {
  const { slug } = useParams<{ slug: string }>();
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    (async () => {
      const res = await room(slug);
      if (res.status === 401) return router.replace("/login");
      // 403 covers both "not your room" and "no such room", like the backend
      setState(res.status === 200 && res.data ? { kind: "ok", room: res.data } : { kind: "forbidden" });
    })();
  }, [slug, router]);

  return (
    <main className="mx-auto flex w-full max-w-xl flex-col gap-4 p-6">
      <Link href="/" className="text-sky-700 underline dark:text-sky-400">
        ← ห้องของฉัน
      </Link>
      {state.kind === "loading" && <p>กำลังโหลด…</p>}
      {state.kind === "forbidden" && (
        <p role="alert" className="text-red-600 dark:text-red-400">
          คุณไม่มีสิทธิ์เข้าห้องนี้
        </p>
      )}
      {state.kind === "ok" && (
        <>
          <h1 className="text-2xl font-semibold">{state.room.name}</h1>
          <p className="opacity-80">แชตกับ agent ของห้องนี้จะมาใน F-05</p>
        </>
      )}
    </main>
  );
}
