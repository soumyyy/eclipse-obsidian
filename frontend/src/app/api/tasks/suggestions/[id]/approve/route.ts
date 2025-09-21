import { NextRequest, NextResponse } from "next/server";
import { getBackendUrl } from "@/utils/config";

export async function POST(req: NextRequest, context: { params: { id: string } }) {
  const { params } = context;
  const backendUrl = getBackendUrl();
  const token = process.env.NEXT_PUBLIC_BACKEND_TOKEN || process.env.BACKEND_API_KEY || process.env.BACKEND_TOKEN;
  const url = new URL(req.url);
  const userId = url.searchParams.get("user_id") || "soumya";

  try {
    const response = await fetch(`${backendUrl}/tasks/suggestions/${params.id}/approve?user_id=${encodeURIComponent(userId)}`, {
      method: "POST",
      headers: { ...(token ? { "X-API-Key": token } : {}) }
    });
    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error("Failed to approve task suggestion:", error);
    return NextResponse.json({ error: "Failed to connect to backend" }, { status: 500 });
  }
}
