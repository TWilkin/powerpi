import { instance, mock, when } from "ts-mockito";
import { vi } from "vitest";
import ConfigService from "./ConfigService.js";
import DatabaseService from "./DatabaseService.js";

const mocks = vi.hoisted(() => ({
    query: vi.fn(),
}));

vi.mock("pg", () => ({
    default: {
        Pool: class {
            connect = async () => ({ query: mocks.query, release: vi.fn() });
        },
    },
}));

const mockedConfigService = mock<ConfigService>();

describe("DatabaseService", () => {
    let subject: DatabaseService | undefined;

    beforeEach(() => {
        when(mockedConfigService.databaseURI).thenResolve("postgres://localhost/powerpi");

        subject = new DatabaseService(instance(mockedConfigService));
    });

    test("getHistoryCount", async () => {
        await subject?.getHistoryCount(undefined, undefined, "device", "thing", "change");

        expect(mocks.query).toHaveBeenCalledWith(
            "SELECT COUNT(*)::int FROM mqtt WHERE type = $1::text AND entity = $2::text AND action = $3::text",
            ["device", "thing", "change"],
        );
    });
});
