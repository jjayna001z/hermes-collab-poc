import { Suspense } from "react";

import RoomView from "./room-view";

// The room name in the URL is only known when someone opens the page, so the part that
// reads it streams in inside <Suspense>; everything around it can be prepared at build time.
export default function RoomPage() {
  return (
    <Suspense fallback={<main className="p-6">กำลังโหลด…</main>}>
      <RoomView />
    </Suspense>
  );
}
