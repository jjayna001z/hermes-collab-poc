"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { logout, me, myRooms, type Room, type User } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [rooms, setRooms] = useState<Room[] | null>(null);

  useEffect(() => {
    (async () => {
      const who = await me();
      if (who.status === 401) return router.replace("/login");
      setUser(who.data);
      setRooms((await myRooms()).data ?? []);
    })();
  }, [router]);

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  if (!user || rooms === null) {
    return <main className="p-6">กำลังโหลด…</main>;
  }

  return (
    <main className="mx-auto flex w-full max-w-xl flex-col gap-6 p-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">สวัสดี {user.display_name}</h1>
        <button onClick={onLogout} className="rounded-md border border-gray-400 px-3 py-1">
          ออกจากระบบ
        </button>
      </header>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-medium">ห้องของฉัน</h2>
        {rooms.length === 0 ? (
          <p>คุณยังไม่ได้อยู่ในห้องไหน ติดต่อผู้ดูแลระบบเพื่อขอเข้าห้อง</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {rooms.map((r) => (
              <li key={r.slug}>
                <Link
                  href={`/rooms/${r.slug}`}
                  className="block rounded-md border border-gray-400 px-4 py-3 hover:bg-sky-700/10"
                >
                  {r.name} <span className="text-sm opacity-70">({r.slug})</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
