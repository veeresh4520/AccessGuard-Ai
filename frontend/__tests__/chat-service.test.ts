import { afterEach, describe, expect, it, vi } from "vitest";
import { createConversation, sendChatMessage } from "@/services/chat-service";

describe("repository chat API", () => {
  afterEach(() => vi.restoreAllMocks());
  it("uses the versioned API and requests AI generation", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } }));
    await createConversation("project", "snapshot", "Chat");
    await sendChatMessage("conversation", "Explain this repository");
    expect(fetchMock).toHaveBeenNthCalledWith(1, expect.stringContaining("/api/v1/projects/project/conversations"), expect.anything());
    expect(fetchMock).toHaveBeenNthCalledWith(2, expect.stringContaining("/api/v1/conversations/conversation/messages"), expect.objectContaining({ body: JSON.stringify({ content: "Explain this repository", use_llm: true }) }));
  });
});
