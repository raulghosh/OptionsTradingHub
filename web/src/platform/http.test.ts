import { ApiError, getJson, postJson } from "./http";

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function respond(status: number, body: unknown) {
  fetchMock.mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

it("returns the parsed body on success", async () => {
  respond(200, { ok: true });
  await expect(getJson("/x")).resolves.toEqual({ ok: true });
});

it("sends the client header on writes and surfaces the API's detail on failure", async () => {
  respond(409, { detail: "A snapshot is already running." });
  await expect(postJson("/x")).rejects.toMatchObject({
    status: 409,
    detail: "A snapshot is already running.",
  });
  expect(fetchMock).toHaveBeenCalledWith(
    "/x",
    expect.objectContaining({
      method: "POST",
      headers: expect.objectContaining({ "X-Calscan-Client": "web" }),
    }),
  );
});

it("reports an unreachable server as status 0", async () => {
  fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
  const error = await getJson("/down").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({ status: 0 });
});
